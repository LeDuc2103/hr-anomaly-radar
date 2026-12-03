"""Level 1 Client Onboarding: Isolated Multi-Tenant Workspaces, Excel Template & Decree 13 PII Masking."""

from __future__ import annotations

import hashlib
import re
import shutil
from io import BytesIO
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import DATA_DIR
from src.etl.connectors import (
    normalize_approved_requests_df,
    normalize_attendance_df,
    normalize_employees_df,
    normalize_payroll_df,
)
from src.etl.pipeline import run_etl
from src.generator.make_data import build_vn_holidays_df
from src.ml.detector import detect_anomalies

TENANTS_ROOT = DATA_DIR / "tenants"


def sanitize_tenant_id(tenant_id: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]", "_", tenant_id.strip().lower())
    clean = clean.strip("_")
    if not clean:
        raise ValueError("tenant_id must contain at least one alphanumeric character.")
    return clean[:48]


def owner_prefix(user_id: str) -> str:
    """Folder-name prefix that ties a dashboard workspace to one account (short: tenant ids cap at 48 chars)."""
    return f"u{hashlib.sha256(user_id.encode('utf-8')).hexdigest()[:12]}__"


def get_tenant_paths(tenant_id: str) -> dict[str, Path]:
    tid = sanitize_tenant_id(tenant_id)
    base = TENANTS_ROOT / tid
    return {
        "base": base,
        "bronze": base / "bronze",
        "silver": base / "silver",
        "gold": base / "gold",
        "db": base / f"{tid}_radar.duckdb",
    }


def list_tenants() -> list[str]:
    if not TENANTS_ROOT.exists():
        return []
    return sorted(
        p.name for p in TENANTS_ROOT.iterdir() if p.is_dir() and (p / "gold" / "gold_anomalies.parquet").exists()
    )


def purge_tenant_workspace(tenant_id: str) -> bool:
    """Decree 13/2023/ND-CP Right-to-Erasure: permanently delete all tenant files & DuckDB database."""
    paths = get_tenant_paths(tenant_id)
    if paths["base"].exists():
        shutil.rmtree(paths["base"], ignore_errors=True)
        return True
    return False


def pseudonymize_pii(
    employees: pd.DataFrame,
    attendance: pd.DataFrame,
    payroll: pd.DataFrame,
    approved: pd.DataFrame,
    tenant_salt: str = "decree13",
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Pseudonymize real names (and optionally hash names) per Vietnam Decree 13/2023/ND-CP before storage."""
    emp = employees.copy()
    att = attendance.copy()
    pay = payroll.copy()
    app = approved.copy()

    def _mask_name(emp_id: str) -> str:
        digest = hashlib.sha256(f"{tenant_salt}:{emp_id}".encode("utf-8")).hexdigest()[:6].upper()
        return f"MASKED_{digest}"

    emp["full_name"] = emp["employee_id"].astype(str).map(_mask_name)
    return emp, att, pay, app


def read_tabular_bytes(file_bytes: bytes, filename: str) -> pd.DataFrame:
    name = filename.lower()
    if name.endswith(".xlsx") or name.endswith(".xls"):
        return pd.read_excel(BytesIO(file_bytes))
    return pd.read_csv(BytesIO(file_bytes))


def parse_multisheet_excel(file_bytes: bytes) -> dict[str, pd.DataFrame | None]:
    """Parse a single 3-or-4-sheet client Excel workbook (Employees, Attendance, Payroll, Approved_OT_Leave)."""
    xls = pd.ExcelFile(BytesIO(file_bytes))
    sheet_map = {s.lower().strip(): s for s in xls.sheet_names}

    def _find(candidates: list[str]) -> pd.DataFrame | None:
        for cand in candidates:
            for low, orig in sheet_map.items():
                if cand in low:
                    return pd.read_excel(xls, sheet_name=orig)
        return None

    emp = _find(["employee", "nhanvien", "nhan_vien", "nhân viên", "staff"])
    att = _find(["attendance", "chamcong", "cham_cong", "chấm công", "punch", "log"])
    pay = _find(["payroll", "bangluong", "bang_luong", "bảng lương", "salary", "luong"])
    app = _find(["approved", "don", "request", "ot_leave", "nghi_phep"])

    missing = [name for name, df in [("Employees", emp), ("Attendance", att), ("Payroll", pay)] if df is None]
    if missing:
        raise ValueError(
            f"Excel workbook is missing required sheet(s): {', '.join(missing)}. "
            f"Found sheets: {xls.sheet_names}"
        )
    return {"employees": emp, "attendance": att, "payroll": pay, "approved": app}


def onboard_and_audit_client(
    tenant_id: str,
    raw_employees: pd.DataFrame,
    raw_attendance: pd.DataFrame,
    raw_payroll: pd.DataFrame,
    raw_approved: pd.DataFrame | None = None,
    pseudonymize: bool = True,
    default_std_days: int = 22,
    default_shift: str = "ADMIN",
) -> dict[str, Any]:
    """Full end-to-end client audit in an isolated tenant workspace (Normalize -> PII Mask -> ETL -> ML)."""
    paths = get_tenant_paths(tenant_id)
    for k in ("bronze", "silver", "gold"):
        paths[k].mkdir(parents=True, exist_ok=True)

    emp_df, emp_map = normalize_employees_df(raw_employees, default_std_days=default_std_days, default_shift=default_shift)
    att_df, att_map = normalize_attendance_df(raw_attendance)
    pay_df, pay_map = normalize_payroll_df(raw_payroll)
    app_df = normalize_approved_requests_df(raw_approved)

    if pseudonymize:
        emp_df, att_df, pay_df, app_df = pseudonymize_pii(emp_df, att_df, pay_df, app_df, tenant_salt=tenant_id)

    emp_df.to_parquet(paths["bronze"] / "employees.parquet", index=False)
    build_vn_holidays_df().to_parquet(paths["bronze"] / "vn_holidays.parquet", index=False)
    att_df.to_parquet(paths["bronze"] / "raw_attendance_logs.parquet", index=False)
    pay_df.to_parquet(paths["bronze"] / "raw_payroll.parquet", index=False)
    app_df.to_parquet(paths["bronze"] / "approved_ot_leave.parquet", index=False)

    dq_metrics = run_etl(
        bronze_dir=paths["bronze"],
        silver_dir=paths["silver"],
        gold_dir=paths["gold"],
        db_path=paths["db"],
        run_mode="CLIENT_ONBOARDING",
    )
    alerts_df, _ = detect_anomalies(gold_dir=paths["gold"], bronze_dir=paths["bronze"])

    return {
        "tenant_id": sanitize_tenant_id(tenant_id),
        "pii_pseudonymized": pseudonymize,
        "employees_loaded": len(emp_df),
        "attendance_logs_loaded": len(att_df),
        "payroll_rows_loaded": len(pay_df),
        "approved_requests_loaded": len(app_df),
        "clean_rate_pct": dq_metrics["clean_rate_pct"],
        "quarantined_rows": dq_metrics["quarantined_rows"],
        "flagged_anomalies": len(alerts_df),
        "critical_anomalies": int((alerts_df["severity"] == "Critical").sum()) if not alerts_df.empty else 0,
        "payroll_exposure_vnd": float(alerts_df["impact_vnd"].sum()) if not alerts_df.empty else 0.0,
        "mappings": {"employees": emp_map, "attendance": att_map, "payroll": pay_map},
    }


def build_client_excel_template_bytes() -> bytes:
    """Create a realistic 4-sheet Vietnamese SME Excel workbook template for 1-click testing & onboarding."""
    emp = pd.DataFrame(
        [
            {"Ma_NV": "SME001", "Ho_Ten": "Nguyen Van An", "Phong_Ban": "Manufacturing", "Chi_Nhanh": "PLANT_HCM", "Ca_Lam": "DAY_SHIFT", "Cong_Chuan": 26, "Luong_Co_Ban": 14_560_000},
            {"Ma_NV": "SME002", "Ho_Ten": "Tran Thi Binh", "Phong_Ban": "Manufacturing", "Chi_Nhanh": "PLANT_HCM", "Ca_Lam": "NIGHT_SHIFT", "Cong_Chuan": 26, "Luong_Co_Ban": 16_640_000},
            {"Ma_NV": "SME003", "Ho_Ten": "Le Hoang Cuong", "Phong_Ban": "Engineering", "Chi_Nhanh": "OFFICE_Q1", "Ca_Lam": "ADMIN", "Cong_Chuan": 22, "Luong_Co_Ban": 26_400_000},
            {"Ma_NV": "SME004", "Ho_Ten": "Pham Minh Dung", "Phong_Ban": "Operations", "Chi_Nhanh": "PLANT_BD", "Ca_Lam": "DAY_SHIFT", "Cong_Chuan": 26, "Luong_Co_Ban": 15_600_000},
        ]
    )

    att = pd.DataFrame(
        [
            # SME001: Normal day + 4h OT on Sep 1 (approved!), plus Sep 2 Holiday 4h OT (300%), plus buddy punch on Sep 3!
            {"Ma_NV": "SME001", "Ngay_Gio": "01/09/2026 06:00:00", "Vao_Ra": "Vào", "Chi_Nhanh": "PLANT_HCM", "May_Cham_Cong": "ZK_HCM_01"},
            {"Ma_NV": "SME001", "Ngay_Gio": "01/09/2026 18:00:00", "Vao_Ra": "Ra", "Chi_Nhanh": "PLANT_HCM", "May_Cham_Cong": "ZK_HCM_01"},
            {"Ma_NV": "SME001", "Ngay_Gio": "02/09/2026 06:00:00", "Vao_Ra": "Vào", "Chi_Nhanh": "PLANT_HCM", "May_Cham_Cong": "ZK_HCM_01"},
            {"Ma_NV": "SME001", "Ngay_Gio": "02/09/2026 10:00:00", "Vao_Ra": "Ra", "Chi_Nhanh": "PLANT_HCM", "May_Cham_Cong": "ZK_HCM_01"},
            {"Ma_NV": "SME001", "Ngay_Gio": "03/09/2026 05:58:00", "Vao_Ra": "C/In", "Chi_Nhanh": "PLANT_HCM", "May_Cham_Cong": "ZK_HCM_01"},
            {"Ma_NV": "SME001", "Ngay_Gio": "03/09/2026 06:03:00", "Vao_Ra": "C/In", "Chi_Nhanh": "PLANT_BD", "May_Cham_Cong": "ZK_BD_01"},
            {"Ma_NV": "SME001", "Ngay_Gio": "03/09/2026 14:05:00", "Vao_Ra": "C/Out", "Chi_Nhanh": "PLANT_HCM", "May_Cham_Cong": "ZK_HCM_01"},
            # SME002: Overnight shift 22:00 -> 06:00 next day (+30% night allowance valid!)
            {"Ma_NV": "SME002", "Ngay_Gio": "01/09/2026 22:00:00", "Vao_Ra": "Vào", "Chi_Nhanh": "PLANT_HCM", "May_Cham_Cong": "ZK_HCM_02"},
            {"Ma_NV": "SME002", "Ngay_Gio": "02/09/2026 06:00:00", "Vao_Ra": "Ra", "Chi_Nhanh": "PLANT_HCM", "May_Cham_Cong": "ZK_HCM_02"},
            # SME003: Daytime office worker (will have fake night allowance in Payroll sheet!)
            {"Ma_NV": "SME003", "Ngay_Gio": "01/09/2026 08:00:00", "Vao_Ra": "IN", "Chi_Nhanh": "OFFICE_Q1", "May_Cham_Cong": "DOOR_Q1"},
            {"Ma_NV": "SME003", "Ngay_Gio": "01/09/2026 17:05:00", "Vao_Ra": "OUT", "Chi_Nhanh": "OFFICE_Q1", "May_Cham_Cong": "DOOR_Q1"},
            # SME004: Missing OUT punch on Sep 1 (no approved leave)
            {"Ma_NV": "SME004", "Ngay_Gio": "01/09/2026 06:02:00", "Vao_Ra": "IN", "Chi_Nhanh": "PLANT_BD", "May_Cham_Cong": "ZK_BD_01"},
        ]
    )

    pay = pd.DataFrame(
        [
            # SME001: OT multiplier overpaid (paid 2.5M instead of ~1.26M) -> triggers ot_multiplier_error!
            {"Ma_NV": "SME001", "Thang": "2026-09", "Cong_Thuc_Te": 2.0, "Gio_OT": 8.0, "Phu_Cap_Ca_Dem": 0, "Tien_OT": 2_500_000, "Luong_Gross": 4_740_000},
            # SME002: Exact valid night shift payout -> 0 variance!
            {"Ma_NV": "SME002", "Thang": "2026-09", "Cong_Thuc_Te": 1.0, "Gio_OT": 0.0, "Phu_Cap_Ca_Dem": 192_000, "Tien_OT": 0, "Luong_Gross": 2_112_000},
            # SME003: Daytime worker wrongly paid 1,500,000 VND night allowance -> triggers night_shift_leakage!
            {"Ma_NV": "SME003", "Thang": "2026-09", "Cong_Thuc_Te": 1.0, "Gio_OT": 0.0, "Phu_Cap_Ca_Dem": 1_500_000, "Tien_OT": 0, "Luong_Gross": 5_100_000},
            # SME004: Paid extra 2.2M unexplained lump sum -> triggers payroll_mismatch!
            {"Ma_NV": "SME004", "Thang": "2026-09", "Cong_Thuc_Te": 0.5, "Gio_OT": 0.0, "Phu_Cap_Ca_Dem": 0, "Tien_OT": 0, "Luong_Gross": 3_700_000},
        ]
    )

    approved = pd.DataFrame(
        [
            # SME001's 4h OT on Sep 1 is pre-approved -> suppresses phantom_ot false positive!
            {"Ma_NV": "SME001", "Ngay": "01/09/2026", "Gio_OT_Duyet": 4.0, "Loai_Nghi": ""},
        ]
    )

    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        emp.to_excel(writer, sheet_name="Employees", index=False)
        att.to_excel(writer, sheet_name="Attendance", index=False)
        pay.to_excel(writer, sheet_name="Payroll", index=False)
        approved.to_excel(writer, sheet_name="Approved_OT_Leave", index=False)
    buf.seek(0)
    return buf.getvalue()
