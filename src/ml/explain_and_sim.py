"""Explainable Risk Attribution (XAI), OT Cost Forecasting & What-If Policy Simulator."""

from __future__ import annotations

import numpy as np
import pandas as pd


def explain_alert(
    alert_row: pd.Series,
    daily_df: pd.DataFrame,
    payroll_df: pd.DataFrame,
) -> pd.DataFrame:
    """Decompose an alert's risk_score into transparent business + ML feature contributions."""
    emp_id = str(alert_row["employee_id"])
    a_type = str(alert_row["anomaly_type"])
    risk_score = float(alert_row["risk_score"])
    ml_score = float(alert_row.get("ml_score", 50.0))

    emp_daily = daily_df[daily_df["employee_id"] == emp_id]
    emp_pay = payroll_df[payroll_df["employee_id"] == emp_id]

    avg_z = float(emp_daily["ot_zscore"].max()) if not emp_daily.empty else 0.0
    max_late = float(emp_daily["late_minutes"].max()) if not emp_daily.empty else 0.0
    max_var_pct = float(emp_pay["payroll_variance_pct"].abs().max()) if not emp_pay.empty else 0.0

    raw_weights = {
        "ML Isolation Forest Signal": max(8.0, ml_score * 0.22),
        "OT Z-Score / Legal Cap": (
            (42.0 + min(18.0, avg_z * 4.0))
            if a_type in ("phantom_ot", "legal_ot_cap_breach")
            else min(10.0, max(0.0, avg_z * 2.0))
        ),
        "VN Payroll / Multiplier Variance": (
            (48.0 + min(24.0, max_var_pct))
            if a_type in ("payroll_mismatch", "ot_multiplier_error", "night_shift_leakage")
            else min(10.0, max_var_pct * 0.5)
        ),
        "Cross-Site / Punch Integrity": (
            52.0 if a_type == "impossible_punch" else (36.0 if a_type == "missing_punch" else 4.0)
        ),
        "Chronic Lateness Pattern": (
            (38.0 + min(15.0, max_late / 5.0)) if a_type == "chronic_lateness" else min(8.0, max_late / 15.0)
        ),
    }

    total_w = sum(raw_weights.values()) or 1.0
    rows = [
        {
            "factor": factor,
            "contribution_pts": round(risk_score * (w / total_w), 1),
            "share_pct": round(100.0 * (w / total_w), 1),
        }
        for factor, w in raw_weights.items()
    ]
    return pd.DataFrame(rows).sort_values("contribution_pts", ascending=True).reset_index(drop=True)


def simulate_policy_savings(
    daily_df: pd.DataFrame,
    payroll_df: pd.DataFrame,
    ot_cap_hours: float = 2.0,
    mismatch_block_pct: float = 90.0,
    lateness_reduction_pct: float = 50.0,
) -> dict[str, float]:
    """What-If Policy Simulator: estimate monthly & annual VND savings under HR controls."""
    n_months = max(1, int(daily_df["year_month"].nunique()))

    # Average hourly rate from payroll base salary
    avg_hourly_rate = (
        float(payroll_df["base_salary_vnd"].mean()) / (22.0 * 8.0) if not payroll_df.empty else 95_000.0
    )

    # 1. OT Cap savings: hours above daily cap paid at 1.5x
    excess_ot_hours = float(np.maximum(0.0, daily_df["ot_hours"] - ot_cap_hours).sum())
    ot_cap_savings_period = excess_ot_hours * avg_hourly_rate * 1.5

    # 2. Blocking unexplained positive payroll mismatches
    positive_variance = float(payroll_df.loc[payroll_df["payroll_variance_vnd"] > 1_000_000, "payroll_variance_vnd"].sum())
    mismatch_savings_period = positive_variance * (mismatch_block_pct / 100.0)

    # 3. Productivity recovered from reducing chronic lateness (>=30 min days)
    severe_late_hours = float(daily_df.loc[daily_df["late_minutes"] >= 30, "late_minutes"].sum()) / 60.0
    lateness_savings_period = severe_late_hours * avg_hourly_rate * (lateness_reduction_pct / 100.0)

    total_period = ot_cap_savings_period + mismatch_savings_period + lateness_savings_period
    monthly_total = total_period / n_months
    annual_total = monthly_total * 12.0

    return {
        "ot_cap_savings_m": round((ot_cap_savings_period / n_months) / 1e6, 2),
        "mismatch_savings_m": round((mismatch_savings_period / n_months) / 1e6, 2),
        "lateness_savings_m": round((lateness_savings_period / n_months) / 1e6, 2),
        "monthly_total_savings_m": round(monthly_total / 1e6, 2),
        "annual_total_savings_m": round(annual_total / 1e6, 2),
        "excess_ot_hours_cut": round(excess_ot_hours / n_months, 1),
    }


def forecast_ot_cost(payroll_df: pd.DataFrame, months_ahead: int = 3) -> pd.DataFrame:
    """Linear-trend forecast of monthly paid OT cost (Million VND) for the next N months."""
    monthly = (
        payroll_df.groupby("year_month", as_index=False)["paid_ot_pay_vnd"]
        .sum()
        .sort_values("year_month")
        .reset_index(drop=True)
    )
    monthly["ot_cost_m_vnd"] = (monthly["paid_ot_pay_vnd"] / 1e6).round(2)
    monthly["series"] = "Actual"

    if len(monthly) < 2:
        return monthly[["year_month", "ot_cost_m_vnd", "series"]]

    x = np.arange(len(monthly), dtype=float)
    y = monthly["ot_cost_m_vnd"].to_numpy(dtype=float)
    slope, intercept = np.polyfit(x, y, 1)

    last_period = pd.Period(monthly["year_month"].iloc[-1], freq="M")
    fc_rows = []
    for step in range(1, months_ahead + 1):
        next_x = len(monthly) - 1 + step
        pred = max(0.0, round(float(intercept + slope * next_x), 2))
        fc_rows.append(
            {
                "year_month": str(last_period + step),
                "ot_cost_m_vnd": pred,
                "series": "Forecast",
            }
        )

    return pd.concat([monthly[["year_month", "ot_cost_m_vnd", "series"]], pd.DataFrame(fc_rows)], ignore_index=True)
