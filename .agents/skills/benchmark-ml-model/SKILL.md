---
name: benchmark-ml-model
description: Workflow to run, evaluate, and benchmark the hybrid Isolation Forest and business-rule anomaly detector across multiple seeds against labeled ground truth before merging model changes.
---

# Skill: Run and Benchmark the ML Model

## Trigger
Activate when modifying `src/ml/detector.py`, tuning `IsolationForest` hyperparameters (`contamination`, `n_estimators`), adjusting Z-score/rule thresholds, or preparing a release.

## Roles Involved
- **Lead:** `03-ml-xai-engineer`
- **Support:** `08-qa-test-engineer`, `04-vn-payroll-expert`

## Step-by-Step Instructions
1. **Run Baseline Pipeline:**
   - Execute `python -m src.run_all --employees 500 --months 6 --seed 42` and capture the baseline Precision / Recall / F1 table.
2. **Multi-Seed Stability Check:**
   - Run with at least 3 seeds (`42`, `7`, `2026`) to verify metrics are stable and not overfitted to one synthetic seed.
3. **Inspect False Positives & False Negatives:**
   - Query `gold_anomalies.parquet` vs. `ground_truth_anomalies.parquet` to inspect why any case was missed or over-flagged.
4. **Verify Latency & Memory Budget:**
   - Confirm full 500-employee × 6-month ETL + ML run completes in `< 15 seconds` locally (critical for Streamlit Community Cloud cold start).
5. **Apply Regression Gate:**
   - Block merge if any scenario drops `> 0.02` in F1 without an explicit domain-expert trade-off documented in an ADR.
6. **Log Results:** Record benchmark table in `knowledge/session-log.md`.

## Checklist
- [ ] Baseline vs. candidate Precision, Recall, F1 recorded across >= 3 seeds
- [ ] False-positive root causes reviewed with Vietnamese HR domain rules
- [ ] End-to-end runtime stays `< 15s` for 500 employees × 6 months
- [ ] `pytest -v` passes

## Benchmark Report Template
```markdown
### ML Benchmark — `<YYYY-MM-DD>` (`<change summary>`)
- **Dataset:** 500 employees × 6 months | Seeds: `42, 7, 2026`
- **Runtime (ETL + ML):** `<X.Xs>`

| Anomaly Type | Precision | Recall | F1 | Delta vs. Baseline |
|---|---:|---:|---:|---:|
| `impossible_punch` | | | | |
| `phantom_ot` | | | | |
| `missing_punch` | | | | |
| `chronic_lateness` | | | | |
| `payroll_mismatch` | | | | |

- **Decision:** Keep / Revert / Tune threshold (`<rationale>`)
```
