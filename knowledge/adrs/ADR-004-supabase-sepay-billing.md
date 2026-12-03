# ADR-004: Zero-Dependency Supabase REST + Edge Function SePay VietQR Billing

- **Status:** Accepted
- **Date:** 2026-12-01
- **Owner:** `05-backend-api-engineer`, `09-devops-security-engineer`

## Context
Launching a Freemium SaaS on `chodev.pro` requires Auth, monthly quota tracking (in Vietnam `UTC+7` timezone), Paywall enforcement, and instant VietQR payment activation on a **0 VND/month** cloud budget. Hosting webhooks on Render Free risks 15-minute cold-start timeouts.

## Decision
1. Use **Supabase Auth + Postgres** (`supabase/schema.sql`) accessed via lightweight `httpx` REST calls in `src/billing/store.py` (reusing existing `httpx`, adding zero heavy SDK dependencies), with an automatic **DuckDB Local Sandbox** fallback when `SUPABASE_URL` is unset.
2. Receive **SePay VietQR** webhooks on an always-on **Supabase Edge Function** (`supabase/functions/sepay-webhook/index.ts`, 0ms cold start) calling an atomic PostgreSQL RPC `confirm_sepay_payment()` that locks the order (`FOR UPDATE`), checks `sepay_tx_id UNIQUE`, verifies `transfer_amount >= amount_vnd`, and extends `plan_expires_at` by `+30 days` in a single transaction.
3. Provide a backup **"Check Payment Now"** button (`reconcile_order_via_sepay_api()`) calling SePay's Transaction List API so users never wait if a webhook is delayed.

## Alternatives Considered
1. **Official `supabase-py` SDK:** Adds ~20 transitive dependencies and version churn on Python 3.15/Streamlit Cloud for 5 simple HTTP endpoints.
2. **Render Free FastAPI Webhook:** Sleeps after 15 minutes of inactivity; requires external pinging workarounds.

## Consequences
- **Positive:** Zero monthly infra cost, atomic double-credit protection, instant local sandbox testing without cloud secrets, and 100% ICT (`UTC+7`) month accuracy.
- **Trade-offs / Risks:** In local DuckDB fallback mode, passwords are stored with PBKDF2-SHA256 for dev/demo convenience only; production launches MUST configure Supabase Auth (`SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`).
