"""End-to-end unit, integration & Vietnam Labor Code 2019 boundary tests."""

from __future__ import annotations

from datetime import datetime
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
from src.generator.make_data import build_vn_holidays_df, generate_dataset
from src.ml.detector import detect_anomalies
from src.ml.explain_and_sim import explain_alert, forecast_ot_cost, simulate_policy_savings


def test_full_medallion_ml_ai_and_de_lab(tmp_path: Path) -> None:
    bronze = tmp_path / "bronze"
    silver = tmp_path / "silver"
    gold = tmp_path / "gold"
    db_path = tmp_path / "test_radar.duckdb"

    # 1. Generate compact synthetic dataset (VN Labor Code 2019)
    counts = generate_dataset(n_employees=80, n_months=2, output_dir=bronze, seed=7)
    assert counts["employees"] == 80
    assert counts["vn_holidays"] >= 5
    assert counts["raw_attendance_logs"] > 4000
    assert counts["raw_payroll"] == 160

    # 2. Run DuckDB Medallion ETL (with Watermark, SCD2, Run History)
    dq = run_etl(bronze_dir=bronze, silver_dir=silver, gold_dir=gold, db_path=db_path)
    assert dq["quarantined_rows"] > 0
    assert dq["duplicate_rows_removed"] > 0
    assert 95.0 <= dq["clean_rate_pct"] <= 99.9
    assert (gold / "dim_employee_scd2.parquet").exists()
    assert (gold / "etl_run_history.parquet").exists()

    # 3. Test ZKTeco Vietnamese CSV (dd/MM/yyyy + Vao/Ra) Schema Drift Auto-Mapper + Incremental Load
    zk_df = pd.read_csv(StringIO(make_sample_drifted_csv("zkteco_vn")))
    drift_info = detect_schema_drift(zk_df)
    assert drift_info["has_drift"] is True
    assert drift_info["missing_required"] == []
    mapped = apply_schema_mapping(zk_df, drift_info["suggested_mapping"])
    assert set(mapped["punch_type"].unique()) == {"IN", "OUT"}
    assert mapped["punch_time"].notna().all()

    inc_res = ingest_incremental_logs(
        mapped, bronze_dir=bronze, silver_dir=silver, gold_dir=gold, db_path=db_path
    )
    assert inc_res["status"] == "INGESTED"
    assert inc_res["accepted_rows"] == len(zk_df)

    # Re-ingesting the same batch must be idempotent (0 new rows past watermark)
    inc_again = ingest_incremental_logs(
        mapped, bronze_dir=bronze, silver_dir=silver, gold_dir=gold, db_path=db_path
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

    # 5. Run Hybrid ML Anomaly Detector across all 8 VN HR/payroll scenarios
    alerts, metrics = detect_anomalies(gold_dir=gold, bronze_dir=bronze)
    assert not alerts.empty
    assert set(alerts["anomaly_type"].unique()).issuperset(
        {
            "impossible_punch",
            "missing_punch",
            "payroll_mismatch",
            "ot_multiplier_error",
            "night_shift_leakage",
            "legal_ot_cap_breach",
        }
    )
    assert not metrics.empty
    for scenario in ("payroll_mismatch", "ot_multiplier_error", "night_shift_leakage", "legal_ot_cap_breach"):
        row = metrics[metrics["anomaly_type"] == scenario].iloc[0]
        assert row["precision"] >= 0.90, f"Low precision on {scenario}: {row['precision']}"
        assert row["recall"] >= 0.90, f"Low recall on {scenario}: {row['recall']}"

    # Same data re-processed must flag exactly the same alerts (verdicts depend on it)
    run_etl(bronze_dir=bronze, silver_dir=silver, gold_dir=gold, db_path=db_path, run_mode="INCREMENTAL")
    rerun, _ = detect_anomalies(gold_dir=gold, bronze_dir=bronze)
    assert set(rerun["alert_id"]) == set(alerts["alert_id"])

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

    brief, mode = generate_executive_brief(alerts, scope_label="Test Scope")
    assert "Executive Audit Brief" in brief
    assert len(mode) > 0

    xlsx_bytes = build_audit_excel_bytes(daily, payroll, alerts, dq_df, metrics)
    assert len(xlsx_bytes) > 5000


def test_vn_labor_code_payroll_rules(tmp_path: Path) -> None:
    """Verify exact Vietnam Labor Code 2019 math: 150% weekday, 200% Sunday, 300% Holiday & overnight +30% shift."""
    bronze = tmp_path / "bronze"
    silver = tmp_path / "silver"
    gold = tmp_path / "gold"
    bronze.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "vn_rules.duckdb"

    # Hourly rate = 100,000 VND for crystal-clear hand-verifiable math
    emps = pd.DataFrame(
        [
            {
                "employee_id": "VN01",
                "full_name": "Nguyen Van Day",
                "department": "Manufacturing",
                "home_site": "PLANT_HCM",
                "shift_code": "ADMIN",
                "standard_work_days": 22,
                "base_salary_vnd": 17_600_000,
                "hourly_rate_vnd": 100_000.0,
                "shift_start_hour": 8,
                "shift_end_hour": 17,
                "break_hours": 1.0,
            },
            {
                "employee_id": "VN02",
                "full_name": "Tran Thi Night",
                "department": "Manufacturing",
                "home_site": "PLANT_HCM",
                "shift_code": "NIGHT_SHIFT",
                "standard_work_days": 26,
                "base_salary_vnd": 20_800_000,
                "hourly_rate_vnd": 100_000.0,
                "shift_start_hour": 22,
                "shift_end_hour": 6,
                "break_hours": 0.0,
            },
        ]
    )

    logs = pd.DataFrame(
        [
            # Case 1: Weekday 2h OT (150%) on 2026-09-01 (Tuesday) -> 2 * 100k * 1.5 = 300,000 VND
            {"log_id": 1, "employee_id": "VN01", "punch_time": datetime(2026, 9, 1, 8, 0), "punch_type": "IN", "site": "PLANT_HCM", "device_id": "G1"},
            {"log_id": 2, "employee_id": "VN01", "punch_time": datetime(2026, 9, 1, 19, 0), "punch_type": "OUT", "site": "PLANT_HCM", "device_id": "G1"},
            # Case 2: Public Holiday 4h OT (300%) on 2026-09-02 (National Day) -> 4 * 100k * 3.0 = 1,200,000 VND
            {"log_id": 3, "employee_id": "VN01", "punch_time": datetime(2026, 9, 2, 8, 0), "punch_type": "IN", "site": "PLANT_HCM", "device_id": "G1"},
            {"log_id": 4, "employee_id": "VN01", "punch_time": datetime(2026, 9, 2, 12, 0), "punch_type": "OUT", "site": "PLANT_HCM", "device_id": "G1"},
            # Case 3: Sunday 4h OT (200%) on 2026-09-06 (Sunday) -> 4 * 100k * 2.0 = 800,000 VND
            {"log_id": 5, "employee_id": "VN01", "punch_time": datetime(2026, 9, 6, 8, 0), "punch_type": "IN", "site": "PLANT_HCM", "device_id": "G1"},
            {"log_id": 6, "employee_id": "VN01", "punch_time": datetime(2026, 9, 6, 12, 0), "punch_type": "OUT", "site": "PLANT_HCM", "device_id": "G1"},
            # Case 4: Overnight Shift (22:00 on 2026-09-01 -> 06:00 on 2026-09-02) -> 8h regular night (+30% = 240,000 VND)
            {"log_id": 7, "employee_id": "VN02", "punch_time": datetime(2026, 9, 1, 22, 0), "punch_type": "IN", "site": "PLANT_HCM", "device_id": "G1"},
            {"log_id": 8, "employee_id": "VN02", "punch_time": datetime(2026, 9, 2, 6, 0), "punch_type": "OUT", "site": "PLANT_HCM", "device_id": "G1"},
        ]
    )

    payroll = pd.DataFrame(
        [
            {"employee_id": "VN01", "year_month": "2026-09", "reported_work_days": 1.0, "reported_ot_hours": 10.0, "paid_night_allowance_vnd": 0.0, "paid_ot_pay_vnd": 2_300_000.0, "paid_gross_vnd": 4_700_000.0},
            {"employee_id": "VN02", "year_month": "2026-09", "reported_work_days": 1.0, "reported_ot_hours": 0.0, "paid_night_allowance_vnd": 240_000.0, "paid_ot_pay_vnd": 0.0, "paid_gross_vnd": 2_640_000.0},
        ]
    )

    emps.to_parquet(bronze / "employees.parquet", index=False)
    build_vn_holidays_df().to_parquet(bronze / "vn_holidays.parquet", index=False)
    logs.to_parquet(bronze / "raw_attendance_logs.parquet", index=False)
    payroll.to_parquet(bronze / "raw_payroll.parquet", index=False)

    run_etl(bronze_dir=bronze, silver_dir=silver, gold_dir=gold, db_path=db_path)
    daily = pd.read_parquet(gold / "gold_daily_kpi.parquet")
    pay_audit = pd.read_parquet(gold / "gold_monthly_payroll_audit.parquet")

    # Verify Case 1 (Weekday 150%), Case 2 (Holiday 300%), Case 3 (Sunday 200%)
    vn01_days = daily[daily["employee_id"] == "VN01"].set_index(pd.to_datetime(daily.loc[daily["employee_id"] == "VN01", "work_date"]).dt.strftime("%Y-%m-%d"))
    assert vn01_days.loc["2026-09-01", "day_type"] == "WEEKDAY"
    assert vn01_days.loc["2026-09-01", "calc_daily_ot_pay_vnd"] == 300_000.0
    assert vn01_days.loc["2026-09-02", "day_type"] == "HOLIDAY"
    assert vn01_days.loc["2026-09-02", "calc_daily_ot_pay_vnd"] == 1_200_000.0
    assert vn01_days.loc["2026-09-06", "day_type"] == "WEEKLY_REST"
    assert vn01_days.loc["2026-09-06", "calc_daily_ot_pay_vnd"] == 800_000.0

    # Verify Case 4 (Overnight Shift paired cleanly to 2026-09-01 with 8h regular night + 240k VND allowance)
    vn02_rows = daily[daily["employee_id"] == "VN02"]
    assert len(vn02_rows) == 1
    assert str(vn02_rows.iloc[0]["work_date"])[:10] == "2026-09-01"
    assert vn02_rows.iloc[0]["is_missing_punch"] == False  # noqa: E712
    assert vn02_rows.iloc[0]["night_regular_hours"] == 8.0
    assert vn02_rows.iloc[0]["calc_daily_night_allow_vnd"] == 240_000.0

    # Verify Monthly Payroll Audit exact zero variance for both VN01 and VN02
    assert pay_audit.loc[pay_audit["employee_id"] == "VN01", "payroll_variance_vnd"].iloc[0] == 0.0
    assert pay_audit.loc[pay_audit["employee_id"] == "VN02", "payroll_variance_vnd"].iloc[0] == 0.0


def test_client_onboarding_pii_and_approved_ot_suppression() -> None:
    """Level 1 & 2 test: 4-sheet VN Excel workbook, Decree 13 PII masking & Approved OT suppression."""
    from src.etl.client_onboarding import (
        build_client_excel_template_bytes,
        get_tenant_paths,
        onboard_and_audit_client,
        parse_multisheet_excel,
        purge_tenant_workspace,
    )

    tid = "pytest_sme_l1_l2"
    purge_tenant_workspace(tid)
    try:
        wb_bytes = build_client_excel_template_bytes()
        sheets = parse_multisheet_excel(wb_bytes)
        summary = onboard_and_audit_client(
            tenant_id=tid,
            raw_employees=sheets["employees"],
            raw_attendance=sheets["attendance"],
            raw_payroll=sheets["payroll"],
            raw_approved=sheets["approved"],
            pseudonymize=True,
            default_std_days=26,
        )
        assert summary["employees_loaded"] == 4
        assert summary["approved_requests_loaded"] == 1
        assert summary["flagged_anomalies"] >= 4

        paths = get_tenant_paths(tid)
        emp_stored = pd.read_parquet(paths["bronze"] / "employees.parquet")
        # Verify Decree 13 PII pseudonymization: zero real names persisted
        assert all(str(n).startswith("MASKED_") for n in emp_stored["full_name"])

        alerts = pd.read_parquet(paths["gold"] / "gold_anomalies.parquet")
        types = set(alerts["anomaly_type"].unique())
        assert {"impossible_punch", "ot_multiplier_error", "night_shift_leakage", "missing_punch", "payroll_mismatch"}.issubset(types)
        # SME001's 4h OT on Sep 1 was pre-approved -> must NOT be falsely flagged as phantom_ot
        assert not ((alerts["employee_id"] == "SME001") & (alerts["anomaly_type"] == "phantom_ot")).any()
    finally:
        assert purge_tenant_workspace(tid) is True


def test_level3_fastapi_multitenant_lifecycle(monkeypatch: pytest.MonkeyPatch) -> None:
    """Level 3 test: FastAPI upload -> webhook incremental sync -> anomalies -> Excel export -> Decree 13 purge."""
    from fastapi.testclient import TestClient

    from src.api.main import app, tenant_api_key
    from src.etl.client_onboarding import build_client_excel_template_bytes, purge_tenant_workspace

    tid = "pytest_api_l3"
    purge_tenant_workspace(tid)
    monkeypatch.setenv("RADAR_API_KEY", "admin-key")
    client = TestClient(app, headers={"X-API-Key": tenant_api_key("admin-key", tid)})
    try:
        assert client.get("/health").status_code == 200

        # 1. Upload multi-sheet Excel workbook
        wb_bytes = build_client_excel_template_bytes()
        up_resp = client.post(
            f"/api/v1/tenants/{tid}/audit/upload?pseudonymize_pii=true&default_std_days=26",
            files={"file": ("company.xlsx", wb_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert up_resp.status_code == 200
        body = up_resp.json()
        assert body["tenant_id"] == tid
        assert body["flagged_anomalies"] >= 4

        # 2. Push incremental attendance webhook batch (Oct 1, 2026 — past watermark)
        wh_resp = client.post(
            f"/api/v1/tenants/{tid}/sync/webhook",
            json={
                "source_system": "paradise_hr",
                "events": [
                    {"employee_id": "SME003", "punch_time": "2026-10-01 08:00:00", "punch_type": "IN", "site": "OFFICE_Q1", "device_id": "PARADISE_01"},
                    {"employee_id": "SME003", "punch_time": "2026-10-01 17:05:00", "punch_type": "OUT", "site": "OFFICE_Q1", "device_id": "PARADISE_01"},
                ],
            },
        )
        assert wh_resp.status_code == 200
        assert wh_resp.json()["status"] == "INGESTED"
        assert wh_resp.json()["accepted_rows"] == 2

        # 3. Query anomalies & stream Excel Audit Pack
        an_resp = client.get(f"/api/v1/tenants/{tid}/anomalies?severity=Critical")
        assert an_resp.status_code == 200
        assert an_resp.json()["total_matching"] >= 3

        xl_resp = client.get(f"/api/v1/tenants/{tid}/report/excel")
        assert xl_resp.status_code == 200
        assert len(xl_resp.content) > 5000

        # 4. Decree 13 Right-to-Erasure purge
        del_resp = client.delete(f"/api/v1/tenants/{tid}")
        assert del_resp.status_code == 200
        assert del_resp.json()["purged"] is True
    finally:
        purge_tenant_workspace(tid)


def test_sql_guardrail_blocks_mutations() -> None:
    with pytest.raises(ValueError, match="SELECT or WITH"):
        validate_read_only_sql("DROP TABLE gold_anomalies")
    with pytest.raises(ValueError, match="multiple statements"):
        validate_read_only_sql("SELECT * FROM gold_anomalies; DROP TABLE gold_anomalies")
    with pytest.raises(ValueError, match="forbidden keyword"):
        validate_read_only_sql("SELECT * FROM (DELETE FROM gold_anomalies)")
    with pytest.raises(ValueError, match="forbidden keyword"):
        validate_read_only_sql("SELECT * FROM read_parquet('data/tenants/other/bronze/employees.parquet')")
    with pytest.raises(ValueError, match="forbidden keyword"):
        validate_read_only_sql("SELECT * FROM read_csv_auto('secret.csv')")
