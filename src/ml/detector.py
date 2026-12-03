"""Hybrid ML (Isolation Forest) + Vietnam Labor Code 2019 HR Anomaly Detection Engine."""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from src.config import BRONZE_DIR, GOLD_DIR


def _severity(score: float) -> str:
    if score >= 85:
        return "Critical"
    if score >= 70:
        return "High"
    return "Medium"


def detect_anomalies(
    gold_dir: Path | None = None,
    bronze_dir: Path | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run hybrid anomaly detection across 8 HR/payroll scenarios and benchmark against ground truth."""
    g_dir = gold_dir or GOLD_DIR
    b_dir = bronze_dir or BRONZE_DIR

    daily = pd.read_parquet(g_dir / "gold_daily_kpi.parquet")
    payroll = pd.read_parquet(g_dir / "gold_monthly_payroll_audit.parquet")
    # DuckDB row order is not stable and IsolationForest depends on it: sort so re-runs flag the same cases.
    daily = daily.sort_values(["employee_id", "work_date"], ignore_index=True)
    payroll = payroll.sort_values(["employee_id", "year_month"], ignore_index=True)

    # Optional Level 2 Approved OT & Leave Requests (suppresses operational false positives!)
    approved_ot_map: dict[tuple[str, object], float] = {}
    approved_leave_set: set[tuple[str, object]] = set()
    approved_path = b_dir / "approved_ot_leave.parquet"
    if approved_path.exists():
        app_df = pd.read_parquet(approved_path)
        if not app_df.empty:
            app_df["work_date"] = pd.to_datetime(app_df["work_date"]).dt.date
            for r in app_df.itertuples(index=False):
                key = (str(r.employee_id), r.work_date)
                if float(r.approved_ot_hours) > 0:
                    approved_ot_map[key] = max(approved_ot_map.get(key, 0.0), float(r.approved_ot_hours))
                if str(r.leave_type).strip():
                    approved_leave_set.add(key)

    # ------------------------------------------------------------------
    # 1. Daily Attendance Isolation Forest + Business Rules
    # ------------------------------------------------------------------
    att_features = ["late_minutes", "ot_hours", "ot_zscore", "worked_hours", "punch_count", "night_regular_hours"]
    X_att = StandardScaler().fit_transform(daily[att_features].fillna(0.0))
    iso_att = IsolationForest(n_estimators=150, contamination=0.03, random_state=42)
    daily["ml_pred"] = iso_att.fit_predict(X_att)
    raw_scores = -iso_att.decision_function(X_att)
    daily["ml_score_norm"] = np.clip(
        100.0 * (raw_scores - raw_scores.min()) / (raw_scores.max() - raw_scores.min() + 1e-9),
        0.0,
        100.0,
    ).round(1)

    alerts: list[dict] = []

    # Scenario 1: Impossible travel / buddy punching
    imp_df = daily[daily["has_impossible_punch"] == True]  # noqa: E712
    for row in imp_df.itertuples(index=False):
        score = round(min(99.0, 92.0 + 0.07 * row.ml_score_norm), 1)
        alerts.append(
            {
                "employee_id": row.employee_id,
                "full_name": row.full_name,
                "department": row.department,
                "home_site": row.home_site,
                "work_date": pd.Timestamp(row.work_date).date(),
                "year_month": row.year_month,
                "anomaly_type": "impossible_punch",
                "risk_score": score,
                "severity": _severity(score),
                "ml_score": row.ml_score_norm,
                "impact_vnd": 0.0,
                "evidence": f"Punched at {row.distinct_sites} distinct sites within <=15 min on {row.work_date}.",
            }
        )

    # Scenario 2: Phantom OT spike (weekday only; suppressed if covered by Approved OT Request)
    ot_mask = (
        (daily["day_type"] == "WEEKDAY")
        & (daily["ot_hours"] >= 3.5)
        & ((daily["ot_zscore"] >= 2.0) | (daily["ml_pred"] == -1))
    )
    for row in daily[ot_mask].itertuples(index=False):
        w_date = pd.Timestamp(row.work_date).date()
        approved_h = approved_ot_map.get((str(row.employee_id), w_date), 0.0)
        if approved_h > 0 and row.ot_hours <= approved_h + 0.5:
            continue
        score = round(min(97.0, 76.0 + min(15.0, row.ot_zscore * 3.0) + 0.06 * row.ml_score_norm), 1)
        alerts.append(
            {
                "employee_id": row.employee_id,
                "full_name": row.full_name,
                "department": row.department,
                "home_site": row.home_site,
                "work_date": w_date,
                "year_month": row.year_month,
                "anomaly_type": "phantom_ot",
                "risk_score": score,
                "severity": _severity(score),
                "ml_score": row.ml_score_norm,
                "impact_vnd": 0.0,
                "evidence": (
                    f"Weekday OT spiked to {row.ot_hours:.1f}h ({row.shift_code}) vs personal avg "
                    f"{row.emp_avg_ot:.1f}h (Z-score: {row.ot_zscore:.2f}; no matching approved OT form)."
                ),
            }
        )

    # Scenario 3: Missing IN/OUT punch (suppressed if covered by Approved Leave Request)
    miss_df = daily[daily["is_missing_punch"] == True]  # noqa: E712
    for row in miss_df.itertuples(index=False):
        w_date = pd.Timestamp(row.work_date).date()
        if (str(row.employee_id), w_date) in approved_leave_set:
            continue
        score = round(min(84.0, 70.0 + 0.10 * row.ml_score_norm), 1)
        alerts.append(
            {
                "employee_id": row.employee_id,
                "full_name": row.full_name,
                "department": row.department,
                "home_site": row.home_site,
                "work_date": w_date,
                "year_month": row.year_month,
                "anomaly_type": "missing_punch",
                "risk_score": score,
                "severity": _severity(score),
                "ml_score": row.ml_score_norm,
                "impact_vnd": 0.0,
                "evidence": f"Incomplete IN/OUT punch pair ({row.shift_code}) on {row.work_date} (worked_day=0.5).",
            }
        )

    # Scenario 4: Chronic lateness pattern
    late_mask = (daily["day_type"] == "WEEKDAY") & (daily["late_minutes"] >= 35) & (daily["emp_severe_late_days"] >= 4)
    for row in daily[late_mask].itertuples(index=False):
        score = round(min(82.0, 64.0 + min(12.0, row.late_minutes / 6.0)), 1)
        alerts.append(
            {
                "employee_id": row.employee_id,
                "full_name": row.full_name,
                "department": row.department,
                "home_site": row.home_site,
                "work_date": pd.Timestamp(row.work_date).date(),
                "year_month": row.year_month,
                "anomaly_type": "chronic_lateness",
                "risk_score": score,
                "severity": _severity(score),
                "ml_score": row.ml_score_norm,
                "impact_vnd": 0.0,
                "evidence": (
                    f"Arrived {row.late_minutes} min late on {row.day_of_week} "
                    f"({row.emp_severe_late_days} severe late days in period)."
                ),
            }
        )

    # ------------------------------------------------------------------
    # 2. Monthly Payroll Isolation Forest + Vietnam Labor Code 2019 Rules
    # ------------------------------------------------------------------
    pay_features = [
        "payroll_variance_vnd",
        "payroll_variance_pct",
        "ot_pay_variance_vnd",
        "night_allowance_variance_vnd",
        "calc_ot_hours",
        "paid_ot_pay_vnd",
    ]
    X_pay = StandardScaler().fit_transform(payroll[pay_features].fillna(0.0))
    iso_pay = IsolationForest(n_estimators=150, contamination=0.05, random_state=42)
    payroll["ml_pred"] = iso_pay.fit_predict(X_pay)
    pay_raw = -iso_pay.decision_function(X_pay)
    payroll["ml_score_norm"] = np.clip(
        100.0 * (pay_raw - pay_raw.min()) / (pay_raw.max() - pay_raw.min() + 1e-9),
        0.0,
        100.0,
    ).round(1)

    # Scenario 5: Legal OT Cap Breach (Vietnam Labor Code Art. 107: >40h OT/month)
    cap_df = payroll[payroll["calc_ot_hours"] > 40.0]
    for row in cap_df.itertuples(index=False):
        excess_h = row.calc_ot_hours - 40.0
        score = round(min(96.0, 82.0 + min(12.0, excess_h * 0.8)), 1)
        alerts.append(
            {
                "employee_id": row.employee_id,
                "full_name": row.full_name,
                "department": row.department,
                "home_site": row.home_site,
                "work_date": pd.Timestamp(f"{row.year_month}-01").date(),
                "year_month": row.year_month,
                "anomaly_type": "legal_ot_cap_breach",
                "risk_score": score,
                "severity": _severity(score),
                "ml_score": row.ml_score_norm,
                "impact_vnd": 0.0,
                "evidence": (
                    f"Monthly OT reached {row.calc_ot_hours:.1f}h (exceeds VN Labor Code Art. 107 40h/month cap by "
                    f"+{excess_h:.1f}h; 150%={row.weekday_ot_150_hours:.1f}h, 200%={row.sunday_ot_200_hours:.1f}h, "
                    f"300%={row.holiday_ot_300_hours:.1f}h)."
                ),
            }
        )

    # Scenario 6: Night-Shift Allowance Leakage (+30% paid despite 0 night hours 22:00-06:00)
    night_leak_df = payroll[
        (payroll["calc_night_regular_hours"] == 0) & (payroll["paid_night_allowance_vnd"] >= 500_000)
    ]
    for row in night_leak_df.itertuples(index=False):
        score = round(min(97.0, 86.0 + min(9.0, row.paid_night_allowance_vnd / 300_000.0)), 1)
        alerts.append(
            {
                "employee_id": row.employee_id,
                "full_name": row.full_name,
                "department": row.department,
                "home_site": row.home_site,
                "work_date": pd.Timestamp(f"{row.year_month}-01").date(),
                "year_month": row.year_month,
                "anomaly_type": "night_shift_leakage",
                "risk_score": score,
                "severity": _severity(score),
                "ml_score": row.ml_score_norm,
                "impact_vnd": float(row.night_allowance_variance_vnd),
                "evidence": (
                    f"Paid {row.paid_night_allowance_vnd:,.0f} VND night-shift allowance (+30%) despite "
                    f"0.0h worked in 22:00-06:00 window ({row.shift_code})."
                ),
            }
        )

    # Scenario 7: OT Multiplier Error (150%/200%/300% mismatch between paid OT and legal attendance OT)
    mult_err_df = payroll[
        (payroll["ot_pay_variance_vnd"].abs() >= 350_000) & (payroll["calc_expected_ot_pay_vnd"] > 0)
    ]
    for row in mult_err_df.itertuples(index=False):
        ratio = row.paid_ot_pay_vnd / max(1.0, row.calc_expected_ot_pay_vnd)
        score = round(min(98.5, 87.0 + min(10.0, abs(ratio - 1.0) * 12.0)), 1)
        alerts.append(
            {
                "employee_id": row.employee_id,
                "full_name": row.full_name,
                "department": row.department,
                "home_site": row.home_site,
                "work_date": pd.Timestamp(f"{row.year_month}-01").date(),
                "year_month": row.year_month,
                "anomaly_type": "ot_multiplier_error",
                "risk_score": score,
                "severity": _severity(score),
                "ml_score": row.ml_score_norm,
                "impact_vnd": float(row.ot_pay_variance_vnd),
                "evidence": (
                    f"Paid OT ({row.paid_ot_pay_vnd:,.0f} VND) is {ratio:.2f}x legal OT ({row.calc_expected_ot_pay_vnd:,.0f} VND); "
                    f"variance {row.ot_pay_variance_vnd:+,.0f} VND (suspected 150%/200%/300% multiplier misconfiguration)."
                ),
            }
        )

    # Scenario 8: Unexplained Lump-Sum Payroll Mismatch (gross variance beyond OT & night allowance)
    residual_var = (
        payroll["payroll_variance_vnd"]
        - payroll["ot_pay_variance_vnd"]
        - payroll["night_allowance_variance_vnd"]
    )
    pay_mask = residual_var.abs() >= 1_000_000
    for row in payroll[pay_mask].itertuples(index=False):
        res_v = float(row.payroll_variance_vnd - row.ot_pay_variance_vnd - row.night_allowance_variance_vnd)
        score = round(min(99.5, 88.0 + min(10.0, abs(row.payroll_variance_pct) / 3.0)), 1)
        alerts.append(
            {
                "employee_id": row.employee_id,
                "full_name": row.full_name,
                "department": row.department,
                "home_site": row.home_site,
                "work_date": pd.Timestamp(f"{row.year_month}-01").date(),
                "year_month": row.year_month,
                "anomaly_type": "payroll_mismatch",
                "risk_score": score,
                "severity": _severity(score),
                "ml_score": row.ml_score_norm,
                "impact_vnd": res_v,
                "evidence": (
                    f"Unexplained gross payroll excess of {res_v:,.0f} VND ({row.payroll_variance_pct:+.1f}% of base salary) "
                    f"not accounted for by attendance, OT, or night allowance."
                ),
            }
        )

    anomalies_df = pd.DataFrame(alerts)
    if not anomalies_df.empty:
        anomalies_df = anomalies_df.sort_values(
            by=["risk_score", "work_date"], ascending=[False, False]
        ).reset_index(drop=True)
        # Stable across re-runs, so saved auditor verdicts stay on the same employee/date/type.
        anomalies_df["alert_id"] = [
            "ALT-" + hashlib.sha256(f"{r.employee_id}|{r.work_date}|{r.anomaly_type}".encode()).hexdigest()[:12].upper()
            for r in anomalies_df.itertuples(index=False)
        ]
        anomalies_df = anomalies_df.drop_duplicates(subset="alert_id").reset_index(drop=True)
        cols = [
            "alert_id",
            "employee_id",
            "full_name",
            "department",
            "home_site",
            "work_date",
            "year_month",
            "anomaly_type",
            "severity",
            "risk_score",
            "ml_score",
            "impact_vnd",
            "evidence",
        ]
        anomalies_df = anomalies_df[cols]

    anomalies_df.to_parquet(g_dir / "gold_anomalies.parquet", index=False)

    # ------------------------------------------------------------------
    # 3. Evaluate Precision / Recall / F1 against Ground Truth
    # ------------------------------------------------------------------
    gt_path = b_dir / "ground_truth_anomalies.parquet"
    metrics_rows: list[dict] = []
    if gt_path.exists() and not anomalies_df.empty:
        gt = pd.read_parquet(gt_path)
        gt["work_date"] = pd.to_datetime(gt["work_date"]).dt.date
        anomalies_df["work_date"] = pd.to_datetime(anomalies_df["work_date"]).dt.date

        for a_type in sorted(gt["anomaly_type"].unique()):
            gt_set = set(
                zip(
                    gt.loc[gt["anomaly_type"] == a_type, "employee_id"],
                    gt.loc[gt["anomaly_type"] == a_type, "work_date"],
                )
            )
            pred_set = set(
                zip(
                    anomalies_df.loc[anomalies_df["anomaly_type"] == a_type, "employee_id"],
                    anomalies_df.loc[anomalies_df["anomaly_type"] == a_type, "work_date"],
                )
            )
            tp = len(gt_set & pred_set)
            fp = len(pred_set - gt_set)
            fn = len(gt_set - pred_set)
            precision = tp / (tp + fp) if (tp + fp) else 0.0
            recall = tp / (tp + fn) if (tp + fn) else 0.0
            f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
            metrics_rows.append(
                {
                    "anomaly_type": a_type,
                    "true_positives": tp,
                    "false_positives": fp,
                    "false_negatives": fn,
                    "precision": round(precision, 4),
                    "recall": round(recall, 4),
                    "f1_score": round(f1, 4),
                }
            )

    metrics_df = pd.DataFrame(metrics_rows)
    metrics_df.to_parquet(g_dir / "gold_model_metrics.parquet", index=False)
    return anomalies_df, metrics_df


if __name__ == "__main__":
    alerts_df, eval_df = detect_anomalies()
    print(f"Detected {len(alerts_df):,} anomalies across {alerts_df['anomaly_type'].nunique()} scenarios.")
    if not eval_df.empty:
        print("\nModel Evaluation vs Synthetic Ground Truth:")
        print(eval_df.to_string(index=False))
