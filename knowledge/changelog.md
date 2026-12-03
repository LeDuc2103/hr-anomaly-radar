# Changelog

All notable changes to **HR Attendance & Payroll Anomaly Radar** are documented in this file (Keep a Changelog format).

## [1.1.0] - 2026-12-01
### Fixed before release (2026-12-03, audit items 3–8) — behaviour changes
- API requires a key; import rejects unreadable money/salary/month values; numeric punch state `0` is now IN.
- Expected gross includes paid holidays and approved paid leave; alert ids are stable hashes.

### Fixed before release (2026-12-03, second pass)
- Dashboard workspaces belong to one account; SQL tab can no longer read files by path.
- No checkout or simulated payment on an unconfigured deploy; no cross-plan day conversion; more tolerant order-code matching; billing write errors are no longer silent.

### Security (fixed before release, 2026-12-03)
- `confirm_sepay_payment()` is executable by `service_role` only; Supabase sign-up respects email confirmation; webhook `Apikey` scheme is case-insensitive.

### Added
- **Phase 1 — Commercial Auth, Quota & Paywall Engine (`src/billing/plans.py`, `src/billing/store.py`, `supabase/schema.sql`):**
  - 3-tier Vietnamese SaaS ladder: `Free` (`<=30 NV`, 1 real audit/mo, Top 5 alerts, 3 AI queries/mo), `Pro Early-Bird` (`299,000 VND/mo`, `<=150 NV`, full alerts, XAI, Excel export, Approved OT/Leave, 100 AI queries/mo), `Business` (`1,990,000 VND/mo`, `<=500 NV`, Webhook API).
  - Lightweight `httpx`-based Supabase Auth + PostgREST client with automatic Local DuckDB Sandbox fallback for zero-config dev testing.
  - Vietnam timezone (`Asia/Ho_Chi_Minh`, `UTC+7`) monthly quota counters enforced across Real Audits, Text-to-SQL (including Quick Questions), and GenAI Executive Brief.
- **Phase 2 — SePay VietQR & Always-On Idempotent Webhook (`src/billing/sepay.py`, `supabase/functions/sepay-webhook/index.ts`, `src/api/main.py`):**
  - Transactional Postgres RPC `confirm_sepay_payment()` (`SELECT ... FOR UPDATE` + `sepay_tx_id UNIQUE`) preventing double-credit race conditions and rejecting underpaid transfers.
  - Always-on Deno Supabase Edge Function (`sepay-webhook`) + FastAPI mirror (`POST /api/v1/webhooks/sepay`) with constant-time API key verification.
  - Interactive **Tab 6 (`💎 Pricing & VietQR`)** with dynamic SePay QR image (`https://qr.sepay.vn/img?...`) and instant backup reconciliation button (*"Tôi đã chuyển khoản — Kiểm tra ngay"*).
- **Automated Billing & Security Tests (`tests/test_billing.py`):** Verifies Auth, Free/Pro quotas, underpaid rejection, atomic activation, idempotent replay, expiry auto-downgrade, and webhook `401` enforcement.

## [1.0.0] - 2026-11-27
### Added
- **Level 1 — Self-Service Client Onboarding & Decree 13 PII Masking (`src/etl/client_onboarding.py`):** Per-tenant isolated workspaces (`data/tenants/<tenant_id>/`), 1-file 4-sheet Excel upload OR 3–4 separate CSV/XLSX uploads, downloadable Vietnamese SME Excel template, irreversible SHA-256 PII pseudonymization (*ẩn danh tên nhân viên theo Nghị định 13/2023/NĐ-CP*), and 1-click Right-to-Erasure tenant purge.
- **Level 2 — Vietnamese HRIS/Timekeeper Connectors & Approved OT/Leave Reconciliation (`src/etl/connectors.py`, `src/ml/detector.py`):** Presets for ZKTeco/Ronald Jack, Paradise HR, and MISA AMIS/VN Excel; optional `Approved_OT_Leave` sheet suppressing false-positive `phantom_ot` and `missing_punch`.
- **Level 3 — Multi-Tenant FastAPI Service & On-Prem Auto-Sync Agent (`src/api/main.py`, `src/api/sync_connector.py`):** REST endpoints for Excel audit upload, incremental webhook sync, filtered anomalies, streaming `.xlsx` audit packs, tenant purge (`DELETE`), optional `X-API-Key` auth, and Paradise HR Read-Only SQL sync query template.
- **Dashboard Multi-Tenant Switcher (`src/dashboard/app.py`):** Sidebar switcher between `Synthetic Demo` and any onboarded `Client Tenant`, plus new **Tab 0 (`🏢 Client Onboarding (L1–L3)`)**.
- **Security Hardening v2 (`src/ai/text_to_sql.py`):** Blocked DuckDB file-reader functions (`READ_PARQUET`, `READ_CSV*`, `READ_JSON*`, `GLOB`, `LOAD`, `INSTALL`, `SET`) inside `validate_read_only_sql()`.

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
