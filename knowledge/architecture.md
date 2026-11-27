# System Architecture (Living Document)

## 1. Current Production Architecture (`v0.2` — Single-Node Startup Prototype)

```mermaid
flowchart LR
    GEN["Synthetic Generator<br/>src/generator/make_data.py<br/>126K+ logs"] --> BR["Bronze Layer<br/>data/bronze/*.parquet"]
    CSV["Custom CSV Upload<br/>Schema Drift Auto-Mapper<br/>src/etl/schema_drift.py"] -->|Incremental Watermark| BR
    BR --> SLV["Silver Layer (DuckDB)<br/>sql/01_silver_clean.sql<br/>Quarantine • 60s Dedup • Shift Pair"]
    SLV --> GLD["Gold Layer (DuckDB)<br/>sql/02_gold_mart.sql<br/>Daily KPI • Payroll Audit • SCD2 • Run History"]
    GLD --> ML["Hybrid ML + XAI<br/>src/ml/detector.py<br/>src/ml/explain_and_sim.py"]
    GLD --> SQL["Agentic Text-to-SQL<br/>src/ai/text_to_sql.py<br/>Read-Only Guardrail + Self-Correction"]
    ML --> AI["GenAI Executive Brief<br/>src/ai/explainer.py<br/>Gemini + Deterministic Fallback"]
    GLD --> UI["5-Tab Interactive Dashboard<br/>src/dashboard/app.py<br/>Streamlit + Plotly + Excel Export"]
    ML --> UI
    SQL --> UI
    AI --> UI
```

### Module Boundaries (Decoupled from UI)
All business logic lives in pure Python/SQL modules under `src/` and `sql/`, keeping `src/dashboard/app.py` a thin presentation layer:
- **Ingestion & ETL:** `src/generator/make_data.py`, `src/etl/schema_drift.py`, `src/etl/pipeline.py`, `sql/*.sql`
- **ML, XAI & Prescriptive:** `src/ml/detector.py`, `src/ml/explain_and_sim.py`
- **GenAI & Text-to-SQL:** `src/ai/explainer.py`, `src/ai/text_to_sql.py`
- **Reporting:** `src/export/excel_report.py`
- **Orchestration:** `src/run_all.py` (single-command full pipeline)

---

## 2. Runtime & Performance Profile (`v0.2` Verified)
- **Scale tested:** 500 employees × 6 calendar months = `126,528` raw punch logs, `62,867` daily attendance records, `3,000` monthly payroll records.
- **Execution time:** ~5–6 seconds end-to-end (Generator + DuckDB ETL + 2 Isolation Forest models) on a single CPU node.
- **Cloud cold start:** Streamlit Community Cloud auto-bootstraps missing Parquet marts on first load via `@st.cache_data`.

---

## 3. Target Startup Architecture (`v1.0` SME Pilot → `v2.0` Multi-Tenant SaaS)

| Layer | Today (`v0.2` Demo) | Pilot (`v1.0` — 3–5 SMEs) | SaaS (`v2.0` — 20+ SMEs) |
|---|---|---|---|
| **Ingestion** | Synthetic + manual CSV upload | ZKTeco / Ronald Jack / Paradise HR / Excel payroll connectors | Scheduled connectors + SFTP/API webhooks |
| **Payroll Engine** | Single daytime shift (`08:00–17:00`), flat 1.5× OT | **VN Labor Code 2019 Engine:** 150%/200%/300% OT, night shift (+30%), night OT (+20%), overnight shifts | Configurable per-tenant *Nội quy lao động* (company labor policy) |
| **Storage & Isolation** | Single local `hr_radar.duckdb` + Parquet | Per-tenant isolated DuckDB + encrypted object storage (`data/tenants/<tenant_id>/`) | PostgreSQL (metadata/RBAC/audit) + DuckDB/ClickHouse OLAP per tenant |
| **API & Auth** | Streamlit direct Python imports | Password-protected pilot workspaces + role scoping | FastAPI (`src/api/`) + JWT/RBAC (`HR Admin`, `C&B Auditor`, `Dept Manager`, `CFO`) |
| **Privacy (Decree 13)** | 100% synthetic data | Mandatory PII pseudonymization (*ẩn danh mã NV/tên*) before LLM calls; opt-in local/on-prem mode | Tenant-managed encryption keys, audit trail, 30-day delete SLA |
