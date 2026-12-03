# Commercial Launch Plan — `chodev.pro` (Freemium SaaS + VietQR SePay)

> Locked via `/grill-me` design interview on **2026-12-01**. Written in English with Vietnamese business/domain terms alongside in parentheses.

---

## 1. Locked Commercial Strategy Summary

| Decision Branch | Final Choice | Rationale |
|---|---|---|
| **Business Model** | **Freemium SaaS Web App** | Low-friction try-before-buy for `chodev.pro` early adopters (indie founders, tech/outsourcing agencies 10–100 staff, HR/C&B referrals). |
| **Paywall Boundary** | **Quota + Value-Export Gate** | Free proves the "Aha! Moment" on real company data (`<=30` employees, Top 5 alerts, 3 AI queries); Pro unlocks full audit queue, XAI, Excel Audit Pack (`.xlsx`), Approved OT/Leave, and Webhook API. |
| **Pricing Ladder** | **Free `0đ` \| Pro Early-Bird `299k/mo` (`499k`) \| Business `1.99M/mo`** | Easy impulse VietQR upgrade on `chodev.pro` while keeping an enterprise-ready factory/agency tier (`<=500` employees). |
| **Auth & Database** | **Supabase** (Auth + Postgres Free Tier) | Zero-cost user accounts (Email/Google), persistent plan state, monthly quota counters, and payment ledger. |
| **Payment & Auto-Unlock** | **SePay (VietQR)** + **Supabase Edge Function** + **Self-Check Button** | Personal VN bank account works immediately (no business license required at MVP); Edge Function never sleeps (0ms cold start) + idempotent `sepay_tx_id` prevents double-activation. |
| **Zero-Cost Hosting** | **Vercel/Cloudflare Pages** (Landing Page) + **Streamlit Cloud** (App) + **Supabase Edge Function** (Webhook) | `0 VND/month` infrastructure at launch; fast static landing page is the primary URL posted on `chodev.pro` so visitors never hit a sleeping Streamlit blank screen. |
| **Language & UX** | **Bilingual UI (Vietnamese default + EN toggle)** | Removes friction for Vietnamese HR Managers (*Trưởng phòng Nhân sự*), C&B Specialists (*Chuyên viên C&B*), and agency founders. |

---

## 2. Architecture: Zero-Cost Commercial SaaS Flow

```mermaid
flowchart LR
    CHODEV["chodev.pro Launch Post"] --> LP["Static Landing Page<br/>Vercel / Cloudflare Pages<br/>(Fast, Custom Domain, Pricing)"]
    LP -->|CTA: Dùng thử miễn phí| APP["Streamlit App<br/>(VI default / EN toggle)<br/>Auth + Paywall Gate"]
    APP <-->|Login, Plan, Quotas| SB["Supabase Postgres + Auth<br/>user_profiles • payment_orders<br/>usage_events • webhook_logs"]
    APP -->|Generate VietQR<br/>memo: HRR-ORDERID| QR["User Scans VietQR<br/>Banking App"]
    QR -->|Bank Transfer| SEPAY["SePay Gateway<br/>(50 Free tx/mo)"]
    SEPAY -->|POST Webhook<br/>Idempotent tx_id| EDGE["Supabase Edge Function<br/>(Always-On, 0ms Cold Start)"]
    EDGE -->|Upgrade plan='pro'<br/>+30 days| SB
    APP -.->|Backup: 'Kiểm tra ngay'<br/>or 10-min Cron| SEPAY
```

---

## 3. Feature Gating Matrix (Free vs. Pro vs. Business)

| Capability | Free (`0đ`) | Pro Early-Bird (`299k/tháng`) | Business (`1.99M/tháng`) |
|---|---:|---:|---:|
| Synthetic Demo Sandbox (500 NV) | Unlimited | Unlimited | Unlimited |
| Real Company Audits (*Kiểm toán dữ liệu thật*) | **1 / month** | **Unlimited** | **Unlimited** |
| Max Employees per Audit | **<= 30 NV** | **<= 150 NV** | **<= 500 NV** |
| Vietnam Labor Code 2019 Engine (`150/200/300%`, Night `+30%`) | Included | Included | Included |
| Decree 13 PII Pseudonymization (*Ẩn danh dữ liệu*) | Included | Included | Included |
| Priority Anomaly Queue | **Top 5 only** *(rest locked + blur CTA)* | **100% Full Queue** | **100% Full Queue** |
| XAI Risk Attribution & Auditor Verdicts | Locked *(Teaser preview)* | **Unlocked** | **Unlocked** |
| **Excel Audit Pack (`.xlsx` 5 sheets)** | **Locked (Key Upgrade Trigger)** | **Unlocked** | **Unlocked** |
| Approved OT & Leave Reconciliation (*Đơn OT/Nghỉ phép*) | Locked | **Unlocked** | **Unlocked** |
| AI Text-to-SQL & Executive Brief | **3 queries / month** | **100 queries / month** | **Unlimited (Fair Use)** |
| Level 3 FastAPI Webhook & Paradise/ZKTeco Sync | Locked | Locked | **Unlocked + 1:1 Setup** |

> **Why this paywall converts:** A founder or C&B specialist uploads 1 month of data, immediately sees *"Detected 18 anomalies — 24.5M VND payroll exposure"*, inspects Top 5 alerts to verify accuracy, and hits the lock right when they need the **full list + signed Excel Audit Pack (`.xlsx`)** for payroll cutoff (*chốt lương*). Paying `299k VND` to recover `24.5M VND` is a no-brainer `80x` ROI.

---

## 4. Supabase Database Schema (Minimal & Idempotent)

Create 4 lightweight tables in Supabase Postgres (all protected with Row-Level Security):

```sql
-- 1. User profiles & active subscription tier
create table public.user_profiles (
    user_id uuid primary key references auth.users(id) on delete cascade,
    email text not null,
    plan text not null default 'free' check (plan in ('free', 'pro', 'business')),
    plan_expires_at timestamptz,
    created_at timestamptz not null default now()
);

-- 2. Pending & paid VietQR checkout orders
create table public.payment_orders (
    order_code text primary key,              -- e.g. HRR261201A9F3 (put in VietQR transfer content)
    user_id uuid not null references auth.users(id),
    target_plan text not null check (target_plan in ('pro', 'business')),
    amount_vnd integer not null,              -- 299000 or 1990000
    status text not null default 'pending' check (status in ('pending', 'paid', 'expired')),
    sepay_tx_id text unique,                  -- IDEMPOTENCY KEY: prevents double-activation!
    paid_at timestamptz,
    created_at timestamptz not null default now()
);

-- 3. Monthly usage quota tracking (audits & AI queries)
create table public.usage_events (
    id bigserial primary key,
    user_id uuid not null references auth.users(id),
    event_type text not null check (event_type in ('real_audit', 'ai_query')),
    year_month text not null,                 -- e.g. '2026-12'
    meta jsonb default '{}'::jsonb,
    created_at timestamptz not null default now()
);

-- 4. Raw webhook audit trail for debugging & reconciliation
create table public.webhook_logs (
    id bigserial primary key,
    provider text not null default 'sepay',
    provider_tx_id text unique,
    payload jsonb not null,
    processed boolean not null default false,
    note text,
    received_at timestamptz not null default now()
);
```

### Payment Reliability (3-Layer Safety Net)
1. **Primary (Real-Time, 0ms Cold Start):** SePay sends `POST` to Supabase Edge Function `sepay-webhook` → verifies `Authorization: Apikey <SEPAY_WEBHOOK_TOKEN>` → extracts regex `HRR[A-Z0-9]{8,12}` from `content` → checks `transferAmount >= order.amount_vnd` → atomically marks `payment_orders.status = 'paid'` (`sepay_tx_id UNIQUE`) and extends `user_profiles.plan_expires_at` by `+30 days`.
2. **Instant User Re-Check:** Inside the Streamlit Billing modal, button **"🔄 Tôi đã chuyển khoản — Kiểm tra ngay"** calls SePay Transaction List API directly for `order_code` and activates immediately if matched (zero wait even if webhook is delayed).
3. **Backup Reconciliation Cron:** GitHub Actions / Supabase `pg_cron` runs every 10 minutes to reconcile any `pending` orders `< 24h` old against SePay API.

---

## 5. 14-Day Build-to-Launch Roadmap

### Phase 1 (Days 1–3): Supabase Auth, Quota & Paywall Gate in App
- [ ] Create Supabase project + run the 4-table SQL schema above + enable Email & Google Auth.
- [ ] Build `src/billing/supabase_client.py` (login/signup, `get_user_entitlement()`, `record_usage()`, `check_quota()`).
- [ ] Enforce Free vs. Pro gates in `src/dashboard/app.py`:
  - `<= 30` employee cap on Free real upload (show clear upgrade banner with exact employee count).
  - Top 5 alerts visible + locked banner for remaining alerts & Excel Audit Pack download.
  - 3 AI queries/month counter visible on Tab 3.

### Phase 2 (Days 4–6): SePay VietQR + Always-On Webhook + Billing Modal
- [ ] Register free **SePay** account linked to personal Vietcombank / MB / TPBank account.
- [ ] Build `src/billing/sepay.py` (`create_order()`, generate dynamic VietQR image URL `https://qr.sepay.vn/img?...`, `reconcile_order_via_api()`).
- [ ] Deploy **Supabase Edge Function** `supabase/functions/sepay-webhook/index.ts` (idempotent on `sepay_tx_id`).
- [ ] Add **"💎 Nâng cấp Pro (VietQR)"** modal inside Streamlit with QR code, countdown, copyable transfer memo (`HRR...`), and **"Kiểm tra thanh toán ngay"** button.
- [ ] End-to-end test with a real `2,000 VND` test order → confirm `plan` flips `free → pro` in `< 5s`.

### Phase 3 (Days 7–10): Bilingual UI (VN Default) + Static Landing Page
- [ ] Build lightweight `src/i18n.py` (`vi` default + `en` toggle in Sidebar) covering navigation, KPIs, onboarding steps, paywall prompts, and Excel headers.
- [ ] Build clean, fast 1-page **Landing Page** (`landing/index.html` + Tailwind CDN or Vite) deployed free on **Vercel / Cloudflare Pages**:
  - Hero: *"Phát hiện thất thoát lương & sai hệ số OT 150%/200%/300% trong 5 phút — không cần thay máy chấm công."*
  - Interactive 60-second demo video/GIF + 3-tier Pricing table (`0đ / 299k / 1.99M`) + Trust badges (*Ẩn danh Nghị định 13/2023*, *Chuẩn BLLĐ 2019*) + CTA button to App (with friendly cold-start notice).

### Phase 4 (Days 11–14): `chodev.pro` Launch Execution & Conversion Loop
- [ ] Prepare `chodev.pro` Launch Kit:
  - **Product Name:** `HR Anomaly Radar — Kiểm toán Chấm công & Lương AI cho SME Việt`
  - **Categories:** `Công cụ AI`, `SaaS & Ứng dụng Web`
  - **Promo Offer:** Mã ưu đãi / giá Early-Bird **`299k/tháng`** (giảm 40% từ 499k) dành riêng cho 30 thành viên đầu tiên từ `chodev.pro`.
  - **Maker Story Comment:** Chia sẻ kinh nghiệm thật làm hệ thống HR/Payroll (Paradise HR) + 2 năm Data Analyst → bài toán nhức nhối của SME/Agency Việt khi chốt lương Excel (sai hệ số `150/200/300%`, ca đêm `+30%`, quẹt thẻ hộ) → mời cộng đồng test sandbox & góp ý.
- [ ] Launch at **09:00 AM ICT (Tuesday–Thursday)** on `chodev.pro` + cross-post concise story to Facebook HR/C&B & Indie Hacker VN groups.
- [ ] Track 4 funnel metrics in Supabase: `Signups → Real Upload → Paywall Hit → Paid Pro (VietQR)`.

---

## 6. Success Metrics (First 30 Days Post-Launch)
- **50+** registered users from `chodev.pro` & VN tech/HR communities
- **15+** real company file uploads (Free tier validation)
- **>= 3–5** paying **Pro (`299k/mo`)** or **Business (`1.99M/mo`)** customers (proving willingness to pay via VietQR!)
- **>= 10** concrete HR/Founder feedback interviews to drive `v1.2`
