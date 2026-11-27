"""Schema Drift detector and auto-mapper with Vietnamese Timekeeper & HRIS presets (ZKTeco, Paradise HR)."""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any

import pandas as pd

EXPECTED_SCHEMA: dict[str, list[str]] = {
    "employee_id": [
        "employee_id",
        "employeeid",
        "emp_id",
        "emp_code",
        "ma_nv",
        "manv",
        "ma_cham_cong",
        "ac_no",
        "staff_id",
        "worker_id",
        "employee_code",
    ],
    "punch_time": [
        "punch_time",
        "scan_time",
        "check_time",
        "checktime",
        "timestamp",
        "datetime",
        "scan_datetime",
        "gio_quet",
        "ngay_gio",
        "thoi_gian",
        "atttime",
    ],
    "punch_type": [
        "punch_type",
        "io_flag",
        "inout",
        "direction",
        "in_out",
        "event_type",
        "loai_quet",
        "vao_ra",
        "trang_thai",
        "state",
        "status",
    ],
    "site": [
        "site",
        "branch",
        "branchid",
        "location",
        "plant",
        "office",
        "chi_nhanh",
        "nha_may",
        "factory",
    ],
    "device_id": [
        "device_id",
        "terminal",
        "machine_id",
        "machineno",
        "gate_id",
        "scanner",
        "may_cham_cong",
        "ten_may",
    ],
}


def _normalize(col: str) -> str:
    return "".join(ch for ch in col.lower().strip() if ch.isalnum() or ch == "_")


def detect_schema_drift(df: pd.DataFrame) -> dict[str, Any]:
    """Compare incoming DataFrame columns against canonical attendance schema and suggest mappings."""
    incoming_cols = list(df.columns)
    norm_to_raw = {_normalize(c): c for c in incoming_cols}

    suggested_mapping: dict[str, str | None] = {}
    used_incoming: set[str] = set()
    drift_events: list[dict[str, str]] = []

    for canonical, aliases in EXPECTED_SCHEMA.items():
        if canonical in norm_to_raw and norm_to_raw[canonical] not in used_incoming:
            raw = norm_to_raw[canonical]
            suggested_mapping[canonical] = raw
            used_incoming.add(raw)
            continue

        matched_raw = None
        for alias in aliases:
            if alias in norm_to_raw and norm_to_raw[alias] not in used_incoming:
                matched_raw = norm_to_raw[alias]
                break

        if matched_raw is None:
            best_score = 0.0
            for norm, raw in norm_to_raw.items():
                if raw in used_incoming:
                    continue
                score = max(SequenceMatcher(None, norm, a).ratio() for a in aliases)
                if score > best_score and score >= 0.62:
                    best_score = score
                    matched_raw = raw

        suggested_mapping[canonical] = matched_raw
        if matched_raw:
            used_incoming.add(matched_raw)
            drift_events.append(
                {
                    "canonical_column": canonical,
                    "incoming_column": matched_raw,
                    "status": "RENAMED (Auto-Mapped)",
                }
            )
        else:
            drift_events.append(
                {
                    "canonical_column": canonical,
                    "incoming_column": "(missing)",
                    "status": "MISSING",
                }
            )

    extra_cols = [c for c in incoming_cols if c not in used_incoming]
    for extra in extra_cols:
        drift_events.append(
            {
                "canonical_column": "(ignored)",
                "incoming_column": extra,
                "status": "EXTRA_COLUMN",
            }
        )

    return {
        "has_drift": len(drift_events) > 0,
        "suggested_mapping": suggested_mapping,
        "drift_events": drift_events,
        "missing_required": [k for k, v in suggested_mapping.items() if v is None],
    }


def apply_schema_mapping(df: pd.DataFrame, mapping: dict[str, str | None]) -> pd.DataFrame:
    """Apply confirmed mapping, parse ISO or Vietnamese dd/MM/yyyy timestamps, and normalize IN/OUT."""
    rename_map = {src: dst for dst, src in mapping.items() if src and src in df.columns}
    cleaned = df[list(rename_map.keys())].rename(columns=rename_map).copy()

    for col in EXPECTED_SCHEMA:
        if col not in cleaned.columns:
            cleaned[col] = None

    raw_ts = cleaned["punch_time"].astype(str).str.strip()
    uses_vn_slash = raw_ts.str.contains(r"^\d{2}/\d{2}/\d{4}", regex=True, na=False).any()
    cleaned["punch_time"] = pd.to_datetime(cleaned["punch_time"], errors="coerce", dayfirst=uses_vn_slash, format="mixed")

    cleaned["punch_type"] = (
        cleaned["punch_type"]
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
    return cleaned[["employee_id", "punch_time", "punch_type", "site", "device_id"]]


def make_sample_drifted_csv(preset: str = "generic") -> str:
    """Generate realistic sample CSVs: 'generic' drifted schema or 'zkteco_vn' (dd/MM/yyyy + Vietnamese headers)."""
    if preset == "zkteco_vn":
        sample = pd.DataFrame(
            [
                {"Ma_NV": "EMP0001", "Ngay_Gio": "01/10/2026 07:56:00", "Vao_Ra": "C/In", "Chi_Nhanh": "PLANT_HCM", "May_Cham_Cong": "ZK_HCM_01"},
                {"Ma_NV": "EMP0001", "Ngay_Gio": "01/10/2026 08:02:00", "Vao_Ra": "Vào", "Chi_Nhanh": "PLANT_BD", "May_Cham_Cong": "ZK_BD_01"},
                {"Ma_NV": "EMP0001", "Ngay_Gio": "01/10/2026 17:08:00", "Vao_Ra": "C/Out", "Chi_Nhanh": "PLANT_HCM", "May_Cham_Cong": "ZK_HCM_01"},
                {"Ma_NV": "EMP0002", "Ngay_Gio": "01/10/2026 21:55:00", "Vao_Ra": "Vào", "Chi_Nhanh": "PLANT_HCM", "May_Cham_Cong": "ZK_HCM_02"},
                {"Ma_NV": "EMP0002", "Ngay_Gio": "02/10/2026 06:04:00", "Vao_Ra": "Ra", "Chi_Nhanh": "PLANT_HCM", "May_Cham_Cong": "ZK_HCM_02"},
            ]
        )
        return sample.to_csv(index=False)

    sample = pd.DataFrame(
        [
            {"emp_code": "EMP0001", "scan_datetime": "2026-10-01 07:58:00", "io_flag": "CHECK_IN", "branch": "PLANT_HCM", "terminal": "GATE_HCM_01", "extra_note": "ok"},
            {"emp_code": "EMP0001", "scan_datetime": "2026-10-01 08:03:00", "io_flag": "CHECK_IN", "branch": "PLANT_BD", "terminal": "GATE_BD_01", "extra_note": "impossible_travel"},
            {"emp_code": "EMP0001", "scan_datetime": "2026-10-01 17:05:00", "io_flag": "CHECK_OUT", "branch": "PLANT_HCM", "terminal": "GATE_HCM_01", "extra_note": "ok"},
            {"emp_code": "EMP0002", "scan_datetime": "2026-10-01 08:01:00", "io_flag": "CHECK_IN", "branch": "OFFICE_Q1", "terminal": "DOOR_Q1_01", "extra_note": "ok"},
            {"emp_code": "EMP0002", "scan_datetime": "2026-10-01 21:45:00", "io_flag": "CHECK_OUT", "branch": "OFFICE_Q1", "terminal": "DOOR_Q1_01", "extra_note": "phantom_ot"},
            {"emp_code": "EMP0003", "scan_datetime": "2026-10-01 08:52:00", "io_flag": "CHECK_IN", "branch": "PLANT_HCM", "terminal": "GATE_HCM_02", "extra_note": "missing_out"},
            {"emp_code": None, "scan_datetime": "2026-10-01 09:00:00", "io_flag": "CHECK_IN", "branch": "PLANT_HCM", "terminal": "GATE_HCM_02", "extra_note": "bad_row"},
        ]
    )
    return sample.to_csv(index=False)
