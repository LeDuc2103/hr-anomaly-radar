"""Synthetic HR Attendance & Payroll data generator with labeled anomalies.

Generates 100% synthetic data (zero real employee data) across 3 Bronze datasets:
  - employees.parquet
  - raw_attendance_logs.parquet (100k+ punch events with dirty rows & injected anomalies)
  - raw_payroll.parquet (monthly payroll records with injected payroll-attendance mismatches)
  - ground_truth_anomalies.parquet (for evaluating ML detector precision/recall)
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

from src.config import BRONZE_DIR, ensure_dirs

DEPARTMENTS = [
    ("Manufacturing", 0.36, 11_000_000, 16_000_000),
    ("Operations", 0.22, 13_000_000, 20_000_000),
    ("Engineering", 0.16, 22_000_000, 38_000_000),
    ("Sales", 0.12, 14_000_000, 25_000_000),
    ("Finance", 0.08, 16_000_000, 26_000_000),
    ("HR", 0.06, 14_000_000, 22_000_000),
]
SITES = ["PLANT_HCM", "PLANT_BD", "OFFICE_Q1"]
DEVICES_BY_SITE = {
    "PLANT_HCM": ["GATE_HCM_01", "GATE_HCM_02", "GATE_HCM_03"],
    "PLANT_BD": ["GATE_BD_01", "GATE_BD_02"],
    "OFFICE_Q1": ["DOOR_Q1_01", "DOOR_Q1_02"],
}


def generate_employees(n_employees: int, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    fake = Faker("en_US")
    Faker.seed(seed)

    dept_names = [d[0] for d in DEPARTMENTS]
    dept_probs = [d[1] for d in DEPARTMENTS]
    dept_salary_map = {d[0]: (d[2], d[3]) for d in DEPARTMENTS}

    chosen_depts = rng.choice(dept_names, size=n_employees, p=dept_probs)
    rows = []
    for idx in range(n_employees):
        dept = str(chosen_depts[idx])
        low, high = dept_salary_map[dept]
        base_salary = int(rng.integers(low // 100_000, high // 100_000) * 100_000)
        if dept == "Manufacturing":
            home_site = str(rng.choice(["PLANT_HCM", "PLANT_BD"], p=[0.6, 0.4]))
        elif dept == "Operations":
            home_site = str(rng.choice(SITES, p=[0.4, 0.4, 0.2]))
        else:
            home_site = "OFFICE_Q1"

        rows.append(
            {
                "employee_id": f"EMP{idx + 1:04d}",
                "full_name": fake.name(),
                "department": dept,
                "home_site": home_site,
                "base_salary_vnd": base_salary,
                "hourly_rate_vnd": round(base_salary / (22 * 8), 2),
                "shift_start_hour": 8,
                "shift_end_hour": 17,
            }
        )
    return pd.DataFrame(rows)


def generate_dataset(
    n_employees: int = 500,
    n_months: int = 6,
    end_date: str = "2026-09-30",
    output_dir: Path | None = None,
    seed: int = 42,
) -> dict[str, int]:
    """Generate synthetic Bronze datasets and return row counts."""
    ensure_dirs()
    out = output_dir or BRONZE_DIR
    out.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(seed)
    employees = generate_employees(n_employees=n_employees, seed=seed)

    end_dt = pd.Timestamp(end_date)
    start_dt = pd.Timestamp(end_dt.year, end_dt.month, 1) - pd.DateOffset(months=n_months - 1)
    work_days = pd.bdate_range(start=start_dt, end=end_dt)

    # Pick small subsets of employees for structured anomaly patterns
    emp_ids = employees["employee_id"].to_numpy()
    chronic_late_emps = set(rng.choice(emp_ids, size=max(5, int(n_employees * 0.03)), replace=False))
    phantom_ot_emps = set(rng.choice(emp_ids, size=max(6, int(n_employees * 0.035)), replace=False))
    buddy_punch_emps = set(rng.choice(emp_ids, size=max(4, int(n_employees * 0.02)), replace=False))

    punch_records: list[dict] = []
    ground_truth: list[dict] = []
    daily_expected: list[dict] = []

    emp_lookup = employees.set_index("employee_id").to_dict("index")

    for emp_id in emp_ids:
        info = emp_lookup[emp_id]
        site = info["home_site"]
        devices = DEVICES_BY_SITE[site]
        other_sites = [s for s in SITES if s != site]

        for day in work_days:
            # 4% normal planned leave / absence
            if rng.random() < 0.04:
                continue

            day_dt = day.to_pydatetime()
            shift_start = day_dt.replace(hour=8, minute=0, second=0)
            shift_end = day_dt.replace(hour=17, minute=0, second=0)

            # Normal arrival jitter (-15 to +10 min)
            in_offset_min = int(rng.normal(loc=-3, scale=6))
            in_offset_min = max(-25, min(20, in_offset_min))
            ot_hours = float(rng.choice([0.0, 0.0, 0.0, 0.5, 1.0, 1.5], p=[0.68, 0.05, 0.05, 0.10, 0.08, 0.04]))

            # Anomaly 1: Chronic Monday/Friday lateness
            if emp_id in chronic_late_emps and day.weekday() in (0, 4) and rng.random() < 0.75:
                in_offset_min = int(rng.integers(35, 70))
                ground_truth.append(
                    {
                        "employee_id": emp_id,
                        "work_date": day.date(),
                        "year_month": day.strftime("%Y-%m"),
                        "anomaly_type": "chronic_lateness",
                    }
                )

            # Anomaly 2: Phantom OT spike (3.5h - 6.0h)
            is_phantom_ot = False
            if emp_id in phantom_ot_emps and rng.random() < 0.18:
                ot_hours = float(np.round(rng.uniform(3.5, 6.0), 2))
                is_phantom_ot = True
                ground_truth.append(
                    {
                        "employee_id": emp_id,
                        "work_date": day.date(),
                        "year_month": day.strftime("%Y-%m"),
                        "anomaly_type": "phantom_ot",
                    }
                )

            punch_in = shift_start + timedelta(minutes=in_offset_min)
            out_jitter = int(rng.integers(0, 12))
            punch_out = shift_end + timedelta(minutes=int(ot_hours * 60) + out_jitter)

            dev_in = str(rng.choice(devices))
            dev_out = str(rng.choice(devices))

            # Anomaly 3: Missing OUT punch (~0.8% of employee-days)
            is_missing_out = rng.random() < 0.008
            punch_records.append(
                {
                    "employee_id": emp_id,
                    "punch_time": punch_in,
                    "punch_type": "IN",
                    "site": site,
                    "device_id": dev_in,
                }
            )

            # Dirty DE record: duplicate punch within 15-55 seconds (~1.5%)
            if rng.random() < 0.015:
                punch_records.append(
                    {
                        "employee_id": emp_id,
                        "punch_time": punch_in + timedelta(seconds=int(rng.integers(15, 55))),
                        "punch_type": "IN",
                        "site": site,
                        "device_id": dev_in,
                    }
                )

            # Anomaly 4: Impossible travel / buddy punching across 2 sites within 3-9 minutes
            if emp_id in buddy_punch_emps and rng.random() < 0.08:
                remote_site = str(rng.choice(other_sites))
                punch_records.append(
                    {
                        "employee_id": emp_id,
                        "punch_time": punch_in + timedelta(minutes=int(rng.integers(3, 9))),
                        "punch_type": "IN",
                        "site": remote_site,
                        "device_id": str(rng.choice(DEVICES_BY_SITE[remote_site])),
                    }
                )
                ground_truth.append(
                    {
                        "employee_id": emp_id,
                        "work_date": day.date(),
                        "year_month": day.strftime("%Y-%m"),
                        "anomaly_type": "impossible_punch",
                    }
                )

            if is_missing_out:
                ground_truth.append(
                    {
                        "employee_id": emp_id,
                        "work_date": day.date(),
                        "year_month": day.strftime("%Y-%m"),
                        "anomaly_type": "missing_punch",
                    }
                )
            else:
                punch_records.append(
                    {
                        "employee_id": emp_id,
                        "punch_time": punch_out,
                        "punch_type": "OUT",
                        "site": site,
                        "device_id": dev_out,
                    }
                )

            daily_expected.append(
                {
                    "employee_id": emp_id,
                    "year_month": day.strftime("%Y-%m"),
                    "worked_day": 1.0 if not is_missing_out else 0.5,
                    "ot_hours": 0.0 if is_missing_out else ot_hours,
                    "late_minutes": max(0, in_offset_min),
                    "is_phantom_ot": is_phantom_ot,
                }
            )

    # Inject corrupted/malformed rows for Data Quality quarantine testing (~0.25%)
    n_corrupt = max(30, int(len(punch_records) * 0.0025))
    for i in range(n_corrupt):
        if i % 2 == 0:
            punch_records.append(
                {
                    "employee_id": None,
                    "punch_time": datetime(2026, 6, 15, 8, 5, 0),
                    "punch_type": "IN",
                    "site": "PLANT_HCM",
                    "device_id": "GATE_HCM_01",
                }
            )
        else:
            punch_records.append(
                {
                    "employee_id": str(emp_ids[i % len(emp_ids)]),
                    "punch_time": datetime(2026, 6, 15, 12, 0, 0),
                    "punch_type": "UNKNOWN",
                    "site": "PLANT_HCM",
                    "device_id": "GATE_HCM_01",
                }
            )

    raw_logs = pd.DataFrame(punch_records)
    raw_logs["log_id"] = np.arange(1, len(raw_logs) + 1, dtype=np.int64)
    raw_logs = raw_logs[["log_id", "employee_id", "punch_time", "punch_type", "site", "device_id"]]

    # Build monthly payroll from expected attendance + inject Anomaly 5: payroll_mismatch
    daily_df = pd.DataFrame(daily_expected)
    monthly = (
        daily_df.groupby(["employee_id", "year_month"], as_index=False)
        .agg(
            actual_work_days=("worked_day", "sum"),
            actual_ot_hours=("ot_hours", "sum"),
            total_late_minutes=("late_minutes", "sum"),
        )
        .merge(employees[["employee_id", "base_salary_vnd", "hourly_rate_vnd"]], on="employee_id", how="left")
    )

    monthly["expected_base_pay_vnd"] = (monthly["base_salary_vnd"] * (monthly["actual_work_days"] / 22.0)).round(0)
    monthly["expected_ot_pay_vnd"] = (monthly["actual_ot_hours"] * monthly["hourly_rate_vnd"] * 1.5).round(0)
    monthly["late_deduction_vnd"] = ((monthly["total_late_minutes"] / 60.0) * monthly["hourly_rate_vnd"]).round(0)
    monthly["paid_ot_pay_vnd"] = monthly["expected_ot_pay_vnd"]
    monthly["paid_gross_vnd"] = (
        monthly["expected_base_pay_vnd"] + monthly["paid_ot_pay_vnd"] - monthly["late_deduction_vnd"]
    ).round(0)

    # Inject payroll mismatch on ~2.5% of employee-months
    mismatch_idx = rng.choice(monthly.index, size=max(10, int(len(monthly) * 0.025)), replace=False)
    for idx in mismatch_idx:
        inflated_factor = float(rng.uniform(1.22, 1.48))
        extra_vnd = float(rng.integers(1_800_000, 5_500_000))
        monthly.loc[idx, "paid_ot_pay_vnd"] = round(monthly.loc[idx, "expected_ot_pay_vnd"] * inflated_factor + extra_vnd, 0)
        monthly.loc[idx, "paid_gross_vnd"] = round(
            monthly.loc[idx, "expected_base_pay_vnd"]
            + monthly.loc[idx, "paid_ot_pay_vnd"]
            - monthly.loc[idx, "late_deduction_vnd"],
            0,
        )
        ground_truth.append(
            {
                "employee_id": str(monthly.loc[idx, "employee_id"]),
                "work_date": pd.Timestamp(f"{monthly.loc[idx, 'year_month']}-01").date(),
                "year_month": str(monthly.loc[idx, "year_month"]),
                "anomaly_type": "payroll_mismatch",
            }
        )

    raw_payroll = monthly[
        [
            "employee_id",
            "year_month",
            "actual_work_days",
            "actual_ot_hours",
            "paid_ot_pay_vnd",
            "paid_gross_vnd",
        ]
    ].rename(
        columns={
            "actual_work_days": "reported_work_days",
            "actual_ot_hours": "reported_ot_hours",
        }
    )

    gt_df = pd.DataFrame(ground_truth).drop_duplicates()

    employees.to_parquet(out / "employees.parquet", index=False)
    raw_logs.to_parquet(out / "raw_attendance_logs.parquet", index=False)
    raw_payroll.to_parquet(out / "raw_payroll.parquet", index=False)
    gt_df.to_parquet(out / "ground_truth_anomalies.parquet", index=False)

    return {
        "employees": len(employees),
        "raw_attendance_logs": len(raw_logs),
        "raw_payroll": len(raw_payroll),
        "ground_truth_anomalies": len(gt_df),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic HR attendance & payroll Bronze data.")
    parser.add_argument("--employees", type=int, default=500)
    parser.add_argument("--months", type=int, default=6)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    counts = generate_dataset(n_employees=args.employees, n_months=args.months, seed=args.seed)
    print("Generated synthetic Bronze dataset:")
    for name, count in counts.items():
        print(f"  - {name}: {count:,} rows")


if __name__ == "__main__":
    main()
