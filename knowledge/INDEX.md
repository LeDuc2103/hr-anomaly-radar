# Knowledge Base Index (Load First)

> **Session Resume Protocol:** Read this file + the latest 3 entries in `session-log.md` + `roadmap-backlog.md` before starting any task. Every task must end by updating `session-log.md` (see `.agents/rules/knowledge-sync.md`).

| Document | Purpose | Primary Owner |
|---|---|---|
| [session-log.md](session-log.md) | Chronological log of work done, decisions, problems & fixes, and next actions | `10-technical-writer` (all agents write) |
| [architecture.md](architecture.md) | Living system architecture (Medallion ETL, ML/XAI, Text-to-SQL, future FastAPI/Multi-tenant path) | `02-data-engineer`, `05-backend-api-engineer` |
| [data-dictionary.md](data-dictionary.md) | Canonical schema of every Bronze/Silver/Gold table, Parquet mart, join key & SCD2 column | `02-data-engineer` |
| [domain-glossary.md](domain-glossary.md) | Vietnamese HR/payroll terms (*Bộ luật Lao động 2019*, OT 150%/200%/300%, night shift +30%, shift patterns) | `04-vn-payroll-expert` |
| [coding-conventions.md](coding-conventions.md) | Python, DuckDB SQL, Guardrail, testing, and Git conventions | `08-qa-test-engineer`, `10-technical-writer` |
| [changelog.md](changelog.md) | Versioned release history (Keep a Changelog format) | `10-technical-writer` |
| [roadmap-backlog.md](roadmap-backlog.md) | Prioritized startup roadmap (`v0.2` Demo → `v1.0` Vietnamese SME Pilot → `v2.0` Multi-Tenant SaaS) | `01-product-strategist` |
| [adrs/](adrs/) | Architecture Decision Records (`ADR-000` template, `ADR-001`..`ADR-003`) | `05-backend-api-engineer` & leads |

## Related Folders
- **Quick Todo & Master Plan Tracker:** [../TodoAndPlan/02_IN_PROGRESS_AND_TODO.md](../TodoAndPlan/02_IN_PROGRESS_AND_TODO.md) | [01_DONE_MD_INVENTORY.md](../TodoAndPlan/01_DONE_MD_INVENTORY.md) | [03_MASTER_PLAN_SUMMARY.md](../TodoAndPlan/03_MASTER_PLAN_SUMMARY.md)
- **Agent Operating System:** [../AGENTS.md](../AGENTS.md) | `.agents/agents/` | `.agents/skills/`
- **Startup Strategy:** [../business/icp-and-value-prop.md](../business/icp-and-value-prop.md)
