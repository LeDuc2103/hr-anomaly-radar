# Session Log

> Append newest entries at the top. Never record API keys, secrets, or real employee PII.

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
