"""End-to-end unit and integration tests for HR Attendance & Payroll Anomaly Radar."""

from __future__ import annotations

from pathlib import Path

from src.ai.explainer import generate_executive_brief
from src.etl.pipeline import run_etl
from src.generator.make_data import generate_dataset
from src.ml.detector import detect_anomalies


def test_full_medallion_and_ml_pipeline(tmp_path: Path) -> None:
    bronze = tmp_path / "bronze"
    silver = tmp_path / "silver"
    gold = tmp_path / "gold"
    db_path = tmp_path / "test_radar.duckdb"

    # 1. Generate compact synthetic dataset
    counts = generate_dataset(n_employees=60, n_months=2, output_dir=bronze, seed=7)
    assert counts["employees"] == 60
    assert counts["raw_attendance_logs"] > 3000
    assert counts["raw_payroll"] == 120

    # 2. Run DuckDB Medallion ETL
    dq = run_etl(bronze_dir=bronze, silver_dir=silver, gold_dir=gold, db_path=db_path)
    assert dq["quarantined_rows"] > 0
    assert dq["duplicate_rows_removed"] > 0
    assert 95.0 <= dq["clean_rate_pct"] <= 99.9

    # 3. Run Hybrid ML Anomaly Detector
    alerts, metrics = detect_anomalies(gold_dir=gold, bronze_dir=bronze)
    assert not alerts.empty
    assert set(alerts["anomaly_type"].unique()).issuperset(
        {"impossible_punch", "missing_punch", "payroll_mismatch"}
    )
    assert not metrics.empty

    # Verify high precision on deterministic + ML rules
    payroll_row = metrics[metrics["anomaly_type"] == "payroll_mismatch"].iloc[0]
    assert payroll_row["precision"] >= 0.90
    assert payroll_row["recall"] >= 0.90

    # 4. Verify AI Explainer deterministic fallback (works without GEMINI_API_KEY)
    brief, mode = generate_executive_brief(alerts, scope_label="Test Scope")
    assert "Executive Audit Brief" in brief
    assert len(mode) > 0
