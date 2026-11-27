"""Hybrid ML (Isolation Forest) + Rule-Based HR Anomaly Detection Engine."""

from __future__ import annotations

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
    """Run hybrid anomaly detection on Gold marts and evaluate against synthetic ground truth."""
    g_dir = gold_dir or GOLD_DIR
    b_dir = bronze_dir or BRONZE_DIR

    daily = pd.read_parquet(g_dir / "gold_daily_kpi.parquet")
    payroll = pd.read_parquet(g_dir / "gold_monthly_payroll_audit.parquet")

    # ------------------------------------------------------------------
    # 1. Daily Attendance Isolation Forest + Business Rules
    # ------------------------------------------------------------------
    att_features = ["late_minutes", "ot_hours", "ot_zscore", "worked_hours", "punch_count"]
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

    # Rule + ML: Impossible travel / buddy punching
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

    # Rule + ML: Phantom OT spike
    ot_mask = (daily["ot_hours"] >= 3.2) & ((daily["ot_zscore"] >= 2.0) | (daily["ml_pred"] == -1))
    for row in daily[ot_mask].itertuples(index=False):
        score = round(min(97.0, 76.0 + min(15.0, row.ot_zscore * 3.0) + 0.06 * row.ml_score_norm), 1)
        alerts.append(
            {
                "employee_id": row.employee_id,
                "full_name": row.full_name,
                "department": row.department,
                "home_site": row.home_site,
                "work_date": pd.Timestamp(row.work_date).date(),
                "year_month": row.year_month,
                "anomaly_type": "phantom_ot",
                "risk_score": score,
                "severity": _severity(score),
                "ml_score": row.ml_score_norm,
                "impact_vnd": 0.0,
                "evidence": (
                    f"OT spiked to {row.ot_hours:.1f}h vs personal avg {row.emp_avg_ot:.1f}h "
                    f"(Z-score: {row.ot_zscore:.2f})."
                ),
            }
        )

    # Rule: Missing IN/OUT punch
    miss_df = daily[daily["is_missing_punch"] == True]  # noqa: E712
    for row in miss_df.itertuples(index=False):
        score = round(min(84.0, 70.0 + 0.10 * row.ml_score_norm), 1)
        alerts.append(
            {
                "employee_id": row.employee_id,
                "full_name": row.full_name,
                "department": row.department,
                "home_site": row.home_site,
                "work_date": pd.Timestamp(row.work_date).date(),
                "year_month": row.year_month,
                "anomaly_type": "missing_punch",
                "risk_score": score,
                "severity": _severity(score),
                "ml_score": row.ml_score_norm,
                "impact_vnd": 0.0,
                "evidence": f"Incomplete IN/OUT punch pair on {row.work_date} (worked_day defaulted to 0.5).",
            }
        )

    # Rule + ML: Chronic lateness pattern
    late_mask = (daily["late_minutes"] >= 35) & (daily["emp_severe_late_days"] >= 4)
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
    # 2. Monthly Payroll Mismatch Isolation Forest + Reconciliation Rule
    # ------------------------------------------------------------------
    pay_features = ["payroll_variance_vnd", "payroll_variance_pct", "calc_ot_hours", "paid_ot_pay_vnd"]
    X_pay = StandardScaler().fit_transform(payroll[pay_features].fillna(0.0))
    iso_pay = IsolationForest(n_estimators=150, contamination=0.03, random_state=42)
    payroll["ml_pred"] = iso_pay.fit_predict(X_pay)
    pay_raw = -iso_pay.decision_function(X_pay)
    payroll["ml_score_norm"] = np.clip(
        100.0 * (pay_raw - pay_raw.min()) / (pay_raw.max() - pay_raw.min() + 1e-9),
        0.0,
        100.0,
    ).round(1)

    pay_mask = (payroll["payroll_variance_vnd"].abs() >= 1_000_000) | (
        (payroll["ml_pred"] == -1) & (payroll["payroll_variance_pct"].abs() >= 8.0)
    )
    for row in payroll[pay_mask].itertuples(index=False):
        score = round(min(99.5, 86.0 + min(10.0, abs(row.payroll_variance_pct) / 3.0)), 1)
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
                "impact_vnd": float(row.payroll_variance_vnd),
                "evidence": (
                    f"Paid gross exceeds attendance-calculated gross by {row.payroll_variance_vnd:,.0f} VND "
                    f"({row.payroll_variance_pct:+.1f}% of base salary)."
                ),
            }
        )

    anomalies_df = pd.DataFrame(alerts)
    if not anomalies_df.empty:
        anomalies_df = anomalies_df.sort_values(
            by=["risk_score", "work_date"], ascending=[False, False]
        ).reset_index(drop=True)
        anomalies_df["alert_id"] = [f"ALT-{i + 1:05d}" for i in range(len(anomalies_df))]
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
    # 3. Evaluate Precision / Recall / F1 against Ground Truth (if present)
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
    print(f"Detected {len(alerts_df):,} anomalies.")
    if not eval_df.empty:
        print("\nModel Evaluation vs Synthetic Ground Truth:")
        print(eval_df.to_string(index=False))
