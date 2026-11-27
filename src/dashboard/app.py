"""Interactive Streamlit Dashboard for HR Attendance & Payroll Anomaly Radar."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ai.explainer import generate_executive_brief
from src.config import GOLD_DIR, SILVER_DIR
from src.run_all import run_full_pipeline

st.set_page_config(
    page_title="HR Attendance & Payroll Anomaly Radar",
    page_icon="🛡️",
    layout="wide",
)


@st.cache_data(show_spinner=False)
def load_marts() -> dict[str, pd.DataFrame]:
    if not (GOLD_DIR / "gold_anomalies.parquet").exists():
        run_full_pipeline(employees=500, months=6, seed=42)

    return {
        "daily": pd.read_parquet(GOLD_DIR / "gold_daily_kpi.parquet"),
        "payroll": pd.read_parquet(GOLD_DIR / "gold_monthly_payroll_audit.parquet"),
        "anomalies": pd.read_parquet(GOLD_DIR / "gold_anomalies.parquet"),
        "dq": pd.read_parquet(GOLD_DIR / "gold_data_quality_summary.parquet"),
        "metrics": pd.read_parquet(GOLD_DIR / "gold_model_metrics.parquet"),
        "quarantine": pd.read_parquet(SILVER_DIR / "silver_quarantine_logs.parquet"),
    }


def main() -> None:
    st.title("🛡️ HR Attendance & Payroll Anomaly Radar")
    st.caption(
        "End-to-End **Data Engineering (DuckDB Medallion)** • **ML Anomaly Detection (Isolation Forest)** • **GenAI Audit Copilot (Gemini)**"
    )

    with st.spinner("Loading Gold analytics marts..."):
        data = load_marts()

    daily = data["daily"]
    payroll = data["payroll"]
    anomalies = data["anomalies"]
    dq = data["dq"].iloc[0]
    metrics = data["metrics"]
    quarantine = data["quarantine"]

    # Sidebar Filters
    st.sidebar.header("Filters")
    depts = sorted(daily["department"].unique().tolist())
    months = sorted(daily["year_month"].unique().tolist())
    severities = ["Critical", "High", "Medium"]
    a_types = sorted(anomalies["anomaly_type"].unique().tolist()) if not anomalies.empty else []

    sel_depts = st.sidebar.multiselect("Department", depts, default=depts)
    sel_months = st.sidebar.multiselect("Year-Month", months, default=months)
    sel_sev = st.sidebar.multiselect("Severity", severities, default=severities)
    sel_types = st.sidebar.multiselect("Anomaly Type", a_types, default=a_types)

    if st.sidebar.button("Regenerate Synthetic Data"):
        st.cache_data.clear()
        with st.spinner("Running full Bronze -> Silver -> Gold -> ML pipeline..."):
            run_full_pipeline(employees=500, months=6, seed=42)
        st.rerun()

    # Apply filters
    f_daily = daily[daily["department"].isin(sel_depts) & daily["year_month"].isin(sel_months)]
    f_payroll = payroll[payroll["department"].isin(sel_depts) & payroll["year_month"].isin(sel_months)]
    f_anom = anomalies[
        anomalies["department"].isin(sel_depts)
        & anomalies["year_month"].isin(sel_months)
        & anomalies["severity"].isin(sel_sev)
        & anomalies["anomaly_type"].isin(sel_types)
    ]

    # Top KPI Row
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Daily Attendance Records", f"{len(f_daily):,}")
    c2.metric("Total OT Hours", f"{f_daily['ot_hours'].sum():,.1f} h")
    c3.metric(
        "Flagged Anomalies",
        f"{len(f_anom):,}",
        delta=f"{int((f_anom['severity'] == 'Critical').sum())} Critical",
        delta_color="inverse",
    )
    c4.metric("Payroll Variance Exposure", f"{f_anom['impact_vnd'].sum() / 1e6:,.1f}M VND")

    tab1, tab2, tab3 = st.tabs(
        ["📊 Executive Overview", "🚨 Anomaly Radar & AI Copilot", "🧪 Pipeline & Model Quality"]
    )

    # ------------------------------------------------------------------
    # TAB 1: Executive Overview
    # ------------------------------------------------------------------
    with tab1:
        col_left, col_right = st.columns(2)

        with col_left:
            ot_trend = (
                f_daily.groupby(["year_month", "department"], as_index=False)["ot_hours"]
                .sum()
                .sort_values("year_month")
            )
            fig_ot = px.line(
                ot_trend,
                x="year_month",
                y="ot_hours",
                color="department",
                markers=True,
                title="Monthly Overtime Trend by Department",
                labels={"year_month": "Month", "ot_hours": "OT Hours"},
            )
            st.plotly_chart(fig_ot, use_container_width=True)

        with col_right:
            day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
            heat_df = (
                f_daily[f_daily["day_of_week"].isin(day_order)]
                .groupby(["department", "day_of_week"], as_index=False)["late_minutes"]
                .mean()
            )
            heat_pivot = (
                heat_df.pivot(index="department", columns="day_of_week", values="late_minutes")
                .reindex(columns=day_order)
                .fillna(0)
            )
            fig_heat = px.imshow(
                heat_pivot,
                text_auto=".1f",
                color_continuous_scale="Blues",
                title="Average Late Minutes Heatmap (Department × Weekday)",
                labels={"color": "Avg Late (min)"},
            )
            st.plotly_chart(fig_heat, use_container_width=True)

        pay_dept = (
            f_payroll.groupby("department", as_index=False)
            .agg(
                paid_gross_m=("paid_gross_vnd", lambda s: s.sum() / 1e6),
                variance_m=("payroll_variance_vnd", lambda s: s.sum() / 1e6),
            )
            .sort_values("variance_m", ascending=False)
        )
        fig_pay = px.bar(
            pay_dept,
            x="department",
            y="variance_m",
            color="variance_m",
            color_continuous_scale="Reds",
            title="Unexplained Payroll Variance by Department (Million VND)",
            labels={"department": "Department", "variance_m": "Variance (M VND)"},
        )
        st.plotly_chart(fig_pay, use_container_width=True)

    # ------------------------------------------------------------------
    # TAB 2: Anomaly Radar & AI Copilot
    # ------------------------------------------------------------------
    with tab2:
        left, right = st.columns([1.2, 1])
        with left:
            if not f_anom.empty:
                by_type = (
                    f_anom.groupby(["anomaly_type", "severity"], as_index=False)
                    .size()
                    .rename(columns={"size": "count"})
                )
                fig_type = px.bar(
                    by_type,
                    x="anomaly_type",
                    y="count",
                    color="severity",
                    color_discrete_map={"Critical": "#EF4444", "High": "#F59E0B", "Medium": "#38BDF8"},
                    title="Flagged Anomalies by Type & Severity",
                )
                st.plotly_chart(fig_type, use_container_width=True)
            else:
                st.info("No anomalies match current filter selection.")

        with right:
            st.subheader("🤖 GenAI Audit Copilot")
            scope = ", ".join(sel_depts) if len(sel_depts) <= 2 else f"{len(sel_depts)} Departments"
            if st.button("Generate Executive Audit Brief", type="primary"):
                with st.spinner("Analyzing anomalies..."):
                    brief, mode = generate_executive_brief(f_anom, scope_label=scope)
                st.caption(f"Engine: **{mode}**")
                st.markdown(brief)
            else:
                st.info("Click **Generate Executive Audit Brief** to summarize root causes and HR actions.")

        st.subheader("Priority Anomaly Queue")
        st.dataframe(
            f_anom[
                [
                    "alert_id",
                    "employee_id",
                    "full_name",
                    "department",
                    "work_date",
                    "anomaly_type",
                    "severity",
                    "risk_score",
                    "impact_vnd",
                    "evidence",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

    # ------------------------------------------------------------------
    # TAB 3: Pipeline & Data Quality
    # ------------------------------------------------------------------
    with tab3:
        st.subheader("Medallion ETL Data Quality Gates (Bronze → Silver → Gold)")
        q1, q2, q3, q4 = st.columns(4)
        q1.metric("Raw Punch Logs", f"{int(dq['total_raw_logs']):,}")
        q2.metric("Quarantined Rows", f"{int(dq['quarantined_rows']):,}")
        q3.metric("Duplicates Removed (<=60s)", f"{int(dq['duplicate_rows_removed']):,}")
        q4.metric("Clean Rate", f"{float(dq['clean_rate_pct']):.2f}%")

        col_q1, col_q2 = st.columns(2)
        with col_q1:
            q_break = quarantine.groupby("reject_reason", as_index=False).size().rename(columns={"size": "rows"})
            fig_q = px.bar(
                q_break,
                x="reject_reason",
                y="rows",
                title="Quarantined Records by Reject Reason",
                color="reject_reason",
            )
            st.plotly_chart(fig_q, use_container_width=True)

        with col_q2:
            st.markdown("#### Hybrid ML Evaluation vs Synthetic Ground Truth")
            if not metrics.empty:
                st.dataframe(metrics, use_container_width=True, hide_index=True)
            else:
                st.info("Ground truth evaluation not available.")


if __name__ == "__main__":
    main()
