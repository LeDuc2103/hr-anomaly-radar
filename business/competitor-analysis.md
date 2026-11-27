# Competitor Analysis (Vietnamese HR & Payroll Market)

## 1. Landscape Overview

Most players in Vietnam sell **Systems of Record** (recording attendance and computing payroll). Almost **nobody** sells an independent **Payroll & Attendance Integrity / Anomaly Audit Layer** (*lớp kiểm toán công–lương độc lập*) that sits *on top* of existing HRIS/Excel setups.

| Competitor | Category | Strengths | Key Gaps We Exploit |
|---|---|---|---|
| **Paradise HR (Vietinsoft)** | Enterprise On-Prem / Hybrid HRIS | Deep Vietnam factory shift/payroll customization, strong SQL Server engine, entrenched in manufacturing. | Complex SQL SP customization per client; lacks ML anomaly scoring, cross-site fraud radar, XAI explanations, and natural-language Text-to-SQL for CFOs. |
| **MISA AMIS HRM** | SME Cloud HRIS Suite | Huge brand distribution via MISA accounting, familiar UI for Vietnamese accountants. | Broad ERP focus; limited deep attendance fraud analytics (no Isolation Forest / personal Z-score baselines / What-If OT cost simulator). |
| **Base.vn / 1Office** | Modern SME SaaS HR & Workflow | Strong approval workflows (*đơn từ*), mobile check-in, clean modern UI. | Geared toward white-collar offices; weaker on complex factory shift/night-OT auditing and cross-checking raw biometric logs vs. final Excel payroll payouts. |
| **Manual Excel (`VLOOKUP` / Pivot)** | Status Quo (~60%+ of Vietnamese SMEs) | Free, flexible, every C&B specialist knows it. | Takes 2–4 days/month before payroll cutoff (*chốt lương*); silently misses subtle buddy punching, formula drift, and gradual OT creep. |

---

## 2. Our Unfair Advantage (Moat)
1. **Founder Domain DNA:** Hands-on experience inside real Vietnamese enterprise HR/payroll systems (Paradise HR) + Data Analytics—we know the real edge cases (*ca qua đêm, công chuẩn, hệ số 150/200/300%, phụ cấp ca đêm +30%, lỗi quẹt đúp máy chấm công*) that generic AI startups miss.
2. **Complementary, Not Competitive:** We do **not** ask SMEs to migrate their HRIS—we audit their existing data in 5 minutes, meaning shorter sales cycles (days instead of 6-month ERP migrations) and potential **partner channel** with HRIS implementers & accounting firms!
3. **Explainable + Compliant:** Built-in Vietnamese Labor Code checks + Excel Audit Pack ready for Chief Accountant sign-off + PII-safe architecture.
