# Session Log

> Append newest entries at the top. Never record API keys, secrets, or real employee PII.

---

## 2026-12-03 — Audit Fixes 3–8 (API Auth, Import Parsing, Paid Days Off, Stable Alerts)
- **Focus / Roles:** `05-backend-api-engineer`, `02-data-engineer`, `04-vn-payroll-expert`, `03-ml-xai-engineer`
- **What Was Done:**
  - API closed (`503`) without `RADAR_API_KEY`; per-tenant keys = HMAC(admin key, tenant); `/health` no longer lists tenants.
  - Shared parsers in `connectors.py` (also used by `schema_drift.py`): IDs, dates, months, money, punch codes (`0`=IN).
  - Paid holidays + approved paid leave added to expected gross; demo generator, Excel template and tests updated.
  - `alert_id` derived from employee/date/type; detector sorts rows before IsolationForest.
- **Problems & Fixes:**
  - *Problem:* fuzzy column matching ran before later exact names, silently stealing salary/gross columns → *Fix:* exact/alias pass first.
  - *Problem:* unstable DuckDB row order made phantom-OT recall vary 0.87–0.99 on identical data → *Fix:* sort before fitting.
- **Open Items:** Confirm with a real export that device state `0` means check-in, and with a payroll expert the paid-leave rules. Verdicts saved under old `ALT-00001` ids no longer match. Excel template still pays less OT than the engine expects for the 03/09 holiday.
- **Next Recommended Step:** Audit items 9, 11, 13+.

---

## 2026-12-03 — Billing Safety, Tenant Ownership & SQL File Access (`/ponytail-review` items 1–4, 6)
- **Focus / Roles:** `09-devops-security-engineer`, `05-backend-api-engineer`, `08-qa-test-engineer`
- **What Was Done:**
  - Checkout shows only when Supabase (incl. service key) + `SEPAY_ACCOUNT_NO` are set; simulated payment needs `BILLING_SANDBOX=1`.
  - Paid days are never converted between plans: different active plan → `create_order` refuses, confirmation returns `plan_conflict` for manual handling.
  - Order code matches `HRR` + 10 hex even when glued to other memo text; unmatched, repeat and conflicting payments are noted in `webhook_logs`.
  - Missing service key disables accounts with a clear message; usage read/write errors now raise.
  - Dashboard tenant folders are prefixed per account (`owner_prefix`); guests see Demo only. `run_safe_sql` loads tables then sets `enable_external_access=false`.
- **Verification:** `pytest -q` 15/15; Streamlit `AppTest` for ownership, checkout visibility and missing key. SQL RPC and Edge Function **not run** (need a real Supabase project).
- **Open Items:** Tenants created before this change (or via the API) are no longer listed in the dashboard. FastAPI still has no per-tenant auth.
- **Next Recommended Step:** Remaining audit items (API auth, import parsing, payroll rules), then live Supabase test before pushing.

---

## 2026-12-03 — `v1.1` Review Fixes + Payment RPC Security Fix
- **Focus / Roles:** `09-devops-security-engineer`, `05-backend-api-engineer`, `08-qa-test-engineer`
- **What Was Done:**
  - Revoked `EXECUTE` on `confirm_sepay_payment()` from `public`/`anon`/`authenticated` — *Why:* `security definer` + default grants let anyone with the anon key self-activate a paid plan.
  - Case-insensitive `Apikey` webhook header; Supabase `sign_up()` without `access_token` now asks for email confirmation; AI quota logic merged into `_try_consume_ai_quota()`; `.streamlit/secrets.toml` gitignored.
- **Verification:** `pytest -v` 8/8; Streamlit `AppTest` confirms the 4th guest AI use is blocked. The SQL grants are **not yet verified** on a real Supabase project.
- **Open Risks:** Without Supabase secrets the app runs Local Sandbox billing (anyone can simulate a payment); without `SUPABASE_SERVICE_ROLE_KEY` usage writes can fail silently.
- **Next Recommended Step:** Founder confirms push of `v1.1`, then live Supabase/SePay setup and Phase 3 (bilingual UI + landing page).

---

## 2026-12-03 — Created `TodoAndPlan/` Central Progress & Plan Tracker
- **Focus / Roles:** `10-technical-writer`, `01-product-strategist`
- **What Was Done:**
  - Created `TodoAndPlan/` with 3 concise tracker documents:
    - `TodoAndPlan/01_DONE_MD_INVENTORY.md` — full catalog of all 40 completed `.md` files with exact git status (`Committed` vs `Uncommitted v1.1`).
    - `TodoAndPlan/02_IN_PROGRESS_AND_TODO.md` — exact unfinished checklist (3 `/ponytail-review` fixes, uncommitted `v1.1` push, live Supabase/SePay setup, Phase 3 Bilingual UI + Landing Page, Phase 4 `chodev.pro` launch).
    - `TodoAndPlan/03_MASTER_PLAN_SUMMARY.md` — end-to-end roadmap (`v0.1` → `v2.0`) and locked `chodev.pro` commercial plan.
  - Linked `TodoAndPlan/` from `knowledge/INDEX.md`.
- **Next Recommended Step:** Fix the 3 `/ponytail-review` findings in `src/api/main.py`, `src/billing/store.py`, and `src/dashboard/app.py`, re-run `pytest -v`, and push `v1.1` to GitHub.

---

## 2026-12-01 — `v1.1` Commercial Billing Phase 1 & Phase 2 (Supabase Auth, Paywall & SePay VietQR)
- **Focus / Roles:** `05-backend-api-engineer`, `06-frontend-dashboard-engineer`, `08-qa-test-engineer`, `09-devops-security-engineer`
- **What Was Done:**
  - Authored `supabase/schema.sql` (4 tables + RLS + `handle_new_user()` trigger + atomic transactional `confirm_sepay_payment()` RPC with `FOR UPDATE` locking and `sepay_tx_id UNIQUE` idempotency).
  - Authored always-on Deno Edge Function `supabase/functions/sepay-webhook/index.ts` and FastAPI mirror `POST /api/v1/webhooks/sepay` with constant-time `SEPAY_WEBHOOK_TOKEN` verification.
  - Built `src/billing/plans.py`, `src/billing/store.py` (Supabase REST via existing `httpx` + Local DuckDB Sandbox fallback, Vietnam `UTC+7` monthly quota periods), and `src/billing/sepay.py` (dynamic VietQR generator + SePay API backup reconciliation).
  - Wired Account panel, Paywall gates (30 NV cap, 1 real audit/mo, Top 5 alerts, locked Excel export, 3 AI queries/mo across all AI buttons), and **Tab 6 (`💎 Pricing & VietQR`)** into `src/dashboard/app.py`.
  - Ran `/ponytail-review` self-review: caught and fixed an un-gated AI quota bypass on Tab 2 Executive Brief and Tab 3 Quick Questions before finalizing; added `tests/test_billing.py` and `knowledge/adrs/ADR-004-supabase-sepay-billing.md`.
- **Decisions & Rationale:**
  - Used `httpx` directly against Supabase REST instead of `supabase-py` — *Why:* Zero extra transitive dependencies, zero Python 3.15 wheel risk, and simpler mocking.
  - Used PostgreSQL `FOR UPDATE` + `sepay_tx_id UNIQUE` inside a single RPC — *Why:* Eliminates concurrent webhook + "Check Payment Now" double-credit race conditions.
- **Verification:** `pytest -v` (7/7 tests passed: 5 pipeline/API/VN-payroll tests + 2 billing/idempotency/webhook security tests).
- **Next Recommended Step:** Execute **Phase 3 of `business/chodev-launch-plan.md`** — build `src/i18n.py` (Vietnamese default + EN toggle) and the fast static Landing Page (`landing/index.html`) for Vercel/Cloudflare Pages before launching on `chodev.pro`.

---

## 2026-12-01 — Commercial Launch Master Plan for `chodev.pro` (`/grill-me`)
- **Focus / Roles:** `01-product-strategist`, `05-backend-api-engineer`, `09-devops-security-engineer`
- **What Was Done:**
  - Researched `chodev.pro` (Vietnam indie maker / Product Hunt + Co-Builder platform) and ran a 6-branch `/grill-me` design interview to lock the full monetization & zero-cost cloud launch plan in `business/chodev-launch-plan.md`.
- **Decisions & Rationale:**
  - **Model:** Freemium SaaS Web App with **Quota + Value-Export Paywall** (Free: `<=30 NV`, 1 real audit/mo, Top 5 alerts, 3 AI queries; Pro Early-Bird `299k/mo`: `<=150 NV`, full queue, XAI, Excel Audit Pack, Approved OT/Leave; Business `1.99M/mo`: `<=500 NV` + Webhook API).
  - **0đ/mo Commercial Architecture:** Static Landing Page (Vercel/Cloudflare Pages) + Streamlit Cloud (Bilingual VI default / EN toggle) + **Supabase** (Auth + Postgres + **Edge Function** for always-on SePay VietQR webhook with idempotent `sepay_tx_id`) + instant "Check Payment Now" self-reconciliation button. — *Why:* Eliminates Render cold-start webhook drops without paying monthly VPS rent at MVP stage.
- **Next Recommended Step:** Start **Phase 1 of `chodev-launch-plan.md`** — integrate Supabase Auth + Entitlements + Paywall Gate (`src/billing/supabase_client.py`) and SePay VietQR checkout (`src/billing/sepay.py`).

---

## 2026-11-27 — `v1.0` All 3 Levels of Real Client Ingestion (L1 Onboarding, L2 VN Connectors, L3 Multi-Tenant FastAPI)
- **Focus / Roles:** `02-data-engineer`, `03-ml-xai-engineer`, `05-backend-api-engineer`, `06-frontend-dashboard-engineer`, `09-devops-security-engineer`, `08-qa-test-engineer`
- **What Was Done:**
  - **Level 1 (`src/etl/client_onboarding.py`):** Built isolated per-tenant workspaces (`data/tenants/<tenant_id>/`), 1-file 4-sheet Excel upload & 3–4 separate CSV/XLSX upload, downloadable Vietnamese SME Excel template, Vietnam Decree 13/2023 PII pseudonymization (`MASKED_XXXXXX`), and Right-to-Erasure tenant purge.
  - **Level 2 (`src/etl/connectors.py`, `src/ml/detector.py`):** Built Vietnamese HRIS/timekeeper column mappers (ZKTeco/Ronald Jack, Paradise HR, MISA AMIS/VN Excel) and integrated optional `Approved_OT_Leave` false-positive suppression for `phantom_ot` and `missing_punch`.
  - **Level 3 (`src/api/main.py`, `src/api/sync_connector.py`):** Built Multi-Tenant FastAPI REST service (Excel upload, incremental webhook sync, filtered anomaly query, streaming `.xlsx` download, Decree 13 `DELETE` purge, optional `X-API-Key`) and on-prem Paradise HR Read-Only SQL sync agent.
  - **UI & Security (`src/dashboard/app.py`, `src/ai/text_to_sql.py`):** Added 6th tab (`🏢 Client Onboarding (L1–L3)`), Sidebar Workspace Switcher (`Demo` vs `Client Tenant`) scoped across all 6 tabs, and SQL Guardrail v2 blocking `READ_PARQUET`/`READ_CSV*`/`READ_JSON*`/`GLOB`/`LOAD`/`INSTALL`/`SET`.
- **Decisions & Rationale:**
  - Per-tenant DuckDB + Parquet folders under `data/tenants/<tid>/` (gitignored) — *Why:* Gives hard filesystem isolation and instant 1-command Decree 13 erasure without needing a managed database server during SME pilots.
- **Verification:** `pytest -v` (5/5 tests passed, including full L1/L2 Decree 13 + Approved OT suppression test, full L3 FastAPI TestClient lifecycle test, VN Labor Code boundary math test, and SQL Guardrail v2 tests).
- **Next Recommended Step:** Push `v1.0` to GitHub/Streamlit Cloud, then build `v1.1` Vietnamese/English UI toggle (`P1-4`) and Docker Compose bundle (`P1-5`) for on-prem factory pilots.

---

## 2026-11-27 — `v0.3` Vietnam Labor Code 2019 Payroll Compliance Engine
- **Focus / Roles:** `04-vn-payroll-expert`, `02-data-engineer`, `03-ml-xai-engineer`, `06-frontend-dashboard-engineer`, `07-genai-text2sql-engineer`, `08-qa-test-engineer`
- **What Was Done:**
  - Implemented multi-shift attendance & payroll engine (`ADMIN`, `DAY_SHIFT`, overnight `NIGHT_SHIFT` 22:00–06:00) with parameterized `standard_work_days` (*công chuẩn* 22/26) and 2026 Vietnam statutory holidays (`vn_holidays.parquet`).
  - Implemented overnight shift midnight pairing in `sql/01_silver_clean.sql` (morning `OUT < 14:00` attributed to `shift_date = D - 1`) and exact Labor Code Art. 98 math (`150%` weekday, `200%` Sunday, `300%` holiday, `+30%` night shift, `+20%` night-OT stacking) in `sql/02_gold_mart.sql`.
  - Added 3 new Vietnamese payroll anomaly scenarios in `src/ml/detector.py` (8 scenarios total): `ot_multiplier_error`, `night_shift_leakage`, and `legal_ot_cap_breach` (>40h/month per Art. 107), plus updated XAI attribution weights.
  - Added ZKTeco / Ronald Jack / Paradise HR Vietnamese column aliases & `dd/MM/yyyy` + `Vào/Ra` normalization in `src/etl/schema_drift.py`.
  - Added VN Labor Code OT & Night-Shift breakdown chart (Tab 1), ZKTeco VN sample CSV download (Tab 4), auto-upgrade check in `load_marts()`, and updated Text-to-SQL schema & sample queries.
  - Added exact boundary math test `test_vn_labor_code_payroll_rules` in `tests/test_pipeline.py`.
- **Decisions & Rationale:**
  - Scoped `phantom_ot` detection to `day_type = 'WEEKDAY'` only — *Why:* Prevents false positives on legitimate 8-hour Sunday (`200%`) and Public Holiday (`300%`) OT shifts.
  - Decomposed monthly payroll variance into 3 orthogonal buckets (`ot_multiplier_error`, `night_shift_leakage`, and residual `payroll_mismatch`) — *Why:* Gives C&B auditors actionable root-cause separation instead of a single generic mismatch flag.
- **Verification:** `python -m src.run_all` (137,846 raw logs, 99.02% clean rate, 1,786 alerts across 8 scenarios; Precision 1.0000 across all 8, Recall 0.9918–1.0000) & `pytest -v` (3/3 passed in 6.94s).
- **Next Recommended Step:** Start **`v1.0` Pilot Ready** — implement **P1-1 PII Pseudonymization Gate (Decree 13/2023/NĐ-CP)** and **P1-3 SQL Guardrail Hardening v2** (blocking DuckDB `read_csv*`/`read_parquet` inside user SQL).

---

## 2026-11-27 — Startup Operating System, Specialist Team, Skills & Knowledge Base
- **Focus / Roles:** `01-product-strategist`, `04-vn-payroll-expert`, `10-technical-writer`
- **What Was Done:**
  - Created root `AGENTS.md` and `CLAUDE.md` as the unified operating manual for Antigravity and Claude Code.
  - Defined 10 specialist sub-agents in `.agents/agents/` (`01` through `10`) with clear ownership, inputs, outputs, and handoffs.
  - Created 8 recurring workflow skills in `.agents/skills/` (`add-anomaly-scenario`, `add-data-source`, `benchmark-ml-model`, `harden-text-to-sql`, `validate-vn-payroll-rules`, `write-feature-spec`, `release-and-deploy`, `session-handoff`).
  - Established `.agents/rules/knowledge-sync.md` enforcing start-of-session context loading and end-of-task write-back.
  - Populated persistent `knowledge/` living docs (`INDEX.md`, `architecture.md`, `data-dictionary.md`, `domain-glossary.md`, `coding-conventions.md`, `changelog.md`, `roadmap-backlog.md`, `adrs/ADR-000..003`).
  - Populated `business/` startup strategy layer (`icp-and-value-prop.md`, `pricing-models.md`, `competitor-analysis.md`, `mvp-milestones.md`, `go-to-market.md`).
- **Decisions & Rationale:**
  - Single-source-of-truth root (`AGENTS.md` imported by `CLAUDE.md`) — *Why:* Keeps maintenance effortless for a 1–2 person startup while supporting both Antigravity and Claude Code.
  - English documentation with Vietnamese HR terms in parentheses — *Why:* Globally readable for investors/engineering hires while preserving exact legal precision for Vietnamese C&B teams.
- **Verification:** `pytest -v` re-verified green (no runtime regressions).
- **Next Recommended Step:** Implement **P0 Vietnamese Payroll Rules Engine** (`v0.3`) — add day-type classification (weekday 150% / Sunday 200% / public holiday 300%), night-shift window (`22:00–06:00`, `+30%`), night-OT bonus (`+20%`), and overnight shift (*ca qua đêm*) pairing in `sql/01_silver_clean.sql` & `src/generator/make_data.py`.

---

## 2026-11-27 — Interactive v0.2 Upgrade & Live Streamlit Cloud Hardening (`79e1ce6` → `759d31d`)
- **Focus / Roles:** `02-data-engineer`, `03-ml-xai-engineer`, `06-frontend-dashboard-engineer`, `07-genai-text2sql-engineer`
- **What Was Done:**
  - Upgraded from static 3-tab demo to an interactive 5-tab application deployed live at `https://hr-anomaly-radar-bbfjh5f28uso3szpceepws.streamlit.app/`.
  - Added Incremental Watermark ingestion (`etl_watermarks`), Schema Drift auto-mapper (`src/etl/schema_drift.py`), SCD Type 2 employee simulator (`dim_employee_scd2`), and pipeline latency observability (`etl_run_history`).
  - Added Explainable AI (XAI) risk attribution, persistent HR Auditor Verdicts (`audit_decisions`), What-If policy simulator, 3-month OT cost forecast, and styled 5-sheet Excel Audit Pack export (`src/export/excel_report.py`).
  - Added bilingual Agentic Text-to-SQL with strict read-only SQL Guardrail, 1-shot DuckDB self-correction, dynamic live Gemini model discovery, and 6 Senior-grade multi-table JOIN/CTE/Window Function templates.
- **Decisions & Rationale:**
  - Prioritize free-tier Flash models in `list_available_gemini_models()` and auto-retry past both `404` and `429` — *Why:* Retired models (`gemini-2.0-flash`, `gemini-2.5-*`) returned `404` for new keys, and flagship `gemini-4-neon` returned `429 RESOURCE_EXHAUSTED` on Google AI Studio Free Tier.
  - Explicitly document `dim_employee_scd2.is_current = TRUE` in Text-to-SQL schema prompt — *Why:* Prevents fan-out row duplication when joining SCD2 employee dimensions to fact tables.
- **Problems & Fixes:**
  - *Problem:* `raw_payroll` generated 3,478 rows instead of 3,000 for 500×6 months → *Fix:* Anchored `start_dt` to the 1st of the start calendar month (`make_data.py`).
  - *Problem:* Streamlit Cloud hot-reloaded `app.py` while keeping stale cached `src.ai.text_to_sql` in `sys.modules` (`TypeError`) → *Fix:* Full **Reboot app** on Streamlit Cloud when function signatures change.
  - *Problem:* `gemini-2.5-flash`/`pro` returned `404`; `gemini-4-neon` returned `429` → *Fix:* Numeric version discovery + automatic `404`/`429` failover to free-tier Flash models (`759d31d`).
- **Verification:** `python -m src.run_all` (126,528 raw logs, 99.01% clean rate, 1,644 alerts, Precision 1.00 / Recall 0.992–1.000) & `pytest -v` (2/2 passed in 5.6s).
- **Next Recommended Step:** Build startup operating structure (`AGENTS.md`, `.agents/`, `knowledge/`, `business/`) and transition to Vietnamese Labor Code payroll rules.
