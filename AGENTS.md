# AGENTS.md — HR Attendance & Payroll Anomaly Radar Operating System

Canonical workspace instructions for all AI agents (Antigravity loads natively; Claude Code imports via `CLAUDE.md`).

---

## 1. Mission & Product Direction

**HR Attendance & Payroll Anomaly Radar** is evolving from a portfolio demo into a startup-grade **HR & Payroll Integrity Platform** tailored for Vietnamese SMEs (*doanh nghiệp vừa và nhỏ*) and HR/payroll teams (*phòng Nhân sự / C&B*).

- **Current Core Stack:** Python 3.11+, DuckDB, Parquet, scikit-learn (Isolation Forest), Streamlit, Plotly, openpyxl, Google Gemini (`google-genai`).
- **Domain Grounding:** Real Vietnamese payroll compliance under the Labor Code 2019 (*Bộ luật Lao động 2019*) and enterprise HRIS practices (Paradise HR background): OT multipliers (`150%` weekday / `200%` weekly rest / `300%` public holiday), night-shift allowance (*phụ cấp ca đêm* `+30%` for `22:00–06:00`), night-OT stack (`+20%`), split/overnight shifts (*ca gãy / ca qua đêm*), and standard working days (*công chuẩn*).
- **Documentation Language:** Write all engineering, knowledge, and business documentation in **English**, keeping Vietnamese HR/payroll domain terms alongside in parentheses.

---

## 2. Session Continuity Protocol (Mandatory)

Follow [.agents/rules/knowledge-sync.md](.agents/rules/knowledge-sync.md) on **every** task:

1. **Start of Session (Resume First):** Read `knowledge/INDEX.md`, the latest 3 entries in `knowledge/session-log.md`, and `knowledge/roadmap-backlog.md` before designing or editing code.
2. **During Work:** Pick the primary Specialist Sub-Agent (`.agents/agents/`) and Workflow Skill (`.agents/skills/`) matching the task. Never invent schema or Vietnamese labor rules—verify against `knowledge/data-dictionary.md` and `knowledge/domain-glossary.md`.
3. **End of Task (Mandatory Write-Back):** Update `knowledge/session-log.md` (and `changelog.md`, `data-dictionary.md`, `roadmap-backlog.md`, or `knowledge/adrs/` if relevant) before declaring a task done.

---

## 3. Specialist Sub-Agent Roster (`.agents/agents/`)

Keep work lean for a 1–2 person team: select **one primary owner** per task and hand off cleanly across interfaces.

| ID | Role | Primary Ownership | Spec |
|---|---|---|---|
| `01` | Product Manager / Startup Strategist | `business/*`, `knowledge/roadmap-backlog.md` | [01-product-strategist.md](.agents/agents/01-product-strategist.md) |
| `02` | Data Engineer | `sql/*`, `src/etl/*`, `src/generator/*`, `knowledge/data-dictionary.md` | [02-data-engineer.md](.agents/agents/02-data-engineer.md) |
| `03` | ML / XAI Engineer | `src/ml/*` | [03-ml-xai-engineer.md](.agents/agents/03-ml-xai-engineer.md) |
| `04` | Vietnamese HR / Payroll Domain Expert | `knowledge/domain-glossary.md`, labor-law rule specs | [04-vn-payroll-expert.md](.agents/agents/04-vn-payroll-expert.md) |
| `05` | Backend / API Engineer | `src/api/*` (planned), multi-tenant architecture & ADRs | [05-backend-api-engineer.md](.agents/agents/05-backend-api-engineer.md) |
| `06` | Frontend / Dashboard Engineer | `src/dashboard/*`, `.streamlit/*`, `src/export/*` | [06-frontend-dashboard-engineer.md](.agents/agents/06-frontend-dashboard-engineer.md) |
| `07` | GenAI / Text-to-SQL Engineer | `src/ai/*` | [07-genai-text2sql-engineer.md](.agents/agents/07-genai-text2sql-engineer.md) |
| `08` | QA / Test Engineer | `tests/*`, `.github/workflows/ci.yml` | [08-qa-test-engineer.md](.agents/agents/08-qa-test-engineer.md) |
| `09` | DevOps / Security Engineer | Deployment, secrets, SQL Guardrail, PII / Decree 13 | [09-devops-security-engineer.md](.agents/agents/09-devops-security-engineer.md) |
| `10` | Technical Writer / Documentation | `README.md`, `knowledge/*`, `docs/*` | [10-technical-writer.md](.agents/agents/10-technical-writer.md) |

---

## 4. Project-Specific Skills (`.agents/skills/`)

| Skill | Use When | Path |
|---|---|---|
| `add-anomaly-scenario` | Adding a new HR/payroll fraud or error detection scenario | [SKILL.md](.agents/skills/add-anomaly-scenario/SKILL.md) |
| `add-data-source` | Adding a new timekeeper/HRIS connector or Schema Drift alias | [SKILL.md](.agents/skills/add-data-source/SKILL.md) |
| `benchmark-ml-model` | Tuning Isolation Forest/rules and verifying Precision/Recall/F1 | [SKILL.md](.agents/skills/benchmark-ml-model/SKILL.md) |
| `harden-text-to-sql` | Updating Text-to-SQL schema, JOIN prompts, or SQL Guardrail | [SKILL.md](.agents/skills/harden-text-to-sql/SKILL.md) |
| `validate-vn-payroll-rules` | Verifying OT 150%/200%/300%, night shift (+30%), and shift logic | [SKILL.md](.agents/skills/validate-vn-payroll-rules/SKILL.md) |
| `write-feature-spec` | Scoping any new SME product feature before coding | [SKILL.md](.agents/skills/write-feature-spec/SKILL.md) |
| `release-and-deploy` | Running pre-release QA, security checks, and Streamlit Cloud deploy | [SKILL.md](.agents/skills/release-and-deploy/SKILL.md) |
| `session-handoff` | Mandatory end-of-task update to `/knowledge` | [SKILL.md](.agents/skills/session-handoff/SKILL.md) |

---

## 5. Non-Negotiable Safety & Quality Rules

1. **Zero Real PII in Repo or LLM Prompts:** Never commit real employee PII (*dữ liệu cá nhân*) or send row-level PII to external LLM APIs. Comply with Vietnam Decree 13/2023/NĐ-CP (*Nghị định 13/2023/NĐ-CP*).
2. **Read-Only SQL Guardrail:** All Text-to-SQL execution must pass `validate_read_only_sql()` and execute against read-only Parquet views.
3. **Test Before Ship:** `pytest -v` must pass 100% before any commit or deployment.
4. **KISS for a 1–2 Person Startup:** Prefer the smallest maintainable change over premature distributed infrastructure. Record every architectural shift in `knowledge/adrs/`.
