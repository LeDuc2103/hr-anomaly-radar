"""Interactive 5-Tab Streamlit Dashboard for HR Attendance & Payroll Anomaly Radar."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ai.explainer import _get_secret, generate_executive_brief, list_available_gemini_models
from src.ai.text_to_sql import SAMPLE_QUESTIONS, generate_sql_from_question, run_safe_sql
from src.config import GOLD_DIR, SILVER_DIR
from src.etl.pipeline import (
    apply_scd2_change,
    ingest_incremental_logs,
    load_audit_decisions,
    save_audit_decision,
)
from src.etl.schema_drift import (
    EXPECTED_SCHEMA,
    apply_schema_mapping,
    detect_schema_drift,
    make_sample_drifted_csv,
)
from src.export.excel_report import build_audit_excel_bytes
from src.ml.detector import detect_anomalies
from src.ml.explain_and_sim import explain_alert, forecast_ot_cost, simulate_policy_savings
from src.run_all import run_full_pipeline

st.set_page_config(
    page_title="HR Attendance & Payroll Anomaly Radar",
    page_icon="🛡️",
    layout="wide",
)


@st.cache_data(ttl=3600, show_spinner=False)
def get_live_models() -> list[str]:
    return list_available_gemini_models()


@st.cache_data(show_spinner=False)
def load_marts() -> dict[str, pd.DataFrame]:
    required = [
        GOLD_DIR / "gold_anomalies.parquet",
        GOLD_DIR / "dim_employee_scd2.parquet",
        GOLD_DIR / "etl_run_history.parquet",
    ]
    needs_rebuild = not all(p.exists() for p in required)
    if not needs_rebuild:
        # Auto-upgrade older v0.2 Parquet files when new v0.3 VN payroll columns are missing
        pay_cols = pd.read_parquet(GOLD_DIR / "gold_monthly_payroll_audit.parquet").columns
        if "ot_pay_variance_vnd" not in pay_cols:
            needs_rebuild = True
    if needs_rebuild:
        run_full_pipeline(employees=500, months=6, seed=42)

    return {
        "daily": pd.read_parquet(GOLD_DIR / "gold_daily_kpi.parquet"),
        "payroll": pd.read_parquet(GOLD_DIR / "gold_monthly_payroll_audit.parquet"),
        "anomalies": pd.read_parquet(GOLD_DIR / "gold_anomalies.parquet"),
        "dq": pd.read_parquet(GOLD_DIR / "gold_data_quality_summary.parquet"),
        "metrics": pd.read_parquet(GOLD_DIR / "gold_model_metrics.parquet"),
        "quarantine": pd.read_parquet(SILVER_DIR / "silver_quarantine_logs.parquet"),
        "scd2": pd.read_parquet(GOLD_DIR / "dim_employee_scd2.parquet"),
        "runs": pd.read_parquet(GOLD_DIR / "etl_run_history.parquet"),
        "watermarks": pd.read_parquet(GOLD_DIR / "etl_watermarks.parquet"),
    }


def main() -> None:
    st.title("🛡️ HR Attendance & Payroll Anomaly Radar")
    st.caption(
        "Interactive **Data Engineering (DuckDB Medallion • Incremental • SCD2 • Schema Drift)** • "
        "**Hybrid ML + XAI** • **Agentic Text-to-SQL & GenAI Copilot**"
    )

    with st.spinner("Loading Gold analytics marts..."):
        data = load_marts()

    daily = data["daily"]
    payroll = data["payroll"]
    anomalies = data["anomalies"]
    dq_df = data["dq"]
    dq = dq_df.iloc[0]
    metrics = data["metrics"]
    quarantine = data["quarantine"]
    scd2 = data["scd2"]
    runs = data["runs"]
    watermarks = data["watermarks"]

    # ------------------------------------------------------------------
    # Sidebar: Filters + One-Click Excel Audit Export
    # ------------------------------------------------------------------
    st.sidebar.header("Filters")
    depts = sorted(daily["department"].unique().tolist())
    months = sorted(daily["year_month"].unique().tolist())
    severities = ["Critical", "High", "Medium"]
    a_types = sorted(anomalies["anomaly_type"].unique().tolist()) if not anomalies.empty else []

    sel_depts = st.sidebar.multiselect("Department", depts, default=depts)
    sel_months = st.sidebar.multiselect("Year-Month", months, default=months)
    sel_sev = st.sidebar.multiselect("Severity", severities, default=severities)
    sel_types = st.sidebar.multiselect("Anomaly Type", a_types, default=a_types)

    f_daily = daily[daily["department"].isin(sel_depts) & daily["year_month"].isin(sel_months)]
    f_payroll = payroll[payroll["department"].isin(sel_depts) & payroll["year_month"].isin(sel_months)]
    f_anom = anomalies[
        anomalies["department"].isin(sel_depts)
        & anomalies["year_month"].isin(sel_months)
        & anomalies["severity"].isin(sel_sev)
        & anomalies["anomaly_type"].isin(sel_types)
    ]

    st.sidebar.divider()
    st.sidebar.subheader("🤖 AI Engine Settings")
    has_key = bool(_get_secret("GEMINI_API_KEY"))
    st.sidebar.caption("Gemini API Key: **Connected**" if has_key else "Gemini API Key: **Not set (Fallback)**")
    model_options = get_live_models()
    secret_model = _get_secret("GEMINI_MODEL")
    default_idx = model_options.index(secret_model) if secret_model in model_options else 0
    selected_model = st.sidebar.selectbox("Gemini Model (Live Discovery)", model_options, index=default_idx)

    st.sidebar.divider()
    st.sidebar.subheader("Export & Actions")
    excel_bytes = build_audit_excel_bytes(f_daily, f_payroll, f_anom, dq_df, metrics)
    st.sidebar.download_button(
        label="📥 Download Excel Audit Pack (.xlsx)",
        data=excel_bytes,
        file_name="HR_Anomaly_Audit_Pack.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )

    if st.sidebar.button("🔄 Reset & Regenerate Data", use_container_width=True):
        st.cache_data.clear()
        with st.spinner("Running full Bronze -> Silver -> Gold -> ML pipeline..."):
            run_full_pipeline(employees=500, months=6, seed=42)
        st.rerun()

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

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        [
            "📊 Overview & What-If",
            "🚨 Anomaly XAI & Audit",
            "💬 AI Text-to-SQL",
            "⚙️ DE Lab (Incremental & SCD2)",
            "🧪 Pipeline Observability",
        ]
    )

    # ------------------------------------------------------------------
    # TAB 1: Executive Overview, OT Forecast & What-If Simulator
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

        st.divider()
        st.subheader("🇻🇳 Vietnam Labor Code 2019 Breakdown (OT 150% / 200% / 300% & Night Shift +30%)")
        vn_ot = (
            f_payroll.groupby("department", as_index=False)
            .agg(
                weekday_150=("weekday_ot_150_hours", "sum"),
                sunday_200=("sunday_ot_200_hours", "sum"),
                holiday_300=("holiday_ot_300_hours", "sum"),
                night_shift_hrs=("calc_night_regular_hours", "sum"),
            )
            .melt(id_vars="department", var_name="category", value_name="hours")
        )
        fig_vn = px.bar(
            vn_ot,
            x="department",
            y="hours",
            color="category",
            barmode="group",
            title="Hours by Legal Rate Category & Department",
            labels={"hours": "Hours", "category": "Labor Code Category"},
        )
        st.plotly_chart(fig_vn, use_container_width=True)

        st.divider()
        st.subheader("🎛️ Interactive What-If Policy Simulator & 3-Month OT Cost Forecast")
        sim_col, fc_col = st.columns([1.15, 1])

        with sim_col:
            s1, s2, s3 = st.columns(3)
            ot_cap = s1.slider("Daily OT Cap (hours)", min_value=1.0, max_value=4.0, value=2.0, step=0.5)
            block_pct = s2.slider("Block Payroll Mismatch (%)", min_value=0, max_value=100, value=90, step=10)
            late_pct = s3.slider("Reduce Chronic Lateness (%)", min_value=0, max_value=100, value=50, step=10)

            sim = simulate_policy_savings(
                f_daily,
                f_payroll,
                ot_cap_hours=ot_cap,
                mismatch_block_pct=float(block_pct),
                lateness_reduction_pct=float(late_pct),
            )
            m1, m2, m3 = st.columns(3)
            m1.metric("Est. Monthly Savings", f"{sim['monthly_total_savings_m']:,.2f}M VND")
            m2.metric("Est. Annual Savings", f"{sim['annual_total_savings_m']:,.1f}M VND")
            m3.metric("OT Hours Cut / Month", f"{sim['excess_ot_hours_cut']:,.1f} h")

            sav_df = pd.DataFrame(
                [
                    {"Lever": "OT Cap Control", "Monthly Savings (M VND)": sim["ot_cap_savings_m"]},
                    {"Lever": "Payroll Mismatch Block", "Monthly Savings (M VND)": sim["mismatch_savings_m"]},
                    {"Lever": "Lateness Recovery", "Monthly Savings (M VND)": sim["lateness_savings_m"]},
                ]
            )
            fig_sav = px.bar(
                sav_df,
                x="Lever",
                y="Monthly Savings (M VND)",
                color="Lever",
                text_auto=".2f",
                title="Projected Monthly Savings Breakdown (Million VND)",
            )
            fig_sav.update_layout(showlegend=False)
            st.plotly_chart(fig_sav, use_container_width=True)

        with fc_col:
            fc_df = forecast_ot_cost(f_payroll, months_ahead=3)
            fig_fc = px.line(
                fc_df,
                x="year_month",
                y="ot_cost_m_vnd",
                color="series",
                markers=True,
                color_discrete_map={"Actual": "#38BDF8", "Forecast": "#F59E0B"},
                title="Monthly Paid OT Cost: Actual vs 3-Month Linear Forecast (M VND)",
                labels={"year_month": "Month", "ot_cost_m_vnd": "OT Cost (M VND)"},
            )
            st.plotly_chart(fig_fc, use_container_width=True)

    # ------------------------------------------------------------------
    # TAB 2: Anomaly Radar, Explainable AI (XAI) & Auditor Verdict Workflow
    # ------------------------------------------------------------------
    with tab2:
        left, right = st.columns([1.15, 1])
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
                with st.spinner(f"Analyzing anomalies with {selected_model}..."):
                    brief, mode = generate_executive_brief(f_anom, scope_label=scope, model_override=selected_model)
                st.caption(f"Engine: **{mode}**")
                st.markdown(brief)
            else:
                st.info("Click **Generate Executive Audit Brief** to summarize root causes and HR actions.")

        st.divider()
        st.subheader("🔍 Interactive Alert Drill-Down (Explainable Risk Attribution & Audit Decision)")
        if not f_anom.empty:
            top_options = f_anom.head(100)
            alert_labels = {
                f"{r.alert_id} | {r.employee_id} ({r.department}) | {r.anomaly_type} | Risk {r.risk_score}": r.alert_id
                for r in top_options.itertuples(index=False)
            }
            chosen_label = st.selectbox("Select an alert to inspect & audit:", list(alert_labels.keys()))
            chosen_id = alert_labels[chosen_label]
            chosen_row = top_options[top_options["alert_id"] == chosen_id].iloc[0]

            xai_col, act_col = st.columns([1.2, 1])
            with xai_col:
                xai_df = explain_alert(chosen_row, daily, payroll)
                fig_xai = px.bar(
                    xai_df,
                    x="contribution_pts",
                    y="factor",
                    orientation="h",
                    text="share_pct",
                    color="contribution_pts",
                    color_continuous_scale="Teal",
                    title=f"Risk Score Attribution ({chosen_row['risk_score']} pts) — {chosen_row['employee_id']}",
                    labels={"contribution_pts": "Risk Points", "factor": "Signal"},
                )
                fig_xai.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
                fig_xai.update_layout(coloraxis_showscale=False)
                st.plotly_chart(fig_xai, use_container_width=True)

            with act_col:
                st.markdown(f"**Employee:** `{chosen_row['employee_id']}` — {chosen_row['full_name']}")
                st.markdown(f"**Department / Site:** {chosen_row['department']} / `{chosen_row['home_site']}`")
                st.markdown(f"**Date:** `{chosen_row['work_date']}` | **Severity:** `{chosen_row['severity']}`")
                st.markdown(f"**Evidence:** {chosen_row['evidence']}")

                with st.form("audit_decision_form"):
                    verdict = st.radio(
                        "HR Auditor Verdict",
                        ["Confirmed Fraud", "False Positive", "Under Review"],
                        horizontal=True,
                    )
                    note = st.text_input("Auditor Note", placeholder="e.g., Verified CCTV gate log, escalated to HRBP")
                    submitted = st.form_submit_button("💾 Save Decision to DuckDB", type="primary")
                    if submitted:
                        save_audit_decision(chosen_id, verdict, note)
                        st.success(f"Saved verdict **{verdict}** for `{chosen_id}` in DuckDB.")

        decisions_df = load_audit_decisions()
        display_anom = f_anom.merge(
            decisions_df[["alert_id", "decision", "auditor_note"]], on="alert_id", how="left"
        )
        display_anom["decision"] = display_anom["decision"].fillna("Pending")

        st.subheader("Priority Anomaly Queue")
        st.dataframe(
            display_anom[
                [
                    "alert_id",
                    "decision",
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
    # TAB 3: Interactive AI Text-to-SQL Analyst (with SQL Guardrail)
    # ------------------------------------------------------------------
    with tab3:
        st.subheader("💬 Agentic Text-to-SQL Analyst (Read-Only DuckDB Guardrail)")
        st.caption(
            "Ask questions in **English or Vietnamese** — AI converts them to safe read-only DuckDB SQL, "
            "executes against Gold Parquet marts, and auto-charts the result. Try typing `DROP TABLE` to test the SQL Guardrail!"
        )

        st.markdown("**Quick Questions:**")
        q_cols = st.columns(3)
        for idx, sample_q in enumerate(SAMPLE_QUESTIONS):
            if q_cols[idx % 3].button(sample_q, key=f"sample_q_{idx}", use_container_width=True):
                st.session_state["nl_question"] = sample_q
                sql_gen, engine_lbl = generate_sql_from_question(sample_q, model_override=selected_model)
                st.session_state["sql_editor"] = sql_gen
                st.session_state["sql_engine"] = engine_lbl

        question = st.text_input(
            "Ask a natural-language question:",
            value=st.session_state.get("nl_question", SAMPLE_QUESTIONS[0]),
            placeholder="e.g., Top 10 nhân viên lệch lương cao nhất hoặc Total OT hours by department",
        )

        if st.button("✨ Generate SQL from Question", type="primary"):
            sql_gen, engine_lbl = generate_sql_from_question(question, model_override=selected_model)
            st.session_state["nl_question"] = question
            st.session_state["sql_editor"] = sql_gen
            st.session_state["sql_engine"] = engine_lbl

        default_sql = st.session_state.get(
            "sql_editor",
            "SELECT department, anomaly_type, COUNT(*) AS alert_count, ROUND(SUM(impact_vnd) / 1e6, 2) AS impact_m_vnd\n"
            "FROM gold_anomalies\nGROUP BY department, anomaly_type\nORDER BY alert_count DESC\nLIMIT 20",
        )
        if "sql_engine" in st.session_state:
            st.caption(f"Generator: **{st.session_state['sql_engine']}**")

        sql_text = st.text_area("Editable DuckDB SQL (Read-Only Guardrail Active):", value=default_sql, height=220)

        if st.button("▶️ Execute Safe SQL"):
            try:
                safe_sql, res_df = run_safe_sql(sql_text)
                st.success(f"Executed safely ({len(res_df):,} rows returned).")
                st.dataframe(res_df, use_container_width=True, hide_index=True)

                # Auto-chart if result has >=1 categorical/string col and >=1 numeric col
                num_cols = res_df.select_dtypes(include="number").columns.tolist()
                cat_cols = [c for c in res_df.columns if c not in num_cols]
                if not res_df.empty and num_cols and cat_cols:
                    fig_auto = px.bar(
                        res_df.head(20),
                        x=cat_cols[0],
                        y=num_cols[0],
                        color=cat_cols[1] if len(cat_cols) > 1 else None,
                        title=f"Auto-Chart: {num_cols[0]} by {cat_cols[0]}",
                    )
                    st.plotly_chart(fig_auto, use_container_width=True)
            except ValueError as guard_err:
                st.error(f"🛡️ {guard_err}")
            except Exception as sql_err:
                st.error(f"SQL execution error: {sql_err}")

    # ------------------------------------------------------------------
    # TAB 4: DE Lab — Incremental Load, Schema Drift & SCD Type 2
    # ------------------------------------------------------------------
    with tab4:
        de_left, de_right = st.columns(2)

        with de_left:
            st.subheader("📤 Incremental Ingestion & Schema Drift Auto-Mapper")
            st.caption(
                "Upload a new CSV with renamed columns (e.g. `emp_code`, `scan_datetime`, `io_flag`). "
                "The pipeline auto-maps drifted columns, filters rows newer than the watermark, and refreshes Gold + ML."
            )
            dl1, dl2 = st.columns(2)
            dl1.download_button(
                "⬇️ Sample Drifted CSV (EN)",
                data=make_sample_drifted_csv("generic"),
                file_name="sample_drifted_oct2026.csv",
                mime="text/csv",
                use_container_width=True,
            )
            dl2.download_button(
                "⬇️ Sample ZKTeco VN (dd/MM/yyyy)",
                data=make_sample_drifted_csv("zkteco_vn"),
                file_name="sample_zkteco_vn_oct2026.csv",
                mime="text/csv",
                use_container_width=True,
            )

            uploaded = st.file_uploader("Upload Attendance CSV", type=["csv"])
            if uploaded is not None:
                raw_up = pd.read_csv(uploaded)
                st.markdown(f"**Uploaded preview:** `{len(raw_up)}` rows × `{len(raw_up.columns)}` columns")
                st.dataframe(raw_up.head(10), use_container_width=True, hide_index=True)

                drift = detect_schema_drift(raw_up)
                if drift["has_drift"]:
                    st.warning("Schema Drift detected! Review and confirm auto-mapped columns below:")
                    st.dataframe(pd.DataFrame(drift["drift_events"]), use_container_width=True, hide_index=True)
                else:
                    st.success("Schema matches canonical format exactly.")

                confirmed_map: dict[str, str | None] = {}
                col_choices = ["(None)"] + list(raw_up.columns)
                m_cols = st.columns(len(EXPECTED_SCHEMA))
                for idx, canonical in enumerate(EXPECTED_SCHEMA):
                    suggested = drift["suggested_mapping"].get(canonical)
                    default_idx = col_choices.index(suggested) if suggested in col_choices else 0
                    picked = m_cols[idx].selectbox(f"`{canonical}` ←", col_choices, index=default_idx, key=f"map_{canonical}")
                    confirmed_map[canonical] = None if picked == "(None)" else picked

                if st.button("🚀 Run Incremental Ingestion (Watermark)", type="primary"):
                    mapped_df = apply_schema_mapping(raw_up, confirmed_map)
                    with st.spinner("Ingesting incremental rows & refreshing Gold + ML..."):
                        res = ingest_incremental_logs(mapped_df)
                        if res["status"] == "INGESTED":
                            detect_anomalies()
                            st.cache_data.clear()
                    if res["status"] == "INGESTED":
                        st.success(
                            f"Ingested **{res['accepted_rows']}** new rows (skipped **{res['skipped_old_rows']}** older than watermark). "
                            f"New total raw logs: **{res['new_total_raw_logs']:,}** | Clean rate: **{res['clean_rate_pct']}%**."
                        )
                        st.rerun()
                    else:
                        st.info(
                            f"No new rows ingested (all {res['skipped_old_rows']} rows were <= watermark `{res['last_watermark_time']}`)."
                        )

        with de_right:
            st.subheader("🧬 SCD Type 2 Employee Dimension Simulator")
            st.caption(
                "Simulate a mid-year promotion, department transfer, or salary adjustment. "
                "SCD Type 2 automatically closes the previous version (`is_current=False`) and opens version N+1."
            )
            emp_list = sorted(scd2["employee_id"].unique().tolist())
            sel_emp = st.selectbox("Select Employee ID:", emp_list, index=0)
            emp_hist = scd2[scd2["employee_id"] == sel_emp].sort_values("version_num")
            curr_emp = emp_hist[emp_hist["is_current"] == True].iloc[-1]  # noqa: E712

            with st.form("scd2_form"):
                new_dept = st.selectbox(
                    "New Department",
                    depts,
                    index=depts.index(curr_emp["department"]) if curr_emp["department"] in depts else 0,
                )
                new_sal = st.number_input(
                    "New Base Salary (VND)",
                    min_value=8_000_000,
                    max_value=80_000_000,
                    value=int(curr_emp["base_salary_vnd"]) + 3_000_000,
                    step=500_000,
                )
                eff_date = st.date_input("Effective Date", value=pd.Timestamp("2026-10-01").date())
                reason = st.text_input("Change Reason", value="ANNUAL_PROMOTION")
                apply_btn = st.form_submit_button("✨ Apply SCD Type 2 Change", type="primary")
                if apply_btn:
                    apply_scd2_change(
                        employee_id=sel_emp,
                        new_department=new_dept,
                        new_base_salary_vnd=int(new_sal),
                        effective_date=str(eff_date),
                        change_reason=reason,
                    )
                    st.cache_data.clear()
                    st.success(f"Applied SCD2 version update for `{sel_emp}`!")
                    st.rerun()

            st.markdown(f"**Version History for `{sel_emp}`:**")
            st.dataframe(
                emp_hist[
                    [
                        "version_num",
                        "department",
                        "base_salary_vnd",
                        "effective_from",
                        "effective_to",
                        "is_current",
                        "change_reason",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
            )

    # ------------------------------------------------------------------
    # TAB 5: Pipeline Observability, Watermarks & ML Model Quality
    # ------------------------------------------------------------------
    with tab5:
        st.subheader("Medallion ETL Data Quality Gates (Bronze → Silver → Gold)")
        q1, q2, q3, q4 = st.columns(4)
        q1.metric("Raw Punch Logs", f"{int(dq['total_raw_logs']):,}")
        q2.metric("Quarantined Rows", f"{int(dq['quarantined_rows']):,}")
        q3.metric("Duplicates Removed (<=60s)", f"{int(dq['duplicate_rows_removed']):,}")
        q4.metric("Clean Rate", f"{float(dq['clean_rate_pct']):.2f}%")

        obs1, obs2 = st.columns(2)
        with obs1:
            st.markdown("#### Active ETL Watermarks")
            st.dataframe(watermarks, use_container_width=True, hide_index=True)

            q_break = quarantine.groupby("reject_reason", as_index=False).size().rename(columns={"size": "rows"})
            fig_q = px.bar(
                q_break,
                x="reject_reason",
                y="rows",
                title="Quarantined Records by Reject Reason",
                color="reject_reason",
            )
            st.plotly_chart(fig_q, use_container_width=True)

        with obs2:
            st.markdown("#### Pipeline Run History & Stage Latency (ms)")
            if not runs.empty:
                run_melt = runs.tail(10).melt(
                    id_vars=["run_id", "run_mode"],
                    value_vars=["bronze_ms", "silver_ms", "gold_ms"],
                    var_name="stage",
                    value_name="latency_ms",
                )
                fig_lat = px.bar(
                    run_melt,
                    x="run_id",
                    y="latency_ms",
                    color="stage",
                    barmode="stack",
                    title="ETL Stage Execution Time (ms)",
                )
                st.plotly_chart(fig_lat, use_container_width=True)
                st.dataframe(
                    runs[["run_id", "run_mode", "rows_ingested", "clean_rate_pct", "total_ms", "status"]].tail(10),
                    use_container_width=True,
                    hide_index=True,
                )

            st.markdown("#### Hybrid ML Evaluation vs Synthetic Ground Truth")
            if not metrics.empty:
                st.dataframe(metrics, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
