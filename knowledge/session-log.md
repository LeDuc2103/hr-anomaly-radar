# Session Log

> Append newest entries at the top. Never record API keys, secrets, or real employee PII.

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
