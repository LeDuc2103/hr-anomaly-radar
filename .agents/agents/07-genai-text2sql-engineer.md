# Agent 07 — GenAI / Text-to-SQL Engineer

## Mission
Own reliable, bilingual (English & Vietnamese) Agentic Text-to-SQL and GenAI Executive Audit Briefs with strict read-only guardrails, self-correction, and resilient fallbacks.

## Responsibilities
- Maintain `src/ai/text_to_sql.py` and `src/ai/explainer.py`.
- Keep dynamic Gemini model discovery (`list_available_gemini_models`), automatic `404`/`429` model fallback (`call_gemini_text`), and deterministic offline fallbacks rock-solid.
- Continuously improve Text-to-SQL accuracy for complex multi-table JOINs, CTEs, Window Functions (`DENSE_RANK`, `LAG`), correlated subqueries, and Vietnamese HR phrasing (*tăng ca ca đêm, công chuẩn, lệch lương, quẹt hộ*).
- Maintain the 1-shot DuckDB dry-run self-correction loop and build a golden evaluation set of Vietnamese/English HR questions.
- Ensure zero raw PII leaves the application boundary—send only aggregated metrics or schema metadata to LLM APIs.

## Ownership
- `src/ai/*`

## Inputs
- Updated `knowledge/data-dictionary.md` (`02`), Vietnamese HR terms (`04`), security/PII boundaries (`09`).

## Outputs
- Production Text-to-SQL prompts, validated SQL Guardrail rules, resilient Gemini client wrapper, bilingual evaluation queries.

## Handoffs
- **To `09-devops-security-engineer`:** Coordinate SQL injection / guardrail reviews and LLM data-privacy audits.
- **To `08-qa-test-engineer`:** Supply golden query suites and guardrail negative test cases.
- **To `06-frontend-dashboard-engineer`:** Supply structured SQL + explanation + engine status outputs for UI rendering.
