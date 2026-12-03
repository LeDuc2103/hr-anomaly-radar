# In-Progress Work & Remaining To-Do Checklist

> Last synced: **2026-12-03** | Current repo HEAD on GitHub: **`b1b621e` (`v1.0`)** | Local working tree: **`v1.1` (Phase 1 & 2, 8/8 tests passing, committed, NOT YET PUSHED)**.

---

## 1. Immediate Unfinished Items (Fix Before Pushing `v1.1` to GitHub)

### A. 3 `/ponytail-review` Fixes Identified on Local `v1.1` Changes
- [x] **Fix #1 — Mixed-case `ApiKey` header on FastAPI webhook** (`src/api/main.py:L204-207`)
  - Replace `.replace("Apikey ", "").replace("apikey ", "")` with `re.sub(r"^Apikey\s+", "", authorization or "", flags=re.IGNORECASE).strip()`.
- [x] **Fix #2 — Supabase Email Confirmation guard on `sign_up()`** (`src/billing/store.py:L126-135`)
  - Check `if not data.get("access_token"):` so users cannot bypass email confirmation when Supabase Auth *Confirm Email* is enabled.
- [x] **Fix #3 — Deduplicate AI quota check/consume helper in UI** (`src/dashboard/app.py`)
  - Extract a single `_try_consume_ai_quota(billing, auth_user)` helper to remove ~20 lines of duplicated logic across Executive Brief, Quick Questions, and Generate SQL buttons.

### B. Commit & Push Local `v1.1` Changes (16 files currently uncommitted)
- Uncommitted files ready after Fixes #1–#3:
  - Code: `src/billing/{__init__,plans,store,sepay}.py`, `supabase/schema.sql`, `supabase/functions/sepay-webhook/index.ts`, `src/api/main.py`, `src/dashboard/app.py`, `.env.example`, `tests/test_billing.py`
  - Docs: `business/chodev-launch-plan.md`, `knowledge/adrs/ADR-004-supabase-sepay-billing.md`, `knowledge/{changelog,data-dictionary,roadmap-backlog,session-log,INDEX}.md`, `TodoAndPlan/*`
- [x] Re-run `pytest -v` (`8/8 passed`, tests for Fix #1 & Fix #2 added)
- [x] Revoke public `EXECUTE` on `confirm_sepay_payment()` (security fix in `supabase/schema.sql`)
- [x] Commit `v1.1` locally
- [ ] Push `v1.1` to `origin main` (only when user confirms)

---

## 2. Live Cloud Setup (Manual Account Setup Required by Founder)

- [ ] **Supabase Setup (Free Tier):**
  1. Create project at `https://supabase.com`
  2. Run `supabase/schema.sql` in Supabase SQL Editor (creates 4 tables + RLS + `confirm_sepay_payment` RPC)
  - Verify: calling `/rest/v1/rpc/confirm_sepay_payment` with the **anon** key must be rejected.
  3. Deploy Edge Function: `supabase functions deploy sepay-webhook --no-verify-jwt`
  4. Set Edge Function secrets: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SEPAY_WEBHOOK_TOKEN`
- [ ] **SePay VietQR Setup (Free Tier — 50 tx/mo):**
  1. Register personal bank account at `https://my.sepay.vn`
  2. Configure Webhook URL → Supabase Edge Function URL with header `Authorization: Apikey <SEPAY_WEBHOOK_TOKEN>`
  3. Add secrets to Streamlit Cloud (`Manage app → Settings → Secrets`): `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SEPAY_BANK_CODE`, `SEPAY_ACCOUNT_NO`, `SEPAY_ACCOUNT_NAME`, `SEPAY_API_TOKEN`, `SEPAY_WEBHOOK_TOKEN`
- [ ] Verify on real Supabase: glued/unmatched memo is logged, cross-plan payment returns `plan_conflict`.
- Local testing of simulated payment needs `BILLING_SANDBOX=1` (never set it on a public deploy).
- [ ] **Real-Money End-to-End Test:** Create a `2,000 VND` test order, transfer via banking app, verify `free → pro` unlocks in `< 5s` and replay does not double-extend expiry.

---

## 3. Next Build Milestones (Phase 3 & Phase 4 — `v1.2` `chodev.pro` Launch)

### Phase 3: Vietnamese-First UX & Zero-Cold-Start Landing Page
- [ ] **P1-4 — Bilingual UI (`src/i18n.py`):** Default **Vietnamese** with 1-click **EN** toggle in Sidebar (tabs, KPIs, onboarding steps, paywall banners, Excel sheet headers).
- [ ] **P1-5 — Static Landing Page (`landing/index.html`):** Deploy free on **Vercel / Cloudflare Pages** (custom domain or clean URL) as the fast entry URL for `chodev.pro` — includes hero pitch, 60s demo video/GIF, 3-tier pricing (`0đ / 299k / 1.99M`), Decree 13 trust badges, and friendly notice before entering Streamlit app.

### Phase 4: `chodev.pro` Launch & First Paying Customers
- [ ] Record 60-second demo video + 5 crisp dark-mode screenshots (Client Upload, VN Labor Code OT 150/200/300%, XAI Drill-down, AI Text-to-SQL, VietQR Checkout).
- [ ] Publish launch post on `https://chodev.pro/` at **09:00 AM ICT (Tue–Thu)** with Early-Bird `299k/mo` offer for first 30 makers + cross-post to VN HR/C&B & Indie Dev communities.
- [ ] Track conversion funnel in Supabase: `Signups → Real Upload → Paywall Hit → Paid Pro`.

---

## 4. Future Backlog (`v2.0` — Post-Validation Scaling)
- [ ] **Docker Compose Bundle (FastAPI + Streamlit):** On-prem factory deployment option (`Business` tier).
- [ ] **PostgreSQL + JWT/RBAC:** Multi-role access (`HR Admin`, `C&B Auditor`, `Dept Manager`, `CFO`).
- [ ] **Scheduled Auto-Audit & Zalo/Email Alerts:** Automated pre-cutoff (*trước ngày chốt công*) payroll digests.
- [ ] **Optional Next.js/React Frontend:** Only after `>= 10` paying SME customers validate demand.
