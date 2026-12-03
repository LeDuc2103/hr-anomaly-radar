# Data Dictionary & Schema

> Canonical reference for `02-data-engineer`, `03-ml-xai-engineer`, and `07-genai-text2sql-engineer`. Keep synchronized with `sql/` and `src/ai/text_to_sql.py`.

---

## 1. Bronze Layer (`data/bronze/*.parquet` — Raw Landed Data)

| Table / File | Grain | Key Columns | Notes |
|---|---|---|---|
| `employees.parquet` (`bronze_employees`) | 1 row / `employee_id` | `employee_id`, `full_name`, `department`, `home_site`, `shift_code`, `standard_work_days`, `base_salary_vnd`, `hourly_rate_vnd`, `shift_start_hour`, `shift_end_hour`, `break_hours` | `shift_code` in (`ADMIN`, `DAY_SHIFT`, `NIGHT_SHIFT`); `standard_work_days` (*công chuẩn*) = `22` or `26`; `hourly_rate_vnd = base_salary_vnd / (standard_work_days * 8)` |
| `vn_holidays.parquet` (`bronze_vn_holidays`) | 1 row / `holiday_date` | `holiday_date`, `holiday_name` | Vietnam statutory public holidays 2026 (drives `day_type = 'HOLIDAY'` and `300%` OT multiplier) |
| `raw_attendance_logs.parquet` (`bronze_attendance_logs`) | 1 row / `log_id` | `log_id`, `employee_id`, `punch_time`, `punch_type`, `site`, `device_id` | Raw punch stream including overnight shifts (`22:00→06:00`), Sunday/holiday OT, ~1.5% double-punches, ~0.25% malformed rows |
| `raw_payroll.parquet` (`bronze_payroll`) | 1 row / `(employee_id, year_month)` | `employee_id`, `year_month`, `reported_work_days`, `reported_ot_hours`, `paid_night_allowance_vnd`, `paid_ot_pay_vnd`, `paid_gross_vnd` | Monthly payroll payouts used for Labor Code 2019 reconciliation |
| `ground_truth_anomalies.parquet` | 1 row / injected anomaly | `employee_id`, `work_date`, `year_month`, `anomaly_type` | Benchmark labels across 8 anomaly scenarios |

---

## 2. Silver Layer (`sql/01_silver_clean.sql` & `data/silver/*.parquet`)

| Table | Grain | Key Columns | Transformation Logic |
|---|---|---|---|
| `silver_quarantine_logs` | 1 row / rejected `log_id` | Raw log cols + `reject_reason` | Captures `NULL_EMPLOYEE_ID`, `NULL_PUNCH_TIME`, `INVALID_PUNCH_TYPE`, `UNKNOWN_EMPLOYEE` |
| `silver_dedup_logs` | 1 row / valid `log_id` | Raw log cols + `work_date`, `is_duplicate` | `LAG(punch_time)` over `(employee_id, punch_type, site)`: `<= 60s` flagged `is_duplicate = TRUE`; overnight `NIGHT_SHIFT` morning `OUT` (`<14:00`) attributed to `work_date = D - 1` |
| `silver_impossible_punches` | 1 row / cross-site conflict | `employee_id`, `work_date`, `prev_site`, `curr_site`, `prev_time`, `curr_time`, `gap_minutes` | Distinct `site <> prev_site` within `<= 15 min (900s)` |
| `silver_daily_attendance` | 1 row / `(employee_id, work_date)` | `shift_code`, `standard_work_days`, `day_type`, `ot_multiplier`, `first_in`, `last_out`, `late_minutes`, `worked_hours`, `ot_hours`, `day_ot_hours`, `night_regular_hours`, `night_ot_hours`, `worked_day`, `calc_daily_night_allow_vnd`, `calc_daily_ot_pay_vnd` | Pairs `MIN(IN)` / `MAX(OUT)` by shift date; applies VN Labor Code 2019 (`150%`/`200%`/`300%` OT, `22:00–06:00` `+30%` night allowance, `+20%` night-OT stack) |

---

## 3. Gold Layer (`sql/02_gold_mart.sql` & `data/gold/*.parquet`)

| Table / View | Grain | Key Columns | Purpose |
|---|---|---|---|
| `gold_daily_kpi` | 1 row / `(employee_id, work_date)` | All `silver_daily_attendance` cols + `emp_avg_ot`, `emp_std_ot`, `emp_avg_late`, `emp_severe_late_days`, `ot_zscore` | Personal weekday OT/lateness baseline & ML input features |
| `gold_monthly_payroll_audit` | 1 row / `(employee_id, year_month)` | `shift_code`, `standard_work_days`, `calc_work_days`, `calc_ot_hours`, `weekday_ot_150_hours`, `sunday_ot_200_hours`, `holiday_ot_300_hours`, `calc_night_regular_hours`, `calc_night_ot_hours`, `calc_expected_night_allow_vnd`, `paid_night_allowance_vnd`, `calc_expected_ot_pay_vnd`, `paid_ot_pay_vnd`, `ot_pay_variance_vnd`, `night_allowance_variance_vnd`, `payroll_variance_vnd`, `payroll_variance_pct` | Full VN Labor Code attendance-to-payroll financial reconciliation |
| `gold_anomalies` | 1 row / `alert_id` | `alert_id`, `employee_id`, `full_name`, `department`, `home_site`, `work_date`, `year_month`, `anomaly_type`, `severity`, `risk_score`, `ml_score`, `impact_vnd`, `evidence` | Unified ML + rule alerts sorted by `risk_score DESC` |
| `gold_model_metrics` | 1 row / `anomaly_type` | `true_positives`, `false_positives`, `false_negatives`, `precision`, `recall`, `f1_score` | Automated ML evaluation vs. synthetic ground truth |
| `gold_data_quality_summary` | 1 row / pipeline run | `total_raw_logs`, `quarantined_rows`, `duplicate_rows_removed`, `clean_valid_logs`, `clean_rate_pct`, `total_daily_records`, `total_payroll_records` | Pipeline health KPIs |
| `dim_employee_scd2` | 1 row / `(employee_id, version_num)` | `employee_id`, `full_name`, `department`, `home_site`, `base_salary_vnd`, `hourly_rate_vnd`, `effective_from`, `effective_to`, `is_current`, `version_num`, `change_reason` | SCD Type 2 history (**always filter `is_current = TRUE`** for point-in-time current joins) |

---

## 4. Operational Metadata Tables (`data/hr_radar.duckdb`)

| Table | Primary Key | Key Columns | Purpose |
|---|---|---|---|
| `etl_watermarks` | `pipeline_name` | `last_log_id`, `last_punch_time`, `updated_at` | Controls incremental CSV ingestion cutoff |
| `etl_run_history` | `run_id` | `run_mode` (`FULL_REFRESH`/`INCREMENTAL`), `bronze_ms`, `silver_ms`, `gold_ms`, `total_ms`, `rows_ingested`, `clean_rate_pct`, `status` | Pipeline SLA & latency observability |
| `audit_decisions` | `alert_id` | `decision` (`Confirmed Fraud`/`False Positive`/`Under Review`), `auditor_note`, `updated_at` | Persistent HR auditor feedback loop |

---

## 5. Commercial Billing Tables (Supabase Postgres — `supabase/schema.sql`)

| Table | Primary Key | Key Columns | Purpose |
|---|---|---|---|
| `public.user_profiles` | `user_id` (`auth.users`) | `email`, `plan` (`free`/`pro`/`business`), `plan_expires_at` | Active subscription tier & expiry (auto-downgrades past `plan_expires_at`) |
| `public.payment_orders` | `order_code` (`HRR...`) | `user_id`, `target_plan`, `amount_vnd`, `status`, `sepay_tx_id` (`UNIQUE`), `paid_at` | VietQR checkout orders with strict idempotency key `sepay_tx_id` |
| `public.usage_events` | `id` | `user_id`, `event_type` (`real_audit`/`ai_query`), `year_month` (`UTC+7`), `created_at` | Monthly Vietnam-timezone quota ledger |
| `public.webhook_logs` | `id` | `provider`, `provider_tx_id` (`UNIQUE`), `payload`, `processed`, `note` | Raw SePay webhook audit trail |

---

## 6. Canonical Join Keys (Critical for SQL & Text-to-SQL)
- **Current employee attributes:** `INNER JOIN dim_employee_scd2 s ON f.employee_id = s.employee_id AND s.is_current = TRUE`
- **Attendance ↔ Payroll:** `(employee_id, year_month)`
- **Anomalies ↔ Daily KPI:** `(employee_id, work_date)`
- **Anomalies ↔ Auditor Verdicts:** `alert_id`

## Changes 2026-12-03
- `bronze_approved_leave(employee_id, work_date, leave_type)`: loaded from `approved_ot_leave.parquet` (empty if absent).
- `gold_monthly_payroll_audit.paid_off_days`: paid holidays + approved paid leave not already counted in `calc_work_days`; included in `calc_expected_gross_vnd`.
- `alert_id`: `ALT-` + 12 hex chars of SHA-256(`employee_id|work_date|anomaly_type`), stable across re-runs.
- Import rules: numeric punch state `0`=IN, `1`=OUT; dates ISO or day-first; payroll month `YYYY-MM` or `MM/YYYY`; base salary and gross pay are required.
