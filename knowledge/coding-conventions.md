# Coding Conventions

## 1. Python Style & Structure
- **Python Version:** 3.11+ (tested on 3.11/3.12 on Linux CI & Streamlit Cloud, 3.15 on Windows local).
- **Type Hints & Clean Modules:** Use `from __future__ import annotations`, explicit return types, and `pathlib.Path` for cross-platform paths (always `.as_posix()` when interpolating into DuckDB SQL).
- **Thin UI Rule:** Keep `src/dashboard/app.py` strictly for layout, caching, and user interaction. All ETL, ML, XAI, SQL, and Excel logic belongs in `src/etl/`, `src/ml/`, `src/ai/`, and `src/export/`.
- **Graceful Degradation:** Every external AI call (`google-genai`) must handle missing keys, `404`, and `429` cleanly with a deterministic fallback so demos and pilots never crash.

## 2. DuckDB SQL Standards
- Keep Silver and Gold SQL in versioned files under `sql/` (`01_silver_clean.sql`, `02_gold_mart.sql`).
- Prefer readable CTEs (`WITH ...`) over deeply nested subqueries.
- Use `NULLIF(denominator, 0)` on every division to prevent divide-by-zero errors.
- Always filter `dim_employee_scd2` with `is_current = TRUE` unless explicitly querying historical versions.
- All user-supplied or LLM-generated SQL must pass `validate_read_only_sql()` before execution.

## 3. Testing & CI
- Every new pipeline feature, anomaly scenario, or guardrail rule requires a test in `tests/test_pipeline.py` (or dedicated module under `tests/`).
- Always run tests in isolated `tmp_path` directories—never mutate `data/` inside unit tests.
- Command to verify before commit: `pytest -v`.

## 4. Security & Git Hygiene
- Commit messages follow Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`, `test:`, `refactor:`).
- Never commit `.env`, API keys, real customer exports, or generated `data/*.parquet` / `data/*.duckdb` files.
- Never commit or push automatically without explicit user approval.
