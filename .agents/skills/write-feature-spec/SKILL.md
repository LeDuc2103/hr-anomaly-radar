---
name: write-feature-spec
description: Lean 1-page PRD / feature specification workflow for Vietnamese SME HR & payroll product capabilities before implementation.
---

# Skill: Write a Feature Spec

## Trigger
Activate before building any new product capability, dashboard workflow, API endpoint, or Vietnamese payroll module.

## Roles Involved
- **Lead:** `01-product-strategist`
- **Reviewers:** `04-vn-payroll-expert`, plus relevant technical owner (`02`, `03`, `05`, `06`, or `07`)

## Step-by-Step Instructions
1. **Check Context First:** Read `knowledge/roadmap-backlog.md` and `business/icp-and-value-prop.md` to confirm alignment with the current milestone.
2. **Draft Lean 1-Page Spec:** Use the template below—keep it under 1 page so a 1–2 person team can review and start building quickly.
3. **Define Measurable Acceptance Criteria:** Every criterion must be verifiable via `pytest` or a concrete UI flow.
4. **Identify Schema / Privacy Impact:** Flag any new DuckDB columns, PII fields (Decree 13/2023), or breaking changes early.
5. **Link in Backlog:** Add the feature to `knowledge/roadmap-backlog.md` before writing code.

## Checklist
- [ ] Target SME persona named (HR Manager, C&B Specialist, Factory Director, or CFO)
- [ ] Concrete business/ROI value stated (time saved or VND leakage prevented)
- [ ] Out-of-scope items explicitly listed (prevents scope creep)
- [ ] Acceptance criteria are binary and testable
- [ ] Privacy/PII impact checked

## 1-Page Feature Spec Template
```markdown
# Feature Spec: <Feature Name>

- **Owner:** <Agent ID> | **Milestone:** <v0.x / v1.0> | **Status:** Draft / Approved
- **Target Persona:** <e.g., C&B Specialist (Chuyên viên C&B) at 150-person factory>

## 1. Problem & Value
<2–3 sentences describing the real HR/payroll pain point and measurable ROI.>

## 2. Proposed Solution
- **Data / SQL:** <Tables or columns added/changed>
- **ML / AI:** <Detection rule, XAI, or prompt impact>
- **UI / Export:** <User interaction flow>

## 3. Out of Scope (Not Building Now)
- <Explicitly defer non-essential complexity>

## 4. Acceptance Criteria
- [ ] <Testable criterion 1>
- [ ] <Testable criterion 2>
- [ ] `pytest -v` passes with new unit/integration test

## 5. Risks & Privacy Notes
- <PII / Decree 13 / performance / false-positive risk + mitigation>
```
