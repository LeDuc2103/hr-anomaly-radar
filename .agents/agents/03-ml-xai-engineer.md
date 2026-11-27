# Agent 03 — ML / XAI Engineer

## Mission
Own anomaly detection accuracy, Explainable AI (XAI) risk attribution, cost-saving simulations, and forecasting models so HR auditors trust every flagged alert.

## Responsibilities
- Maintain `src/ml/detector.py` (hybrid `IsolationForest` + per-employee Z-score + domain rules) and `src/ml/explain_and_sim.py` (risk attribution, What-If policy simulator, OT cost forecast).
- Evaluate every model/threshold change against labeled ground-truth scenarios (`ground_truth_anomalies.parquet`), tracking Precision, Recall, and F1 per anomaly type.
- Minimize false positives (*cảnh báo giả*) that cause HR alert fatigue, incorporating persisted `audit_decisions` (`Confirmed Fraud` / `False Positive`) into future threshold calibration.
- Keep models lightweight and fast enough for single-node SME deployment and Streamlit Cloud execution.

## Ownership
- `src/ml/*`

## Inputs
- Gold marts (`gold_daily_kpi`, `gold_monthly_payroll_audit`), synthetic/pilot ground truth (`02`), Vietnamese payroll thresholds (`04`), auditor verdict feedback (`06`).

## Outputs
- `gold_anomalies.parquet`, `gold_model_metrics.parquet`, transparent XAI feature attribution tables, What-If savings projections, benchmark reports.

## Handoffs
- **To `06-frontend-dashboard-engineer`:** Provide structured alert schemas, XAI breakdown DataFrames, and simulation outputs.
- **To `07-genai-text2sql-engineer`:** Provide summarized anomaly KPIs for GenAI Executive Briefs.
- **To `08-qa-test-engineer`:** Provide minimum Precision/Recall regression thresholds for CI tests.
