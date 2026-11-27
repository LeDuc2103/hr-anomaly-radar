# Changelog

All notable changes to **HR Attendance & Payroll Anomaly Radar** are documented in this file (Keep a Changelog format).

## [0.3.0] - 2026-11-27
### Added
- **Vietnam Labor Code 2019 Payroll Engine:** `ADMIN`, `DAY_SHIFT`, and overnight `NIGHT_SHIFT` (`22:00–06:00` crossing midnight) shift pairing in DuckDB SQL; statutory 2026 holiday calendar (`vn_holidays.parquet`); `150%` weekday / `200%` Sunday / `300%` holiday OT multipliers; `+30%` night-shift allowance; `+20%` night-OT stacking; parameterized `standard_work_days` (*công chuẩn* 22/26).
- **3 New VN Payroll Anomaly Scenarios (8 total):** `ot_multiplier_error` (*sai hệ số tăng ca*), `night_shift_leakage` (*khai khống phụ cấp ca đêm +30%*), and `legal_ot_cap_breach` (*vượt trần tăng ca >40h/tháng — Điều 107 BLLĐ*).
- **Vietnamese Timekeeper Schema Drift Preset:** ZKTeco / Ronald Jack / Paradise HR column aliases (`Ma_NV`, `Ngay_Gio`, `Vao_Ra`, `Chi_Nhanh`, `May_Cham_Cong`), `dd/MM/yyyy` date parsing, and `C/In`/`C/Out`/`Vào`/`Ra` normalization.
- **Dashboard & Text-to-SQL:** Added Vietnam Labor Code OT & Night-Shift breakdown chart in Tab 1, ZKTeco VN sample CSV download in Tab 4, and updated Text-to-SQL views/templates.
- **Boundary Unit Tests:** Added `test_vn_labor_code_payroll_rules` verifying exact VND math across all day types and overnight shifts.

## [0.2.5] - 2026-11-27
### Added
- Startup Agent Operating System: `AGENTS.md`, `CLAUDE.md`, `.agents/rules/knowledge-sync.md`.
- 10 specialist sub-agent definitions in `.agents/agents/`.
- 8 recurring workflow skills in `.agents/skills/`.
- Persistent `knowledge/` base (`INDEX.md`, `session-log.md`, `architecture.md`, `data-dictionary.md`, `domain-glossary.md`, `coding-conventions.md`, `roadmap-backlog.md`, and `adrs/ADR-000..003`).
- Startup strategy layer in `business/` (`icp-and-value-prop.md`, `pricing-models.md`, `competitor-analysis.md`, `mvp-milestones.md`, `go-to-market.md`).

## [0.2.1] - 2026-11-27
### Added
- Dynamic live Gemini model discovery (`list_available_gemini_models`) sorting newest versions first and preferring free-tier Flash models.
- Automatic `404` and `429 RESOURCE_EXHAUSTED` failover across available Gemini models.
- 6 Senior-grade Multi-Table JOIN / CTE / Window Function (`DENSE_RANK`, `LAG`) Text-to-SQL questions & templates with explicit join keys and `is_current = TRUE` SCD2 rules.
- Live Demo badge in `README.md` linked to Streamlit Community Cloud.

## [0.2.0] - 2026-11-27
### Added
- 5-tab interactive Streamlit dashboard (`Overview & What-If`, `Anomaly XAI & Audit`, `AI Text-to-SQL`, `DE Lab`, `Pipeline Observability`).
- Incremental watermark ingestion (`etl_watermarks`), Schema Drift auto-mapper (`src/etl/schema_drift.py`), SCD Type 2 employee simulator (`dim_employee_scd2`), and ETL latency tracking (`etl_run_history`).
- Explainable AI (XAI) risk factor attribution, persistent HR Auditor Verdicts (`audit_decisions`), What-If policy savings simulator, and 3-month OT cost forecast.
- Bilingual Agentic Text-to-SQL with strict read-only SQL Guardrail (`validate_read_only_sql`) and 1-shot DuckDB self-correction.
- Styled 5-sheet Excel Audit Pack export (`src/export/excel_report.py`).

## [0.1.0] - 2026-11-27
### Added
- Initial MVP: synthetic HR/payroll generator (`500 employees × 6 months`), DuckDB Medallion ETL (`Bronze → Silver → Gold`), hybrid Isolation Forest + rules detector for 5 anomaly scenarios, Gemini Executive Brief with fallback, 3-tab Streamlit dashboard, and `pytest` + GitHub Actions CI.
