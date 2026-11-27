-- ============================================================================
-- SILVER LAYER: Data Quality Quarantine, Deduplication & Daily Shift Pairing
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

-- 2. Deduplicate accidental double-punches within 60 seconds at the same site
CREATE OR REPLACE TABLE silver_dedup_logs AS
WITH valid_logs AS (
    SELECT
        l.log_id,
        l.employee_id,
        CAST(l.punch_time AS TIMESTAMP) AS punch_time,
        CAST(l.punch_time AS DATE) AS work_date,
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

-- 3. Detect impossible travel / badge sharing (2 distinct sites within 15 minutes)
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

-- 4. Pair daily IN/OUT punches and calculate attendance KPIs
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
)
SELECT
    d.employee_id,
    e.full_name,
    e.department,
    e.home_site,
    d.work_date,
    STRFTIME(d.work_date, '%Y-%m') AS year_month,
    DAYNAME(d.work_date) AS day_of_week,
    d.first_in,
    d.last_out,
    d.punch_count,
    d.distinct_sites,
    CASE WHEN d.first_in IS NULL OR d.last_out IS NULL THEN TRUE ELSE FALSE END AS is_missing_punch,
    CASE WHEN imp.employee_id IS NOT NULL THEN TRUE ELSE FALSE END AS has_impossible_punch,
    CASE
        WHEN d.first_in IS NULL THEN 0
        ELSE GREATEST(
            0,
            CAST(ROUND(
                EXTRACT(EPOCH FROM (
                    d.first_in - (CAST(d.work_date AS TIMESTAMP) + INTERVAL (e.shift_start_hour) HOUR)
                )) / 60.0,
                0
            ) AS INTEGER)
        )
    END AS late_minutes,
    CASE
        WHEN d.first_in IS NOT NULL AND d.last_out IS NOT NULL THEN
            ROUND(GREATEST(0.0, EXTRACT(EPOCH FROM (d.last_out - d.first_in)) / 3600.0 - 1.0), 2)
        ELSE 0.0
    END AS worked_hours,
    CASE
        WHEN d.first_in IS NOT NULL AND d.last_out IS NOT NULL THEN
            ROUND(GREATEST(
                0.0,
                EXTRACT(EPOCH FROM (
                    d.last_out - (CAST(d.work_date AS TIMESTAMP) + INTERVAL (e.shift_end_hour) HOUR)
                )) / 3600.0
            ), 2)
        ELSE 0.0
    END AS ot_hours,
    CASE
        WHEN d.first_in IS NOT NULL AND d.last_out IS NOT NULL THEN 1.0
        ELSE 0.5
    END AS worked_day
FROM daily_pairs d
INNER JOIN bronze_employees e ON d.employee_id = e.employee_id
LEFT JOIN imp_flags imp ON d.employee_id = imp.employee_id AND d.work_date = imp.work_date;
