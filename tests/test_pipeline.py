"""End-to-end unit and integration tests for HR Attendance & Payroll Anomaly Radar."""

from __future__ import annotations

from io import StringIO
from pathlib import Path

import pandas as pd
import pytest

from src.ai.explainer import generate_executive_brief
from src.ai.text_to_sql import (
    SAMPLE_QUESTIONS,
    generate_sql_from_question,
    run_safe_sql,
    validate_read_only_sql,
)
from src.etl.pipeline import (
    apply_scd2_change,
    ingest_incremental_logs,
    load_audit_decisions,
    run_etl,
    save_audit_decision,
)
from src.etl.schema_drift import apply_schema_mapping, detect_schema_drift, make_sample_drifted_csv
from src.export.excel_report import build_audit_excel_bytes
from src.generator.make_data import generate_dataset
from src.ml.detector import detect_anomalies
from src.ml.explain_and_sim import explain_alert, forecast_ot_cost, simulate_policy_savings


def test_full_medallion_ml_ai_and_de_lab(tmp_path: Path) -> None:
    bronze = tmp_path / "bronze"
    silver = tmp_path / "silver"
    gold = tmp_path / "gold"
    db_path = tmp_path / "test_radar.duckdb"

    # 1. Generate compact synthetic dataset
    counts = generate_dataset(n_employees=60, n_months=2, output_dir=bronze, seed=7)
    assert counts["employees"] == 60
    assert counts["raw_attendance_logs"] > 3000
    assert counts["raw_payroll"] == 120

    # 2. Run DuckDB Medallion ETL (with Watermark, SCD2, Run History)
    dq = run_etl(bronze_dir=bronze, silver_dir=silver, gold_dir=gold, db_path=db_path)
    assert dq["quarantined_rows"] > 0
    assert dq["duplicate_rows_removed"] > 0
    assert 95.0 <= dq["clean_rate_pct"] <= 99.9
    assert (gold / "dim_employee_scd2.parquet").exists()
    assert (gold / "etl_run_history.parquet").exists()

    # 3. Test Schema Drift Auto-Mapper + Incremental Load past Watermark
    drifted_df = pd.read_csv(StringIO(make_sample_drifted_csv()))
    drift_info = detect_schema_drift(drifted_df)
    assert drift_info["has_drift"] is True
    assert drift_info["missing_required"] == []
    mapped = apply_schema_mapping(drifted_df, drift_info["suggested_mapping"])
    inc_res = ingest_incremental_logs(
        mapped, bronze_dir=bronze, silver_dir=silver, gold_dir=gold, db_path=db_path
    )
    assert inc_res["status"] == "INGESTED"
    assert inc_res["accepted_rows"] == len(drifted_df)

    # Re-ingesting the exact same batch should skip old rows (except null timestamp)
    inc_again = ingest_incremental_logs(
        mapped[mapped["punch_time"].notna()],
        bronze_dir=bronze,
        silver_dir=silver,
        gold_dir=gold,
        db_path=db_path,
    )
    assert inc_again["accepted_rows"] == 0
    assert inc_again["status"] == "NO_NEW_RECORDS"

    # 4. Test SCD Type 2 version history
    scd_hist = apply_scd2_change(
        employee_id="EMP0001",
        new_department="Engineering",
        new_base_salary_vnd=30_000_000,
        effective_date="2026-10-01",
        db_path=db_path,
        gold_dir=gold,
    )
    assert len(scd_hist) == 2
    assert list(scd_hist["is_current"]) == [False, True]
    assert list(scd_hist["version_num"]) == [1, 2]

    # 5. Run Hybrid ML Anomaly Detector
    alerts, metrics = detect_anomalies(gold_dir=gold, bronze_dir=bronze)
    assert not alerts.empty
    assert set(alerts["anomaly_type"].unique()).issuperset(
        {"impossible_punch", "missing_punch", "payroll_mismatch"}
    )
    payroll_row = metrics[metrics["anomaly_type"] == "payroll_mismatch"].iloc[0]
    assert payroll_row["precision"] >= 0.90
    assert payroll_row["recall"] >= 0.90

    # 6. Test XAI Attribution, What-If Simulator, OT Forecast & Auditor Decisions
    daily = pd.read_parquet(gold / "gold_daily_kpi.parquet")
    payroll = pd.read_parquet(gold / "gold_monthly_payroll_audit.parquet")
    dq_df = pd.read_parquet(gold / "gold_data_quality_summary.parquet")

    xai = explain_alert(alerts.iloc[0], daily, payroll)
    assert len(xai) == 5
    assert abs(xai["share_pct"].sum() - 100.0) <= 1.0

    sim = simulate_policy_savings(daily, payroll, ot_cap_hours=2.0, mismatch_block_pct=90.0)
    assert sim["annual_total_savings_m"] > 0

    fc = forecast_ot_cost(payroll, months_ahead=3)
    assert (fc["series"] == "Forecast").sum() == 3

    save_audit_decision(alerts.iloc[0]["alert_id"], "Confirmed Fraud", "Verified CCTV", db_path=db_path)
    dec = load_audit_decisions(db_path=db_path)
    assert len(dec) == 1
    assert dec.iloc[0]["decision"] == "Confirmed Fraud"

    # 7. Test all 6 Senior Multi-Table JOIN / CTE / Window Function SQL queries + AI Explainer + Excel Export
    for sample_q in SAMPLE_QUESTIONS:
        gen_sql, _ = generate_sql_from_question(sample_q)
        _, res_df = run_safe_sql(gen_sql, gold_dir=gold, silver_dir=silver)
        assert isinstance(res_df, pd.DataFrame)

    gen_sql, _ = generate_sql_from_question("Top 10 employees with highest payroll variance")
    _, res_df = run_safe_sql(gen_sql, gold_dir=gold, silver_dir=silver)
    assert not res_df.empty

    brief, mode = generate_executive_brief(alerts, scope_label="Test Scope")
    assert "Executive Audit Brief" in brief
    assert len(mode) > 0

    xlsx_bytes = build_audit_excel_bytes(daily, payroll, alerts, dq_df, metrics)
    assert len(xlsx_bytes) > 5000


def test_sql_guardrail_blocks_mutations() -> None:
    with pytest.raises(ValueError, match="SELECT or WITH"):
        validate_read_only_sql("DROP TABLE gold_anomalies")
    with pytest.raises(ValueError, match="multiple statements"):
        validate_read_only_sql("SELECT * FROM gold_anomalies; DROP TABLE gold_anomalies")
    with pytest.raises(ValueError, match="forbidden keyword"):
        validate_read_only_sql("SELECT * FROM (DELETE FROM gold_anomalies)")
