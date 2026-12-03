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


def clean_ids(values: pd.Series) -> pd.Series:
    """Employee IDs as text; Excel turns 101 into 101.0 when the column has blanks."""
    ids = values.astype("string").str.strip().str.replace(r"\.0$", "", regex=True)
    return ids.mask(ids == "")


def parse_datetimes(values: pd.Series) -> pd.Series:
    """ISO or Vietnamese day-first (d/M/yyyy). Unparseable values become NaT."""
    text = values.astype("string").str.strip()
    day_first = text.str.match(r"\d{1,2}[/-]\d{1,2}[/-]\d{4}").fillna(False).astype(bool)
    out = pd.Series(pd.NaT, index=values.index, dtype="datetime64[us]")
    for mask, dayfirst in ((day_first, True), (~day_first, False)):
        if mask.any():
            out[mask] = pd.to_datetime(text[mask], errors="coerce", dayfirst=dayfirst, format="mixed")
    return out


def normalize_punch_type(values: pd.Series) -> pd.Series:
    """Map device codes to IN/OUT. Numeric states follow ZKTeco / Paradise HR: 0 = in, 1 = out."""
    codes = values.astype(str).str.strip().str.upper().str.replace(r"\.0$", "", regex=True)
    ins = ["CHECKIN", "CHECK_IN", "CHECK-IN", "C/IN", "VÀO", "VAO", "I", "0"]
    outs = ["CHECKOUT", "CHECK_OUT", "CHECK-OUT", "C/OUT", "RA", "O", "1"]
    return codes.replace({**{c: "IN" for c in ins}, **{c: "OUT" for c in outs}})


def parse_year_month(values: pd.Series) -> pd.Series:
    """Payroll period as YYYY-MM from 2026-09, 09/2026, or a full date."""
    text = values.astype("string").str.strip()
    out = text.str.replace(r"^(\d{1,2})[/-](\d{4})$", lambda m: f"{m[2]}-{int(m[1]):02d}", regex=True)
    full_date = ~out.str.fullmatch(r"\d{4}-\d{2}").fillna(False).astype(bool)
    has_year = text.str.contains(r"\d{4}").fillna(False).astype(bool)  # "September" alone is not a period
    out[full_date] = parse_datetimes(text[full_date].where(has_year[full_date])).dt.strftime("%Y-%m")
    bad = out.isna() | ~out.str.fullmatch(r"\d{4}-(0[1-9]|1[0-2])").fillna(False).astype(bool)
    if bad.any():
        raise ValueError(f"Unreadable payroll month(s): {text[bad].head(3).tolist()}. Use YYYY-MM or MM/YYYY.")
    return out


def parse_numbers(values: pd.Series, label: str, money: bool = False, required: bool = False) -> pd.Series:
    """Numbers with VN/US formatting. Bad text is rejected, never silently zero. Blank = 0 unless required."""
    if pd.api.types.is_numeric_dtype(values):
        numbers = values.astype(float)
        blank = numbers.isna()
    else:
        text = values.astype("string").str.strip().str.replace(r"(?i)\s|vnd|vnđ|đ|₫", "", regex=True)
        blank = text.isna() | text.isin(["", "-"])
        if money:  # 14,560,000 and 14.560.000 are thousands separators
            us = text.str.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?").fillna(False).astype(bool)
            vn = text.str.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?").fillna(False).astype(bool)
            text[us] = text[us].str.replace(",", "")
            text[vn] = text[vn].str.replace(".", "").str.replace(",", ".")
        text = text.str.replace(r"^(-?\d+),(\d{1,2})$", r"\1.\2", regex=True)  # decimal comma
        numbers = pd.to_numeric(text.mask(blank), errors="coerce").astype(float)
    bad = numbers.isna() & (~blank | required)
    if bad.any():
        raise ValueError(f"Missing or unreadable {label}: {int(bad.sum())} row(s), e.g. {values[bad].head(3).tolist()}.")
    return numbers.fillna(0.0)


def map_columns_generic(df: pd.DataFrame, schema: dict[str, list[str]]) -> tuple[pd.DataFrame, dict[str, str | None]]:
    """Auto-map incoming DataFrame columns to canonical schema using exact, alias, and fuzzy matching."""
    norm_to_raw = {_norm_ascii(c): c for c in df.columns}
    mapping: dict[str, str | None] = {}
    used: set[str] = set()

    # Pass 1: exact names and aliases for every field, so fuzzy matching can never steal another field's column.
    for canonical, aliases in schema.items():
        mapping[canonical] = None
        for alias in [canonical, *aliases]:
            a_norm = _norm_ascii(alias)
            if a_norm in norm_to_raw and norm_to_raw[a_norm] not in used:
                mapping[canonical] = norm_to_raw[a_norm]
                used.add(norm_to_raw[a_norm])
                break

    # Pass 2: fuzzy match what is still missing.
    for canonical, aliases in schema.items():
        if mapping[canonical]:
            continue
        matched = None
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
    df["employee_id"] = clean_ids(df["employee_id"])
    df = df[df["employee_id"].notna()].copy()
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
    salary = parse_numbers(df["base_salary_vnd"], "base salary", money=True, required=True)
    if (salary <= 0).any():
        raise ValueError("Base salary must be greater than 0 for every employee.")
    df["base_salary_vnd"] = salary.round(0).astype(int)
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
    df["employee_id"] = clean_ids(df["employee_id"])  # blanks stay null so quarantine catches them
    df["punch_time"] = parse_datetimes(df["punch_time"])
    df["punch_type"] = normalize_punch_type(df["punch_type"])
    df["site"] = df["site"].fillna("OFFICE_Q1").astype(str).str.strip()
    df["device_id"] = df["device_id"].fillna("DEVICE_01").astype(str).str.strip()
    df["log_id"] = range(1, len(df) + 1)
    return df[["log_id", "employee_id", "punch_time", "punch_type", "site", "device_id"]], mapping


def normalize_payroll_df(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    df, mapping = map_columns_generic(raw_df, PAYROLL_SCHEMA)
    df["employee_id"] = clean_ids(df["employee_id"])
    df = df[df["employee_id"].notna()].copy()
    df["year_month"] = parse_year_month(df["year_month"])
    for col in ("reported_work_days", "reported_ot_hours"):
        df[col] = parse_numbers(df[col], col)
    for col in ("paid_night_allowance_vnd", "paid_ot_pay_vnd", "paid_gross_vnd"):
        df[col] = parse_numbers(df[col], col, money=True, required=col == "paid_gross_vnd")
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
    df["employee_id"] = clean_ids(df["employee_id"])
    df["work_date"] = parse_datetimes(df["work_date"]).dt.date
    df["approved_ot_hours"] = parse_numbers(df["approved_ot_hours"], "approved OT hours")
    df["leave_type"] = df["leave_type"].astype(object).fillna("").astype(str).str.strip()
    return df[["employee_id", "work_date", "approved_ot_hours", "leave_type"]].dropna(subset=["work_date"])
