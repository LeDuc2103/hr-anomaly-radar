# MVP Milestones (90-Day Execution Plan)

> Built for a 1–2 person founding team optimizing for real customer validation over premature scaling.

---

## Phase 1 (Days 1–30): Vietnamese Payroll Depth (`v0.3`)
**Goal:** Make the audit engine indisputably credible to a Vietnamese C&B Manager (*Trưởng phòng C&B*).
- [ ] Implement real **Vietnamese Labor Code 2019** calculations in DuckDB SQL: `150%/200%/300%` OT, `22:00–06:00` night-shift allowance (`+30%`), night-OT bonus (`+20%`), overnight shift (*ca qua đêm*) pairing, and configurable *công chuẩn* (`22/24/26`).
- [ ] Add 3 high-impact VN anomaly scenarios: `ot_multiplier_error`, `night_shift_leakage`, `legal_ot_cap_breach` (>40h/mo or >200h/yr).
- [ ] Add Schema Drift presets for **ZKTeco / Ronald Jack** and **Paradise HR / Excel payroll** exports (`dd/MM/yyyy` support).
- **Exit Criteria:** `pytest -v` passes 100% including all VN Labor Code boundary cases; live demo updated.

## Phase 2 (Days 31–60): First 3–5 SME Pilots (`v1.0`)
**Goal:** Run real anonymized audits and prove measurable VND leakage discovered.
- [ ] Implement **PII Pseudonymization Gate** (Decree 13/2023/NĐ-CP) before ingestion/LLM calls.
- [ ] Support optional **Approved OT & Leave sheet** (*đơn tăng ca / nghỉ phép*) to keep pilot false-positive rate `< 15%`.
- [ ] Add **Vietnamese / English UI toggle** and localized Excel Audit Pack headers.
- [ ] Onboard **3–5 pilot Vietnamese SMEs** (manufacturing/F&B/logistics) via Free 1-Month Payroll Health Check.
- **Exit Criteria:** At least **3 real SME audits delivered**, **>= 1 real payroll/OT discrepancy caught per pilot**, and **>= 2 testimonials / case studies** (anonymized).

## Phase 3 (Days 61–90): First Paying Customers & SaaS Foundation (`v1.5 → v2.0`)
**Goal:** Convert pilots into recurring VND revenue and decouple API for multi-tenancy.
- [ ] Convert **>= 2 pilot SMEs** into paying customers (Managed Audit or SME Growth tier: `3M–5M VND/month`).
- [ ] Finalize ADR & scaffold **FastAPI (`src/api/`)** with per-tenant workspace isolation (`tenant_id`) and basic RBAC (`HR Admin` vs. `CFO Viewer`).
- [ ] Automate monthly pre-cutoff reminder & Excel Audit Pack generation.
- **Exit Criteria:** First recurring revenue booked, repeatable `< 30 min` customer onboarding playbook documented in `knowledge/`.
