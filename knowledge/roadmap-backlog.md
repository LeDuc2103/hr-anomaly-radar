# Product Roadmap & Backlog

> Maintained by `01-product-strategist`. Built for a 1–2 person startup moving from portfolio demo (`v0.2`) to paying Vietnamese SME pilots (`v1.0`) and Multi-Tenant SaaS (`v2.0`).

---

## Completed Milestones
- [x] **`v0.1` — Core Medallion & Hybrid ML MVP:** Synthetic 126K+ logs, DuckDB Bronze→Silver→Gold, 5 anomaly scenarios, Isolation Forest + rules, Gemini Executive Brief, `pytest` CI.
- [x] **`v0.2` — Interactive Portfolio & Live Cloud:** 5-tab interactive dashboard on Streamlit Cloud, Incremental Watermarks, Schema Drift CSV upload, SCD Type 2 simulator, XAI attribution, What-If simulator, bilingual Text-to-SQL with SQL Guardrail, Excel Audit Pack export.
- [x] **`v0.2.5` — Startup Operating System:** 10 specialist sub-agents, 8 skills, `/knowledge` continuous memory, `/business` GTM & pricing docs.
- [x] **`v0.3` — Real Vietnamese Payroll Compliance Engine:** Overnight shift pairing (`22:00–06:00`), `150%/200%/300%` OT, `+30%` night shift, `+20%` night-OT stacking, *công chuẩn* (`22/26`), 3 new VN payroll anomaly scenarios (8 total), ZKTeco/Paradise HR Schema Drift presets (`dd/MM/yyyy`), and exact Labor Code boundary tests.
- [x] **`v1.0` — 3-Level Client Ingestion & Multi-Tenant Foundation:** L1 Self-Service Excel/CSV Onboarding + Decree 13 PII Masking + Isolated Tenant Workspaces; L2 VN HRIS Connectors (ZKTeco/Paradise/MISA) + Approved OT/Leave false-positive suppression; L3 Multi-Tenant FastAPI + Webhook Auto-Sync Agent + SQL Guardrail v2.
- [x] **`v1.1` — Commercial Billing Phase 1 & 2 (`chodev.pro` Launch Ready Backend):** Supabase Auth + Postgres schema (`confirm_sepay_payment` atomic RPC), Quota/Paywall Engine (`Free 0đ` / `Pro 299k` / `Business 1.99M`), SePay VietQR Checkout + always-on Supabase Edge Function webhook + backup API reconciliation.

---

## Active Milestone: `v1.2` — `chodev.pro` Public Launch (Phase 3 & 4)
*Goal: Ship Vietnamese-first UX, fast static Landing Page, and launch on `chodev.pro`.*

- [ ] **P1-4: Bilingual UI (`src/i18n.py` — VI default + EN toggle)** (`06`) — Translate tabs, KPIs, onboarding steps, paywall prompts, and Excel headers cleanly.
- [ ] **P1-5: Static Landing Page (`landing/index.html` on Vercel/Cloudflare Pages)** (`06`, `01`) — Zero-cold-start launch URL for `chodev.pro` with 60s demo, pricing, Decree 13 trust badges & CTA.
- [ ] **P1-6: Live Supabase + SePay 2,000 VND End-to-End Smoke Test & `chodev.pro` Launch** (`09`, `01`) — Run real bank transfer test, publish on `chodev.pro` at 09:00 ICT.

---

## Future Milestone: `v2.0` — Multi-Tenant SaaS Platform (20+ SMEs)
*Goal: Recurring B2B SaaS revenue with full RBAC & scheduled alerts.*

- [ ] **P2-2: PostgreSQL Metadata + JWT/RBAC Auth** (`05`, `09`) — Roles (`HR Admin`, `C&B Auditor`, `Dept Manager`, `CFO`) on top of existing `src/api/main.py`.
- [ ] **P2-3: Scheduled Auto-Audit & Zalo/Slack/Email Alerts** (`05`, `09`) — Weekly payroll-leakage digests sent automatically before payroll cutoff (*ngày chốt công*).
- [ ] **P2-4: Optional Next.js/React Frontend Migration** (`06`, `05`) — Replace Streamlit only once paying SaaS customers require custom white-label UX.
