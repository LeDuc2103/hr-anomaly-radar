# Vietnamese HR & Payroll Domain Glossary

> Grounded in **Vietnam Labor Code 2019 (*Bộ luật Lao động 2019*, Law No. 45/2019/QH14)**, **Decree 145/2020/NĐ-CP (*Nghị định 145/2020/NĐ-CP*)**, **Decree 13/2023/NĐ-CP (*Nghị định 13/2023/NĐ-CP* on Personal Data Protection)**, and real enterprise HRIS practices (Paradise HR).

---

## 1. Core Attendance & Shift Terms

| English Term | Vietnamese Term | Operational Definition & System Impact |
|---|---|---|
| **Standard Working Days** | *Công chuẩn* | Monthly denominator used to compute daily/hourly rate (commonly `22` for Mon–Fri offices, `24` or `26` for factories working Saturdays, or calendar working days minus Sundays). |
| **Shift Pattern** | *Phân ca / Lịch làm việc* | Assigned schedule per employee/day: Administrative (*ca hành chính* 08:00–17:00), Morning (*ca sáng* 06:00–14:00), Afternoon (*ca chiều* 14:00–22:00), Night (*ca đêm* 22:00–06:00), Split shift (*ca gãy*). |
| **Overnight Shift** | *Ca qua đêm* | Shift starting on Day D (e.g., `22:00`) and ending on Day D+1 (`06:00`). OUT punch must be attributed to shift-start date D, not calendar date D+1. |
| **Timekeeper / Punch Log** | *Máy chấm công / Dữ liệu quẹt thẻ* | Raw biometric/RFID scan events (`IN`/`OUT`). Prone to accidental double-punches (*quẹt đúp*) within seconds and missing punches (*quên chấm công*). |
| **Grace Period** | *Phút ân hạn đi trễ* | Policy tolerance (often 5–10 min) before late deduction (*trừ đi trễ*) applies. |
| **Buddy Punching / Impossible Punch** | *Chấm công hộ / Quẹt thẻ hộ* | Fraud where a coworker scans another employee's badge. Detected when one `employee_id` punches at 2 distinct physical sites within `<= 15 minutes`. |
| **Paid days without work** | *Ngày nghỉ hưởng nguyên lương* | Public holidays (Art. 112) and approved annual / paid leave (Art. 113, 115) count toward expected base pay (`paid_off_days`). Sick, maternity and unpaid leave do not. Half days and substitute days are not handled. *Pending HR/payroll expert confirmation.* |
| **Approved OT / Leave Request** | *Đơn tăng ca / Đơn nghỉ phép đã duyệt* | Formal workflow approval required to separate legitimate OT/absence from `phantom_ot` or `missing_punch`. |

---

## 2. Vietnamese Overtime & Night-Shift Multipliers (Art. 98, Labor Code 2019)

| Work Category | Vietnamese Term | Legal Minimum Multiplier | Formula / Notes |
|---|---|---|---|
| **Normal Weekday OT** | *Tăng ca ngày thường* | **`150%`** (`1.5×`) | Applied to hours beyond standard daily shift on Mon–Fri (or Mon–Sat). |
| **Weekly Rest Day OT** | *Tăng ca ngày nghỉ hằng tuần* | **`200%`** (`2.0×`) | Typically Sunday (*Chủ nhật*) or assigned weekly rest day. |
| **Public Holiday / Paid Leave OT** | *Tăng ca ngày lễ, Tết* | **`300%`** (`3.0×`) | On top of the `100%` base paid holiday wage (total `400%` cash outlay for daily-paid workers). |
| **Night-Shift Allowance** | *Phụ cấp làm việc ban đêm* | **`+30%`** (`+0.3×`) | Applies to any working hours between **`22:00` and `06:00`**. Regular night shift = `130%`. |
| **Night Overtime (Weekday)** | *Tăng ca ban đêm ngày thường* | **`200%`** or **`210%`** | Base weekday OT (`150%`) + Night allowance (`+30%`) + Night-OT bonus (`+20%` of normal daytime rate = `200%`, or `+20%` of daytime OT rate if daytime OT was worked prior per Art. 57 Decree 145 = `210%`). |
| **Night Overtime (Weekly Rest)** | *Tăng ca ban đêm ngày nghỉ tuần* | **`270%`** | `200% + 30% + (20% × 200%) = 270%`. |
| **Night Overtime (Public Holiday)** | *Tăng ca ban đêm ngày lễ, Tết* | **`390%`** | `300% + 30% + (20% × 300%) = 390%`. |
| **Annual OT Cap** | *Trần giờ tăng ca năm* | `200h/year` (standard) / `300h/year` (special industries) | Legal compliance threshold (Art. 107) — strong SME audit selling point (*cảnh báo vượt trần OT luật định*). |

---

## 3. Payroll & Compliance Terms

| English Term | Vietnamese Term | Relevance to HR Anomaly Radar |
|---|---|---|
| **Base Salary / Contract Salary** | *Lương cơ bản / Lương hợp đồng* | Basis for hourly rate and statutory social insurance (*BHXH*). |
| **Gross Pay / Net Take-Home** | *Lương Gross / Lương thực lãnh (Net)* | Reconciled in `gold_monthly_payroll_audit` to detect `payroll_mismatch`. |
| **Phantom Overtime** | *Tăng ca ảo / Khai khống OT* | Inflated OT hours or payouts uncorrelated with shift/personal baseline (`ot_zscore >= 2.0`). |
| **Personal Income Tax (PIT)** | *Thuế thu nhập cá nhân (TNCN)* | Future `v1.x` audit scope: verify tax-exempt OT differential (*phần chênh lệch tăng ca miễn thuế TNCN*). |
| **Personal Data Protection** | *Bảo vệ dữ liệu cá nhân (Nghị định 13/2023/NĐ-CP)* | Requires explicit consent, purpose limitation, and PII anonymization before transmitting data to third-party AI APIs. |
