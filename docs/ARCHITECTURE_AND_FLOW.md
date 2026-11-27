# Kiến Trúc & Quy Trình Vận Hành Chi Tiết — HR Attendance & Payroll Anomaly Radar

> Tài liệu giải thích trọn vẹn luồng dữ liệu, logic kỹ thuật từng file và cách vận hành từ đầu đến cuối (DE → ML → GenAI → DA) giúp anh nắm chắc 100% dự án để vận hành, mở rộng và trả lời phỏng vấn.

---

## 1. Bức tranh tổng thể (End-to-End Architecture)

Hệ thống chạy theo 5 giai đoạn nối tiếp nhau, được điều phối qua entrypoint [`src/run_all.py`](../src/run_all.py) (hoặc tự động kích hoạt lần đầu khi mở Dashboard trên Streamlit Cloud):

```mermaid
flowchart TD
    S0["1. Generator<br/>src/generator/make_data.py"] -->|Parquet thô| B["Bronze Layer<br/>data/bronze/*.parquet"]
    B -->|DuckDB SQL<br/>01_silver_clean.sql| S["2. Silver Layer<br/>Quarantine • Dedup 60s • Impossible Punch • Pair IN/OUT"]
    S -->|DuckDB SQL<br/>02_gold_mart.sql| G["3. Gold Layer<br/>Daily KPI • Payroll Audit • DQ Summary"]
    G -->|Isolation Forest + Rules<br/>src/ml/detector.py| M["4. Anomaly Engine<br/>gold_anomalies.parquet + Model Metrics"]
    M -->|JSON Context<br/>src/ai/explainer.py| AI["5a. GenAI Copilot<br/>Gemini API + Deterministic Fallback"]
    G --> UI["5b. Streamlit + Plotly Dashboard<br/>src/dashboard/app.py"]
    M --> UI
    AI --> UI
```

---

## 2. Giai đoạn 1 — Sinh dữ liệu giả lập (`src/generator/make_data.py`)

**Mục đích:** Tạo dữ liệu doanh nghiệp giống thực tế nhưng **100% giả lập** (không lộ thông tin công ty/nhân sự thật) và có sẵn đáp án đúng (`ground_truth`) để đo độ chính xác của mô hình ML.

### Dữ liệu sinh ra tại `data/bronze/` (mặc định 500 nhân viên × 6 tháng):
| File | Số dòng mẫu | Nội dung |
|---|---:|---|
| `employees.parquet` | 500 | Mã NV, tên, 6 phòng ban, địa điểm làm việc (`PLANT_HCM`, `PLANT_BD`, `OFFICE_Q1`), lương cơ bản, đơn giá giờ, ca chuẩn `08:00–17:00`. |
| `raw_attendance_logs.parquet` | ~126,500 | Log quẹt thẻ chi tiết (`log_id`, `employee_id`, `punch_time`, `punch_type`, `site`, `device_id`). |
| `raw_payroll.parquet` | 3,000 | Bảng lương tháng (`500 × 6`): công báo cáo, giờ OT báo cáo, tiền OT đã trả, lương gross đã trả. |
| `ground_truth_anomalies.parquet` | ~1,650 | Danh sách nhãn bất thường cố tình tiêm vào để chấm điểm Precision / Recall / F1. |

### 2 nhóm "lỗi" cố tình tiêm vào dữ liệu thô:
1. **Lỗi dữ liệu (Dirty Data — để kiểm chứng tầng DE):**
   - **~1.5% log quẹt trùng:** Cùng nhân viên, cùng máy, quẹt 2 lần liên tiếp trong vòng `15–55 giây`.
   - **~0.25% log hỏng schema:** `employee_id = NULL` hoặc `punch_type = 'UNKNOWN'`.
2. **5 bất thường nghiệp vụ (Business Anomalies — để kiểm chứng tầng ML/AI):**
   - `impossible_punch`: Quẹt thẻ ở 2 chi nhánh/nhà máy khác nhau chỉ cách nhau `3–9 phút` (dấu hiệu quẹt hộ / chia sẻ thẻ).
   - `phantom_ot`: Giờ tăng ca tăng đột biến `3.5–6.0h/ngày` so với thói quen bình thường.
   - `missing_punch`: Có quẹt `IN` nhưng mất quẹt `OUT` (~0.8% số ngày công).
   - `chronic_lateness`: Nhóm nhân sự cố định đi trễ `35–70 phút` lặp lại vào Thứ 2 / Thứ 6.
   - `payroll_mismatch`: ~2.5% dòng lương có `paid_ot_pay_vnd` bị đội lên bất thường (+1.8M đến +5.5M VND) so với công chấm thực tế.

---

## 3. Giai đoạn 2 — Data Engineering: Medallion ETL trên DuckDB

**Files phụ trách:** [`src/etl/pipeline.py`](../src/etl/pipeline.py), [`sql/01_silver_clean.sql`](../sql/01_silver_clean.sql), [`sql/02_gold_mart.sql`](../sql/02_gold_mart.sql)

### Tại sao dùng DuckDB + Parquet?
- **DuckDB** là hệ quản trị OLAP nhúng (in-process), chạy SQL phân tích hàng trăm nghìn dòng trong <1 giây, đọc/ghi trực tiếp file **Parquet** (định dạng cột chuẩn ngành Data Engineering) mà không cần cài server nặng.

### Luồng xử lý theo kiến trúc Medallion (3 tầng):

#### A. Bronze Layer (Dữ liệu thô nguyên bản)
- `pipeline.py` nạp 3 file Parquet thô vào DuckDB (`bronze_employees`, `bronze_attendance_logs`, `bronze_payroll`) mà không sửa đổi gì, đảm bảo truy vết được nguồn gốc (lineage).

#### B. Silver Layer (`sql/01_silver_clean.sql` — Làm sạch & Chuẩn hóa)
Gồm 4 bảng xử lý tuần tự:
1. **`silver_quarantine_logs` (Cổng kiểm soát chất lượng — Data Quality Gate):**
   - Tách riêng các dòng có `employee_id IS NULL`, `punch_time IS NULL`, `punch_type NOT IN ('IN','OUT')`, hoặc mã nhân viên không tồn tại trong danh mục.
   - Gắn nhãn `reject_reason` (`NULL_EMPLOYEE_ID`, `INVALID_PUNCH_TYPE`...) để hiển thị trên Dashboard giám sát dữ liệu, không làm sập pipeline.
2. **`silver_dedup_logs` (Khử trùng lặp bằng SQL Window Function):**
   - Dùng `LAG(punch_time) OVER (PARTITION BY employee_id, punch_type, site ORDER BY punch_time)` tính khoảng cách thời gian giữa 2 lần quẹt liên tiếp.
   - Nếu `<= 60 giây` → đánh cờ `is_duplicate = TRUE` và loại khỏi tập sạch.
3. **`silver_impossible_punches` (Phát hiện di chuyển bất khả thi):**
   - Dùng `LAG(site)` và `LAG(punch_time)` trong cùng ngày của từng nhân viên.
   - Nếu `site <> prev_site` và khoảng cách `<= 15 phút (900 giây)` → ghi nhận vi phạm `impossible_punch`.
4. **`silver_daily_attendance` (Ghép cặp ca làm việc trong ngày):**
   - Gom theo `(employee_id, work_date)`: lấy `MIN(punch_time)` cho `IN` và `MAX(punch_time)` cho `OUT`.
   - Tính các chỉ số công ngày:
     - `late_minutes`: Số phút đi trễ so với `shift_start_hour` (08:00).
     - `worked_hours`: Tổng giờ làm trừ 1 tiếng nghỉ trưa.
     - `ot_hours`: Số giờ làm thêm sau `shift_end_hour` (17:00).
     - `worked_day`: `1.0` nếu đủ cặp IN/OUT, `0.5` nếu thiếu 1 đầu (`is_missing_punch = TRUE`).

#### C. Gold Layer (`sql/02_gold_mart.sql` — Bảng dữ liệu phục vụ BI & ML)
1. **`gold_daily_kpi`:** Tính thêm đường cơ sở cá nhân (personal baseline) gồm `emp_avg_ot`, `emp_std_ot`, `emp_severe_late_days` và chỉ số thống kê **`ot_zscore`** = `(ot_hours - emp_avg_ot) / emp_std_ot`.
2. **`gold_monthly_payroll_audit`:** Tổng hợp công/OT thực tế từ `silver_daily_attendance` theo tháng, tính ngược ra **lương gross chuẩn (`calc_expected_gross_vnd`)**, rồi đối soát với **lương thực chi (`paid_gross_vnd`)** để ra:
   - `payroll_variance_vnd` = Thực chi − Tính chuẩn
   - `payroll_variance_pct` = `% chênh lệch trên lương cơ bản`
3. **`gold_data_quality_summary`:** Tổng hợp tỷ lệ dữ liệu sạch (`clean_rate_pct`), số dòng bị cách ly, số dòng trùng đã loại.

Tất cả bảng Silver & Gold đều được export ra `.parquet` để tầng ML và Dashboard đọc siêu nhanh.

---

## 4. Giai đoạn 3 — Hybrid ML Anomaly Detection (`src/ml/detector.py`)

**Tại sao dùng Hybrid (ML + Business Rules)?**
- Nếu chỉ dùng **Rule cứng**: dễ bỏ sót bất thường đa biến (VD: tổ hợp giờ làm + số lần quẹt + Z-score lệch nhẹ nhưng bất thường tổng thể).
- Nếu chỉ dùng **ML thuần (Unsupervised)**: khó giải thích cho phòng HR *tại sao* nhân viên đó bị cảnh báo.
- **Hybrid** kết hợp cả 2: vừa phát hiện sâu bằng `IsolationForest`, vừa gắn đúng loại lỗi nghiệp vụ + lý do rõ ràng (`evidence`).

### Cơ chế hoạt động:
1. **Chuẩn hóa đặc trưng (`StandardScaler`):** Đưa các cột khác đơn vị (`late_minutes`, `ot_hours`, `ot_zscore`, `worked_hours`, `punch_count`) về cùng thang đo trước khi đưa vào ML.
2. **Huấn luyện 2 mô hình `IsolationForest` (`scikit-learn`):**
   - Mô hình 1 trên `gold_daily_kpi` (phát hiện bất thường chấm công ngày).
   - Mô hình 2 trên `gold_monthly_payroll_audit` (phát hiện lệch bảng lương tháng).
   - Chuyển đổi `decision_function` thành điểm `ml_score_norm` từ `0 → 100`.
3. **Chấm điểm rủi ro (`risk_score` 0–100) & Phân cấp (`severity`):**
   - `>= 85`: **Critical** (VD: `impossible_punch`, `payroll_mismatch`, `phantom_ot` nặng)
   - `70 – 84.9`: **High** (VD: `missing_punch`, `phantom_ot` vừa)
   - `< 70`: **Medium** (VD: `chronic_lateness`)
4. **Tự động chấm điểm mô hình (Evaluation):**
   - So sánh tập cảnh báo `gold_anomalies.parquet` với `ground_truth_anomalies.parquet` để tính **True Positives, False Positives, False Negatives, Precision, Recall, F1 Score** cho từng loại bất thường và lưu vào `gold_model_metrics.parquet`.

---

## 5. Giai đoạn 4 — GenAI Audit Copilot (`src/ai/explainer.py`)

**Mục đích:** Thay vì bắt HR Manager tự đọc 1,600 dòng bảng Excel, hệ thống tự động tóm tắt thành 1 bản **Executive Audit Brief** (tóm tắt rủi ro, tiền VND bị ảnh hưởng, nguyên nhân gốc và 3 hành động ưu tiên).

### Cách thiết kế an toàn & tối ưu chi phí:
1. **Không gửi raw data lên LLM:** Hàm `_build_context()` chỉ nén dữ liệu thành 1 JSON nhỏ gồm các chỉ số tổng hợp (tổng alert, số Critical/High, tổng tiền variance VND, top 3 phòng ban, top 5 case nặng nhất). → **Tiết kiệm token + bảo vệ dữ liệu nhạy cảm**.
2. **Đọc API key linh hoạt (`_get_secret`):**
   - Chạy local: đọc từ file `.env` (`GEMINI_API_KEY`).
   - Chạy trên Streamlit Cloud: tự động đọc từ `st.secrets`.
3. **Cơ chế Graceful Fallback (Không bao giờ crash):**
   - Nếu có `GEMINI_API_KEY` hợp lệ → gọi `google-genai` (`gemini-2.0-flash`) sinh phân tích AI trực tiếp.
   - Nếu chưa cấu hình key / hết quota / lỗi mạng → tự động chuyển sang `_fallback_brief()` tạo báo cáo chuẩn xác 100% từ dữ liệu thực và ghi rõ trạng thái `Engine: Fallback`.

---

## 6. Giai đoạn 5 — Interactive Dashboard & Cloud (`src/dashboard/app.py`)

### Luồng chạy khi người dùng mở link Streamlit Cloud:
1. Hàm `load_marts()` có gắn `@st.cache_data` (lưu RAM để mỗi lần bấm filter phản hồi tức thì, không đọc đĩa lại).
2. **Auto-Bootstrap:** Nếu trên server cloud chưa có file `data/gold/gold_anomalies.parquet` (do `data/` nằm trong `.gitignore`), app tự gọi `run_full_pipeline()` trong ~5 giây để sinh data → chạy DuckDB ETL → chạy ML ngay lần load đầu tiên.
3. **Sidebar Filters:** Lọc đồng thời theo `Department`, `Year-Month`, `Severity`, `Anomaly Type`. Mọi KPI và biểu đồ ở cả 3 tab tự động cập nhật theo bộ lọc.
4. **3 Tab chức năng:**
   - **Tab 1 — Executive Overview:** Xu hướng OT theo tháng/phòng ban (Line chart), Heatmap đi trễ theo Phòng ban × Thứ trong tuần, Biểu đồ chênh lệch lương theo phòng ban (Bar chart).
   - **Tab 2 — Anomaly Radar & AI Copilot:** Biểu đồ phân bổ cảnh báo theo loại & mức độ nghiêm trọng, nút bấm gọi **GenAI Audit Copilot**, và bảng **Priority Anomaly Queue** xếp từ rủi ro cao nhất xuống thấp nhất.
   - **Tab 3 — Pipeline & Model Quality:** Thẻ giám sát Data Quality (`Raw logs`, `Quarantined`, `Duplicates removed`, `Clean rate`), biểu đồ nguyên nhân lỗi bị chặn, và bảng **Precision / Recall / F1** của mô hình ML.

---

## 7. Giai đoạn 6 — Kiểm thử tự động & CI (`tests/test_pipeline.py`, `.github/workflows/ci.yml`)

- **`pytest`** chạy bài test end-to-end trong thư mục tạm `tmp_path` (60 NV × 2 tháng) để xác minh trong ~5 giây:
  1. Generator sinh đúng số lượng nhân viên & bảng lương (`60 × 2 = 120`).
  2. DuckDB ETL bắt được dòng quarantine, khử được log trùng, tỷ lệ sạch hợp lý.
  3. ML Detector phát hiện đủ các loại lỗi chính và đạt `Precision >= 0.90`, `Recall >= 0.90` cho `payroll_mismatch`.
  4. AI Explainer chạy mượt không lỗi dù không có API key.
- **GitHub Actions (`.github/workflows/ci.yml`):** Tự động chạy `pytest -v` mỗi khi anh `git push` lên nhánh `main` hoặc mở Pull Request.

---

## 8. Bộ câu hỏi phỏng vấn hay gặp & Gợi ý trả lời

1. **"Tại sao em chọn DuckDB thay vì PostgreSQL/Spark cho dự án này?"**
   - *Trả lời:* Dữ liệu mức 100K–vài triệu dòng là quy mô single-node OLAP; DuckDB chạy in-process trên Parquet nhanh hơn nhiều, không tốn hạ tầng server, dễ deploy miễn phí lên Cloud, và toàn bộ SQL chuẩn ANSI nên sau này scale lên Snowflake/BigQuery/PostgreSQL chuyển đổi rất nhẹ.
2. **"Làm sao em xử lý log máy chấm công bị quẹt đúp (double punch)?"**
   - *Trả lời:* Dùng SQL Window Function `LAG(punch_time)` phân vùng theo `(employee_id, punch_type, site)` ở tầng Silver; các bản ghi cách nhau `<= 60 giây` được gắn cờ `is_duplicate` trước khi ghép cặp `IN/OUT`.
3. **"Nếu máy chấm công đẩy dòng rác (thiếu mã NV hoặc sai loại quẹt) thì pipeline có gãy không?"**
   - *Trả lời:* Không. Em thiết kế Data Quality Gate tách toàn bộ bản ghi không đạt chuẩn sang bảng `silver_quarantine_logs` kèm `reject_reason`, vẫn đảm bảo pipeline chạy tiếp và đo được `Clean Rate %` trên Dashboard.
4. **"Tại sao lại dùng Isolation Forest kết hợp Rule mà không dùng Deep Learning?"**
   - *Trả lời:* Dữ liệu dạng bảng (tabular) và bất thường trong HR thường không có nhãn sẵn trong thực tế (unsupervised). Isolation Forest rất mạnh cho tabular anomaly detection, chạy nhanh, kết hợp thêm Rule nghiệp vụ giúp giải thích rõ ràng (`explainability`) cho phòng HR và kế toán.
5. **"Gửi dữ liệu lương lên Gemini API có sợ lộ dữ liệu nhạy cảm không?"**
   - *Trả lời:* Em không gửi dữ liệu chi tiết từng dòng lương hay PII thật lên LLM — chỉ gửi JSON thống kê tổng hợp (số lượng cảnh báo, tổng chênh lệch, mã alert ẩn danh), đồng thời có cơ chế Fallback nội bộ nếu môi trường doanh nghiệp không cho gọi API ngoài.
6. **"Nếu triển khai thực tế vào doanh nghiệp 5,000 nhân viên thì cần nâng cấp gì?"**
   - *Trả lời:* Chuyển từ batch full-refresh sang **Incremental Load** (theo ngày/watermark), đặt lịch chạy bằng **Airflow/Prefect**, tách kho dữ liệu sang **PostgreSQL/ClickHouse/BigQuery**, và thêm phân quyền xem theo trưởng bộ phận (RBAC).
