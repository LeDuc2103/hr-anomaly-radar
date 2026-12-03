-- ============================================================================
-- GOLD LAYER: Daily KPI, Vietnam Labor Code Payroll Audit & DQ Observability
-- ============================================================================

-- 1. Daily KPI Mart with employee-level OT baseline and Z-score
CREATE OR REPLACE TABLE gold_daily_kpi AS
WITH emp_stats AS (
    SELECT
        employee_id,
        AVG(CASE WHEN day_type = 'WEEKDAY' THEN ot_hours ELSE NULL END) AS emp_avg_ot,
        COALESCE(STDDEV_SAMP(CASE WHEN day_type = 'WEEKDAY' THEN ot_hours ELSE NULL END), 0.0) AS emp_std_ot,
        AVG(late_minutes) AS emp_avg_late,
        SUM(CASE WHEN late_minutes >= 30 THEN 1 ELSE 0 END) AS emp_severe_late_days
    FROM silver_daily_attendance
    GROUP BY employee_id
)
SELECT
    a.*,
    ROUND(COALESCE(s.emp_avg_ot, 0.0), 2) AS emp_avg_ot,
    ROUND(COALESCE(s.emp_std_ot, 0.0), 2) AS emp_std_ot,
    ROUND(COALESCE(s.emp_avg_late, 0.0), 2) AS emp_avg_late,
    COALESCE(s.emp_severe_late_days, 0) AS emp_severe_late_days,
    CASE
        WHEN a.day_type = 'WEEKDAY' AND s.emp_std_ot > 0.1
        THEN ROUND((a.ot_hours - s.emp_avg_ot) / s.emp_std_ot, 2)
        ELSE 0.0
    END AS ot_zscore
FROM silver_daily_attendance a
INNER JOIN emp_stats s ON a.employee_id = s.employee_id;

-- 2. Monthly Payroll vs Attendance Reconciliation Mart (VN Labor Code 2019: 150%/200%/300% + Night +30%)
CREATE OR REPLACE TABLE gold_monthly_payroll_audit AS
WITH att_monthly AS (
    SELECT
        employee_id,
        year_month,
        SUM(worked_day) AS calc_work_days,
        ROUND(SUM(ot_hours), 2) AS calc_ot_hours,
        ROUND(SUM(CASE WHEN day_type = 'WEEKDAY' THEN ot_hours ELSE 0.0 END), 2) AS weekday_ot_150_hours,
        ROUND(SUM(CASE WHEN day_type = 'WEEKLY_REST' THEN ot_hours ELSE 0.0 END), 2) AS sunday_ot_200_hours,
        ROUND(SUM(CASE WHEN day_type = 'HOLIDAY' THEN ot_hours ELSE 0.0 END), 2) AS holiday_ot_300_hours,
        ROUND(SUM(night_regular_hours), 2) AS calc_night_regular_hours,
        ROUND(SUM(night_ot_hours), 2) AS calc_night_ot_hours,
        ROUND(SUM(calc_daily_night_allow_vnd), 0) AS calc_expected_night_allow_vnd,
        ROUND(SUM(calc_daily_ot_pay_vnd), 0) AS calc_expected_ot_pay_vnd,
        SUM(late_minutes) AS calc_late_minutes,
        SUM(CASE WHEN is_missing_punch THEN 1 ELSE 0 END) AS missing_punch_days,
        SUM(CASE WHEN has_impossible_punch THEN 1 ELSE 0 END) AS impossible_punch_days
    FROM silver_daily_attendance
    GROUP BY employee_id, year_month
),
-- Paid days without work: public holidays (Art. 112) + approved paid leave (Art. 113/115).
-- shortcut: no half-day leave and no substitute day for a holiday on a rest day; add when clients need it.
off_dates AS (
    SELECT e.employee_id, CAST(h.holiday_date AS DATE) AS off_date
    FROM bronze_employees e CROSS JOIN bronze_vn_holidays h
    UNION
    SELECT employee_id, work_date AS off_date
    FROM bronze_approved_leave
    WHERE REGEXP_MATCHES(LOWER(leave_type), 'annual|ph[eé]p|^al$|^paid')
      AND NOT REGEXP_MATCHES(LOWER(leave_type), 'unpaid|kh[oô]ng')
),
paid_off AS (
    SELECT
        o.employee_id,
        STRFTIME(o.off_date, '%Y-%m') AS year_month,
        SUM(1.0 - COALESCE(d.worked_day, 0.0)) AS paid_off_days
    FROM off_dates o
    INNER JOIN bronze_employees e ON o.employee_id = e.employee_id
    LEFT JOIN silver_daily_attendance d
        ON o.employee_id = d.employee_id AND o.off_date = CAST(d.work_date AS DATE)
    WHERE DAYNAME(o.off_date) <> 'Sunday'
      AND NOT (e.standard_work_days <= 22 AND DAYNAME(o.off_date) = 'Saturday')
    GROUP BY o.employee_id, STRFTIME(o.off_date, '%Y-%m')
),
calc AS (
    SELECT
        p.employee_id,
        e.full_name,
        e.department,
        e.home_site,
        e.shift_code,
        e.standard_work_days,
        p.year_month,
        e.base_salary_vnd,
        COALESCE(a.calc_work_days, 0.0) AS calc_work_days,
        COALESCE(o.paid_off_days, 0.0) AS paid_off_days,
        COALESCE(a.calc_ot_hours, 0.0) AS calc_ot_hours,
        COALESCE(a.weekday_ot_150_hours, 0.0) AS weekday_ot_150_hours,
        COALESCE(a.sunday_ot_200_hours, 0.0) AS sunday_ot_200_hours,
        COALESCE(a.holiday_ot_300_hours, 0.0) AS holiday_ot_300_hours,
        COALESCE(a.calc_night_regular_hours, 0.0) AS calc_night_regular_hours,
        COALESCE(a.calc_night_ot_hours, 0.0) AS calc_night_ot_hours,
        COALESCE(a.calc_late_minutes, 0) AS calc_late_minutes,
        COALESCE(a.missing_punch_days, 0) AS missing_punch_days,
        COALESCE(a.impossible_punch_days, 0) AS impossible_punch_days,
        p.reported_work_days,
        p.reported_ot_hours,
        COALESCE(a.calc_expected_night_allow_vnd, 0.0) AS calc_expected_night_allow_vnd,
        p.paid_night_allowance_vnd,
        COALESCE(a.calc_expected_ot_pay_vnd, 0.0) AS calc_expected_ot_pay_vnd,
        p.paid_ot_pay_vnd,
        ROUND(
            (e.base_salary_vnd * ((COALESCE(a.calc_work_days, 0.0) + COALESCE(o.paid_off_days, 0.0)) / NULLIF(e.standard_work_days, 0)))
            + COALESCE(a.calc_expected_ot_pay_vnd, 0.0)
            + COALESCE(a.calc_expected_night_allow_vnd, 0.0)
            - ((COALESCE(a.calc_late_minutes, 0) / 60.0) * e.hourly_rate_vnd),
            0
        ) AS calc_expected_gross_vnd,
        p.paid_gross_vnd
    FROM bronze_payroll p
    INNER JOIN bronze_employees e ON p.employee_id = e.employee_id
    LEFT JOIN att_monthly a ON p.employee_id = a.employee_id AND p.year_month = a.year_month
    LEFT JOIN paid_off o ON p.employee_id = o.employee_id AND p.year_month = o.year_month
)
SELECT
    *,
    ROUND(paid_ot_pay_vnd - calc_expected_ot_pay_vnd, 0) AS ot_pay_variance_vnd,
    ROUND(paid_night_allowance_vnd - calc_expected_night_allow_vnd, 0) AS night_allowance_variance_vnd,
    ROUND(paid_gross_vnd - calc_expected_gross_vnd, 0) AS payroll_variance_vnd,
    ROUND(100.0 * (paid_gross_vnd - calc_expected_gross_vnd) / NULLIF(base_salary_vnd, 0), 2) AS payroll_variance_pct
FROM calc;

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
