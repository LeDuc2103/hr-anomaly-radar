# Product Roadmap & Backlog

> Maintained by `01-product-strategist`. Built for a 1–2 person startup moving from portfolio demo (`v0.2`) to paying Vietnamese SME pilots (`v1.0`) and Multi-Tenant SaaS (`v2.0`).

---

## Completed Milestones
- [x] **`v0.1` — Core Medallion & Hybrid ML MVP:** Synthetic 126K+ logs, DuckDB Bronze→Silver→Gold, 5 anomaly scenarios, Isolation Forest + rules, Gemini Executive Brief, `pytest` CI.
- [x] **`v0.2` — Interactive Portfolio & Live Cloud:** 5-tab interactive dashboard on Streamlit Cloud, Incremental Watermarks, Schema Drift CSV upload, SCD Type 2 simulator, XAI attribution, What-If simulator, bilingual Text-to-SQL with SQL Guardrail, Excel Audit Pack export.
- [x] **`v0.2.5` — Startup Operating System:** 10 specialist sub-agents, 8 skills, `/knowledge` continuous memory, `/business` GTM & pricing docs.
- [x] **`v0.3` — Real Vietnamese Payroll Compliance Engine:** Overnight shift pairing (`22:00–06:00`), `150%/200%/300%` OT, `+30%` night shift, `+20%` night-OT stacking, *công chuẩn* (`22/26`), 3 new VN payroll anomaly scenarios (8 total), ZKTeco/Paradise HR Schema Drift presets (`dd/MM/yyyy`), and exact Labor Code boundary tests.

---

## Active Milestone: `v1.0` — Vietnamese SME Pilot Ready (3–5 Pilot Companies)
*Goal: Run real "Free Payroll Health Check" audits on anonymized SME data safely.*

- [ ] **P1-1: PII Pseudonymization Gate (Decree 13/2023/NĐ-CP)** (`09`, `02`) — Hash/mask employee names, national IDs, and bank accounts on ingestion before storage or LLM calls.
- [ ] **P1-2: Approved OT & Leave Reconciliation** (`04`, `02`, `03`) — Ingest optional approved OT/leave Excel sheet (*đơn tăng ca / nghỉ phép*) to dramatically cut false positives on `phantom_ot` and `missing_punch`.
- [ ] **P1-3: SQL Guardrail Hardening v2** (`09`, `07`) — Explicitly block DuckDB file-reader table functions (`read_csv*`, `read_parquet`, `read_json*`, `httpfs`) inside user-edited Text-to-SQL.
- [ ] **P1-4: Vietnamese / English UI Toggle** (`06`) — One-click language switcher for Vietnamese HR Managers (*Trưởng phòng Nhân sự*) who prefer Vietnamese UI labels and Excel audit sheets.

---

## Future Milestone: `v2.0` — Multi-Tenant SaaS Platform (20+ SMEs)
*Goal: Recurring B2B SaaS revenue with secure tenant isolation and API layer.*

- [ ] **P2-1: FastAPI Service Layer (`src/api/`)** (`05`) — REST API decoupling ETL, ML scoring, Text-to-SQL, and Excel exports from Streamlit.
- [ ] **P2-2: Multi-Tenant Isolation & RBAC** (`05`, `09`) — Per-tenant data isolation (`tenant_id` / isolated DuckDB or Postgres), JWT auth, and roles (`HR Admin`, `C&B Auditor`, `Dept Manager`, `CFO`).
- [ ] **P2-3: Scheduled Auto-Audit & Zalo/Slack/Email Alerts** (`05`, `09`) — Weekly payroll-leakage digests sent automatically before payroll cutoff (*ngày chốt công*).
- [ ] **P2-4: Optional Next.js/React Frontend Migration** (`06`, `05`) — Replace Streamlit only once paying SaaS customers require custom white-label UX.
