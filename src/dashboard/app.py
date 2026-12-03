"""Interactive 6-Tab Streamlit App: Level 1-3 Client Onboarding + Multi-Tenant HR & Payroll Anomaly Radar."""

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
from src.api.sync_connector import PARADISE_HR_READONLY_QUERY
from src.billing.plans import PLANS, PlanSpec, get_plan_spec
from src.billing.sepay import build_vietqr_url, reconcile_order_via_sepay_api
from src.billing.store import BillingStore
from src.config import BRONZE_DIR, DB_PATH, GOLD_DIR, SILVER_DIR
from src.etl.client_onboarding import (
    build_client_excel_template_bytes,
    get_tenant_paths,
    list_tenants,
    onboard_and_audit_client,
    owner_prefix,
    parse_multisheet_excel,
    purge_tenant_workspace,
    read_tabular_bytes,
    sanitize_tenant_id,
)
from src.etl.connectors import CONNECTOR_PRESETS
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


def _resolve_workspace(workspace_key: str) -> dict[str, Path]:
    if workspace_key == "demo":
        return {"bronze": BRONZE_DIR, "silver": SILVER_DIR, "gold": GOLD_DIR, "db": DB_PATH}
    return get_tenant_paths(workspace_key)


@st.cache_data(show_spinner=False)
def load_marts(workspace_key: str) -> dict[str, pd.DataFrame]:
    ws = _resolve_workspace(workspace_key)
    g_dir, s_dir = ws["gold"], ws["silver"]

    if workspace_key == "demo":
        required = [
            g_dir / "gold_anomalies.parquet",
            g_dir / "dim_employee_scd2.parquet",
            g_dir / "etl_run_history.parquet",
        ]
        needs_rebuild = not all(p.exists() for p in required)
        if not needs_rebuild:
            pay_cols = pd.read_parquet(g_dir / "gold_monthly_payroll_audit.parquet").columns
            if "paid_off_days" not in pay_cols:
                needs_rebuild = True
        if needs_rebuild:
            run_full_pipeline(employees=500, months=6, seed=42)

    metrics_path = g_dir / "gold_model_metrics.parquet"
    return {
        "daily": pd.read_parquet(g_dir / "gold_daily_kpi.parquet"),
        "payroll": pd.read_parquet(g_dir / "gold_monthly_payroll_audit.parquet"),
        "anomalies": pd.read_parquet(g_dir / "gold_anomalies.parquet"),
        "dq": pd.read_parquet(g_dir / "gold_data_quality_summary.parquet"),
        "metrics": pd.read_parquet(metrics_path) if metrics_path.exists() else pd.DataFrame(),
        "quarantine": pd.read_parquet(s_dir / "silver_quarantine_logs.parquet"),
        "scd2": pd.read_parquet(g_dir / "dim_employee_scd2.parquet"),
        "runs": pd.read_parquet(g_dir / "etl_run_history.parquet"),
        "watermarks": pd.read_parquet(g_dir / "etl_watermarks.parquet"),
    }


def _try_consume_ai_quota(billing: BillingStore, auth_user: dict | None) -> bool:
    """Count one AI use for the account (or guest session); show the paywall and return False if exhausted."""
    if auth_user:
        ok, msg = billing.check_ai_query_allowed(auth_user["user_id"])
    else:
        ok = st.session_state.get("guest_ai_used", 0) < PLANS["free"].max_ai_queries_per_month
        msg = "Chế độ khách miễn phí tối đa **3 lượt AI** — Đăng nhập hoặc nâng cấp Pro (299k/tháng) để tiếp tục!"
    if not ok:
        st.error(f"🔒 {msg}")
        return False
    if auth_user:
        billing.record_usage(auth_user["user_id"], "ai_query")
    else:
        st.session_state["guest_ai_used"] = st.session_state.get("guest_ai_used", 0) + 1
    return True


def main() -> None:
    st.title("🛡️ HR Attendance & Payroll Anomaly Radar")
    st.caption(
        "Vietnam SME Payroll Integrity Platform • **L1 Self-Service Upload & Decree 13 PII Masking** • "
        "**L2 VN HRIS Connectors (ZKTeco/Paradise/MISA)** • **L3 Multi-Tenant FastAPI & Auto-Sync**"
    )

    # ------------------------------------------------------------------
    # Sidebar: Account, Plan Entitlements & Active Workspace Switcher
    # ------------------------------------------------------------------
    billing = BillingStore()
    auth_user = st.session_state.get("auth_user")

    st.sidebar.header("👤 Account & Plan")
    if billing.is_misconfigured:
        st.sidebar.error("Hệ thống tài khoản chưa cấu hình đủ (thiếu `SUPABASE_SERVICE_ROLE_KEY`). Tạm thời chỉ dùng được Demo.")
        auth_user = None
    if auth_user:
        ent = billing.get_entitlement(auth_user["user_id"])
        plan_spec: PlanSpec = ent["spec"]
        st.sidebar.success(f"**{auth_user['email']}**\n\nGói: **{plan_spec.display_name}**")
        audit_cap = "∞" if plan_spec.max_real_audits_per_month < 0 else str(plan_spec.max_real_audits_per_month)
        ai_cap = "∞" if plan_spec.max_ai_queries_per_month < 0 else str(plan_spec.max_ai_queries_per_month)
        st.sidebar.caption(
            f"Tháng `{ent['year_month']}` (ICT) • Audit thật: **{ent['real_audits_used']}/{audit_cap}** • "
            f"AI: **{ent['ai_queries_used']}/{ai_cap}**"
        )
        if st.sidebar.button("Đăng xuất", use_container_width=True):
            st.session_state.pop("auth_user", None)
            st.session_state.pop("active_order", None)
            st.rerun()
    else:
        ent = {
            "user_id": None,
            "plan": "free",
            "spec": get_plan_spec("free"),
            "year_month": "",
            "real_audits_used": 0,
            "ai_queries_used": 0,
        }
        plan_spec = ent["spec"]
        st.sidebar.caption(f"Chế độ khách (**Free**) • Backend: `{billing.backend_label}`")
        if not billing.is_misconfigured:
            with st.sidebar.expander("🔐 Đăng nhập / Đăng ký (Dùng thử Free & Nâng cấp Pro)", expanded=False):
                auth_mode = st.radio("Mode", ["Đăng nhập", "Đăng ký mới"], horizontal=True, label_visibility="collapsed")
                email_in = st.text_input("Email", key="auth_email", placeholder="hr@company.vn")
                pw_in = st.text_input("Mật khẩu (>=6 ký tự)", type="password", key="auth_pw")
                if st.button("Tiếp tục", type="primary", use_container_width=True, key="auth_submit"):
                    try:
                        user = billing.sign_in(email_in, pw_in) if auth_mode == "Đăng nhập" else billing.sign_up(email_in, pw_in)
                        st.session_state["auth_user"] = user
                        st.rerun()
                    except ValueError as auth_err:
                        st.error(str(auth_err))

    st.sidebar.divider()
    st.sidebar.header("🏢 Active Workspace")
    my_prefix = owner_prefix(auth_user["user_id"]) if auth_user else ""
    tenants = [t for t in list_tenants() if my_prefix and t.startswith(my_prefix)]
    ws_options = ["demo"] + tenants
    default_ws = st.session_state.get("active_workspace", "demo")
    if default_ws not in ws_options:
        default_ws = "demo"

    active_ws = st.sidebar.selectbox(
        "Data Mode",
        ws_options,
        index=ws_options.index(default_ws),
        format_func=lambda x: "🧪 Synthetic Demo (500 NV)" if x == "demo" else f"🏢 Client Tenant: {x.removeprefix(my_prefix)}",
    )
    st.session_state["active_workspace"] = active_ws
    ws_paths = _resolve_workspace(active_ws)

    if active_ws != "demo":
        st.sidebar.success(f"Auditing isolated client tenant **`{active_ws.removeprefix(my_prefix)}`**")

    with st.spinner("Loading Gold analytics marts..."):
        data = load_marts(active_ws)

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

    # Sidebar Filters
    st.sidebar.divider()
    st.sidebar.header("Filters")
    depts = sorted(daily["department"].unique().tolist()) if not daily.empty else []
    months = sorted(daily["year_month"].unique().tolist()) if not daily.empty else []
    severities = ["Critical", "High", "Medium"]
    a_types = sorted(anomalies["anomaly_type"].unique().tolist()) if not anomalies.empty else []

    sel_depts = st.sidebar.multiselect("Department", depts, default=depts)
    sel_months = st.sidebar.multiselect("Year-Month", months, default=months)
    sel_sev = st.sidebar.multiselect("Severity", severities, default=severities)
    sel_types = st.sidebar.multiselect("Anomaly Type", a_types, default=a_types)

    f_daily = daily[daily["department"].isin(sel_depts) & daily["year_month"].isin(sel_months)] if not daily.empty else daily
    f_payroll = payroll[payroll["department"].isin(sel_depts) & payroll["year_month"].isin(sel_months)] if not payroll.empty else payroll
    f_anom = (
        anomalies[
            anomalies["department"].isin(sel_depts)
            & anomalies["year_month"].isin(sel_months)
            & anomalies["severity"].isin(sel_sev)
            & anomalies["anomaly_type"].isin(sel_types)
        ]
        if not anomalies.empty
        else anomalies
    )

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
    if active_ws == "demo" or plan_spec.can_export_excel:
        excel_bytes = build_audit_excel_bytes(f_daily, f_payroll, f_anom, dq_df, metrics)
        st.sidebar.download_button(
            label="📥 Download Excel Audit Pack (.xlsx)",
            data=excel_bytes,
            file_name=f"{active_ws}_HR_Anomaly_Audit_Pack.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
    else:
        st.sidebar.warning("🔒 Xuất **Excel Audit Pack (.xlsx)** chỉ mở từ gói **Pro (299k/tháng)**. Mở tab **💎 Pricing & VietQR** để nâng cấp!")

    if active_ws == "demo":
        if st.sidebar.button("🔄 Reset Synthetic Demo", use_container_width=True):
            st.cache_data.clear()
            with st.spinner("Running full Bronze -> Silver -> Gold -> ML pipeline..."):
                run_full_pipeline(employees=500, months=6, seed=42)
            st.rerun()
    else:
        if st.sidebar.button("🗑️ Purge Client Data (Decree 13)", use_container_width=True):
            purge_tenant_workspace(active_ws)
            st.session_state["active_workspace"] = "demo"
            st.cache_data.clear()
            st.rerun()

    # Top KPI Row
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Daily Attendance Records", f"{len(f_daily):,}")
    c2.metric("Total OT Hours", f"{f_daily['ot_hours'].sum():,.1f} h" if not f_daily.empty else "0.0 h")
    crit_cnt = int((f_anom["severity"] == "Critical").sum()) if not f_anom.empty else 0
    c3.metric("Flagged Anomalies", f"{len(f_anom):,}", delta=f"{crit_cnt} Critical", delta_color="inverse")
    exp_m = (f_anom["impact_vnd"].sum() / 1e6) if not f_anom.empty else 0.0
    c4.metric("Payroll Variance Exposure", f"{exp_m:,.2f}M VND")

    tab0, tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(
        [
            "🏢 Client Onboarding (L1–L3)",
            "📊 Overview & What-If",
            "🚨 Anomaly XAI & Audit",
            "💬 AI Text-to-SQL",
            "⚙️ DE Lab (Incremental & SCD2)",
            "🧪 Pipeline Observability",
            "💎 Pricing & VietQR",
        ]
    )

    # ------------------------------------------------------------------
    # TAB 0: Level 1, 2 & 3 Real Client Data Onboarding & Auto-Sync
    # ------------------------------------------------------------------
    with tab0:
        st.subheader("🏢 Level 1 & 2: Upload Real Company Data (Isolated Tenant + Decree 13 PII Masking)")
        st.caption(
            "Upload your company's actual Excel/CSV exports from **ZKTeco / Ronald Jack**, **Paradise HR**, or **MISA AMIS**. "
            "Data is stored in an isolated tenant folder and can be permanently purged anytime."
        )

        col_cfg, col_tpl = st.columns([1.6, 1])
        with col_cfg:
            c_t1, c_t2, c_t3 = st.columns(3)
            tenant_input = c_t1.text_input("Company / Tenant ID", value="pilot_factory_vn")
            std_days_opt = c_t2.selectbox("Công chuẩn (Std Days)", [26, 22, 24], index=0)
            default_shift_opt = c_t3.selectbox("Default Shift", ["DAY_SHIFT", "ADMIN", "NIGHT_SHIFT"], index=0)

            c_p1, c_p2 = st.columns(2)
            preset_key = c_p1.selectbox(
                "Level 2 HRIS / Timekeeper Connector",
                list(CONNECTOR_PRESETS.keys()),
                format_func=lambda k: CONNECTOR_PRESETS[k],
            )
            mask_pii = c_p2.checkbox(
                "🔒 Pseudonymize Employee Names (Vietnam Decree 13/2023/NĐ-CP)",
                value=True,
                help="Replaces real full names with irreversible SHA-256 MASKED_XXXXXX IDs before storage or LLM calls.",
            )

        with col_tpl:
            st.markdown("#### Quick Start Template")
            st.caption("Contains 4 sheets (`Employees`, `Attendance`, `Payroll`, `Approved_OT_Leave`) with real VN scenarios (`dd/MM/yyyy`, overnight shift, Holiday 300% OT, buddy punch & fake night allowance).")
            st.download_button(
                "⬇️ Download Company Excel Template (.xlsx)",
                data=build_client_excel_template_bytes(),
                file_name="VN_SME_Company_Audit_Template.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )

        upload_mode = st.radio(
            "Select Level 1 Upload Mode:",
            ["📘 Single Multi-Sheet Excel Workbook (.xlsx — 3 or 4 sheets)", "📂 Separate Files (.xlsx or .csv — Employees, Attendance, Payroll, Approved OT/Leave)"],
            horizontal=True,
        )

        if upload_mode.startswith("📘"):
            wb_file = st.file_uploader("Upload Multi-Sheet Excel Workbook (.xlsx)", type=["xlsx", "xls"], key="client_wb")
            if wb_file is not None:
                try:
                    sheets = parse_multisheet_excel(wb_file.getvalue())
                    st.success(
                        f"Parsed workbook cleanly: **{len(sheets['employees'])}** employees, "
                        f"**{len(sheets['attendance'])}** punch logs, **{len(sheets['payroll'])}** payroll rows"
                        + (f", **{len(sheets['approved'])}** approved OT/leave forms." if sheets["approved"] is not None else ".")
                    )
                    if st.button("🚀 Run Real Company Audit (Isolated Tenant)", type="primary", key="run_wb_audit"):
                        if not auth_user:
                            st.warning("🔐 Vui lòng **Đăng nhập / Đăng ký** ở Sidebar trái để lưu hạn mức dùng thử miễn phí (1 lượt/tháng, tối đa 30 NV).")
                        else:
                            n_emps = len(sheets["employees"])
                            allowed, reason = billing.check_real_audit_allowed(auth_user["user_id"], n_emps)
                            if not allowed:
                                st.error(f"🔒 {reason}")
                                st.info("Mở tab **💎 Pricing & VietQR** để nâng cấp Pro Early-Bird `299,000đ/tháng` và mở khóa tức thì!")
                            else:
                                approved_sheet = sheets.get("approved") if plan_spec.can_use_approved_ot else None
                                if sheets.get("approved") is not None and not plan_spec.can_use_approved_ot:
                                    st.info("ℹ️ Gói Free tạm bỏ qua sheet `Approved_OT_Leave` (mở khóa ở gói Pro 299k/tháng).")
                                with st.spinner(f"Running {CONNECTOR_PRESETS[preset_key]} -> DuckDB -> ML Audit..."):
                                    summary = onboard_and_audit_client(
                                        tenant_id=my_prefix + sanitize_tenant_id(tenant_input),
                                        raw_employees=sheets["employees"],
                                        raw_attendance=sheets["attendance"],
                                        raw_payroll=sheets["payroll"],
                                        raw_approved=approved_sheet,
                                        pseudonymize=mask_pii,
                                        default_std_days=int(std_days_opt),
                                        default_shift=default_shift_opt,
                                    )
                                    billing.record_usage(auth_user["user_id"], "real_audit")
                                st.session_state["active_workspace"] = summary["tenant_id"]
                                st.cache_data.clear()
                                st.rerun()
                except Exception as err:
                    st.error(f"Could not parse Excel workbook: {err}")
        else:
            u1, u2 = st.columns(2)
            emp_up = u1.file_uploader("1. Employees & Salary (.xlsx / .csv)", type=["xlsx", "xls", "csv"], key="up_emp")
            att_up = u2.file_uploader("2. Raw Timekeeper Logs (.xlsx / .csv)", type=["xlsx", "xls", "csv"], key="up_att")
            u3, u4 = st.columns(2)
            pay_up = u3.file_uploader("3. Monthly Payroll (.xlsx / .csv)", type=["xlsx", "xls", "csv"], key="up_pay")
            app_up = u4.file_uploader("4. Approved OT & Leave (Optional — cuts false positives)", type=["xlsx", "xls", "csv"], key="up_app")

            if emp_up and att_up and pay_up:
                if st.button("🚀 Run Real Company Audit (3-4 Files)", type="primary", key="run_sep_audit"):
                    if not auth_user:
                        st.warning("🔐 Vui lòng **Đăng nhập / Đăng ký** ở Sidebar trái trước khi chạy kiểm toán dữ liệu thật.")
                    else:
                        try:
                            emp_df = read_tabular_bytes(emp_up.getvalue(), emp_up.name)
                            allowed, reason = billing.check_real_audit_allowed(auth_user["user_id"], len(emp_df))
                            if not allowed:
                                st.error(f"🔒 {reason}")
                            else:
                                att_df = read_tabular_bytes(att_up.getvalue(), att_up.name)
                                pay_df = read_tabular_bytes(pay_up.getvalue(), pay_up.name)
                                app_df = read_tabular_bytes(app_up.getvalue(), app_up.name) if (app_up and plan_spec.can_use_approved_ot) else None
                                with st.spinner("Normalizing columns, applying PII gate & running DuckDB + ML audit..."):
                                    summary = onboard_and_audit_client(
                                        tenant_id=my_prefix + sanitize_tenant_id(tenant_input),
                                        raw_employees=emp_df,
                                        raw_attendance=att_df,
                                        raw_payroll=pay_df,
                                        raw_approved=app_df,
                                        pseudonymize=mask_pii,
                                        default_std_days=int(std_days_opt),
                                        default_shift=default_shift_opt,
                                    )
                                    billing.record_usage(auth_user["user_id"], "real_audit")
                                st.session_state["active_workspace"] = summary["tenant_id"]
                                st.cache_data.clear()
                                st.rerun()
                        except Exception as err:
                            st.error(f"Onboarding failed: {err}")

        st.divider()
        st.subheader("🔌 Level 3: Multi-Tenant REST API & Automated On-Premises HRIS Sync")
        api_left, api_right = st.columns(2)
        with api_left:
            st.markdown("**FastAPI Multi-Tenant Endpoints (`src/api/main.py`):**")
            st.code(
                "# Start multi-tenant API server\n"
                "uvicorn src.api.main:app --host 0.0.0.0 --port 8000\n\n"
                "# Upload company Excel workbook (with Decree 13 PII masking)\n"
                "curl -X POST 'http://localhost:8000/api/v1/tenants/factory_abc/audit/upload?pseudonymize_pii=true' \\\n"
                "  -H 'X-API-Key: <RADAR_API_KEY>' \\\n"
                "  -F 'file=@VN_SME_Company_Audit_Template.xlsx'\n\n"
                "# Push automated daily attendance batch via Webhook\n"
                "python -m src.api.sync_connector --file daily_zkteco.csv --tenant factory_abc --api-url http://localhost:8000\n\n"
                "# Download formatted Excel Audit Pack or Purge tenant (Decree 13)\n"
                "GET    /api/v1/tenants/{tenant_id}/anomalies\n"
                "GET    /api/v1/tenants/{tenant_id}/report/excel\n"
                "DELETE /api/v1/tenants/{tenant_id}",
                language="bash",
            )
        with api_right:
            st.markdown("**Paradise HR / SQL Server Read-Only Sync Query (`src/api/sync_connector.py`):**")
            st.caption("Runs on-premise with zero PII (no employee names/CCCD transmitted) and pushes only new punches past the watermark:")
            st.code(PARADISE_HR_READONLY_QUERY, language="sql")

    # ------------------------------------------------------------------
    # TAB 1: Executive Overview, VN Labor Code Breakdown & What-If Simulator
    # ------------------------------------------------------------------
    with tab1:
        if f_daily.empty:
            st.info("No attendance records match current filters.")
        else:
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
                if not heat_df.empty:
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
            scope = f"{active_ws} ({len(sel_depts)} Departments)"
            if st.button("Generate Executive Audit Brief", type="primary"):
                if _try_consume_ai_quota(billing, auth_user):
                    with st.spinner(f"Analyzing anomalies with {selected_model}..."):
                        brief, mode = generate_executive_brief(f_anom, scope_label=scope, model_override=selected_model)
                    st.caption(f"Engine: **{mode}**")
                    st.markdown(brief)
            else:
                st.info("Click **Generate Executive Audit Brief** to summarize root causes and HR actions.")

        st.divider()
        st.subheader("🔍 Interactive Alert Drill-Down (Explainable Risk Attribution & Audit Decision)")
        is_free_real = (active_ws != "demo") and (not plan_spec.can_use_xai_audit)
        if not f_anom.empty:
            if is_free_real:
                st.warning(
                    "🔒 **XAI Risk Attribution & Lưu phán quyết Kiểm toán (Auditor Verdict)** là tính năng gói **Pro (299k/tháng)**. "
                    "Mở tab **💎 Pricing & VietQR** để mở khóa toàn bộ!"
                )
            else:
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
                            save_audit_decision(chosen_id, verdict, note, db_path=ws_paths["db"])
                            st.success(f"Saved verdict **{verdict}** for `{chosen_id}` in DuckDB.")

            decisions_df = load_audit_decisions(db_path=ws_paths["db"])
            display_anom = f_anom.merge(
                decisions_df[["alert_id", "decision", "auditor_note"]], on="alert_id", how="left"
            )
            display_anom["decision"] = display_anom["decision"].fillna("Pending")

            st.subheader("Priority Anomaly Queue")
            if active_ws != "demo" and plan_spec.max_visible_alerts > 0 and len(display_anom) > plan_spec.max_visible_alerts:
                hidden_cnt = len(display_anom) - plan_spec.max_visible_alerts
                st.warning(
                    f"🔒 Gói **Free** hiển thị **Top {plan_spec.max_visible_alerts}** cảnh báo rủi ro cao nhất "
                    f"(đang khóa **{hidden_cnt}** cảnh báo còn lại). Nâng cấp **Pro (299k/tháng)** để mở 100% danh sách & tải Excel!"
                )
                display_anom = display_anom.head(plan_spec.max_visible_alerts)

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
    # TAB 3: Interactive AI Text-to-SQL Analyst (Scoped to Active Workspace!)
    # ------------------------------------------------------------------
    with tab3:
        st.subheader("💬 Agentic Text-to-SQL Analyst (Hardened Read-Only DuckDB Guardrail)")
        st.caption(
            f"Querying workspace **`{active_ws}`** — AI converts English or Vietnamese questions into safe read-only DuckDB SQL. "
            "Blocks DDL/DML, stacked `;`, and file-reader functions (`read_csv`, `read_parquet`)."
        )

        st.markdown("**Quick Questions:**")
        q_cols = st.columns(3)
        for idx, sample_q in enumerate(SAMPLE_QUESTIONS):
            if q_cols[idx % 3].button(sample_q, key=f"sample_q_{idx}", use_container_width=True):
                if _try_consume_ai_quota(billing, auth_user):
                    st.session_state["nl_question"] = sample_q
                    sql_gen, engine_lbl = generate_sql_from_question(
                        sample_q,
                        model_override=selected_model,
                        gold_dir=ws_paths["gold"],
                        silver_dir=ws_paths["silver"],
                    )
                    st.session_state["sql_editor"] = sql_gen
                    st.session_state["sql_engine"] = engine_lbl

        question = st.text_input(
            "Ask a natural-language question:",
            value=st.session_state.get("nl_question", SAMPLE_QUESTIONS[0]),
            placeholder="e.g., Top 10 nhân viên lệch lương cao nhất hoặc OT 150/200/300% theo phòng ban",
        )

        if st.button("✨ Generate SQL from Question", type="primary"):
            if _try_consume_ai_quota(billing, auth_user):
                sql_gen, engine_lbl = generate_sql_from_question(
                    question,
                    model_override=selected_model,
                    gold_dir=ws_paths["gold"],
                    silver_dir=ws_paths["silver"],
                )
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

        sql_text = st.text_area("Editable DuckDB SQL (Read-Only Guardrail v2 Active):", value=default_sql, height=220)

        if st.button("▶️ Execute Safe SQL"):
            try:
                safe_sql, res_df = run_safe_sql(sql_text, gold_dir=ws_paths["gold"], silver_dir=ws_paths["silver"])
                st.success(f"Executed safely ({len(res_df):,} rows returned).")
                st.dataframe(res_df, use_container_width=True, hide_index=True)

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
                f"Appends incremental punches to active workspace **`{active_ws}`** strictly past `etl_watermarks`."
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

            uploaded = st.file_uploader("Upload Incremental Attendance CSV", type=["csv"], key="inc_csv")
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
                        res = ingest_incremental_logs(
                            mapped_df,
                            bronze_dir=ws_paths["bronze"],
                            silver_dir=ws_paths["silver"],
                            gold_dir=ws_paths["gold"],
                            db_path=ws_paths["db"],
                        )
                        if res["status"] == "INGESTED":
                            detect_anomalies(gold_dir=ws_paths["gold"], bronze_dir=ws_paths["bronze"])
                            st.cache_data.clear()
                    if res["status"] == "INGESTED":
                        st.success(
                            f"Ingested **{res['accepted_rows']}** new rows (skipped **{res['skipped_old_rows']}** older than watermark)."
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
            if emp_list:
                sel_emp = st.selectbox("Select Employee ID:", emp_list, index=0)
                emp_hist = scd2[scd2["employee_id"] == sel_emp].sort_values("version_num")
                curr_emp = emp_hist[emp_hist["is_current"] == True].iloc[-1]  # noqa: E712

                with st.form("scd2_form"):
                    dept_choices = sorted(set(depts + [str(curr_emp["department"])]))
                    new_dept = st.selectbox("New Department", dept_choices, index=dept_choices.index(str(curr_emp["department"])))
                    new_sal = st.number_input(
                        "New Base Salary (VND)",
                        min_value=5_000_000,
                        max_value=120_000_000,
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
                            db_path=ws_paths["db"],
                            gold_dir=ws_paths["gold"],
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
        st.subheader(f"Medallion ETL Data Quality Gates — Workspace `{active_ws}`")
        q1, q2, q3, q4 = st.columns(4)
        q1.metric("Raw Punch Logs", f"{int(dq['total_raw_logs']):,}")
        q2.metric("Quarantined Rows", f"{int(dq['quarantined_rows']):,}")
        q3.metric("Duplicates Removed (<=60s)", f"{int(dq['duplicate_rows_removed']):,}")
        q4.metric("Clean Rate", f"{float(dq['clean_rate_pct']):.2f}%")

        obs1, obs2 = st.columns(2)
        with obs1:
            st.markdown("#### Active ETL Watermarks")
            st.dataframe(watermarks, use_container_width=True, hide_index=True)

            if not quarantine.empty:
                q_break = quarantine.groupby("reject_reason", as_index=False).size().rename(columns={"size": "rows"})
                fig_q = px.bar(
                    q_break,
                    x="reject_reason",
                    y="rows",
                    title="Quarantined Records by Reject Reason",
                    color="reject_reason",
                )
                st.plotly_chart(fig_q, use_container_width=True)
            else:
                st.success("Zero quarantined rows in this workspace.")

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
            else:
                st.info("Real client workspace (no synthetic ground-truth labels).")

    # ------------------------------------------------------------------
    # TAB 6: Pricing & SePay VietQR Self-Serve Upgrade (Phase 2)
    # ------------------------------------------------------------------
    with tab6:
        st.subheader("💎 Bảng Giá & Nâng Cấp Tự Động Qua VietQR (Ưu Đãi chodev.pro)")
        st.caption(
            "Chuyển khoản qua mã VietQR (SePay) — Hệ thống tự động mở khóa gói Pro/Business trong **5 giây** qua Supabase Edge Function (Idempotent)."
        )

        p1, p2, p3 = st.columns(3)
        with p1:
            st.markdown("### 🆓 Free")
            st.markdown("## **0đ** `/ tháng`")
            st.markdown(
                "- Demo Sandbox 500 NV không giới hạn\n"
                "- **1 lượt** Audit dữ liệu thật / tháng (`<= 30 NV`)\n"
                "- Xem **Top 5** cảnh báo rủi ro cao nhất\n"
                "- **3 lượt** AI Text-to-SQL / tháng\n"
                "- Ẩn danh PII (Nghị định 13/2023)"
            )
        with p2:
            st.markdown("### 🚀 Pro Early-Bird *(chodev.pro)*")
            st.markdown("## **299,000đ** `/ tháng` ~~499,000đ~~")
            st.markdown(
                "- Audit dữ liệu thật **không giới hạn** (`<= 150 NV`)\n"
                "- Mở **100%** danh sách cảnh báo + **XAI Drill-down**\n"
                "- Xuất **Excel Audit Pack (.xlsx 5 sheets)**\n"
                "- Đối soát **Đơn OT / Nghỉ phép đã duyệt**\n"
                "- **100 lượt** AI Text-to-SQL & Executive Brief / tháng"
            )
        with p3:
            st.markdown("### 🏭 Business / Factory")
            st.markdown("## **1,990,000đ** `/ tháng` ~~2,900,000đ~~")
            st.markdown(
                "- Quy mô tới **500 nhân viên** (đa chi nhánh)\n"
                "- Mở khóa toàn bộ **FastAPI Webhook Auto-Sync**\n"
                "- **Không giới hạn** AI Text-to-SQL\n"
                "- Hỗ trợ cài đặt 1:1 Connector ZKTeco / Paradise HR\n"
                "- Tùy chọn chạy On-Premise Docker nội bộ"
            )

        st.divider()
        if not billing.checkout_enabled:
            st.info("Thanh toán trực tuyến chưa mở. Vui lòng quay lại sau.")
        elif not auth_user:
            st.info("🔐 Vui lòng **Đăng nhập hoặc Đăng ký tài khoản** ở Sidebar bên trái để tạo mã VietQR nâng cấp gói cho tài khoản của anh.")
        else:
            c_ord1, c_ord2 = st.columns([1, 1.3])
            with c_ord1:
                st.markdown("#### 1. Chọn gói cần nâng cấp")
                chosen_plan = st.radio(
                    "Gói nâng cấp",
                    ["pro", "business"],
                    format_func=lambda p: f"{PLANS[p].display_name} — {PLANS[p].monthly_price_vnd:,}đ / 30 ngày",
                )
                if st.button("⚡ Tạo mã VietQR thanh toán", type="primary", use_container_width=True):
                    try:
                        st.session_state["active_order"] = billing.create_order(auth_user["user_id"], chosen_plan)
                    except ValueError as order_err:
                        st.error(str(order_err))

            with c_ord2:
                active_order = st.session_state.get("active_order")
                if active_order:
                    qr_info = build_vietqr_url(active_order["order_code"], active_order["amount_vnd"])
                    st.markdown(f"#### 2. Quét mã VietQR — Đơn `{active_order['order_code']}`")
                    q_img, q_txt = st.columns([1, 1.2])
                    with q_img:
                        st.image(qr_info["qr_url"], width=230, caption="Quét bằng App Ngân hàng bất kỳ")
                    with q_txt:
                        st.markdown(f"- **Ngân hàng:** `{qr_info['bank_code']}`")
                        st.markdown(f"- **Số tài khoản:** `{qr_info['account_no']}`")
                        st.markdown(f"- **Chủ TK:** `{qr_info['account_name']}`")
                        st.markdown(f"- **Số tiền:** **`{int(active_order['amount_vnd']):,} VND`**")
                        st.markdown("**Nội dung CK (giữ nguyên để tự kích hoạt):**")
                        st.code(active_order["order_code"], language="text")

                        if st.button("🔄 Tôi đã chuyển khoản — Kiểm tra ngay", use_container_width=True):
                            rec = reconcile_order_via_sepay_api(active_order["order_code"], billing)
                            if rec.get("ok"):
                                st.success(f"🎉 Đã xác nhận thanh toán! Gói **{rec.get('plan', active_order['target_plan']).upper()}** đã kích hoạt!")
                                st.session_state.pop("active_order", None)
                                st.rerun()
                            else:
                                st.warning(rec.get("message") or f"Trạng thái: {rec.get('status')}")

                        # Only with BILLING_SANDBOX=1 and no Supabase
                        if billing.is_sandbox:
                            if st.button("🧪 [Dev Sandbox] Giả lập SePay Webhook thành công", use_container_width=True):
                                sim_res = billing.confirm_payment_idempotent(
                                    order_code=active_order["order_code"],
                                    sepay_tx_id=f"SANDBOX_TX_{active_order['order_code']}",
                                    transfer_amount=int(active_order["amount_vnd"]),
                                )
                                st.success(f"Sandbox activated: `{sim_res['status']}` → Plan **{active_order['target_plan'].upper()}**!")
                                st.session_state.pop("active_order", None)
                                st.rerun()


if __name__ == "__main__":
    main()
