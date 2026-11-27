---
name: add-data-source
description: Workflow to onboard a new attendance or payroll data source (ZKTeco, Ronald Jack, Paradise HR export, MISA/Excel payroll) with Schema Drift mapping and incremental watermark verification.
---

# Skill: Add a New Data Source or Schema Mapper

## Trigger
Activate when supporting a new timekeeper export format (*máy chấm công* ZKTeco/Ronald Jack/Hikvision), HRIS export (Paradise HR, 1Office, Base, MISA AMIS), or custom SME Excel/CSV layout.

## Roles Involved
- **Lead:** `02-data-engineer`
- **Support:** `04-vn-payroll-expert`, `08-qa-test-engineer`, `09-devops-security-engineer`

## Step-by-Step Instructions
1. **Inspect Sample & Scrub PII (`09-devops-security-engineer`):**
   - Never commit real customer files. Create an anonymized synthetic fixture matching exact column names, date formats (e.g., `dd/MM/yyyy HH:mm`), and encoding (`UTF-8-SIG` / `cp1258`).
2. **Extend Schema Drift Aliases (`src/etl/schema_drift.py`):**
   - Add column aliases to `EXPECTED_SCHEMA` (including common Vietnamese headers such as `ma_nv`, `ngay_gio`, `vao_ra`, `chi_nhanh`, `may_cham_cong`).
   - Add value normalizers in `apply_schema_mapping()` (e.g., `Vào`/`Check-In`/`C/In` → `IN`; `Ra`/`Check-Out`/`C/Out` → `OUT`).
3. **Verify Incremental Watermark Behavior (`src/etl/pipeline.py`):**
   - Confirm `ingest_incremental_logs()` accepts records strictly newer than `etl_watermarks.last_punch_time`, skips duplicates/re-uploads cleanly, and routes bad rows to `silver_quarantine_logs`.
4. **Add Sample Generator & Tests (`tests/test_pipeline.py`):**
   - Add a test confirming zero `missing_required` columns after auto-mapping and idempotent second ingestion (`accepted_rows == 0`).
5. **Update Knowledge:** Document supported source formats and canonical columns in `knowledge/data-dictionary.md` and run `session-handoff`.

## Checklist
- [ ] Real customer PII stripped / replaced with synthetic fixture
- [ ] Vietnamese + English column aliases added to `EXPECTED_SCHEMA`
- [ ] Date parsing (`dayfirst` handling if `dd/MM/yyyy`) and `punch_type` normalization verified
- [ ] Watermark idempotency tested (second upload skips old rows)
- [ ] `pytest -v` passes and `knowledge/data-dictionary.md` updated

## Connector Mapping Template
```markdown
### Data Source Connector: `<Source Name>`
- **Origin System:** (e.g., Paradise HR / ZKTeco BioTime / SME Excel Payroll)
- **File Format & Encoding:** CSV / XLSX (`utf-8-sig`)
- **Column Mapping:**
  - `employee_id` ← `<source_col>`
  - `punch_time` ← `<source_col>` (format: `<YYYY-MM-DD HH:MM:SS>`)
  - `punch_type` ← `<source_col>` (values: `<mapping>`)
  - `site` ← `<source_col>`
  - `device_id` ← `<source_col>`
- **Known Quirks:** <e.g., merged Excel headers, missing OUT on overnight shift>
```
