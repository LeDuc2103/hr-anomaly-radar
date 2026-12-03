"""Synthetic Vietnamese HR Attendance & Payroll data generator with Labor Code 2019 rules.

Generates 100% synthetic data across Bronze datasets:
  - employees.parquet (with shift_code: ADMIN, DAY_SHIFT, NIGHT_SHIFT & standard_work_days: 22/26)
  - vn_holidays.parquet (2026 Vietnam statutory public holidays)
  - raw_attendance_logs.parquet (130k+ punch events including overnight shifts, Sunday/holiday OT)
  - raw_payroll.parquet (monthly payroll with base pay, 150%/200%/300% OT, +30% night allowance)
  - ground_truth_anomalies.parquet (8 labeled anomaly scenarios for ML benchmarking)
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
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

# Vietnam Statutory Public Holidays in 2026 (within Apr-Sep default window & full year)
VN_HOLIDAYS_2026 = [
    ("2026-01-01", "New Year's Day (Tết Dương lịch)"),
    ("2026-04-26", "Hung Kings' Commemoration Day (Giỗ Tổ Hùng Vương)"),
    ("2026-04-30", "Reunification Day (Ngày Giải phóng miền Nam)"),
    ("2026-05-01", "International Workers' Day (Quốc tế Lao động)"),
    ("2026-09-02", "National Day (Quốc khánh 2/9)"),
    ("2026-09-03", "National Day Extended Holiday (Nghỉ lễ Quốc khánh)"),
]


def build_vn_holidays_df() -> pd.DataFrame:
    return pd.DataFrame(
        [{"holiday_date": pd.Timestamp(d).date(), "holiday_name": name} for d, name in VN_HOLIDAYS_2026]
    )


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
            shift_code = str(rng.choice(["DAY_SHIFT", "NIGHT_SHIFT"], p=[0.70, 0.30]))
            standard_work_days = 26
        elif dept == "Operations":
            home_site = str(rng.choice(SITES, p=[0.4, 0.4, 0.2]))
            shift_code = str(rng.choice(["DAY_SHIFT", "NIGHT_SHIFT", "ADMIN"], p=[0.55, 0.25, 0.20]))
            standard_work_days = 26 if shift_code != "ADMIN" else 22
        else:
            home_site = "OFFICE_Q1"
            shift_code = "ADMIN"
            standard_work_days = 22

        if shift_code == "ADMIN":
            shift_start_hour, shift_end_hour, break_hours = 8, 17, 1.0
        elif shift_code == "DAY_SHIFT":
            shift_start_hour, shift_end_hour, break_hours = 6, 14, 0.0
        else:  # NIGHT_SHIFT (overnight 22:00 -> 06:00 next day)
            shift_start_hour, shift_end_hour, break_hours = 22, 6, 0.0

        rows.append(
            {
                "employee_id": f"EMP{idx + 1:04d}",
                "full_name": fake.name(),
                "department": dept,
                "home_site": home_site,
                "shift_code": shift_code,
                "standard_work_days": standard_work_days,
                "base_salary_vnd": base_salary,
                "hourly_rate_vnd": round(base_salary / (standard_work_days * 8.0), 2),
                "shift_start_hour": shift_start_hour,
                "shift_end_hour": shift_end_hour,
                "break_hours": break_hours,
            }
        )
    return pd.DataFrame(rows)


def _overlap_hours(start_dt: datetime, end_dt: datetime, win_start: datetime, win_end: datetime) -> float:
    lo = max(start_dt, win_start)
    hi = min(end_dt, win_end)
    if hi <= lo:
        return 0.0
    return (hi - lo).total_seconds() / 3600.0


def generate_dataset(
    n_employees: int = 500,
    n_months: int = 6,
    end_date: str = "2026-09-30",
    output_dir: Path | None = None,
    seed: int = 42,
) -> dict[str, int]:
    """Generate synthetic Bronze datasets grounded in Vietnam Labor Code 2019."""
    ensure_dirs()
    out = output_dir or BRONZE_DIR
    out.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(seed)
    employees = generate_employees(n_employees=n_employees, seed=seed)
    holidays_df = build_vn_holidays_df()
    holiday_set: set[date] = set(holidays_df["holiday_date"].tolist())

    end_dt = pd.Timestamp(end_date)
    start_dt = pd.Timestamp(end_dt.year, end_dt.month, 1) - pd.DateOffset(months=n_months - 1)
    all_days = pd.date_range(start=start_dt, end=end_dt, freq="D")

    emp_ids = employees["employee_id"].to_numpy()
    chronic_late_emps = set(rng.choice(emp_ids, size=max(5, int(n_employees * 0.03)), replace=False))
    phantom_ot_emps = set(rng.choice(emp_ids, size=max(6, int(n_employees * 0.035)), replace=False))
    buddy_punch_emps = set(rng.choice(emp_ids, size=max(4, int(n_employees * 0.02)), replace=False))
    cap_breach_emps = set(rng.choice(emp_ids, size=max(3, int(n_employees * 0.02)), replace=False))

    punch_records: list[dict] = []
    ground_truth: list[dict] = []
    daily_expected: list[dict] = []

    emp_lookup = employees.set_index("employee_id").to_dict("index")

    for emp_id in emp_ids:
        info = emp_lookup[emp_id]
        site = info["home_site"]
        shift_code = info["shift_code"]
        std_days = int(info["standard_work_days"])
        devices = DEVICES_BY_SITE[site]
        other_sites = [s for s in SITES if s != site]

        for day in all_days:
            d_date = day.date()
            weekday = day.weekday()  # 0=Mon .. 5=Sat, 6=Sun
            is_holiday = d_date in holiday_set
            is_sunday = weekday == 6
            is_saturday = weekday == 5

            # Determine if this is a scheduled workday vs weekend/holiday OT
            if is_holiday:
                # 12% of plant/ops staff work holiday OT (300%)
                if shift_code == "ADMIN" or rng.random() >= 0.12:
                    continue
                day_type = "HOLIDAY"
                ot_mult = 3.0
            elif is_sunday:
                # 8% of staff work Sunday OT (200%), cap_breach_emps work extra Sundays
                prob = 0.45 if emp_id in cap_breach_emps else 0.06
                if rng.random() >= prob:
                    continue
                day_type = "WEEKLY_REST"
                ot_mult = 2.0
            elif is_saturday and std_days == 22:
                continue
            else:
                if rng.random() < 0.04:
                    continue
                day_type = "WEEKDAY"
                ot_mult = 1.5

            day_dt = day.to_pydatetime()
            shift_start = day_dt.replace(hour=int(info["shift_start_hour"]), minute=0, second=0)
            if shift_code == "NIGHT_SHIFT":
                shift_end = (day_dt + timedelta(days=1)).replace(hour=int(info["shift_end_hour"]), minute=0, second=0)
            else:
                shift_end = day_dt.replace(hour=int(info["shift_end_hour"]), minute=0, second=0)

            in_offset_min = max(-20, min(18, int(rng.normal(loc=-3, scale=5))))

            if day_type in ("WEEKLY_REST", "HOLIDAY"):
                # Whole shift counts as OT on Sunday (200%) or Public Holiday (300%)
                ot_hours = float(rng.choice([4.0, 6.0, 8.0], p=[0.35, 0.25, 0.40]))
                if emp_id in cap_breach_emps:
                    ot_hours = 8.0
                punch_in = shift_start + timedelta(minutes=in_offset_min)
                punch_out = punch_in + timedelta(hours=ot_hours, minutes=int(rng.integers(0, 6)))
                is_missing_out = False
            else:
                ot_hours = float(rng.choice([0.0, 0.0, 0.0, 0.5, 1.0, 1.5], p=[0.70, 0.05, 0.05, 0.09, 0.07, 0.04]))
                if emp_id in cap_breach_emps and rng.random() < 0.72:
                    ot_hours = float(rng.choice([2.0, 2.5, 3.0]))

                # Anomaly 1: Chronic Monday/Friday lateness
                if emp_id in chronic_late_emps and weekday in (0, 4) and rng.random() < 0.75:
                    in_offset_min = int(rng.integers(36, 70))
                    ground_truth.append(
                        {
                            "employee_id": emp_id,
                            "work_date": d_date,
                            "year_month": day.strftime("%Y-%m"),
                            "anomaly_type": "chronic_lateness",
                        }
                    )

                # Anomaly 2: Phantom OT spike (3.8h - 6.0h)
                if emp_id in phantom_ot_emps and rng.random() < 0.16:
                    ot_hours = float(np.round(rng.uniform(3.8, 6.0), 2))
                    ground_truth.append(
                        {
                            "employee_id": emp_id,
                            "work_date": d_date,
                            "year_month": day.strftime("%Y-%m"),
                            "anomaly_type": "phantom_ot",
                        }
                    )

                punch_in = shift_start + timedelta(minutes=in_offset_min)
                out_jitter = int(rng.integers(0, 8))
                punch_out = shift_end + timedelta(minutes=int(ot_hours * 60) + out_jitter)
                is_missing_out = rng.random() < 0.008

            dev_in = str(rng.choice(devices))
            dev_out = str(rng.choice(devices))

            punch_records.append(
                {
                    "employee_id": emp_id,
                    "punch_time": punch_in,
                    "punch_type": "IN",
                    "site": site,
                    "device_id": dev_in,
                }
            )

            # Dirty DE record: double-punch within 15-55 seconds (~1.5%)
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

            # Anomaly 3: Impossible travel / buddy punching
            if emp_id in buddy_punch_emps and day_type == "WEEKDAY" and rng.random() < 0.08:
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
                        "work_date": d_date,
                        "year_month": day.strftime("%Y-%m"),
                        "anomaly_type": "impossible_punch",
                    }
                )

            if is_missing_out:
                ground_truth.append(
                    {
                        "employee_id": emp_id,
                        "work_date": d_date,
                        "year_month": day.strftime("%Y-%m"),
                        "anomaly_type": "missing_punch",
                    }
                )
                calc_worked_day = 0.5
                calc_day_ot = 0.0
                calc_night_ot = 0.0
                calc_night_reg = 0.0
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
                night_win_start = day_dt.replace(hour=22, minute=0, second=0)
                night_win_end = (day_dt + timedelta(days=1)).replace(hour=6, minute=0, second=0)
                if day_type == "WEEKDAY":
                    calc_worked_day = 1.0
                    reg_end = min(punch_out, shift_end)
                    calc_night_reg = round(_overlap_hours(punch_in, reg_end, night_win_start, night_win_end), 2)
                    actual_ot = round(max(0.0, (punch_out - shift_end).total_seconds() / 3600.0), 2)
                    calc_night_ot = round(_overlap_hours(shift_end, punch_out, night_win_start, night_win_end), 2)
                    calc_day_ot = round(max(0.0, actual_ot - calc_night_ot), 2)
                else:
                    calc_worked_day = 0.0
                    calc_night_reg = 0.0
                    actual_ot = round(max(0.0, (punch_out - punch_in).total_seconds() / 3600.0), 2)
                    calc_night_ot = round(_overlap_hours(punch_in, punch_out, night_win_start, night_win_end), 2)
                    calc_day_ot = round(max(0.0, actual_ot - calc_night_ot), 2)

            hourly = float(info["hourly_rate_vnd"])
            night_ot_mult = ot_mult + 0.30 + (0.20 * ot_mult)
            expected_ot_pay = (calc_day_ot * hourly * ot_mult) + (calc_night_ot * hourly * night_ot_mult)
            expected_night_allow = calc_night_reg * hourly * 0.30

            daily_expected.append(
                {
                    "employee_id": emp_id,
                    "year_month": day.strftime("%Y-%m"),
                    "worked_day": calc_worked_day,
                    "total_ot_hours": round(calc_day_ot + calc_night_ot, 2),
                    "night_regular_hours": calc_night_reg,
                    "expected_ot_pay_vnd": expected_ot_pay,
                    "expected_night_allow_vnd": expected_night_allow,
                    "late_minutes": max(0, in_offset_min) if day_type == "WEEKDAY" else 0,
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

    # Aggregate monthly payroll
    daily_df = pd.DataFrame(daily_expected)
    monthly = (
        daily_df.groupby(["employee_id", "year_month"], as_index=False)
        .agg(
            actual_work_days=("worked_day", "sum"),
            actual_ot_hours=("total_ot_hours", "sum"),
            actual_night_reg_hours=("night_regular_hours", "sum"),
            expected_ot_pay_vnd=("expected_ot_pay_vnd", "sum"),
            expected_night_allow_vnd=("expected_night_allow_vnd", "sum"),
            total_late_minutes=("late_minutes", "sum"),
        )
        .merge(
            employees[["employee_id", "shift_code", "standard_work_days", "base_salary_vnd", "hourly_rate_vnd"]],
            on="employee_id",
            how="left",
        )
    )

    # Public holidays are paid days (Art. 112); same rule as sql/02_gold_mart.sql
    def _paid_holidays(year_month: str, std_days: int) -> int:
        rest_days = (5, 6) if std_days <= 22 else (6,)
        return sum(
            d.strftime("%Y-%m") == year_month and d.weekday() not in rest_days and start_dt.date() <= d <= end_dt.date()
            for d in holiday_set
        )

    paid_off = [_paid_holidays(r.year_month, r.standard_work_days) for r in monthly.itertuples(index=False)]
    monthly["expected_base_pay_vnd"] = (
        monthly["base_salary_vnd"] * ((monthly["actual_work_days"] + paid_off) / monthly["standard_work_days"])
    ).round(0)
    monthly["expected_ot_pay_vnd"] = monthly["expected_ot_pay_vnd"].round(0)
    monthly["expected_night_allow_vnd"] = monthly["expected_night_allow_vnd"].round(0)
    monthly["late_deduction_vnd"] = ((monthly["total_late_minutes"] / 60.0) * monthly["hourly_rate_vnd"]).round(0)

    monthly["paid_ot_pay_vnd"] = monthly["expected_ot_pay_vnd"]
    monthly["paid_night_allowance_vnd"] = monthly["expected_night_allow_vnd"]

    # Track Anomaly 6: legal_ot_cap_breach (>40h OT/month per VN Labor Code Art. 107)
    for row in monthly[monthly["actual_ot_hours"] > 40.0].itertuples(index=False):
        ground_truth.append(
            {
                "employee_id": str(row.employee_id),
                "work_date": pd.Timestamp(f"{row.year_month}-01").date(),
                "year_month": str(row.year_month),
                "anomaly_type": "legal_ot_cap_breach",
            }
        )

    # Disjoint monthly payroll anomaly injections so labels stay crisp
    available_idx = set(monthly.index.tolist())

    # Anomaly 7: night_shift_leakage (daytime worker paid >=800k VND night allowance with 0 night hours)
    day_zero_night = monthly[monthly["actual_night_reg_hours"] == 0].index.tolist()
    n_night_leak = min(len(day_zero_night), max(8, int(len(monthly) * 0.015)))
    night_leak_idx = list(rng.choice(day_zero_night, size=n_night_leak, replace=False)) if n_night_leak else []
    for idx in night_leak_idx:
        fake_allow = float(rng.integers(900_000, 2_800_000))
        monthly.loc[idx, "paid_night_allowance_vnd"] = fake_allow
        available_idx.discard(idx)
        ground_truth.append(
            {
                "employee_id": str(monthly.loc[idx, "employee_id"]),
                "work_date": pd.Timestamp(f"{monthly.loc[idx, 'year_month']}-01").date(),
                "year_month": str(monthly.loc[idx, "year_month"]),
                "anomaly_type": "night_shift_leakage",
            }
        )

    # Anomaly 8: ot_multiplier_error (OT paid at wrong 200%/300% rate instead of 150%)
    ot_eligible = [i for i in available_idx if monthly.loc[i, "expected_ot_pay_vnd"] >= 1_200_000]
    n_mult_err = min(len(ot_eligible), max(8, int(len(monthly) * 0.015)))
    mult_err_idx = list(rng.choice(ot_eligible, size=n_mult_err, replace=False)) if n_mult_err else []
    for idx in mult_err_idx:
        # Wrongly applied 200% or 300% instead of 150% (factor 1.33x to 2.0x)
        wrong_factor = float(rng.choice([2.0 / 1.5, 3.0 / 1.5]))
        monthly.loc[idx, "paid_ot_pay_vnd"] = round(monthly.loc[idx, "expected_ot_pay_vnd"] * wrong_factor, 0)
        available_idx.discard(idx)
        ground_truth.append(
            {
                "employee_id": str(monthly.loc[idx, "employee_id"]),
                "work_date": pd.Timestamp(f"{monthly.loc[idx, 'year_month']}-01").date(),
                "year_month": str(monthly.loc[idx, "year_month"]),
                "anomaly_type": "ot_multiplier_error",
            }
        )

    # Anomaly 5: general payroll_mismatch (unexplained extra lump-sum gross inflation)
    rem_list = sorted(available_idx)
    n_pay_mis = min(len(rem_list), max(10, int(len(monthly) * 0.02)))
    mismatch_idx = list(rng.choice(rem_list, size=n_pay_mis, replace=False)) if n_pay_mis else []

    monthly["paid_gross_vnd"] = (
        monthly["expected_base_pay_vnd"]
        + monthly["paid_ot_pay_vnd"]
        + monthly["paid_night_allowance_vnd"]
        - monthly["late_deduction_vnd"]
    ).round(0)

    for idx in mismatch_idx:
        extra_vnd = float(rng.integers(1_800_000, 5_500_000))
        monthly.loc[idx, "paid_gross_vnd"] = round(monthly.loc[idx, "paid_gross_vnd"] + extra_vnd, 0)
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
            "paid_night_allowance_vnd",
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
    holidays_df.to_parquet(out / "vn_holidays.parquet", index=False)
    raw_logs.to_parquet(out / "raw_attendance_logs.parquet", index=False)
    raw_payroll.to_parquet(out / "raw_payroll.parquet", index=False)
    gt_df.to_parquet(out / "ground_truth_anomalies.parquet", index=False)

    return {
        "employees": len(employees),
        "vn_holidays": len(holidays_df),
        "raw_attendance_logs": len(raw_logs),
        "raw_payroll": len(raw_payroll),
        "ground_truth_anomalies": len(gt_df),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic Vietnamese HR attendance & payroll Bronze data.")
    parser.add_argument("--employees", type=int, default=500)
    parser.add_argument("--months", type=int, default=6)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    counts = generate_dataset(n_employees=args.employees, n_months=args.months, seed=args.seed)
    print("Generated synthetic Bronze dataset (VN Labor Code 2019):")
    for name, count in counts.items():
        print(f"  - {name}: {count:,} rows")


if __name__ == "__main__":
    main()
