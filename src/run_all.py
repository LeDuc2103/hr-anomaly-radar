"""Single-command entrypoint: Generate Bronze -> Run DuckDB ETL -> Detect Anomalies."""

from __future__ import annotations

import argparse

from src.etl.pipeline import run_etl
from src.generator.make_data import generate_dataset
from src.ml.detector import detect_anomalies


def run_full_pipeline(employees: int = 500, months: int = 6, seed: int = 42) -> None:
    print("[1/3] Generating synthetic Bronze HR attendance & payroll dataset...")
    counts = generate_dataset(n_employees=employees, n_months=months, seed=seed)
    for k, v in counts.items():
        print(f"      - {k}: {v:,} rows")

    print("\n[2/3] Running DuckDB Medallion ETL (Bronze -> Silver -> Gold)...")
    dq = run_etl()
    print(
        f"      - Raw logs: {int(dq['total_raw_logs']):,} | Quarantined: {int(dq['quarantined_rows']):,} | "
        f"Duplicates removed: {int(dq['duplicate_rows_removed']):,} | Clean rate: {dq['clean_rate_pct']:.2f}%"
    )

    print("\n[3/3] Running Hybrid ML (Isolation Forest + Rules) Anomaly Detector...")
    alerts, metrics = detect_anomalies()
    print(f"      - Total anomalies flagged: {len(alerts):,}")
    if not metrics.empty:
        print("\nModel Evaluation vs Synthetic Ground Truth:")
        print(metrics.to_string(index=False))

    print("\nPipeline finished! Launch dashboard with:")
    print("  streamlit run src/dashboard/app.py")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run full HR Anomaly Radar pipeline.")
    parser.add_argument("--employees", type=int, default=500)
    parser.add_argument("--months", type=int, default=6)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    run_full_pipeline(employees=args.employees, months=args.months, seed=args.seed)
