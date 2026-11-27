"""Agentic Text-to-SQL Analytics Engine with strict Read-Only SQL Guardrail."""

from __future__ import annotations

import re
from pathlib import Path

import duckdb
import pandas as pd

from src.ai.explainer import _get_secret
from src.config import GOLD_DIR, SILVER_DIR

FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|CREATE|REPLACE|TRUNCATE|MERGE|ATTACH|DETACH|COPY|EXPORT|IMPORT|PRAGMA|CALL|EXEC|EXECUTE|GRANT|REVOKE)\b",
    re.IGNORECASE,
)

SCHEMA_DESCRIPTION = """
Available DuckDB read-only views (from Gold & Silver Parquet marts):
1. gold_anomalies(alert_id, employee_id, full_name, department, home_site, work_date, year_month, anomaly_type, severity, risk_score, ml_score, impact_vnd, evidence)
2. gold_daily_kpi(employee_id, full_name, department, home_site, work_date, year_month, day_of_week, first_in, last_out, punch_count, distinct_sites, is_missing_punch, has_impossible_punch, late_minutes, worked_hours, ot_hours, worked_day, emp_avg_ot, emp_std_ot, emp_avg_late, emp_severe_late_days, ot_zscore)
3. gold_monthly_payroll_audit(employee_id, full_name, department, home_site, year_month, base_salary_vnd, calc_work_days, calc_ot_hours, calc_late_minutes, missing_punch_days, impossible_punch_days, reported_work_days, reported_ot_hours, calc_expected_ot_pay_vnd, paid_ot_pay_vnd, calc_expected_gross_vnd, paid_gross_vnd, payroll_variance_vnd, payroll_variance_pct)
4. dim_employee_scd2(employee_id, full_name, department, home_site, base_salary_vnd, hourly_rate_vnd, effective_from, effective_to, is_current, version_num, change_reason)
5. gold_data_quality_summary(total_raw_logs, quarantined_rows, duplicate_rows_removed, clean_valid_logs, clean_rate_pct, total_daily_records, total_payroll_records)
6. silver_quarantine_logs(log_id, employee_id, punch_time, punch_type, site, device_id, reject_reason)
"""

SAMPLE_QUESTIONS: list[str] = [
    "Top 10 employees with highest total payroll variance (VND)",
    "Total OT hours and average late minutes by department",
    "Count of anomalies by department and anomaly type",
    "Monthly payroll variance trend across all months",
    "Top 10 employees with impossible punch (buddy punching) alerts",
    "Show SCD Type 2 employee history with multiple versions",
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
    q = question.lower()
    if any(k in q for k in ["scd", "version", "history", "lịch sử", "thăng chức"]):
        return (
            "SELECT employee_id, full_name, department, base_salary_vnd, effective_from, effective_to, is_current, version_num, change_reason\n"
            "FROM dim_employee_scd2\n"
            "ORDER BY version_num DESC, employee_id\n"
            "LIMIT 30"
        )
    if any(k in q for k in ["impossible", "quẹt hộ", "buddy", "2 cổng", "hai cổng"]):
        return (
            "SELECT employee_id, full_name, department, COUNT(*) AS impossible_alerts, ROUND(AVG(risk_score), 1) AS avg_risk\n"
            "FROM gold_anomalies\n"
            "WHERE anomaly_type = 'impossible_punch'\n"
            "GROUP BY employee_id, full_name, department\n"
            "ORDER BY impossible_alerts DESC, avg_risk DESC\n"
            "LIMIT 10"
        )
    if any(k in q for k in ["trend", "monthly", "theo tháng", "hàng tháng", "tháng"]):
        return (
            "SELECT year_month, COUNT(*) AS payroll_rows, ROUND(SUM(paid_gross_vnd) / 1e6, 2) AS paid_gross_m_vnd, "
            "ROUND(SUM(payroll_variance_vnd) / 1e6, 2) AS variance_m_vnd\n"
            "FROM gold_monthly_payroll_audit\n"
            "GROUP BY year_month\n"
            "ORDER BY year_month"
        )
    if any(k in q for k in ["variance", "lệch lương", "payroll", "lương", "chênh lệch"]):
        return (
            "SELECT employee_id, full_name, department, COUNT(*) AS months_flagged, "
            "ROUND(SUM(payroll_variance_vnd), 0) AS total_variance_vnd\n"
            "FROM gold_monthly_payroll_audit\n"
            "WHERE ABS(payroll_variance_vnd) >= 1000000\n"
            "GROUP BY employee_id, full_name, department\n"
            "ORDER BY total_variance_vnd DESC\n"
            "LIMIT 10"
        )
    if any(k in q for k in ["ot", "overtime", "tăng ca", "late", "đi trễ"]):
        return (
            "SELECT department, COUNT(*) AS work_days, ROUND(SUM(ot_hours), 1) AS total_ot_hours, "
            "ROUND(AVG(late_minutes), 2) AS avg_late_minutes\n"
            "FROM gold_daily_kpi\n"
            "GROUP BY department\n"
            "ORDER BY total_ot_hours DESC"
        )
    if any(k in q for k in ["quality", "quarantine", "lỗi dữ liệu", "rác"]):
        return (
            "SELECT reject_reason, COUNT(*) AS rejected_rows\n"
            "FROM silver_quarantine_logs\n"
            "GROUP BY reject_reason\n"
            "ORDER BY rejected_rows DESC"
        )
    return (
        "SELECT department, anomaly_type, COUNT(*) AS alert_count, ROUND(SUM(impact_vnd) / 1e6, 2) AS impact_m_vnd\n"
        "FROM gold_anomalies\n"
        "GROUP BY department, anomaly_type\n"
        "ORDER BY alert_count DESC\n"
        "LIMIT 30"
    )


def generate_sql_from_question(
    question: str,
    model_override: str | None = None,
) -> tuple[str, str]:
    """Generate a safe DuckDB SELECT query from a natural-language question (EN or VI)."""
    api_key = _get_secret("GEMINI_API_KEY")
    model_name = (model_override or _get_secret("GEMINI_MODEL", "gemini-2.5-flash") or "gemini-2.5-flash").strip()

    if api_key:
        prompt = (
            "You are an expert DuckDB SQL Analyst. Convert the user's question (English or Vietnamese) "
            "into a SINGLE read-only DuckDB SELECT query using ONLY the views below. "
            "Return ONLY raw SQL without explanation or markdown.\n\n"
            f"{SCHEMA_DESCRIPTION}\n\n"
            f"User question: {question}"
        )
        try:
            from google import genai

            client = genai.Client(api_key=api_key)
            resp = client.models.generate_content(model=model_name, contents=prompt)
            raw_sql = (resp.text or "").strip()
            if raw_sql:
                safe_sql = validate_read_only_sql(raw_sql)
                return safe_sql, f"Gemini Text-to-SQL ({model_name})"
        except Exception as exc:
            fallback_sql = validate_read_only_sql(_intent_fallback_sql(question))
            short_err = str(exc).splitlines()[0][:140]
            return fallback_sql, f"Fallback — Gemini ({model_name}) error: {short_err}"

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
                con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{path.as_posix()}')")
        df = con.execute(safe_sql).fetchdf()
        return safe_sql, df
    finally:
        con.close()
