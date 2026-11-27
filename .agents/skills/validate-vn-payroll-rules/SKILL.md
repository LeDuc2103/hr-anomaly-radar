---
name: validate-vn-payroll-rules
description: Domain verification workflow for Vietnamese Labor Code 2019 attendance and payroll rules (OT 150%/200%/300%, night-shift allowance +30%, night OT +20%, overnight shifts, standard working days).
---

# Skill: Validate Vietnamese Payroll Rules

## Trigger
Activate whenever adding or modifying attendance shift-pairing SQL, overtime multipliers, night-shift calculations, holiday calendars, or payroll reconciliation formulas.

## Roles Involved
- **Lead:** `04-vn-payroll-expert`
- **Support:** `02-data-engineer`, `08-qa-test-engineer`

## Step-by-Step Instructions
1. **Verify Legal Baseline (Labor Code 2019 — *Bộ luật Lao động 2019*, Art. 98 & Decree 145/2020/NĐ-CP):**
   - **Daytime OT (*tăng ca ban ngày*):**
     - Normal weekday (*ngày thường*): `150%`
     - Weekly rest day (*ngày nghỉ hằng tuần*, usually Sunday): `200%`
     - Public holiday / paid leave (*ngày lễ, Tết*): `300%` (excluding base holiday pay)
   - **Night-Shift Window (*giờ làm việc ban đêm*):** `22:00` to `06:00` next day → `+30%` night-shift allowance (*phụ cấp ca đêm*).
   - **Night Overtime (*tăng ca ban đêm*):**
     - Weekday night OT: `150% + 30% + 20% = 200%` (or `210%` if daytime OT was already worked per Art. 57 Decree 145: `+20%` of daytime OT rate `150%` = `+30%` → check company policy *nội quy lao động*!)
     - Weekly rest night OT: `200% + 30% + 20% * 200% = 270%`
     - Public holiday night OT: `300% + 30% + 20% * 300% = 390%`
2. **Verify Shift Pairing Edge Cases (Paradise HR Patterns):**
   - **Overnight Shift (*ca qua đêm*, e.g. 22:00 → 06:00):** OUT punch belongs to the *shift start date* (D), not calendar date (D+1). Never pair solely by `CAST(punch_time AS DATE)` when overnight shifts are enabled.
   - **Standard Working Days (*công chuẩn*):** Confirm company denominator (`22`, `24`, `26`, or calendar working days in month) before computing hourly rate (*đơn giá giờ*).
   - **Break & Grace Period (*nghỉ giữa ca & ân hạn đi trễ*):** Confirm lunch deduction (e.g., 60 min) and grace window (e.g., `<= 5 min` not penalized if company policy allows).
3. **Create Boundary Test Matrix (`tests/`):**
   - Add unit tests for: normal 8h day, 2h weekday OT (150%), Sunday OT (200%), holiday OT (300%), night shift 22:00–06:00 (+30%), and overnight punch crossing midnight.
4. **Update Glossary:** Record any new policy toggle in `knowledge/domain-glossary.md`.

## Checklist
- [ ] OT multipliers (`150% / 200% / 300%`) verified against day type
- [ ] Night window (`22:00–06:00`) and `+30%` / night-OT stacking verified
- [ ] Overnight shift midnight-crossing handled explicitly (if shift type enabled)
- [ ] Standard working days denominator (`công chuẩn`) parameterized, not silently hardcoded across tenants
- [ ] Boundary test cases added to `pytest`

## Payroll Rule Verification Table
```markdown
| Case | Day Type | Shift Window | Worked / OT Hours | Expected Multiplier | Expected Pay Formula |
|---|---|---|---|---|---|
| Normal shift | Weekday | 08:00–17:00 | 8h / 0h | 100% | `hourly * 8` |
| Weekday OT | Weekday | 17:00–19:00 | 0h / 2h | 150% | `hourly * 2 * 1.5` |
| Night shift | Weekday | 22:00–06:00 | 8h / 0h | 130% | `hourly * 8 * 1.3` |
| Sunday OT | Weekly rest | 08:00–12:00 | 0h / 4h | 200% | `hourly * 4 * 2.0` |
| Holiday OT | Public holiday | 08:00–12:00 | 0h / 4h | 300% | `hourly * 4 * 3.0` |
```
