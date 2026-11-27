-- ============================================================================
-- GOLD LAYER: Analytics Marts, Payroll Audit & Data Quality Observability
-- ============================================================================

-- 1. Daily KPI Mart with employee-level OT baseline and Z-score
CREATE OR REPLACE TABLE gold_daily_kpi AS
WITH emp_stats AS (
    SELECT
        employee_id,
        AVG(ot_hours) AS emp_avg_ot,
        COALESCE(STDDEV_SAMP(ot_hours), 0.0) AS emp_std_ot,
        AVG(late_minutes) AS emp_avg_late,
        SUM(CASE WHEN late_minutes >= 30 THEN 1 ELSE 0 END) AS emp_severe_late_days
    FROM silver_daily_attendance
    GROUP BY employee_id
)
SELECT
    a.*,
    ROUND(s.emp_avg_ot, 2) AS emp_avg_ot,
    ROUND(s.emp_std_ot, 2) AS emp_std_ot,
    ROUND(s.emp_avg_late, 2) AS emp_avg_late,
    s.emp_severe_late_days,
    CASE
        WHEN s.emp_std_ot > 0.1 THEN ROUND((a.ot_hours - s.emp_avg_ot) / s.emp_std_ot, 2)
        ELSE 0.0
    END AS ot_zscore
FROM silver_daily_attendance a
INNER JOIN emp_stats s ON a.employee_id = s.employee_id;

-- 2. Monthly Payroll vs Attendance Reconciliation Mart
CREATE OR REPLACE TABLE gold_monthly_payroll_audit AS
WITH att_monthly AS (
    SELECT
        employee_id,
        year_month,
        SUM(worked_day) AS calc_work_days,
        ROUND(SUM(ot_hours), 2) AS calc_ot_hours,
        SUM(late_minutes) AS calc_late_minutes,
        SUM(CASE WHEN is_missing_punch THEN 1 ELSE 0 END) AS missing_punch_days,
        SUM(CASE WHEN has_impossible_punch THEN 1 ELSE 0 END) AS impossible_punch_days
    FROM silver_daily_attendance
    GROUP BY employee_id, year_month
)
SELECT
    p.employee_id,
    e.full_name,
    e.department,
    e.home_site,
    p.year_month,
    e.base_salary_vnd,
    a.calc_work_days,
    a.calc_ot_hours,
    a.calc_late_minutes,
    a.missing_punch_days,
    a.impossible_punch_days,
    p.reported_work_days,
    p.reported_ot_hours,
    ROUND(a.calc_ot_hours * e.hourly_rate_vnd * 1.5, 0) AS calc_expected_ot_pay_vnd,
    p.paid_ot_pay_vnd,
    ROUND(
        (e.base_salary_vnd * (a.calc_work_days / 22.0))
        + (a.calc_ot_hours * e.hourly_rate_vnd * 1.5)
        - ((a.calc_late_minutes / 60.0) * e.hourly_rate_vnd),
        0
    ) AS calc_expected_gross_vnd,
    p.paid_gross_vnd,
    ROUND(
        p.paid_gross_vnd - (
            (e.base_salary_vnd * (a.calc_work_days / 22.0))
            + (a.calc_ot_hours * e.hourly_rate_vnd * 1.5)
            - ((a.calc_late_minutes / 60.0) * e.hourly_rate_vnd)
        ),
        0
    ) AS payroll_variance_vnd,
    ROUND(
        100.0 * (
            p.paid_gross_vnd - (
                (e.base_salary_vnd * (a.calc_work_days / 22.0))
                + (a.calc_ot_hours * e.hourly_rate_vnd * 1.5)
                - ((a.calc_late_minutes / 60.0) * e.hourly_rate_vnd)
            )
        ) / NULLIF(e.base_salary_vnd, 0),
        2
    ) AS payroll_variance_pct
FROM bronze_payroll p
INNER JOIN bronze_employees e ON p.employee_id = e.employee_id
LEFT JOIN att_monthly a ON p.employee_id = a.employee_id AND p.year_month = a.year_month;

-- 3. Data Quality Observability Summary
CREATE OR REPLACE TABLE gold_data_quality_summary AS
SELECT
    (SELECT COUNT(*) FROM bronze_attendance_logs) AS total_raw_logs,
    (SELECT COUNT(*) FROM silver_quarantine_logs) AS quarantined_rows,
    (SELECT COUNT(*) FROM silver_dedup_logs WHERE is_duplicate) AS duplicate_rows_removed,
    (SELECT COUNT(*) FROM silver_dedup_logs WHERE NOT is_duplicate) AS clean_valid_logs,
    ROUND(
        100.0 * (SELECT COUNT(*) FROM silver_dedup_logs WHERE NOT is_duplicate)
        / NULLIF((SELECT COUNT(*) FROM bronze_attendance_logs), 0),
        2
    ) AS clean_rate_pct,
    (SELECT COUNT(*) FROM silver_daily_attendance) AS total_daily_records,
    (SELECT COUNT(*) FROM gold_monthly_payroll_audit) AS total_payroll_records;
