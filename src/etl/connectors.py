"""Level 2 Connectors: Vietnamese Timekeeper & HRIS export presets (ZKTeco, Paradise HR, MISA AMIS)."""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any

import pandas as pd

CONNECTOR_PRESETS: dict[str, str] = {
    "auto": "Auto-Detect (Schema Drift Fuzzy Mapper)",
    "zkteco_ronald_jack": "ZKTeco BioTime / Ronald Jack (Vietnamese Timekeeper)",
    "paradise_hr": "Paradise HR / Vietinsoft (Enterprise HRIS Export)",
    "misa_amis_excel": "MISA AMIS / Vietnamese SME Payroll Excel",
}

EMPLOYEE_SCHEMA: dict[str, list[str]] = {
    "employee_id": ["employee_id", "employeeid", "emp_id", "emp_code", "ma_nv", "manv", "ma_nhan_vien", "ac_no"],
    "full_name": ["full_name", "fullname", "ho_ten", "ho_va_ten", "ten_nv", "employee_name", "name"],
    "department": ["department", "departmentname", "dept", "phong_ban", "bo_phan", "don_vi"],
    "home_site": ["home_site", "site", "branch", "branchid", "chi_nhanh", "nha_may", "dia_diem"],
    "shift_code": ["shift_code", "shift", "ca_lam", "ma_ca", "shiftcode"],
    "standard_work_days": ["standard_work_days", "std_days", "cong_chuan", "ngay_cong_chuan"],
    "base_salary_vnd": ["base_salary_vnd", "base_salary", "basic_salary", "actualmonthlybasic", "luong_co_ban", "luong_hop_dong", "salary"],
}

ATTENDANCE_SCHEMA: dict[str, list[str]] = {
    "employee_id": ["employee_id", "employeeid", "emp_id", "emp_code", "ma_nv", "manv", "ma_nhan_vien", "ma_cham_cong", "ac_no"],
    "punch_time": ["punch_time", "scan_time", "check_time", "checktime", "time", "datetime", "ngay_gio", "gio_quet", "thoi_gian", "atttime"],
    "punch_type": ["punch_type", "io_flag", "inout", "direction", "in_out", "state", "vao_ra", "loai_quet", "trang_thai", "loai_cham_cong"],
    "site": ["site", "branch", "branchid", "location", "chi_nhanh", "nha_may", "factory"],
    "device_id": ["device_id", "terminal", "machine", "machine_id", "machineno", "may_cham_cong", "ten_may"],
}

PAYROLL_SCHEMA: dict[str, list[str]] = {
    "employee_id": ["employee_id", "employeeid", "emp_id", "emp_code", "ma_nv", "manv", "ma_nhan_vien"],
    "year_month": ["year_month", "month", "ky_luong", "thang", "period"],
    "reported_work_days": ["reported_work_days", "work_days", "actual_work_days", "ngay_cong", "cong_thuc_te"],
    "reported_ot_hours": ["reported_ot_hours", "ot_hours", "gio_ot", "gio_tang_ca", "tong_ot"],
    "paid_night_allowance_vnd": ["paid_night_allowance_vnd", "night_allowance", "nsamount", "phu_cap_ca_dem", "phu_cap_dem"],
    "paid_ot_pay_vnd": ["paid_ot_pay_vnd", "ot_pay", "otamount", "tien_ot", "tien_tang_ca", "luong_ot"],
    "paid_gross_vnd": ["paid_gross_vnd", "gross_pay", "grosstakehome", "tong_luong_gross", "luong_gross", "thuc_lanh", "total_gross"],
}

APPROVED_REQUEST_SCHEMA: dict[str, list[str]] = {
    "employee_id": ["employee_id", "employeeid", "emp_id", "ma_nv", "ma_nhan_vien"],
    "work_date": ["work_date", "date", "ngay", "attdate", "ngay_lam_viec"],
    "approved_ot_hours": ["approved_ot_hours", "ot_approved", "gio_ot_duyet", "so_gio_ot"],
    "leave_type": ["leave_type", "leave", "loai_nghi", "ly_do", "reason"],
}


def _norm_ascii(col: str) -> str:
    """Normalize Vietnamese/English header names for reliable matching."""
    vn_map = str.maketrans(
        "àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ",
        "aaaaaaaaaaaaaaaaaeeeeeeeeeeeiiiiiooooooooooooooooouuuuuuuuuuuyyyyyd",
    )
    cleaned = col.lower().strip().translate(vn_map)
    return "".join(ch if ch.isalnum() else "_" for ch in cleaned).strip("_")


def map_columns_generic(df: pd.DataFrame, schema: dict[str, list[str]]) -> tuple[pd.DataFrame, dict[str, str | None]]:
    """Auto-map incoming DataFrame columns to canonical schema using exact, alias, and fuzzy matching."""
    norm_to_raw = {_norm_ascii(c): c for c in df.columns}
    mapping: dict[str, str | None] = {}
    used: set[str] = set()

    for canonical, aliases in schema.items():
        if canonical in norm_to_raw and norm_to_raw[canonical] not in used:
            mapping[canonical] = norm_to_raw[canonical]
            used.add(norm_to_raw[canonical])
            continue

        matched = None
        for alias in aliases:
            a_norm = _norm_ascii(alias)
            if a_norm in norm_to_raw and norm_to_raw[a_norm] not in used:
                matched = norm_to_raw[a_norm]
                break

        if matched is None:
            best_score = 0.0
            for norm, raw in norm_to_raw.items():
                if raw in used:
                    continue
                score = max(SequenceMatcher(None, norm, _norm_ascii(a)).ratio() for a in aliases)
                if score > best_score and score >= 0.65:
                    best_score = score
                    matched = raw

        mapping[canonical] = matched
        if matched:
            used.add(matched)

    rename_map = {src: dst for dst, src in mapping.items() if src and src in df.columns}
    out = df[list(rename_map.keys())].rename(columns=rename_map).copy()
    for col in schema:
        if col not in out.columns:
            out[col] = None
    return out, mapping


def normalize_employees_df(
    raw_df: pd.DataFrame,
    default_std_days: int = 22,
    default_shift: str = "ADMIN",
) -> tuple[pd.DataFrame, dict[str, Any]]:
    df, mapping = map_columns_generic(raw_df, EMPLOYEE_SCHEMA)
    df["employee_id"] = df["employee_id"].astype(str).str.strip()
    df["full_name"] = df["full_name"].fillna(df["employee_id"]).astype(str).str.strip()
    df["department"] = df["department"].fillna("General").astype(str).str.strip()
    df["home_site"] = df["home_site"].fillna("OFFICE_Q1").astype(str).str.strip()

    shift_norm = (
        df["shift_code"]
        .fillna(default_shift)
        .astype(str)
        .str.strip()
        .str.upper()
        .replace(
            {
                "CA HANH CHINH": "ADMIN",
                "HANH CHINH": "ADMIN",
                "HC": "ADMIN",
                "CA SANG": "DAY_SHIFT",
                "CA NGAY": "DAY_SHIFT",
                "DAY": "DAY_SHIFT",
                "CA DEM": "NIGHT_SHIFT",
                "NIGHT": "NIGHT_SHIFT",
            }
        )
    )
    df["shift_code"] = shift_norm.where(shift_norm.isin(["ADMIN", "DAY_SHIFT", "NIGHT_SHIFT"]), default_shift)
    df["standard_work_days"] = pd.to_numeric(df["standard_work_days"], errors="coerce").fillna(default_std_days).astype(int)
    df["base_salary_vnd"] = pd.to_numeric(df["base_salary_vnd"], errors="coerce").fillna(15_000_000).astype(float).round(0).astype(int)
    df["hourly_rate_vnd"] = (df["base_salary_vnd"] / (df["standard_work_days"] * 8.0)).round(2)

    shift_hours = {
        "ADMIN": (8, 17, 1.0),
        "DAY_SHIFT": (6, 14, 0.0),
        "NIGHT_SHIFT": (22, 6, 0.0),
    }
    df["shift_start_hour"] = df["shift_code"].map(lambda s: shift_hours[s][0]).astype(int)
    df["shift_end_hour"] = df["shift_code"].map(lambda s: shift_hours[s][1]).astype(int)
    df["break_hours"] = df["shift_code"].map(lambda s: shift_hours[s][2]).astype(float)

    cols = [
        "employee_id",
        "full_name",
        "department",
        "home_site",
        "shift_code",
        "standard_work_days",
        "base_salary_vnd",
        "hourly_rate_vnd",
        "shift_start_hour",
        "shift_end_hour",
        "break_hours",
    ]
    return df[cols].drop_duplicates(subset=["employee_id"]).reset_index(drop=True), mapping


def normalize_attendance_df(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    df, mapping = map_columns_generic(raw_df, ATTENDANCE_SCHEMA)
    # Keep actual NaNs as None for employee_id so quarantine catches them
    df["employee_id"] = df["employee_id"].where(df["employee_id"].notna(), None)
    df.loc[df["employee_id"].notna(), "employee_id"] = df.loc[df["employee_id"].notna(), "employee_id"].astype(str).str.strip()

    raw_ts = df["punch_time"].astype(str).str.strip()
    uses_vn_slash = raw_ts.str.contains(r"^\d{2}/\d{2}/\d{4}", regex=True, na=False).any()
    df["punch_time"] = pd.to_datetime(df["punch_time"], errors="coerce", dayfirst=uses_vn_slash, format="mixed")

    df["punch_type"] = (
        df["punch_type"]
        .astype(str)
        .str.strip()
        .str.upper()
        .replace(
            {
                "CHECKIN": "IN",
                "CHECK_IN": "IN",
                "CHECK-IN": "IN",
                "C/IN": "IN",
                "VÀO": "IN",
                "VAO": "IN",
                "I": "IN",
                "1": "IN",
                "CHECKOUT": "OUT",
                "CHECK_OUT": "OUT",
                "CHECK-OUT": "OUT",
                "C/OUT": "OUT",
                "RA": "OUT",
                "O": "OUT",
                "0": "OUT",
            }
        )
    )
    df["site"] = df["site"].fillna("OFFICE_Q1").astype(str).str.strip()
    df["device_id"] = df["device_id"].fillna("DEVICE_01").astype(str).str.strip()
    df["log_id"] = range(1, len(df) + 1)
    return df[["log_id", "employee_id", "punch_time", "punch_type", "site", "device_id"]], mapping


def normalize_payroll_df(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    df, mapping = map_columns_generic(raw_df, PAYROLL_SCHEMA)
    df["employee_id"] = df["employee_id"].astype(str).str.strip()
    df["year_month"] = df["year_month"].astype(str).str.strip().str.slice(0, 7)
    for col in (
        "reported_work_days",
        "reported_ot_hours",
        "paid_night_allowance_vnd",
        "paid_ot_pay_vnd",
        "paid_gross_vnd",
    ):
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0).astype(float)
    cols = [
        "employee_id",
        "year_month",
        "reported_work_days",
        "reported_ot_hours",
        "paid_night_allowance_vnd",
        "paid_ot_pay_vnd",
        "paid_gross_vnd",
    ]
    return df[cols], mapping


def normalize_approved_requests_df(raw_df: pd.DataFrame | None) -> pd.DataFrame:
    if raw_df is None or raw_df.empty:
        return pd.DataFrame(columns=["employee_id", "work_date", "approved_ot_hours", "leave_type"])
    df, _ = map_columns_generic(raw_df, APPROVED_REQUEST_SCHEMA)
    df["employee_id"] = df["employee_id"].astype(str).str.strip()
    raw_dt = df["work_date"].astype(str).str.strip()
    uses_vn = raw_dt.str.contains(r"^\d{2}/\d{2}/\d{4}", regex=True, na=False).any()
    df["work_date"] = pd.to_datetime(df["work_date"], errors="coerce", dayfirst=uses_vn, format="mixed").dt.date
    df["approved_ot_hours"] = pd.to_numeric(df["approved_ot_hours"], errors="coerce").fillna(0.0)
    df["leave_type"] = df["leave_type"].astype(object).fillna("").astype(str).str.strip()
    return df[["employee_id", "work_date", "approved_ot_hours", "leave_type"]].dropna(subset=["work_date"])
