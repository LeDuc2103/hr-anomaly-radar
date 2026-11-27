# ADR-002: Hybrid Anomaly Detection (Isolation Forest + Domain Rules) Over Pure Deep Learning

- **Status:** Accepted
- **Date:** 2026-11-27
- **Owner:** `03-ml-xai-engineer`, `04-vn-payroll-expert`

## Context
HR Managers (*Trưởng phòng Nhân sự*) and C&B Auditors (*Chuyên viên C&B*) will not act on "black-box" fraud flags. Real SME datasets also lack labeled fraud history at onboarding time.

## Decision
Combine **unsupervised Isolation Forest (`scikit-learn`)** with **employee-level Z-score baselines** and **deterministic Vietnamese HR/payroll rules**, plus transparent 5-factor **XAI risk attribution** (`explain_alert`) and persisted auditor verdicts (`audit_decisions`).

## Alternatives Considered
1. **Rules-only:** Misses subtle multivariate anomalies (e.g., abnormal combination of punch counts, shift duration, and OT variance).
2. **Deep Learning / Autoencoders:** Heavy dependencies, slow cold start on free cloud containers, poor explainability for non-technical HR buyers.

## Consequences
- **Positive:** High Precision/Recall (`0.99+` on labeled benchmarks), sub-second inference, crystal-clear audit evidence for HR sign-off, and continuous feedback via `audit_decisions`.
- **Trade-offs / Risks:** Synthetic benchmarks can appear overly optimistic (~100%); thresholds must be re-calibrated during real SME pilots using approved OT/leave records to suppress operational false positives.
