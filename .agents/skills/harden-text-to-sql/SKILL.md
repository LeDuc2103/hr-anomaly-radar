---
name: harden-text-to-sql
description: Workflow to expand, harden, and test the bilingual (English/Vietnamese) DuckDB Text-to-SQL engine, read-only SQL Guardrail, and Gemini multi-model fallback.
---

# Skill: Harden Text-to-SQL Queries & Guardrails

## Trigger
Activate when adding new Gold/Silver views or columns, fixing failed Vietnamese/English natural-language queries, updating `validate_read_only_sql()`, or updating Gemini model discovery/fallback.

## Roles Involved
- **Lead:** `07-genai-text2sql-engineer`
- **Support:** `02-data-engineer`, `09-devops-security-engineer`, `08-qa-test-engineer`

## Step-by-Step Instructions
1. **Sync Schema & Join Keys (`src/ai/text_to_sql.py`):**
   - Compare `SCHEMA_DESCRIPTION` against `knowledge/data-dictionary.md`. Document exact join keys and SCD2 filtering (`is_current = TRUE`) to prevent fan-out joins.
2. **Audit the Read-Only SQL Guardrail (`validate_read_only_sql`):**
   - Ensure mutations (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `CREATE`, `COPY`, `ATTACH`, `PRAGMA`, `CALL`), multi-statement `;`, and unauthorized file-reader functions (`read_csv`, `read_parquet`, `read_text`, `httpfs`) are blocked.
3. **Verify Self-Correction & Quota Resilience:**
   - Ensure `call_gemini_text()` gracefully falls back across live models on `404` and `429` (`RESOURCE_EXHAUSTED`), and falls back cleanly to multi-table CTE templates if all LLM calls fail.
4. **Test Complex Bilingual Queries:**
   - Run all `SAMPLE_QUESTIONS` plus at least 2 Vietnamese multi-table JOIN/CTE questions (e.g., OT + salary + anomaly count) in `pytest`.
5. **Sync Memory:** Update `knowledge/session-log.md` and `knowledge/changelog.md`.

## Checklist
- [ ] `SCHEMA_DESCRIPTION` matches `knowledge/data-dictionary.md` 100%
- [ ] Negative security tests pass (DDL, DML, multi-statement, stacked queries blocked)
- [ ] All `SAMPLE_QUESTIONS` execute cleanly against DuckDB in `pytest`
- [ ] Zero row-level PII sent in LLM prompt
- [ ] `pytest -v` passes

## Golden Eval Case Template
```markdown
- **Question (VI/EN):** `<Natural-language question>`
- **Expected Views Joined:** `<view_a> JOIN <view_b>`
- **Key SQL Pattern:** CTE / Window Function (`DENSE_RANK`, `LAG`) / Subquery
- **Guardrail Expectation:** Allowed (Read-Only) / Blocked (`ValueError`)
```
