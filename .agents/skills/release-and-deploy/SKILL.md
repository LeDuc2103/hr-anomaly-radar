---
name: release-and-deploy
description: Pre-release quality, security, documentation, and Streamlit Community Cloud deployment checklist.
---

# Skill: Release and Deploy to Streamlit Cloud

## Trigger
Activate when preparing a version bump, pushing a milestone to `origin main`, or verifying a live deployment on Streamlit Community Cloud.

## Roles Involved
- **Lead:** `09-devops-security-engineer`
- **Support:** `08-qa-test-engineer`, `10-technical-writer`

## Step-by-Step Instructions
1. **Run Full Local Verification:**
   - Run `python -m src.run_all` and `pytest -v` inside `.venv`. Confirm 100% green tests and healthy ML metrics.
2. **Security & Secrets Audit:**
   - Run `git status` and `git diff` to verify ZERO `.env`, API keys (`AIza...`), real customer CSV/XLSX files, or generated `data/*.parquet` artifacts are staged.
   - Verify `requirements.txt` contains all runtime packages (`pyarrow`, `openpyxl`, `duckdb`, `google-genai`, etc.).
3. **Update Release Documentation:**
   - Add entry to `knowledge/changelog.md` and `knowledge/session-log.md`.
4. **Push & Verify Live Cloud App:**
   - Only commit/push when explicitly requested by the user.
   - After push, wait ~60s for Streamlit Cloud rebuild (or trigger **Manage app → Reboot app** if submodule signatures changed).
   - Smoke-test all 5 tabs on the live URL:
     - Overview KPIs & What-If sliders respond
     - Anomaly XAI chart & Auditor Verdict save works
     - Text-to-SQL executes 1 complex JOIN query AND blocks `DROP TABLE`
     - DE Lab downloads drifted CSV & applies SCD2 change
     - Excel Audit Pack downloads cleanly

## Checklist
- [ ] `python -m src.run_all` succeeds cleanly
- [ ] `pytest -v` passes 100%
- [ ] Zero secrets, zero real PII, zero large binary data files staged
- [ ] `requirements.txt` complete for Linux Python 3.11/3.12 container
- [ ] `knowledge/changelog.md` & `knowledge/session-log.md` updated
- [ ] Live Streamlit Cloud smoke test passed (5/5 tabs)

## Release Note Template
```markdown
## [vX.Y.Z] - YYYY-MM-DD
### Added
- ...
### Changed
- ...
### Fixed
- ...
### Verification
- `pytest -v`: X passed
- Live Streamlit Cloud smoke test: Pass
```
