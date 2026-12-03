"""Agentic Text-to-SQL Analytics Engine with strict Read-Only SQL Guardrail."""

from __future__ import annotations

import re
from pathlib import Path

import duckdb
import pandas as pd

from src.ai.explainer import _get_secret, call_gemini_text
from src.config import GOLD_DIR, SILVER_DIR

FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|CREATE|REPLACE|TRUNCATE|MERGE|ATTACH|DETACH|COPY|EXPORT|IMPORT|PRAGMA|CALL|EXEC|EXECUTE|GRANT|REVOKE|LOAD|INSTALL|SET|READ_CSV|READ_CSV_AUTO|READ_PARQUET|READ_JSON|READ_JSON_AUTO|READ_TEXT|READ_BLOB|GLOB|PARQUET_SCAN)\b",
    re.IGNORECASE,
)

SCHEMA_DESCRIPTION = """
Available DuckDB read-only views (from Gold & Silver Parquet marts) & Join Keys:
1. gold_anomalies(alert_id, employee_id, full_name, department, home_site, work_date, year_month, anomaly_type, severity, risk_score, ml_score, impact_vnd, evidence)
   -- anomaly_type values: impossible_punch, phantom_ot, missing_punch, chronic_lateness, payroll_mismatch, ot_multiplier_error, night_shift_leakage, legal_ot_cap_breach
2. gold_daily_kpi(employee_id, full_name, department, home_site, shift_code, standard_work_days, hourly_rate_vnd, work_date, year_month, day_of_week, day_type, ot_multiplier, first_in, last_out, punch_count, distinct_sites, is_missing_punch, has_impossible_punch, late_minutes, worked_hours, ot_hours, night_regular_hours, night_ot_hours, day_ot_hours, worked_day, calc_daily_night_allow_vnd, calc_daily_ot_pay_vnd, emp_avg_ot, emp_std_ot, emp_avg_late, emp_severe_late_days, ot_zscore)
   -- shift_code: ADMIN, DAY_SHIFT, NIGHT_SHIFT (overnight 22:00-06:00); day_type: WEEKDAY (1.5x), WEEKLY_REST (2.0x), HOLIDAY (3.0x)
3. gold_monthly_payroll_audit(employee_id, full_name, department, home_site, shift_code, standard_work_days, year_month, base_salary_vnd, calc_work_days, paid_off_days, calc_ot_hours, weekday_ot_150_hours, sunday_ot_200_hours, holiday_ot_300_hours, calc_night_regular_hours, calc_night_ot_hours, calc_late_minutes, missing_punch_days, impossible_punch_days, reported_work_days, reported_ot_hours, calc_expected_night_allow_vnd, paid_night_allowance_vnd, calc_expected_ot_pay_vnd, paid_ot_pay_vnd, calc_expected_gross_vnd, paid_gross_vnd, ot_pay_variance_vnd, night_allowance_variance_vnd, payroll_variance_vnd, payroll_variance_pct)
4. dim_employee_scd2(employee_id, full_name, department, home_site, base_salary_vnd, hourly_rate_vnd, effective_from, effective_to, is_current, version_num, change_reason)
5. gold_data_quality_summary(total_raw_logs, quarantined_rows, duplicate_rows_removed, clean_valid_logs, clean_rate_pct, total_daily_records, total_payroll_records)
6. silver_quarantine_logs(log_id, employee_id, punch_time, punch_type, site, device_id, reject_reason)

Relationships / Join Keys:
- dim_employee_scd2.employee_id = gold_daily_kpi.employee_id = gold_monthly_payroll_audit.employee_id = gold_anomalies.employee_id (filter dim_employee_scd2.is_current = TRUE when joining current salary/dept to avoid duplicating rows!)
- gold_daily_kpi.(employee_id, year_month) joins to gold_monthly_payroll_audit.(employee_id, year_month)
- gold_anomalies.(employee_id, work_date) joins to gold_daily_kpi.(employee_id, work_date)
"""

SAMPLE_QUESTIONS: list[str] = [
    "VN Labor Code OT Breakdown: 150% Weekday, 200% Sunday, 300% Holiday & +30% Night Allowance by department",
    "Rank Top 3 highest-OT employees per department (JOIN SCD2 salary + anomaly count)",
    "Employees breaching VN Art. 107 (>40h OT/month) OR having OT multiplier / night-shift leakage",
    "Month-over-Month (MoM) OT cost & payroll variance growth using LAG() window function",
    "Cross-table Risk Matrix: JOIN Daily KPI, Payroll Audit & Anomalies by department",
    "Repeat Offenders: Employees flagged for >=2 distinct anomaly types + total VND impact",
]


def validate_read_only_sql(sql: str) -> str:
    """Enforce strict read-only SELECT/WITH guardrail against SQL injection & DDL/DML."""
    cleaned = sql.strip()
    # Strip markdown code fences if LLM returned them
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:sql)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        cleaned = cleaned.strip()

    # Remove single trailing semicolon, reject multiple statements
    cleaned = cleaned.rstrip(";").strip()
    if ";" in cleaned:
        raise ValueError("SQL Guardrail blocked: multiple statements (';') are not allowed.")

    if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
        raise ValueError("SQL Guardrail blocked: query must start with SELECT or WITH.")

    match = FORBIDDEN_SQL_PATTERN.search(cleaned)
    if match:
        raise ValueError(f"SQL Guardrail blocked: forbidden keyword '{match.group(1).upper()}' detected.")

    if not re.search(r"\bLIMIT\s+\d+\b", cleaned, re.IGNORECASE):
        cleaned = f"{cleaned}\nLIMIT 200"
    return cleaned


def _intent_fallback_sql(question: str) -> str:
    """Senior-grade multi-table JOIN / CTE / Window Function SQL templates when LLM quota is unavailable."""
    q = question.lower()
    if any(k in q for k in ["150%", "200%", "300%", "labor code", "ca đêm", "night allowance", "hệ số"]):
        return (
            "SELECT p.department,\n"
            "       ROUND(SUM(p.weekday_ot_150_hours), 1) AS ot_150_weekday_h,\n"
            "       ROUND(SUM(p.sunday_ot_200_hours), 1) AS ot_200_sunday_h,\n"
            "       ROUND(SUM(p.holiday_ot_300_hours), 1) AS ot_300_holiday_h,\n"
            "       ROUND(SUM(p.calc_night_regular_hours), 1) AS night_shift_30pct_h,\n"
            "       ROUND(SUM(p.ot_pay_variance_vnd) / 1e6, 2) AS ot_multiplier_var_m_vnd,\n"
            "       ROUND(SUM(p.night_allowance_variance_vnd) / 1e6, 2) AS night_allow_leak_m_vnd\n"
            "FROM gold_monthly_payroll_audit p\n"
            "GROUP BY p.department\n"
            "ORDER BY ot_150_weekday_h DESC"
        )
    if any(k in q for k in ["art. 107", "40h", "cap", "vượt trần", "night-shift leakage", "multiplier"]):
        return (
            "SELECT a.employee_id, a.full_name, a.department, a.year_month, a.anomaly_type, a.severity,\n"
            "       p.calc_ot_hours, p.ot_pay_variance_vnd, p.night_allowance_variance_vnd, a.evidence\n"
            "FROM gold_anomalies a\n"
            "INNER JOIN gold_monthly_payroll_audit p\n"
            "    ON a.employee_id = p.employee_id AND a.year_month = p.year_month\n"
            "WHERE a.anomaly_type IN ('legal_ot_cap_breach', 'ot_multiplier_error', 'night_shift_leakage')\n"
            "ORDER BY a.risk_score DESC, p.calc_ot_hours DESC\n"
            "LIMIT 25"
        )
    if any(k in q for k in ["repeat", "distinct anomaly", "nhiều loại lỗi", "tái phạm"]):
        return (
            "WITH emp_alerts AS (\n"
            "    SELECT employee_id, COUNT(*) AS total_alerts,\n"
            "           COUNT(DISTINCT anomaly_type) AS distinct_anomaly_types,\n"
            "           STRING_AGG(DISTINCT anomaly_type, ', ') AS anomaly_types,\n"
            "           ROUND(MAX(risk_score), 1) AS max_risk_score\n"
            "    FROM gold_anomalies\n"
            "    GROUP BY employee_id\n"
            "    HAVING COUNT(DISTINCT anomaly_type) >= 2\n"
            "),\n"
            "emp_payroll AS (\n"
            "    SELECT employee_id, ROUND(SUM(payroll_variance_vnd), 0) AS total_variance_vnd,\n"
            "           ROUND(SUM(calc_ot_hours), 1) AS total_ot_hours\n"
            "    FROM gold_monthly_payroll_audit\n"
            "    GROUP BY employee_id\n"
            ")\n"
            "SELECT e.employee_id, e.full_name, e.department, e.base_salary_vnd,\n"
            "       a.distinct_anomaly_types, a.total_alerts, a.max_risk_score,\n"
            "       COALESCE(p.total_ot_hours, 0) AS total_ot_hours,\n"
            "       COALESCE(p.total_variance_vnd, 0) AS total_variance_vnd,\n"
            "       a.anomaly_types\n"
            "FROM emp_alerts a\n"
            "INNER JOIN dim_employee_scd2 e ON a.employee_id = e.employee_id AND e.is_current = TRUE\n"
            "LEFT JOIN emp_payroll p ON a.employee_id = p.employee_id\n"
            "ORDER BY a.distinct_anomaly_types DESC, total_variance_vnd DESC, a.total_alerts DESC\n"
            "LIMIT 20"
        )
    if any(k in q for k in ["mom", "growth", "lag", "tăng trưởng", "so với tháng trước", "monthly", "theo tháng"]):
        return (
            "WITH monthly_agg AS (\n"
            "    SELECT p.year_month,\n"
            "           ROUND(SUM(p.paid_ot_pay_vnd) / 1e6, 2) AS ot_cost_m_vnd,\n"
            "           ROUND(SUM(p.payroll_variance_vnd) / 1e6, 2) AS variance_m_vnd,\n"
            "           COUNT(DISTINCT a.alert_id) AS anomaly_count\n"
            "    FROM gold_monthly_payroll_audit p\n"
            "    LEFT JOIN gold_anomalies a ON p.employee_id = a.employee_id AND p.year_month = a.year_month\n"
            "    GROUP BY p.year_month\n"
            ")\n"
            "SELECT year_month, ot_cost_m_vnd,\n"
            "       LAG(ot_cost_m_vnd) OVER (ORDER BY year_month) AS prev_month_ot_m,\n"
            "       ROUND(100.0 * (ot_cost_m_vnd - LAG(ot_cost_m_vnd) OVER (ORDER BY year_month))\n"
            "             / NULLIF(LAG(ot_cost_m_vnd) OVER (ORDER BY year_month), 0), 2) AS ot_mom_growth_pct,\n"
            "       variance_m_vnd, anomaly_count\n"
            "FROM monthly_agg\n"
            "ORDER BY year_month"
        )
    if any(k in q for k in ["exceed", "average", "50%", "vượt trung bình", "above avg"]):
        return (
            "WITH emp_ot AS (\n"
            "    SELECT employee_id, full_name, department, ROUND(SUM(ot_hours), 2) AS emp_total_ot\n"
            "    FROM gold_daily_kpi\n"
            "    GROUP BY employee_id, full_name, department\n"
            "),\n"
            "dept_benchmark AS (\n"
            "    SELECT department, ROUND(AVG(emp_total_ot), 2) AS dept_avg_ot\n"
            "    FROM emp_ot\n"
            "    GROUP BY department\n"
            "),\n"
            "emp_var AS (\n"
            "    SELECT employee_id, ROUND(SUM(payroll_variance_vnd), 0) AS total_variance_vnd\n"
            "    FROM gold_monthly_payroll_audit\n"
            "    GROUP BY employee_id\n"
            ")\n"
            "SELECT o.employee_id, o.full_name, o.department, o.emp_total_ot, b.dept_avg_ot,\n"
            "       ROUND(100.0 * (o.emp_total_ot - b.dept_avg_ot) / NULLIF(b.dept_avg_ot, 0), 1) AS pct_above_dept_avg,\n"
            "       v.total_variance_vnd\n"
            "FROM emp_ot o\n"
            "INNER JOIN dept_benchmark b ON o.department = b.department\n"
            "INNER JOIN emp_var v ON o.employee_id = v.employee_id\n"
            "WHERE o.emp_total_ot > b.dept_avg_ot * 1.5\n"
            "  AND ABS(v.total_variance_vnd) >= 1000000\n"
            "ORDER BY pct_above_dept_avg DESC\n"
            "LIMIT 20"
        )
    if any(k in q for k in ["scd", "version", "history", "lịch sử", "thăng chức"]):
        return (
            "WITH pay_summary AS (\n"
            "    SELECT employee_id, COUNT(*) AS payroll_months,\n"
            "           ROUND(SUM(payroll_variance_vnd), 0) AS total_variance_vnd\n"
            "    FROM gold_monthly_payroll_audit\n"
            "    GROUP BY employee_id\n"
            ")\n"
            "SELECT s.employee_id, s.full_name, s.department, s.base_salary_vnd,\n"
            "       s.version_num, s.effective_from, s.effective_to, s.is_current, s.change_reason,\n"
            "       COALESCE(p.payroll_months, 0) AS payroll_months,\n"
            "       COALESCE(p.total_variance_vnd, 0) AS total_variance_vnd\n"
            "FROM dim_employee_scd2 s\n"
            "LEFT JOIN pay_summary p ON s.employee_id = p.employee_id\n"
            "ORDER BY s.version_num DESC, ABS(COALESCE(p.total_variance_vnd, 0)) DESC\n"
            "LIMIT 30"
        )
    if any(k in q for k in ["matrix", "risk matrix", "cross-table", "tổng hợp phòng", "ma trận"]):
        return (
            "WITH att AS (\n"
            "    SELECT department, COUNT(DISTINCT employee_id) AS headcount,\n"
            "           ROUND(SUM(ot_hours), 1) AS total_ot_hours, ROUND(AVG(late_minutes), 2) AS avg_late_min\n"
            "    FROM gold_daily_kpi\n"
            "    GROUP BY department\n"
            "),\n"
            "pay AS (\n"
            "    SELECT department, ROUND(SUM(paid_gross_vnd) / 1e6, 2) AS paid_gross_m,\n"
            "           ROUND(SUM(payroll_variance_vnd) / 1e6, 2) AS variance_m\n"
            "    FROM gold_monthly_payroll_audit\n"
            "    GROUP BY department\n"
            "),\n"
            "al AS (\n"
            "    SELECT department, COUNT(*) AS total_alerts,\n"
            "           SUM(CASE WHEN severity = 'Critical' THEN 1 ELSE 0 END) AS critical_alerts\n"
            "    FROM gold_anomalies\n"
            "    GROUP BY department\n"
            ")\n"
            "SELECT a.department, a.headcount, a.total_ot_hours, a.avg_late_min,\n"
            "       p.paid_gross_m, p.variance_m, COALESCE(al.total_alerts, 0) AS total_alerts,\n"
            "       COALESCE(al.critical_alerts, 0) AS critical_alerts,\n"
            "       ROUND(100.0 * COALESCE(al.critical_alerts, 0) / NULLIF(a.headcount, 0), 1) AS critical_per_100_emp\n"
            "FROM att a\n"
            "INNER JOIN pay p ON a.department = p.department\n"
            "LEFT JOIN al ON a.department = al.department\n"
            "ORDER BY p.variance_m DESC"
        )
    if any(k in q for k in ["ot", "overtime", "tăng ca", "rank", "top 3", "cao nhất"]):
        return (
            "WITH emp_ot AS (\n"
            "    SELECT k.employee_id, k.full_name, k.department,\n"
            "           ROUND(SUM(k.ot_hours), 2) AS total_ot_hours,\n"
            "           ROUND(MAX(k.ot_zscore), 2) AS max_ot_zscore\n"
            "    FROM gold_daily_kpi k\n"
            "    GROUP BY k.employee_id, k.full_name, k.department\n"
            "),\n"
            "ranked AS (\n"
            "    SELECT o.*, s.base_salary_vnd,\n"
            "           DENSE_RANK() OVER (PARTITION BY o.department ORDER BY o.total_ot_hours DESC) AS dept_ot_rank,\n"
            "           (SELECT COUNT(*) FROM gold_anomalies a WHERE a.employee_id = o.employee_id) AS anomaly_count\n"
            "    FROM emp_ot o\n"
            "    INNER JOIN dim_employee_scd2 s ON o.employee_id = s.employee_id AND s.is_current = TRUE\n"
            ")\n"
            "SELECT department, dept_ot_rank, employee_id, full_name, base_salary_vnd,\n"
            "       total_ot_hours, max_ot_zscore, anomaly_count\n"
            "FROM ranked\n"
            "WHERE dept_ot_rank <= 3\n"
            "ORDER BY department, dept_ot_rank\n"
            "LIMIT 30"
        )
    if any(k in q for k in ["variance", "lệch lương", "payroll", "lương", "chênh lệch"]):
        return (
            "WITH pay_emp AS (\n"
            "    SELECT employee_id, full_name, department, COUNT(*) AS flagged_months,\n"
            "           ROUND(SUM(paid_gross_vnd), 0) AS total_paid_vnd,\n"
            "           ROUND(SUM(payroll_variance_vnd), 0) AS total_variance_vnd\n"
            "    FROM gold_monthly_payroll_audit\n"
            "    WHERE ABS(payroll_variance_vnd) >= 1000000\n"
            "    GROUP BY employee_id, full_name, department\n"
            ")\n"
            "SELECT p.employee_id, p.full_name, p.department, s.base_salary_vnd, p.flagged_months,\n"
            "       p.total_variance_vnd,\n"
            "       (SELECT COUNT(*) FROM gold_anomalies a WHERE a.employee_id = p.employee_id) AS total_alerts\n"
            "FROM pay_emp p\n"
            "INNER JOIN dim_employee_scd2 s ON p.employee_id = s.employee_id AND s.is_current = TRUE\n"
            "ORDER BY p.total_variance_vnd DESC\n"
            "LIMIT 15"
        )
    return (
        "WITH dept_stats AS (\n"
        "    SELECT department, anomaly_type, COUNT(*) AS alert_count,\n"
        "           ROUND(SUM(impact_vnd) / 1e6, 2) AS impact_m_vnd\n"
        "    FROM gold_anomalies\n"
        "    GROUP BY department, anomaly_type\n"
        ")\n"
        "SELECT d.department, d.anomaly_type, d.alert_count, d.impact_m_vnd,\n"
        "       ROUND(100.0 * d.alert_count / SUM(d.alert_count) OVER (PARTITION BY d.department), 1) AS dept_share_pct\n"
        "FROM dept_stats d\n"
        "ORDER BY d.department, d.alert_count DESC\n"
        "LIMIT 30"
    )


def generate_sql_from_question(
    question: str,
    model_override: str | None = None,
    gold_dir: Path | None = None,
    silver_dir: Path | None = None,
) -> tuple[str, str]:
    """Generate a senior-grade, validated DuckDB SELECT query with 1-shot SQL self-correction."""
    api_key = _get_secret("GEMINI_API_KEY")
    preferred = (model_override or _get_secret("GEMINI_MODEL") or "").strip() or None

    if api_key:
        system_rules = (
            "You are a Principal Data Engineer & DuckDB SQL Expert.\n"
            "Convert the user's question (Vietnamese or English) into ONE clean, production-grade, read-only DuckDB SQL query.\n"
            "Rules:\n"
            "- Use CTEs (WITH ...), Window Functions (RANK()/ROW_NUMBER()/SUM() OVER), and ROUND(..., 2) when appropriate.\n"
            "- If the user asks a multi-part question (e.g. 'which department has the most OT employees AND top 10 highest-OT employees with employee_id'), "
            "combine both insights cleanly in one result set using CTEs (e.g. rank departments, filter or join top department stats alongside top 10 employee_id rows).\n"
            "- Use ONLY the exact view and column names listed below.\n"
            "- Return ONLY raw executable SQL (no markdown fences, no commentary).\n\n"
            f"{SCHEMA_DESCRIPTION}\n\n"
            "Example (multi-part):\n"
            "Question: phòng ban nào nhiều người OT nhất và top 10 nhân viên OT cao nhất lấy employee_id\n"
            "SQL:\n"
            "WITH dept_ot AS (\n"
            "    SELECT department, COUNT(DISTINCT CASE WHEN ot_hours > 0 THEN employee_id END) AS ot_employee_count,\n"
            "           ROUND(SUM(ot_hours), 1) AS dept_total_ot\n"
            "    FROM gold_daily_kpi\n"
            "    GROUP BY department\n"
            "),\n"
            "top_dept AS (\n"
            "    SELECT department, ot_employee_count, dept_total_ot\n"
            "    FROM dept_ot\n"
            "    ORDER BY ot_employee_count DESC, dept_total_ot DESC\n"
            "    LIMIT 1\n"
            ")\n"
            "SELECT k.employee_id, k.full_name, k.department,\n"
            "       t.department AS top_ot_department, t.ot_employee_count AS top_dept_ot_employees,\n"
            "       ROUND(SUM(k.ot_hours), 2) AS total_ot_hours\n"
            "FROM gold_daily_kpi k\n"
            "CROSS JOIN top_dept t\n"
            "GROUP BY k.employee_id, k.full_name, k.department, t.department, t.ot_employee_count\n"
            "ORDER BY total_ot_hours DESC\n"
            "LIMIT 10\n"
        )
        try:
            prompt = f"{system_rules}\nUser question: {question}\nSQL:"
            raw_sql, used_model = call_gemini_text(prompt, preferred_model=preferred)
            safe_sql = validate_read_only_sql(raw_sql)
            # Dry-run self-correction: if DuckDB errors on syntax/column, ask Gemini to fix once
            try:
                run_safe_sql(safe_sql, gold_dir=gold_dir, silver_dir=silver_dir)
                return safe_sql, f"Gemini Pro Text-to-SQL ({used_model})"
            except Exception as db_err:
                fix_prompt = (
                    f"{system_rules}\nUser question: {question}\n"
                    f"Your previous SQL failed in DuckDB with error:\n{db_err}\n\n"
                    f"Failed SQL:\n{safe_sql}\n\nReturn ONLY the corrected raw DuckDB SQL:"
                )
                fixed_raw, used_model2 = call_gemini_text(fix_prompt, preferred_model=used_model)
                fixed_sql = validate_read_only_sql(fixed_raw)
                return fixed_sql, f"Gemini Pro Text-to-SQL ({used_model2} • self-corrected)"
        except Exception as exc:
            fallback_sql = validate_read_only_sql(_intent_fallback_sql(question))
            return fallback_sql, f"Fallback — Gemini error: {str(exc)[:300]}"

    fallback_sql = validate_read_only_sql(_intent_fallback_sql(question))
    return fallback_sql, "Smart Intent Router (Fallback — no GEMINI_API_KEY configured)"


def run_safe_sql(
    sql: str,
    gold_dir: Path | None = None,
    silver_dir: Path | None = None,
) -> tuple[str, pd.DataFrame]:
    """Validate and execute a read-only SQL query against Gold/Silver Parquet views in DuckDB."""
    safe_sql = validate_read_only_sql(sql)
    g_dir = gold_dir or GOLD_DIR
    s_dir = silver_dir or SILVER_DIR

    con = duckdb.connect(":memory:")
    try:
        views = {
            "gold_anomalies": g_dir / "gold_anomalies.parquet",
            "gold_daily_kpi": g_dir / "gold_daily_kpi.parquet",
            "gold_monthly_payroll_audit": g_dir / "gold_monthly_payroll_audit.parquet",
            "gold_data_quality_summary": g_dir / "gold_data_quality_summary.parquet",
            "dim_employee_scd2": g_dir / "dim_employee_scd2.parquet",
            "silver_quarantine_logs": s_dir / "silver_quarantine_logs.parquet",
        }
        for name, path in views.items():
            if path.exists():
                con.execute(f"CREATE TABLE {name} AS SELECT * FROM read_parquet('{path.as_posix()}')")
        # Data is loaded; user SQL must not reach any file (e.g. FROM '<other tenant>.parquet').
        con.execute("SET enable_external_access=false")
        df = con.execute(safe_sql).fetchdf()
        return safe_sql, df
    finally:
        con.close()
