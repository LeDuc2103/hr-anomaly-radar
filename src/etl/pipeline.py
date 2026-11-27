"""DuckDB Medallion ETL pipeline (Bronze -> Silver -> Gold)."""

from __future__ import annotations

from pathlib import Path

import duckdb

from src.config import BRONZE_DIR, DB_PATH, GOLD_DIR, SILVER_DIR, SQL_DIR, ensure_dirs


def run_etl(
    bronze_dir: Path | None = None,
    silver_dir: Path | None = None,
    gold_dir: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, int | float]:
    """Execute Bronze -> Silver -> Gold SQL transformations in DuckDB and export Parquet marts."""
    ensure_dirs()
    b_dir = bronze_dir or BRONZE_DIR
    s_dir = silver_dir or SILVER_DIR
    g_dir = gold_dir or GOLD_DIR
    s_dir.mkdir(parents=True, exist_ok=True)
    g_dir.mkdir(parents=True, exist_ok=True)
    target_db = db_path or DB_PATH

    con = duckdb.connect(str(target_db))
    try:
        # Load Bronze Parquet files
        con.execute(
            f"CREATE OR REPLACE TABLE bronze_employees AS SELECT * FROM read_parquet('{(b_dir / 'employees.parquet').as_posix()}')"
        )
        con.execute(
            f"CREATE OR REPLACE TABLE bronze_attendance_logs AS SELECT * FROM read_parquet('{(b_dir / 'raw_attendance_logs.parquet').as_posix()}')"
        )
        con.execute(
            f"CREATE OR REPLACE TABLE bronze_payroll AS SELECT * FROM read_parquet('{(b_dir / 'raw_payroll.parquet').as_posix()}')"
        )

        # Run Silver & Gold SQL scripts
        for sql_file in ("01_silver_clean.sql", "02_gold_mart.sql"):
            sql_text = (SQL_DIR / sql_file).read_text(encoding="utf-8")
            con.execute(sql_text)

        # Export Silver & Gold Parquet artifacts for fast BI / ML consumption
        con.execute(
            f"COPY silver_daily_attendance TO '{(s_dir / 'silver_daily_attendance.parquet').as_posix()}' (FORMAT PARQUET)"
        )
        con.execute(
            f"COPY silver_quarantine_logs TO '{(s_dir / 'silver_quarantine_logs.parquet').as_posix()}' (FORMAT PARQUET)"
        )
        con.execute(
            f"COPY silver_impossible_punches TO '{(s_dir / 'silver_impossible_punches.parquet').as_posix()}' (FORMAT PARQUET)"
        )
        con.execute(
            f"COPY gold_daily_kpi TO '{(g_dir / 'gold_daily_kpi.parquet').as_posix()}' (FORMAT PARQUET)"
        )
        con.execute(
            f"COPY gold_monthly_payroll_audit TO '{(g_dir / 'gold_monthly_payroll_audit.parquet').as_posix()}' (FORMAT PARQUET)"
        )
        con.execute(
            f"COPY gold_data_quality_summary TO '{(g_dir / 'gold_data_quality_summary.parquet').as_posix()}' (FORMAT PARQUET)"
        )

        summary_row = con.execute("SELECT * FROM gold_data_quality_summary").fetchdf().iloc[0].to_dict()
        return {k: (float(v) if isinstance(v, float) else int(v)) for k, v in summary_row.items()}
    finally:
        con.close()


if __name__ == "__main__":
    metrics = run_etl()
    print("ETL Pipeline completed (Bronze -> Silver -> Gold):")
    for k, v in metrics.items():
        print(f"  - {k}: {v}")
