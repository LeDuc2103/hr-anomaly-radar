---
trigger: always_on
---

# Mandatory Rule: Continuous Knowledge Sync

Applies to every session and every non-trivial task in `hr-anomaly-radar`.

## 1. Start of Session — Load Context First
Before modifying code, SQL, ML models, or business docs, read:
1. `knowledge/INDEX.md` — map of all living documents.
2. `knowledge/session-log.md` — read the latest 3 session entries to recover recent work, active blockers, and decisions.
3. `knowledge/roadmap-backlog.md` — confirm current milestone priority.
4. Read `knowledge/data-dictionary.md` before SQL/ETL/Text-to-SQL work, or `knowledge/domain-glossary.md` before payroll rule work.

## 2. End of Task — Mandatory Write-Back
No task is considered complete until persistent memory is updated:
1. **Always append/update `knowledge/session-log.md`** with:
   - Date & task summary
   - Files changed
   - Key decisions & rationale
   - Problems encountered & root-cause fixes
   - Next recommended action
2. **Update living docs when affected:**
   - Schema or Parquet mart changed → `knowledge/data-dictionary.md`
   - Architectural flow or tech stack changed → `knowledge/architecture.md` + new `knowledge/adrs/ADR-XXX-*.md`
   - Vietnamese payroll rule added/refined → `knowledge/domain-glossary.md`
   - User-visible feature or fix shipped → `knowledge/changelog.md`
   - Milestone item completed or newly discovered → `knowledge/roadmap-backlog.md`
3. **Never write secrets or real PII** (API keys, passwords, real employee IDs/names/salaries) into any file under `knowledge/` or `business/`.
