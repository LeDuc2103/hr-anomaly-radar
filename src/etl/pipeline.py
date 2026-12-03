"""DuckDB Medallion ETL pipeline with Incremental Load, Watermarks, SCD Type 2 & Observability."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from src.config import BRONZE_DIR, DB_PATH, GOLD_DIR, SILVER_DIR, SQL_DIR, ensure_dirs


def _init_metadata_tables(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS etl_watermarks (
            pipeline_name VARCHAR PRIMARY KEY,
            last_log_id BIGINT,
            last_punch_time TIMESTAMP,
            updated_at TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS etl_run_history (
            run_id VARCHAR,
            run_mode VARCHAR,
            started_at TIMESTAMP,
            bronze_ms DOUBLE,
            silver_ms DOUBLE,
            gold_ms DOUBLE,
            total_ms DOUBLE,
            rows_ingested BIGINT,
            quarantined_rows BIGINT,
            duplicates_removed BIGINT,
            clean_rate_pct DOUBLE,
            status VARCHAR
        );
        CREATE TABLE IF NOT EXISTS audit_decisions (
            alert_id VARCHAR PRIMARY KEY,
            decision VARCHAR,
            auditor_note VARCHAR,
            updated_at TIMESTAMP
        );
        """
    )


def _init_scd2_from_bronze(con: duckdb.DuckDBPyConnection) -> None:
    """Initialize SCD Type 2 dimension table for employees with a few realistic historical changes."""
    con.execute(
        """
        CREATE OR REPLACE TABLE dim_employee_scd2 AS
        SELECT
            employee_id,
            full_name,
            department,
            home_site,
            base_salary_vnd,
            hourly_rate_vnd,
            DATE '2026-01-01' AS effective_from,
            DATE '9999-12-31' AS effective_to,
            TRUE AS is_current,
            1 AS version_num,
            'INITIAL_LOAD' AS change_reason
        FROM bronze_employees;
        """
    )


def apply_scd2_change(
    employee_id: str,
    new_department: str,
    new_base_salary_vnd: int,
    effective_date: str = "2026-10-01",
    change_reason: str = "PROMOTION_OR_TRANSFER",
    db_path: Path | None = None,
    gold_dir: Path | None = None,
) -> pd.DataFrame:
    """Apply an SCD Type 2 change: expire current version and insert version N+1."""
    target_db = db_path or DB_PATH
    g_dir = gold_dir or GOLD_DIR
    con = duckdb.connect(str(target_db))
    try:
        curr = con.execute(
            "SELECT * FROM dim_employee_scd2 WHERE employee_id = ? AND is_current = TRUE",
            [employee_id],
        ).fetchdf()
        if curr.empty:
            raise ValueError(f"Employee {employee_id} not found in dim_employee_scd2.")

        row = curr.iloc[0]
        next_ver = int(row["version_num"]) + 1
        eff_dt = pd.Timestamp(effective_date).date()
        prev_end = (pd.Timestamp(effective_date) - pd.Timedelta(days=1)).date()
        new_hourly = round(float(new_base_salary_vnd) / (22 * 8), 2)

        con.execute(
            """
            UPDATE dim_employee_scd2
            SET effective_to = ?, is_current = FALSE
            WHERE employee_id = ? AND is_current = TRUE
            """,
            [prev_end, employee_id],
        )
        con.execute(
            """
            INSERT INTO dim_employee_scd2
            VALUES (?, ?, ?, ?, ?, ?, ?, DATE '9999-12-31', TRUE, ?, ?)
            """,
            [
                employee_id,
                str(row["full_name"]),
                new_department,
                str(row["home_site"]),
                int(new_base_salary_vnd),
                new_hourly,
                eff_dt,
                next_ver,
                change_reason,
            ],
        )
        con.execute(
            f"COPY dim_employee_scd2 TO '{(g_dir / 'dim_employee_scd2.parquet').as_posix()}' (FORMAT PARQUET)"
        )
        return con.execute(
            "SELECT * FROM dim_employee_scd2 WHERE employee_id = ? ORDER BY version_num",
            [employee_id],
        ).fetchdf()
    finally:
        con.close()


def _export_marts(con: duckdb.DuckDBPyConnection, s_dir: Path, g_dir: Path) -> dict[str, int | float]:
    con.execute(f"COPY silver_daily_attendance TO '{(s_dir / 'silver_daily_attendance.parquet').as_posix()}' (FORMAT PARQUET)")
    con.execute(f"COPY silver_quarantine_logs TO '{(s_dir / 'silver_quarantine_logs.parquet').as_posix()}' (FORMAT PARQUET)")
    con.execute(f"COPY silver_impossible_punches TO '{(s_dir / 'silver_impossible_punches.parquet').as_posix()}' (FORMAT PARQUET)")
    con.execute(f"COPY gold_daily_kpi TO '{(g_dir / 'gold_daily_kpi.parquet').as_posix()}' (FORMAT PARQUET)")
    con.execute(f"COPY gold_monthly_payroll_audit TO '{(g_dir / 'gold_monthly_payroll_audit.parquet').as_posix()}' (FORMAT PARQUET)")
    con.execute(f"COPY gold_data_quality_summary TO '{(g_dir / 'gold_data_quality_summary.parquet').as_posix()}' (FORMAT PARQUET)")
    con.execute(f"COPY dim_employee_scd2 TO '{(g_dir / 'dim_employee_scd2.parquet').as_posix()}' (FORMAT PARQUET)")
    con.execute(f"COPY etl_run_history TO '{(g_dir / 'etl_run_history.parquet').as_posix()}' (FORMAT PARQUET)")
    con.execute(f"COPY etl_watermarks TO '{(g_dir / 'etl_watermarks.parquet').as_posix()}' (FORMAT PARQUET)")

    summary_row = con.execute("SELECT * FROM gold_data_quality_summary").fetchdf().iloc[0].to_dict()
    return {k: (float(v) if isinstance(v, float) else int(v)) for k, v in summary_row.items()}


def run_etl(
    bronze_dir: Path | None = None,
    silver_dir: Path | None = None,
    gold_dir: Path | None = None,
    db_path: Path | None = None,
    run_mode: str = "FULL_REFRESH",
) -> dict[str, int | float]:
    """Execute Bronze -> Silver -> Gold SQL transformations in DuckDB with run observability."""
    ensure_dirs()
    b_dir = bronze_dir or BRONZE_DIR
    s_dir = silver_dir or SILVER_DIR
    g_dir = gold_dir or GOLD_DIR
    s_dir.mkdir(parents=True, exist_ok=True)
    g_dir.mkdir(parents=True, exist_ok=True)
    target_db = db_path or DB_PATH

    started_at = datetime.now(timezone.utc).replace(tzinfo=None)
    t0 = time.perf_counter()

    con = duckdb.connect(str(target_db))
    try:
        _init_metadata_tables(con)

        # Bronze load
        t_b = time.perf_counter()
        con.execute(f"CREATE OR REPLACE TABLE bronze_employees AS SELECT * FROM read_parquet('{(b_dir / 'employees.parquet').as_posix()}')")
        holidays_path = b_dir / "vn_holidays.parquet"
        if holidays_path.exists():
            con.execute(f"CREATE OR REPLACE TABLE bronze_vn_holidays AS SELECT * FROM read_parquet('{holidays_path.as_posix()}')")
        else:
            con.execute("CREATE OR REPLACE TABLE bronze_vn_holidays (holiday_date DATE, holiday_name VARCHAR)")
        con.execute(f"CREATE OR REPLACE TABLE bronze_attendance_logs AS SELECT * FROM read_parquet('{(b_dir / 'raw_attendance_logs.parquet').as_posix()}')")
        con.execute(f"CREATE OR REPLACE TABLE bronze_payroll AS SELECT * FROM read_parquet('{(b_dir / 'raw_payroll.parquet').as_posix()}')")
        leave_path = b_dir / "approved_ot_leave.parquet"
        con.execute("CREATE OR REPLACE TABLE bronze_approved_leave (employee_id VARCHAR, work_date DATE, leave_type VARCHAR)")
        if leave_path.exists():
            con.execute(
                "INSERT INTO bronze_approved_leave SELECT CAST(employee_id AS VARCHAR), CAST(work_date AS DATE), "
                f"CAST(leave_type AS VARCHAR) FROM read_parquet('{leave_path.as_posix()}')"
            )
        if run_mode != "INCREMENTAL":
            _init_scd2_from_bronze(con)
        bronze_ms = round((time.perf_counter() - t_b) * 1000, 1)

        # Silver SQL
        t_s = time.perf_counter()
        con.execute((SQL_DIR / "01_silver_clean.sql").read_text(encoding="utf-8"))
        silver_ms = round((time.perf_counter() - t_s) * 1000, 1)

        # Gold SQL
        t_g = time.perf_counter()
        con.execute((SQL_DIR / "02_gold_mart.sql").read_text(encoding="utf-8"))
        gold_ms = round((time.perf_counter() - t_g) * 1000, 1)
        total_ms = round((time.perf_counter() - t0) * 1000, 1)

        # Update watermark
        wm = con.execute("SELECT MAX(log_id), MAX(CAST(punch_time AS TIMESTAMP)) FROM bronze_attendance_logs").fetchone()
        con.execute("DELETE FROM etl_watermarks WHERE pipeline_name = 'attendance_logs'")
        con.execute(
            "INSERT INTO etl_watermarks VALUES ('attendance_logs', ?, ?, ?)",
            [int(wm[0] or 0), wm[1], datetime.now(timezone.utc).replace(tzinfo=None)],
        )

        # Log run history
        dq_row = con.execute("SELECT * FROM gold_data_quality_summary").fetchdf().iloc[0]
        run_id = f"RUN-{started_at.strftime('%Y%m%d-%H%M%S')}"
        con.execute(
            "INSERT INTO etl_run_history VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SUCCESS')",
            [
                run_id,
                run_mode,
                started_at,
                bronze_ms,
                silver_ms,
                gold_ms,
                total_ms,
                int(dq_row["total_raw_logs"]),
                int(dq_row["quarantined_rows"]),
                int(dq_row["duplicate_rows_removed"]),
                float(dq_row["clean_rate_pct"]),
            ],
        )

        return _export_marts(con, s_dir, g_dir)
    finally:
        con.close()


def ingest_incremental_logs(
    new_logs_df: pd.DataFrame,
    bronze_dir: Path | None = None,
    silver_dir: Path | None = None,
    gold_dir: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Incrementally append only rows newer than the watermark, then refresh Silver/Gold marts."""
    b_dir = bronze_dir or BRONZE_DIR
    s_dir = silver_dir or SILVER_DIR
    g_dir = gold_dir or GOLD_DIR
    target_db = db_path or DB_PATH

    bronze_logs_path = b_dir / "raw_attendance_logs.parquet"
    existing = pd.read_parquet(bronze_logs_path)

    con = duckdb.connect(str(target_db))
    try:
        _init_metadata_tables(con)
        wm_row = con.execute(
            "SELECT last_log_id, last_punch_time FROM etl_watermarks WHERE pipeline_name = 'attendance_logs'"
        ).fetchone()
    finally:
        con.close()

    last_log_id = int(wm_row[0]) if wm_row and wm_row[0] is not None else int(existing["log_id"].max())
    last_punch_time = pd.Timestamp(wm_row[1]) if wm_row and wm_row[1] is not None else pd.to_datetime(existing["punch_time"]).max()

    incoming = new_logs_df.copy()
    incoming["punch_time"] = pd.to_datetime(incoming["punch_time"], errors="coerce")

    # Incremental filter: keep rows strictly after watermark (or rows with NULL punch_time so DQ catches them)
    is_new = incoming["punch_time"].isna() | (incoming["punch_time"] > last_punch_time)
    accepted = incoming[is_new].copy()
    skipped_old = int((~is_new).sum())

    if accepted.empty:
        return {
            "accepted_rows": 0,
            "skipped_old_rows": skipped_old,
            "last_watermark_time": str(last_punch_time),
            "status": "NO_NEW_RECORDS",
        }

    accepted["log_id"] = range(last_log_id + 1, last_log_id + 1 + len(accepted))
    accepted = accepted[["log_id", "employee_id", "punch_time", "punch_type", "site", "device_id"]]

    combined = pd.concat([existing, accepted], ignore_index=True)
    combined.to_parquet(bronze_logs_path, index=False)

    dq_metrics = run_etl(
        bronze_dir=b_dir,
        silver_dir=s_dir,
        gold_dir=g_dir,
        db_path=target_db,
        run_mode="INCREMENTAL",
    )
    return {
        "accepted_rows": len(accepted),
        "skipped_old_rows": skipped_old,
        "new_total_raw_logs": int(dq_metrics["total_raw_logs"]),
        "clean_rate_pct": float(dq_metrics["clean_rate_pct"]),
        "status": "INGESTED",
    }


def save_audit_decision(
    alert_id: str,
    decision: str,
    auditor_note: str = "",
    db_path: Path | None = None,
) -> pd.DataFrame:
    """Persist HR auditor verdict (Confirmed Fraud / False Positive / Under Review) in DuckDB."""
    target_db = db_path or DB_PATH
    con = duckdb.connect(str(target_db))
    try:
        _init_metadata_tables(con)
        con.execute("DELETE FROM audit_decisions WHERE alert_id = ?", [alert_id])
        con.execute(
            "INSERT INTO audit_decisions VALUES (?, ?, ?, ?)",
            [alert_id, decision, auditor_note, datetime.now(timezone.utc).replace(tzinfo=None)],
        )
        return con.execute("SELECT * FROM audit_decisions ORDER BY updated_at DESC").fetchdf()
    finally:
        con.close()


def load_audit_decisions(db_path: Path | None = None) -> pd.DataFrame:
    target_db = db_path or DB_PATH
    if not target_db.exists():
        return pd.DataFrame(columns=["alert_id", "decision", "auditor_note", "updated_at"])
    con = duckdb.connect(str(target_db))
    try:
        _init_metadata_tables(con)
        return con.execute("SELECT * FROM audit_decisions ORDER BY updated_at DESC").fetchdf()
    finally:
        con.close()


if __name__ == "__main__":
    metrics = run_etl()
    print("ETL Pipeline completed (Bronze -> Silver -> Gold):")
    for k, v in metrics.items():
        print(f"  - {k}: {v}")
