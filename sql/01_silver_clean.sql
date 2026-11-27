-- ============================================================================
-- SILVER LAYER: Quarantine, 60s Dedup, Overnight Shift Pairing & VN Labor Rules
-- ============================================================================

-- 1. Quarantine malformed / orphan records for Data Quality observability
CREATE OR REPLACE TABLE silver_quarantine_logs AS
SELECT
    l.*,
    CASE
        WHEN l.employee_id IS NULL THEN 'NULL_EMPLOYEE_ID'
        WHEN l.punch_time IS NULL THEN 'NULL_PUNCH_TIME'
        WHEN l.punch_type NOT IN ('IN', 'OUT') THEN 'INVALID_PUNCH_TYPE'
        WHEN e.employee_id IS NULL THEN 'UNKNOWN_EMPLOYEE'
        ELSE 'OTHER'
    END AS reject_reason
FROM bronze_attendance_logs l
LEFT JOIN bronze_employees e ON l.employee_id = e.employee_id
WHERE l.employee_id IS NULL
   OR l.punch_time IS NULL
   OR l.punch_type NOT IN ('IN', 'OUT')
   OR e.employee_id IS NULL;

-- 2. Deduplicate accidental double-punches within 60s + assign shift_date for Overnight Shifts (ca qua dem)
CREATE OR REPLACE TABLE silver_dedup_logs AS
WITH valid_logs AS (
    SELECT
        l.log_id,
        l.employee_id,
        CAST(l.punch_time AS TIMESTAMP) AS punch_time,
        CASE
            -- Overnight shift (22:00 -> 06:00): morning OUT punch (00:00..13:59) belongs to shift_date D-1
            WHEN e.shift_code = 'NIGHT_SHIFT'
             AND l.punch_type = 'OUT'
             AND EXTRACT(HOUR FROM CAST(l.punch_time AS TIMESTAMP)) < 14
            THEN CAST(l.punch_time AS DATE) - INTERVAL 1 DAY
            ELSE CAST(l.punch_time AS DATE)
        END AS work_date,
        l.punch_type,
        l.site,
        l.device_id
    FROM bronze_attendance_logs l
    INNER JOIN bronze_employees e ON l.employee_id = e.employee_id
    WHERE l.employee_id IS NOT NULL
      AND l.punch_time IS NOT NULL
      AND l.punch_type IN ('IN', 'OUT')
),
ordered AS (
    SELECT
        *,
        LAG(punch_time) OVER (
            PARTITION BY employee_id, punch_type, site
            ORDER BY punch_time, log_id
        ) AS prev_same_punch_time
    FROM valid_logs
)
SELECT
    log_id,
    employee_id,
    punch_time,
    work_date,
    punch_type,
    site,
    device_id,
    CASE
        WHEN prev_same_punch_time IS NOT NULL
         AND EXTRACT(EPOCH FROM (punch_time - prev_same_punch_time)) <= 60
        THEN TRUE
        ELSE FALSE
    END AS is_duplicate
FROM ordered;

-- 3. Detect impossible travel / buddy punching (2 distinct sites within 15 minutes)
CREATE OR REPLACE TABLE silver_impossible_punches AS
WITH clean_logs AS (
    SELECT *
    FROM silver_dedup_logs
    WHERE NOT is_duplicate
),
cross_site AS (
    SELECT
        log_id,
        employee_id,
        work_date,
        punch_time,
        site,
        LAG(site) OVER (
            PARTITION BY employee_id, work_date
            ORDER BY punch_time, log_id
        ) AS prev_site,
        LAG(punch_time) OVER (
            PARTITION BY employee_id, work_date
            ORDER BY punch_time, log_id
        ) AS prev_time
    FROM clean_logs
)
SELECT
    employee_id,
    work_date,
    prev_site,
    site AS curr_site,
    prev_time,
    punch_time AS curr_time,
    ROUND(EXTRACT(EPOCH FROM (punch_time - prev_time)) / 60.0, 2) AS gap_minutes
FROM cross_site
WHERE prev_site IS NOT NULL
  AND site <> prev_site
  AND EXTRACT(EPOCH FROM (punch_time - prev_time)) <= 900;

-- 4. Pair daily IN/OUT punches & apply Vietnam Labor Code 2019 (150%/200%/300% OT & 22:00-06:00 night hours)
CREATE OR REPLACE TABLE silver_daily_attendance AS
WITH clean_logs AS (
    SELECT *
    FROM silver_dedup_logs
    WHERE NOT is_duplicate
),
daily_pairs AS (
    SELECT
        employee_id,
        work_date,
        MIN(punch_time) FILTER (WHERE punch_type = 'IN') AS first_in,
        MAX(punch_time) FILTER (WHERE punch_type = 'OUT') AS last_out,
        COUNT(*) AS punch_count,
        COUNT(DISTINCT site) AS distinct_sites
    FROM clean_logs
    GROUP BY employee_id, work_date
),
imp_flags AS (
    SELECT DISTINCT employee_id, work_date
    FROM silver_impossible_punches
),
enriched AS (
    SELECT
        d.employee_id,
        e.full_name,
        e.department,
        e.home_site,
        e.shift_code,
        e.standard_work_days,
        e.hourly_rate_vnd,
        e.break_hours,
        d.work_date,
        STRFTIME(d.work_date, '%Y-%m') AS year_month,
        DAYNAME(d.work_date) AS day_of_week,
        CASE
            WHEN h.holiday_date IS NOT NULL THEN 'HOLIDAY'
            WHEN DAYNAME(d.work_date) = 'Sunday' THEN 'WEEKLY_REST'
            ELSE 'WEEKDAY'
        END AS day_type,
        CASE
            WHEN h.holiday_date IS NOT NULL THEN 3.0
            WHEN DAYNAME(d.work_date) = 'Sunday' THEN 2.0
            ELSE 1.5
        END AS ot_multiplier,
        d.first_in,
        d.last_out,
        d.punch_count,
        d.distinct_sites,
        CASE WHEN d.first_in IS NULL OR d.last_out IS NULL THEN TRUE ELSE FALSE END AS is_missing_punch,
        CASE WHEN imp.employee_id IS NOT NULL THEN TRUE ELSE FALSE END AS has_impossible_punch,
        CAST(d.work_date AS TIMESTAMP) + INTERVAL (e.shift_start_hour) HOUR AS shift_start_ts,
        CASE
            WHEN e.shift_code = 'NIGHT_SHIFT'
            THEN CAST(d.work_date + INTERVAL 1 DAY AS TIMESTAMP) + INTERVAL (e.shift_end_hour) HOUR
            ELSE CAST(d.work_date AS TIMESTAMP) + INTERVAL (e.shift_end_hour) HOUR
        END AS shift_end_ts,
        CAST(d.work_date AS TIMESTAMP) + INTERVAL 22 HOUR AS night_win_start,
        CAST(d.work_date + INTERVAL 1 DAY AS TIMESTAMP) + INTERVAL 6 HOUR AS night_win_end
    FROM daily_pairs d
    INNER JOIN bronze_employees e ON d.employee_id = e.employee_id
    LEFT JOIN bronze_vn_holidays h ON d.work_date = h.holiday_date
    LEFT JOIN imp_flags imp ON d.employee_id = imp.employee_id AND d.work_date = imp.work_date
),
hours_calc AS (
    SELECT
        *,
        CASE
            WHEN first_in IS NULL OR day_type <> 'WEEKDAY' THEN 0
            ELSE GREATEST(
                0,
                CAST(ROUND(EXTRACT(EPOCH FROM (first_in - shift_start_ts)) / 60.0, 0) AS INTEGER)
            )
        END AS late_minutes,
        CASE
            WHEN first_in IS NOT NULL AND last_out IS NOT NULL THEN
                ROUND(GREATEST(0.0, EXTRACT(EPOCH FROM (last_out - first_in)) / 3600.0 - CASE WHEN day_type = 'WEEKDAY' THEN break_hours ELSE 0.0 END), 2)
            ELSE 0.0
        END AS worked_hours,
        CASE
            WHEN first_in IS NULL OR last_out IS NULL THEN 0.0
            WHEN day_type = 'WEEKDAY' THEN
                ROUND(GREATEST(0.0, EXTRACT(EPOCH FROM (last_out - shift_end_ts)) / 3600.0), 2)
            ELSE
                ROUND(GREATEST(0.0, EXTRACT(EPOCH FROM (last_out - first_in)) / 3600.0), 2)
        END AS ot_hours,
        -- Regular night hours (22:00-06:00) eligible for +30% night-shift allowance (phu cap ca dem)
        CASE
            WHEN first_in IS NULL OR last_out IS NULL OR day_type <> 'WEEKDAY' THEN 0.0
            ELSE ROUND(
                GREATEST(
                    0.0,
                    EXTRACT(EPOCH FROM (LEAST(last_out, shift_end_ts, night_win_end) - GREATEST(first_in, night_win_start))) / 3600.0
                ),
                2
            )
        END AS night_regular_hours,
        -- Night OT hours (OT overlapping 22:00-06:00) eligible for ot_multiplier + 30% + 20%*ot_multiplier
        CASE
            WHEN first_in IS NULL OR last_out IS NULL THEN 0.0
            WHEN day_type = 'WEEKDAY' THEN
                ROUND(
                    GREATEST(
                        0.0,
                        EXTRACT(EPOCH FROM (LEAST(last_out, night_win_end) - GREATEST(shift_end_ts, night_win_start))) / 3600.0
                    ),
                    2
                )
            ELSE
                ROUND(
                    GREATEST(
                        0.0,
                        EXTRACT(EPOCH FROM (LEAST(last_out, night_win_end) - GREATEST(first_in, night_win_start))) / 3600.0
                    ),
                    2
                )
        END AS night_ot_hours,
        CASE
            WHEN day_type <> 'WEEKDAY' THEN 0.0
            WHEN first_in IS NOT NULL AND last_out IS NOT NULL THEN 1.0
            ELSE 0.5
        END AS worked_day
    FROM enriched
)
SELECT
    employee_id,
    full_name,
    department,
    home_site,
    shift_code,
    standard_work_days,
    hourly_rate_vnd,
    work_date,
    year_month,
    day_of_week,
    day_type,
    ot_multiplier,
    first_in,
    last_out,
    punch_count,
    distinct_sites,
    is_missing_punch,
    has_impossible_punch,
    late_minutes,
    worked_hours,
    ot_hours,
    night_regular_hours,
    night_ot_hours,
    ROUND(GREATEST(0.0, ot_hours - night_ot_hours), 2) AS day_ot_hours,
    worked_day,
    ROUND(night_regular_hours * hourly_rate_vnd * 0.30, 0) AS calc_daily_night_allow_vnd,
    ROUND(
        (GREATEST(0.0, ot_hours - night_ot_hours) * hourly_rate_vnd * ot_multiplier)
        + (night_ot_hours * hourly_rate_vnd * (ot_multiplier + 0.30 + 0.20 * ot_multiplier)),
        0
    ) AS calc_daily_ot_pay_vnd
FROM hours_calc;
