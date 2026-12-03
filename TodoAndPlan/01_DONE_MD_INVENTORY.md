# Inventory of Completed `.md` Documentation (`hr-anomaly-radar`)

> Last synced: **2026-12-03** | Total active Markdown docs: **40 files** (excluding `.venv/` & `.pytest_cache/`).

---

## 1. Root & Operating Rules (4 files)
| File | Purpose | Git Status |
|---|---|---|
| [README.md](../README.md) | Public GitHub overview, Live Demo badge, architecture Mermaid, Quick Start & Startup OS links | Committed (`860fe5b`) |
| [AGENTS.md](../AGENTS.md) | Canonical Agent Operating System manual (10 agents, 8 skills, safety & Decree 13 rules) | Committed (`860fe5b`) |
| [CLAUDE.md](../CLAUDE.md) | Thin `@AGENTS.md` pointer for Claude Code compatibility | Committed (`860fe5b`) |
| [.agents/rules/knowledge-sync.md](../.agents/rules/knowledge-sync.md) | Mandatory rule: load `/knowledge` at start of session, write back at end of every task | Committed (`860fe5b`) |

---

## 2. Specialist Sub-Agents — `.agents/agents/` (10 files)
| File | Role & Ownership | Git Status |
|---|---|---|
| [01-product-strategist.md](../.agents/agents/01-product-strategist.md) | PM / Startup Strategist (`business/*`, `roadmap-backlog.md`) | Committed (`860fe5b`) |
| [02-data-engineer.md](../.agents/agents/02-data-engineer.md) | Data Engineer (`sql/*`, `src/etl/*`, `src/generator/*`, `data-dictionary.md`) | Committed (`860fe5b`) |
| [03-ml-xai-engineer.md](../.agents/agents/03-ml-xai-engineer.md) | ML / XAI Engineer (`src/ml/*`) | Committed (`860fe5b`) |
| [04-vn-payroll-expert.md](../.agents/agents/04-vn-payroll-expert.md) | Vietnamese HR/Payroll Domain Expert (Labor Code 2019, `domain-glossary.md`) | Committed (`860fe5b`) |
| [05-backend-api-engineer.md](../.agents/agents/05-backend-api-engineer.md) | Backend / API Engineer (`src/api/*`, `src/billing/*`, multi-tenant ADRs) | Committed (`860fe5b`) |
| [06-frontend-dashboard-engineer.md](../.agents/agents/06-frontend-dashboard-engineer.md) | Frontend / Dashboard Engineer (`src/dashboard/*`, `src/export/*`) | Committed (`860fe5b`) |
| [07-genai-text2sql-engineer.md](../.agents/agents/07-genai-text2sql-engineer.md) | GenAI / Text-to-SQL Engineer (`src/ai/*`) | Committed (`860fe5b`) |
| [08-qa-test-engineer.md](../.agents/agents/08-qa-test-engineer.md) | QA / Test Engineer (`tests/*`, `.github/workflows/ci.yml`) | Committed (`860fe5b`) |
| [09-devops-security-engineer.md](../.agents/agents/09-devops-security-engineer.md) | DevOps / Security Engineer (Secrets, SQL Guardrail, Decree 13 PII, deploy) | Committed (`860fe5b`) |
| [10-technical-writer.md](../.agents/agents/10-technical-writer.md) | Technical Writer (`README.md`, `knowledge/*`, `docs/*`) | Committed (`860fe5b`) |

---

## 3. Project Workflow Skills — `.agents/skills/` (8 files)
| Skill File | Trigger / Workflow | Git Status |
|---|---|---|
| [add-anomaly-scenario/SKILL.md](../.agents/skills/add-anomaly-scenario/SKILL.md) | Design, inject, detect, explain & benchmark a new HR/payroll anomaly scenario | Committed (`860fe5b`) |
| [add-data-source/SKILL.md](../.agents/skills/add-data-source/SKILL.md) | Add new timekeeper/HRIS connector & Schema Drift aliases | Committed (`860fe5b`) |
| [benchmark-ml-model/SKILL.md](../.agents/skills/benchmark-ml-model/SKILL.md) | Multi-seed Precision/Recall/F1 regression benchmark | Committed (`860fe5b`) |
| [harden-text-to-sql/SKILL.md](../.agents/skills/harden-text-to-sql/SKILL.md) | Sync schema, strengthen CTE/JOIN prompts & audit SQL Guardrail | Committed (`860fe5b`) |
| [validate-vn-payroll-rules/SKILL.md](../.agents/skills/validate-vn-payroll-rules/SKILL.md) | Verify 150%/200%/300% OT, +30% night shift, +20% night OT & overnight shifts | Committed (`860fe5b`) |
| [write-feature-spec/SKILL.md](../.agents/skills/write-feature-spec/SKILL.md) | Draft lean 1-page PRD before building any feature | Committed (`860fe5b`) |
| [release-and-deploy/SKILL.md](../.agents/skills/release-and-deploy/SKILL.md) | Pre-release QA, security audit & Streamlit Cloud smoke test | Committed (`860fe5b`) |
| [session-handoff/SKILL.md](../.agents/skills/session-handoff/SKILL.md) | Mandatory end-of-task write-back to `knowledge/` | Committed (`860fe5b`) |

---

## 4. Persistent Knowledge Base & ADRs — `knowledge/` (13 files)
| File | Content | Git Status |
|---|---|---|
| [knowledge/INDEX.md](../knowledge/INDEX.md) | Load-first reading map for every new session | Modified (uncommitted) |
| [knowledge/session-log.md](../knowledge/session-log.md) | Chronological log of all work, decisions, fixes & next steps | Modified (uncommitted — has `v1.1` log) |
| [knowledge/architecture.md](../knowledge/architecture.md) | Living architecture (`v0.2` → `v1.0` Pilot → `v2.0` SaaS) | Committed (`860fe5b`) |
| [knowledge/data-dictionary.md](../knowledge/data-dictionary.md) | Full Bronze/Silver/Gold + Metadata + Supabase Billing schemas | Modified (uncommitted — has Billing tables) |
| [knowledge/domain-glossary.md](../knowledge/domain-glossary.md) | Vietnam Labor Code 2019 & Paradise HR domain glossary | Committed (`860fe5b`) |
| [knowledge/coding-conventions.md](../knowledge/coding-conventions.md) | Python, DuckDB SQL, testing & Git hygiene standards | Committed (`860fe5b`) |
| [knowledge/changelog.md](../knowledge/changelog.md) | Release notes from `v0.1.0` through `v1.1.0` | Modified (uncommitted — has `v1.1.0`) |
| [knowledge/roadmap-backlog.md](../knowledge/roadmap-backlog.md) | Completed milestones & active backlog (`v1.2` Launch → `v2.0`) | Modified (uncommitted — updated for `v1.2`) |
| [knowledge/adrs/ADR-000-template.md](../knowledge/adrs/ADR-000-template.md) | Standard ADR template | Committed (`860fe5b`) |
| [knowledge/adrs/ADR-001-duckdb-medallion.md](../knowledge/adrs/ADR-001-duckdb-medallion.md) | Why DuckDB + Parquet Medallion over Spark/heavy infra | Committed (`860fe5b`) |
| [knowledge/adrs/ADR-002-hybrid-ml-xai.md](../knowledge/adrs/ADR-002-hybrid-ml-xai.md) | Why Isolation Forest + Domain Rules + XAI over black-box DL | Committed (`860fe5b`) |
| [knowledge/adrs/ADR-003-readonly-sql-guardrail.md](../knowledge/adrs/ADR-003-readonly-sql-guardrail.md) | Read-Only SQL Guardrail & resilient Gemini model failover | Committed (`860fe5b`) |
| [knowledge/adrs/ADR-004-supabase-sepay-billing.md](../knowledge/adrs/ADR-004-supabase-sepay-billing.md) | Zero-dependency Supabase REST + Edge Function SePay VietQR billing | **New (uncommitted — `v1.1`)** |

---

## 5. Business Strategy & Technical Docs — `business/` & `docs/` (7 files)
| File | Content | Git Status |
|---|---|---|
| [business/icp-and-value-prop.md](../business/icp-and-value-prop.md) | Target Vietnamese SME segments (manufacturing, F&B, logistics) & ROI math | Committed (`860fe5b`) |
| [business/pricing-models.md](../business/pricing-models.md) | 3-tier VND SaaS pricing + Audit-as-a-Service model | Committed (`860fe5b`) |
| [business/competitor-analysis.md](../business/competitor-analysis.md) | Comparison vs. Paradise HR, MISA AMIS, Base/1Office & manual Excel | Committed (`860fe5b`) |
| [business/mvp-milestones.md](../business/mvp-milestones.md) | 90-day pilot & commercialization milestones | Committed (`860fe5b`) |
| [business/go-to-market.md](../business/go-to-market.md) | Free Payroll Health Check funnel & objection handling | Committed (`860fe5b`) |
| [business/chodev-launch-plan.md](../business/chodev-launch-plan.md) | Locked `/grill-me` launch plan for `chodev.pro` (Freemium + SePay VietQR) | **New (uncommitted — `v1.1`)** |
| [docs/ARCHITECTURE_AND_FLOW.md](../docs/ARCHITECTURE_AND_FLOW.md) | Vietnamese technical deep-dive & 6 interview Q&As | Committed (`79e1ce6`) |
