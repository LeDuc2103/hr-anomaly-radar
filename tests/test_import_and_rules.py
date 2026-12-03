"""API access control, import parsing, paid days off and stable alert ids."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.api.main import app, tenant_api_key
from src.etl.connectors import (
    normalize_attendance_df,
    normalize_employees_df,
    normalize_payroll_df,
    parse_datetimes,
)
from src.etl.pipeline import run_etl
from src.etl.schema_drift import apply_schema_mapping
from src.generator.make_data import build_vn_holidays_df
from src.ml.detector import detect_anomalies


def test_api_is_closed_without_key_and_tenant_keys_are_scoped(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(app)
    monkeypatch.delenv("RADAR_API_KEY", raising=False)
    assert client.delete("/api/v1/tenants/acme").status_code == 503
    monkeypatch.setenv("RADAR_API_KEY", "admin")
    own = {"X-API-Key": tenant_api_key("admin", "acme")}
    assert client.get("/api/v1/tenants/acme/anomalies").status_code == 401
    assert client.get("/api/v1/tenants/acme/anomalies", headers=own).status_code == 404  # authorised, no data
    assert client.delete("/api/v1/tenants/other", headers=own).status_code == 401
    assert client.get("/api/v1/tenants", headers=own).status_code == 401
    assert client.get("/api/v1/tenants", headers={"X-API-Key": "admin"}).status_code == 200
    assert "active_tenants" not in client.get("/health").json()


def test_numeric_ids_with_blanks_match_across_files() -> None:
    att = pd.DataFrame({"Ma_NV": [101, None], "Ngay_Gio": ["1/9/2026 08:00"] * 2, "Vao_Ra": [0, 1]})
    norm, _ = normalize_attendance_df(att)
    assert norm["employee_id"].tolist()[0] == "101" and pd.isna(norm["employee_id"].tolist()[1])
    assert norm["punch_type"].tolist() == ["IN", "OUT"]
    assert norm["punch_time"][0] == pd.Timestamp("2026-09-01 08:00")
    emp, _ = normalize_employees_df(pd.DataFrame({"Ma_NV": [101], "Luong_Co_Ban": ["14.560.000"]}))
    assert (emp["employee_id"][0], emp["base_salary_vnd"][0]) == ("101", 14_560_000)
    drifted = apply_schema_mapping(att, {"employee_id": "Ma_NV", "punch_time": "Ngay_Gio", "punch_type": "Vao_Ra"})
    assert drifted["employee_id"].tolist()[0] == "101"


def test_dates_months_and_money_formats() -> None:
    parsed = parse_datetimes(pd.Series(["2026-09-01 08:00:00", "1/9/2026", "13-09-2026"]))
    assert [d.strftime("%m-%d") for d in parsed] == ["09-01", "09-01", "09-13"]
    pay, _ = normalize_payroll_df(
        pd.DataFrame({"Ma_NV": ["A", "B", "C"], "Thang": ["09/2026", "2026-09", datetime(2026, 9, 1)],
                      "Cong_Thuc_Te": ["2,5", "22", None], "Luong_Gross": ["14,560,000", "14.560.000 đ", 14560000]})
    )
    assert pay["year_month"].tolist() == ["2026-09"] * 3
    assert pay["paid_gross_vnd"].tolist() == [14_560_000] * 3
    assert pay["reported_work_days"].tolist() == [2.5, 22.0, 0.0]


@pytest.mark.parametrize("bad", [{"Luong_Gross": "abc"}, {"Luong_Gross": None}, {"Thang": "September"}])
def test_bad_payroll_values_are_rejected(bad: dict) -> None:
    row = {"Ma_NV": "A", "Thang": "2026-09", "Luong_Gross": 1, **bad}
    with pytest.raises(ValueError):
        normalize_payroll_df(pd.DataFrame([row]))


def test_missing_salary_is_rejected() -> None:
    with pytest.raises(ValueError, match="base salary"):
        normalize_employees_df(pd.DataFrame({"Ma_NV": ["A"]}))


def test_holidays_and_paid_leave_are_paid_and_alert_ids_survive_new_data(tmp_path: Path) -> None:
    emp, _ = normalize_employees_df(
        pd.DataFrame({"Ma_NV": ["A", "B"], "Luong_Co_Ban": [22_000_000] * 2, "Cong_Chuan": [22] * 2})
    )
    emp.to_parquet(tmp_path / "employees.parquet", index=False)
    build_vn_holidays_df().to_parquet(tmp_path / "vn_holidays.parquet", index=False)
    logs = pd.DataFrame(
        [{"log_id": i, "employee_id": e, "punch_time": datetime(2026, 9, 7, h), "punch_type": t, "site": "S", "device_id": "D"}
         for i, (e, h, t) in enumerate([("A", 8, "IN"), ("A", 17, "OUT"), ("B", 8, "IN")], 1)]
    )
    logs.to_parquet(tmp_path / "raw_attendance_logs.parquet", index=False)
    pd.DataFrame(
        {"employee_id": ["A", "A", "A"], "work_date": [date(2026, 9, d) for d in (8, 9, 10)],
         "approved_ot_hours": [0.0] * 3, "leave_type": ["Annual", "Phép năm", "Nghỉ không lương"]}
    ).to_parquet(tmp_path / "approved_ot_leave.parquet", index=False)
    # 1 worked + 2 holidays + 2 paid leave days, at 1,000,000 per day
    pay = pd.DataFrame({"employee_id": ["A", "B"], "year_month": ["2026-09"] * 2, "reported_work_days": [1.0] * 2,
                        "reported_ot_hours": [0.0] * 2, "paid_night_allowance_vnd": [0.0] * 2,
                        "paid_ot_pay_vnd": [0.0] * 2, "paid_gross_vnd": [5_000_000.0, 9_000_000.0]})
    pay.to_parquet(tmp_path / "raw_payroll.parquet", index=False)

    def audit() -> pd.DataFrame:
        run_etl(bronze_dir=tmp_path, silver_dir=tmp_path, gold_dir=tmp_path, db_path=tmp_path / "t.duckdb")
        return detect_anomalies(gold_dir=tmp_path, bronze_dir=tmp_path)[0]

    first = audit()
    gold = pd.read_parquet(tmp_path / "gold_monthly_payroll_audit.parquet").set_index("employee_id")
    assert gold.loc["A", "paid_off_days"] == 4.0
    assert gold.loc["A", "payroll_variance_vnd"] == 0.0

    def key(df: pd.DataFrame) -> dict:
        return {(r.employee_id, str(r.work_date)[:10], r.anomaly_type): r.alert_id for r in df.itertuples()}

    # a new employee's earlier, higher-ranked alert must not renumber existing ones
    pay.assign(paid_gross_vnd=[40_000_000.0, 9_000_000.0]).to_parquet(tmp_path / "raw_payroll.parquet", index=False)
    second = audit()
    assert len(second) > len(first)
    assert all(key(second)[k] == v for k, v in key(first).items())
