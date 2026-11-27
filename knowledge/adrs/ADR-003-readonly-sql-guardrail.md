# ADR-003: Read-Only SQL Guardrail & Resilient Multi-Model Gemini Failover

- **Status:** Accepted
- **Date:** 2026-11-27
- **Owner:** `07-genai-text2sql-engineer`, `09-devops-security-engineer`

## Context
Allowing HR users to run natural-language Text-to-SQL introduces two major risks: (1) SQL injection / accidental data mutation, and (2) live demo outages from deprecated Gemini model IDs (`404`) or Free-Tier quota limits (`429`).

## Decision
1. Enforce `validate_read_only_sql()` requiring `SELECT`/`WITH`, blocking all DDL/DML/pragma/multi-statement queries, auto-appending `LIMIT 200`, and executing against an **in-memory DuckDB instance** exposing only Gold/Silver Parquet views.
2. Dynamically discover available Gemini models (`list_available_gemini_models`), prioritize free-tier Flash models, auto-retry across live models on `404`/`429`, run 1-shot DuckDB dry-run self-correction, and fall back to multi-table CTE SQL templates when offline.

## Alternatives Considered
1. **Hardcoded single model ID:** Repeatedly breaks when Google retires older preview/minor models or throttles flagship tiers.
2. **Direct DB connection for Text-to-SQL:** Unacceptable risk of mutating `audit_decisions` or `etl_watermarks`.

## Consequences
- **Positive:** Zero mutation risk on operational DuckDB files; dashboard remains 100% functional even with zero API key or exhausted quota.
- **Trade-offs / Risks:** Must further harden `validate_read_only_sql()` in `v1.0` (`P1-3`) to also block DuckDB file-scanning table functions (`read_csv*`, `read_parquet`, `httpfs`) before allowing untrusted tenant users to edit SQL freely.
