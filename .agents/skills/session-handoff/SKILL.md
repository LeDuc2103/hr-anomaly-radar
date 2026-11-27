---
name: session-handoff
description: Mandatory end-of-task / end-of-session knowledge write-back workflow so any future session resumes with complete context.
---

# Skill: Session Handoff (Continuous Memory Sync)

## Trigger
**Mandatory** at the end of every substantive coding, architecture, domain, or business task—before writing the final response to the user.

## Roles Involved
- **Lead:** `10-technical-writer` (executed by whichever agent completed the task)

## Step-by-Step Instructions
1. **Append to `knowledge/session-log.md`:**
   - Summarize what was built/fixed, files changed, decisions & rationale, problems hit & root causes, verification results, and the exact next recommended step.
2. **Sync Affected Living Docs (Only What Changed):**
   - Table/column/mart change → update `knowledge/data-dictionary.md`
   - Pipeline/system flow change → update `knowledge/architecture.md` + add `knowledge/adrs/ADR-XXX-*.md`
   - Vietnamese HR/payroll rule change → update `knowledge/domain-glossary.md`
   - User-visible change → update `knowledge/changelog.md`
   - Backlog item finished or newly uncovered → update `knowledge/roadmap-backlog.md`
3. **Privacy Check:** Confirm zero secrets, API keys, or real PII were written into any Markdown file.

## Checklist
- [ ] `knowledge/session-log.md` updated with date, summary, decisions, fixes, next step
- [ ] Any affected living doc (`data-dictionary`, `architecture`, `domain-glossary`, `changelog`, `roadmap-backlog`, `adrs`) updated
- [ ] Zero secrets or PII written

## Session Log Entry Template
```markdown
## YYYY-MM-DD — <Concise Session Title>
- **Focus / Roles:** `<e.g., 02-data-engineer, 04-vn-payroll-expert>`
- **What Was Done:**
  - <Bullet 1>
  - <Bullet 2>
- **Decisions & Rationale:**
  - <Decision> — *Why:* <short rationale>
- **Problems & Fixes:**
  - <Issue> → <Root cause & fix>
- **Verification:** `<e.g., pytest -v (X passed), live Streamlit check>`
- **Next Recommended Step:** <Single clearest next priority from roadmap-backlog.md>
```
