# Master Plan Summary — From Demo to Paid SaaS on `chodev.pro`

> Quick executive reference consolidating `business/chodev-launch-plan.md`, `knowledge/roadmap-backlog.md`, and `knowledge/architecture.md`.

---

## 1. Product Evolution Timeline

| Version | Scope | Status |
|---|---|---|
| **`v0.1` – `v0.2`** | DuckDB Medallion ETL (`126K+` logs), 5 anomaly scenarios, Isolation Forest + XAI, What-If Simulator, Bilingual Text-to-SQL + SQL Guardrail, Incremental Watermark, Schema Drift, SCD Type 2, Excel Export, Live Streamlit Cloud | **Done & Pushed** |
| **`v0.2.5`** | Startup Agent OS (`AGENTS.md`, `CLAUDE.md`, 10 Sub-Agents, 8 Skills, `/knowledge`, `/business`) | **Done & Pushed (`860fe5b`)** |
| **`v0.3`** | **Vietnam Labor Code 2019 Engine:** Overnight shifts (`22:00–06:00`), `150%/200%/300%` OT, `+30%` night allowance, `+20%` night-OT stack, *công chuẩn* (`22/26`), 8 total anomaly scenarios, ZKTeco/Paradise VN presets (`dd/MM/yyyy`) | **Done & Pushed (`974626c`)** |
| **`v1.0`** | **3-Level Real Client Ingestion:** L1 Self-Service Excel/CSV Onboarding + Decree 13 PII Masking + Isolated Tenant Workspaces; L2 VN Connectors + Approved OT/Leave suppression; L3 Multi-Tenant FastAPI + Auto-Sync Agent + SQL Guardrail v2 | **Done & Pushed (`b1b621e`)** |
| **`v1.1`** | **Commercial Billing (Phase 1 & 2):** Supabase Auth + Postgres (`confirm_sepay_payment` atomic RPC), Quota/Paywall Gate, SePay VietQR Checkout + always-on Supabase Edge Function webhook + backup SePay API reconciliation | **Committed & Tested (8/8) — Pending push** |
| **`v1.2`** | **Launch Polish (Phase 3 & 4):** Bilingual UI (VI default + EN), Static Landing Page (Vercel/Cloudflare Pages), Live Supabase/SePay `2,000đ` smoke test, `chodev.pro` public launch | **Next Up** |
| **`v2.0`** | Docker On-Prem Bundle, PostgreSQL + JWT/RBAC, Scheduled Zalo/Email Alerts, optional Next.js frontend | **Post-Revenue** |

---

## 2. Locked Commercial Strategy (`chodev.pro`)

- **Model:** Freemium SaaS Web App (0 VND/month zero-cost cloud architecture at launch).
- **Pricing Ladder (VND / Month):**
  - **Free (`0đ`):** Demo Sandbox + `1` real audit/month (`<= 30 NV`), Top `5` alerts visible, `3` AI queries/month, Decree 13 PII masking.
  - **Pro Early-Bird (`299,000đ/tháng`, gốc `499k` cho `chodev.pro`):** Unlimited audits (`<= 150 NV`), 100% alert queue + XAI Drill-down, **Excel Audit Pack (`.xlsx`)**, Approved OT/Leave reconciliation, `100` AI queries/month.
  - **Business (`1,990,000đ/tháng`):** `<= 500 NV`, Multi-site, **Level 3 FastAPI Webhook Auto-Sync**, 1:1 ZKTeco/Paradise HR connector setup.
- **Zero-Cold-Start Payment Architecture:**
  - Landing Page on **Vercel / Cloudflare Pages** (fast launch link for `chodev.pro`).
  - App on **Streamlit Cloud** + Auth/DB on **Supabase Free Tier**.
  - **SePay VietQR Webhook** on **Supabase Edge Function** (always-on, 0ms cold start) + atomic Postgres `confirm_sepay_payment()` (`FOR UPDATE` + `sepay_tx_id UNIQUE`) + instant **"Tôi đã chuyển khoản — Kiểm tra ngay"** button.

---

## 3. 30-Day Post-Launch Targets (`chodev.pro`)
- `50+` registered accounts
- `15+` real company uploads (Free tier validation)
- `3–5` paying `Pro (299k)` or `Business (1.99M)` users via VietQR
- `10+` HR/Founder feedback interviews feeding `v1.3` / `v2.0`

---

## 4. How to Resume Any New Session
1. Open `TodoAndPlan/02_IN_PROGRESS_AND_TODO.md` + `knowledge/session-log.md`.
2. Pick the top unchecked `[ ]` item (currently: **Push `v1.1` → Start Phase 3 Bilingual UI + Landing Page**).
3. Run `pytest -v` after every change and update `TodoAndPlan/` + `knowledge/session-log.md` before ending the session.
