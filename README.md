# HR Attendance & Payroll Anomaly Radar

End-to-end **Data Engineering + Machine Learning + GenAI + Analytics** platform for detecting enterprise attendance fraud, overtime spikes, and payroll discrepancies.

> **Privacy Note:** 100% of data is generated synthetically via `src/generator/make_data.py` with labeled anomaly scenarios for reproducible benchmarking.

---

## Architecture

```mermaid
flowchart LR
    A["Synthetic Generator<br/>100K+ logs (6 months)"] --> B["Bronze Layer<br/>Raw Parquet"]
    B --> C["Silver Layer (DuckDB)<br/>Quarantine, Dedup, Shift Pairing"]
    C --> D["Gold Layer (DuckDB)<br/>Daily KPI & Payroll Audit Marts"]
    D --> E["Hybrid ML Engine<br/>Isolation Forest + HR Rules"]
    E --> F["GenAI Copilot<br/>Gemini Executive Brief"]
    D --> G["Streamlit + Plotly<br/>3-Tab Analytics Dashboard"]
    F --> G
```

## Key Capabilities

- **Data Engineering (Medallion Architecture):**
  - Processes **100,000+ punch events** and monthly payroll records using **DuckDB** and **Parquet**.
  - Automated **Data Quality Gates** quarantine malformed/orphan rows (`NULL_EMPLOYEE_ID`, `INVALID_PUNCH_TYPE`) and deduplicate accidental double-punches within 60 seconds.
  - Reconciles attendance-derived gross pay against reported payroll to surface financial variance.
- **Machine Learning & Business Rules:**
  - Combines **Isolation Forest** (`scikit-learn`) with employee-level Z-score baselines and deterministic HR audit rules.
  - Flags 5 real-world scenarios: `impossible_punch` (cross-site badge sharing), `phantom_ot`, `missing_punch`, `chronic_lateness`, and `payroll_mismatch`.
  - Benchmarks Precision, Recall, and F1 against synthetic ground truth.
- **GenAI Audit Copilot:**
  - Integrates **Google Gemini API** (`google-genai`) to generate prioritized Executive Audit Briefs with VND exposure and root-cause actions.
  - Includes a deterministic fallback engine so the dashboard works out-of-the-box without an API key.
- **Interactive Analytics Dashboard:**
  - Built with **Streamlit + Plotly** featuring Executive Overview, Anomaly Radar & AI Copilot, and Pipeline Data Quality observability.

---

## Quick Start

```bash
# 1. Create virtual environment & install dependencies
python -m venv .venv
.venv\Scripts\activate      # Windows
# source .venv/bin/activate # macOS/Linux
pip install -r requirements.txt

# 2. (Optional) Configure Gemini API key for live GenAI summaries
copy .env.example .env

# 3. Run full Bronze -> Silver -> Gold -> ML pipeline
python -m src.run_all

# 4. Launch interactive dashboard
streamlit run src/dashboard/app.py
```

## Run Tests

```bash
pytest -v
```

---

## Project Structure

```text
hr-anomaly-radar/
├── .github/workflows/ci.yml      # Automated pytest CI
├── sql/
│   ├── 01_silver_clean.sql       # Quarantine, 60s dedup, impossible-travel & shift pairing
│   └── 02_gold_mart.sql          # Daily KPI baselines, payroll reconciliation & DQ summary
├── src/
│   ├── generator/make_data.py    # Vectorized synthetic HR & payroll generator
│   ├── etl/pipeline.py           # DuckDB Medallion ETL runner
│   ├── ml/detector.py            # Isolation Forest + rule hybrid anomaly engine
│   ├── ai/explainer.py           # Gemini API executive brief generator + fallback
│   ├── dashboard/app.py          # Streamlit + Plotly 3-tab dashboard
│   └── run_all.py                # Single-command pipeline entrypoint
└── tests/
    └── test_pipeline.py          # End-to-end ETL, ML & AI verification
```
