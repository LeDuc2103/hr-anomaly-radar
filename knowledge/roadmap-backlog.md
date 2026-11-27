# Product Roadmap & Backlog

> Maintained by `01-product-strategist`. Built for a 1–2 person startup moving from portfolio demo (`v0.2`) to paying Vietnamese SME pilots (`v1.0`) and Multi-Tenant SaaS (`v2.0`).

---

## Completed Milestones
- [x] **`v0.1` — Core Medallion & Hybrid ML MVP:** Synthetic 126K+ logs, DuckDB Bronze→Silver→Gold, 5 anomaly scenarios, Isolation Forest + rules, Gemini Executive Brief, `pytest` CI.
- [x] **`v0.2` — Interactive Portfolio & Live Cloud:** 5-tab interactive dashboard on Streamlit Cloud, Incremental Watermarks, Schema Drift CSV upload, SCD Type 2 simulator, XAI attribution, What-If simulator, bilingual Text-to-SQL with SQL Guardrail, Excel Audit Pack export.
- [x] **`v0.2.5` — Startup Operating System:** 10 specialist sub-agents, 8 skills, `/knowledge` continuous memory, `/business` GTM & pricing docs.

---

## Active Milestone: `v0.3` — Real Vietnamese Payroll Compliance Engine (P0 — Next Up)
*Goal: Reflect real Vietnamese Labor Code 2019 (*Bộ luật Lao động 2019*) and Paradise HR shift/payroll realities.*

- [ ] **P0-1: Vietnamese Shift & Day-Type Engine** (`04`, `02`)
  - Support weekday (`150%`), weekly rest day (`200%`), public holiday (`300%`), night-shift window (`22:00–06:00`, `+30%`), and night-OT stacking (`+20%`).
  - Support **overnight shifts (*ca qua đêm*)** where `OUT` punch on Day D+1 pairs cleanly to shift-start Day D.
  - Parameterize **standard working days (*công chuẩn*: 22 / 24 / 26)** per company policy.
- [ ] **P0-2: New Vietnamese Payroll Anomaly Scenarios** (`04`, `03`, `02`)
  - `ot_multiplier_error` (*sai hệ số tăng ca*: paying 200%/300% on normal weekday or underpaying holiday OT).
  - `night_shift_leakage` (*khai khống phụ cấp ca đêm*: claiming +30% night allowance without 22:00–06:00 punch overlap).
  - `legal_ot_cap_breach` (*vượt trần tăng ca luật định*: tracking monthly >40h / annual >200h–300h cap per Art. 107).
- [ ] **P0-3: Real Vietnamese Timekeeper & Excel Connectors** (`02`, `04`)
  - Add Schema Drift presets for **ZKTeco / Ronald Jack** `.csv/.xlsx`, **Paradise HR** attendance/payroll export columns, and Vietnamese `dd/MM/yyyy HH:mm` date parsing.

---

## Upcoming Milestone: `v1.0` — Vietnamese SME Pilot Ready (3–5 Pilot Companies)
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
