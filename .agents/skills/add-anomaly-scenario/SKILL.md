---
name: add-anomaly-scenario
description: End-to-end workflow to design, simulate, implement, explain, and benchmark a new HR attendance or payroll anomaly detection scenario. Use when adding a new fraud/leakage rule (e.g., ghost employee, night-OT inflation, split-shift abuse, unauthorized holiday OT).
---

# Skill: Add a New Anomaly Scenario

## Trigger
Activate when adding a new anomaly type to `hr-anomaly-radar` (e.g., ghost employee *nhân viên ma*, night-shift allowance inflation *khai khống ca đêm*, holiday OT multiplier misuse *sai hệ số tăng ca lễ 300%*).

## Roles Involved
- **Lead:** `03-ml-xai-engineer` + `04-vn-payroll-expert`
- **Support:** `02-data-engineer`, `06-frontend-dashboard-engineer`, `08-qa-test-engineer`

## Step-by-Step Instructions
1. **Define Domain Spec (`04-vn-payroll-expert`):**
   - Document the exact Vietnamese HR/payroll rule, legitimate operational exceptions (false-positive traps), and estimated VND impact formula.
2. **Inject Labeled Ground Truth (`src/generator/make_data.py`):**
   - Add realistic synthetic injection for the scenario (~1–3% prevalence) and emit matching rows to `ground_truth_anomalies.parquet` with a clear snake_case `anomaly_type`.
3. **Add Silver/Gold Features (`sql/01_silver_clean.sql`, `sql/02_gold_mart.sql`):**
   - Compute any required shift, night-hour, or payroll delta signals in DuckDB SQL. Update `knowledge/data-dictionary.md`.
4. **Implement Hybrid Detection & XAI (`src/ml/detector.py`, `src/ml/explain_and_sim.py`):**
   - Combine Isolation Forest `ml_score_norm` with the domain rule, compute `risk_score` (0–100), `severity`, `impact_vnd`, and human-readable `evidence`.
   - Add the new factor weight to `explain_alert()`.
5. **Verify Dashboard & Text-to-SQL (`src/dashboard/app.py`, `src/ai/text_to_sql.py`):**
   - Confirm the new `anomaly_type` automatically surfaces in filters, charts, Excel export, and `SCHEMA_DESCRIPTION` if new columns were added.
6. **Add Regression Tests (`tests/test_pipeline.py`):**
   - Assert the new `anomaly_type` is detected and meets target Precision/Recall (`>= 0.90` for deterministic+hybrid rules).
7. **Sync Memory:** Run `session-handoff` to update `knowledge/session-log.md`, `knowledge/domain-glossary.md`, and `knowledge/changelog.md`.

## Checklist
- [ ] Domain rule validated against Vietnamese Labor Code 2019 (*Bộ luật Lao động 2019*)
- [ ] Synthetic ground-truth injection added to `make_data.py`
- [ ] Gold mart features documented in `knowledge/data-dictionary.md`
- [ ] XAI risk attribution updated in `explain_alert()`
- [ ] `python -m src.run_all` and `pytest -v` pass with Precision/Recall logged
- [ ] `knowledge/session-log.md` updated

## Scenario Spec Template
```markdown
### Anomaly Scenario: `<snake_case_name>`
- **Vietnamese Term:** (<thuật ngữ tiếng Việt>)
- **Business Risk / Leakage:** <How this causes payroll overpayment or compliance risk>
- **Detection Signal (SQL + ML):** <Exact columns, thresholds, and ML features>
- **Legitimate Exceptions (Avoid False Positives):** <e.g., approved OT form / đơn tăng ca đã duyệt>
- **Severity & Risk Score Band:** Critical (85–99) / High (70–84) / Medium (<70)
- **Target Benchmark:** Precision >= 0.90, Recall >= 0.90
```
