# HR Attendance & Payroll Anomaly Radar

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Streamlit%20Cloud-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://hr-anomaly-radar-bbfjh5f28uso3szpceepws.streamlit.app/)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![DuckDB](https://img.shields.io/badge/DuckDB-Medallion%20ETL-FFF000?style=for-the-badge&logo=duckdb&logoColor=black)](https://duckdb.org)

End-to-end **Data Engineering + Machine Learning + GenAI + Prescriptive Analytics** platform for detecting enterprise attendance fraud, overtime spikes, and payroll discrepancies.

> **Privacy Note:** 100% of data is generated synthetically via `src/generator/make_data.py` with labeled anomaly scenarios for reproducible benchmarking.

---

## Architecture

```mermaid
flowchart LR
    A["Synthetic Generator<br/>126K+ logs (6 months)"] --> B["Bronze Layer<br/>Raw Parquet"]
    U["Custom CSV Upload<br/>Schema Drift Mapper"] -->|Incremental Watermark| B
    B --> C["Silver Layer (DuckDB)<br/>Quarantine • Dedup 60s • Shift Pairing"]
    C --> D["Gold Layer (DuckDB)<br/>KPI • Payroll Audit • SCD2 • Run History"]
    D --> E["Hybrid ML + XAI<br/>Isolation Forest + Risk Attribution"]
    D --> SQL["Agentic Text-to-SQL<br/>Read-Only SQL Guardrail"]
    E --> F["GenAI Copilot<br/>Gemini Executive Brief"]
    D --> G["5-Tab Interactive Dashboard<br/>Streamlit • Plotly • What-If • Excel Export"]
    E --> G
    SQL --> G
    F --> G
```

## Key Capabilities

- **Data Engineering (Medallion + Incremental + SCD Type 2 + Schema Drift):**
  - Processes **126,000+ punch events** and monthly payroll records using **DuckDB** and **Parquet**.
  - Automated **Data Quality Gates** quarantine malformed/orphan rows and deduplicate accidental double-punches within 60 seconds.
  - **Interactive DE Lab:** Upload CSVs with drifted/renamed columns (`emp_code`, `scan_datetime`, `io_flag`), auto-map schema, run **Incremental Ingestion** past `etl_watermarks`, and simulate **SCD Type 2** employee promotions/transfers with version history.
  - **Pipeline Observability:** Tracks per-stage execution latency (`bronze_ms`, `silver_ms`, `gold_ms`) in `etl_run_history`.
- **Hybrid ML, Explainable AI (XAI) & Prescriptive Analytics:**
  - Combines **Isolation Forest** (`scikit-learn`) with employee-level Z-score baselines and deterministic HR rules across 5 real-world scenarios (`impossible_punch`, `phantom_ot`, `missing_punch`, `chronic_lateness`, `payroll_mismatch`).
  - **XAI Risk Attribution:** Drill down into any alert to inspect feature-level risk contribution and save HR auditor verdicts (`Confirmed Fraud` / `False Positive`) directly to DuckDB.
  - **What-If Policy Simulator & OT Forecast:** Interactive sliders estimate monthly/annual VND savings under OT caps and payroll controls alongside a 3-month OT cost forecast.
- **Agentic Text-to-SQL & GenAI Audit Copilot:**
  - **Text-to-SQL Analyst:** Ask questions in English or Vietnamese → generates read-only DuckDB SQL protected by a strict **SQL Guardrail** (blocks DDL/DML & multi-statements) → executes & auto-charts results.
  - **GenAI Executive Brief:** Integrates **Google Gemini API** (`google-genai`) with automatic deterministic fallback.
- **Enterprise Reporting:**
  - One-click styled multi-sheet **Excel Audit Pack (`.xlsx`)** export via `openpyxl`.

---

## Quick Start

```bash
# 1. Create virtual environment & install dependencies
python -m venv .venv
.venv\Scripts\activate      # Windows
# source .venv/bin/activate # macOS/Linux
pip install -r requirements.txt

# 2. (Optional) Configure Gemini API key for live GenAI summaries & Text-to-SQL
copy .env.example .env

# 3. Run full Bronze -> Silver -> Gold -> ML pipeline
python -m src.run_all

# 4. Launch interactive 5-tab dashboard
streamlit run src/dashboard/app.py
```

## Run Tests

```bash
pytest -v
```

---

## Startup & Agent Operating System

This repository is structured to scale from a single-founder prototype into a startup-grade HR & Payroll Integrity SaaS for Vietnamese SMEs:

- **Agent Entrypoint:** [AGENTS.md](AGENTS.md) & [CLAUDE.md](CLAUDE.md) — orchestrates 10 specialist sub-agents (`.agents/agents/`), 8 reusable workflow skills (`.agents/skills/`), and continuous memory rules (`.agents/rules/knowledge-sync.md`).
- **Persistent Knowledge Base:** [knowledge/INDEX.md](knowledge/INDEX.md) — living architecture, data dictionary, Vietnamese HR/payroll domain glossary, ADRs, roadmap, changelog, and session log.
- **Startup Strategy Layer:** [business/icp-and-value-prop.md](business/icp-and-value-prop.md) — target SME ICP, pricing tiers, Vietnamese HRIS competitor matrix, 90-day MVP milestones, and go-to-market plan.

