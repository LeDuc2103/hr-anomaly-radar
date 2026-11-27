"""Schema Drift detector and auto-mapper for incoming HR attendance CSV files."""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any

import pandas as pd

EXPECTED_SCHEMA: dict[str, list[str]] = {
    "employee_id": ["employee_id", "emp_id", "emp_code", "ma_nv", "staff_id", "worker_id", "employee_code"],
    "punch_time": ["punch_time", "scan_time", "check_time", "timestamp", "datetime", "scan_datetime", "gio_quet"],
    "punch_type": ["punch_type", "io_flag", "direction", "in_out", "event_type", "loai_quet", "status"],
    "site": ["site", "branch", "location", "plant", "office", "chi_nhanh", "factory"],
    "device_id": ["device_id", "terminal", "machine_id", "gate_id", "scanner", "may_cham_cong"],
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
        # 1. Exact canonical match
        if canonical in norm_to_raw and norm_to_raw[canonical] not in used_incoming:
            raw = norm_to_raw[canonical]
            suggested_mapping[canonical] = raw
            used_incoming.add(raw)
            continue

        # 2. Alias match
        matched_raw = None
        for alias in aliases:
            if alias in norm_to_raw and norm_to_raw[alias] not in used_incoming:
                matched_raw = norm_to_raw[alias]
                break

        # 3. Fuzzy string similarity fallback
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
    """Apply confirmed canonical <- incoming column mapping and normalize punch_type values."""
    rename_map = {src: dst for dst, src in mapping.items() if src and src in df.columns}
    cleaned = df[list(rename_map.keys())].rename(columns=rename_map).copy()

    for col in EXPECTED_SCHEMA:
        if col not in cleaned.columns:
            cleaned[col] = None

    cleaned["punch_time"] = pd.to_datetime(cleaned["punch_time"], errors="coerce")
    cleaned["punch_type"] = (
        cleaned["punch_type"]
        .astype(str)
        .str.strip()
        .str.upper()
        .replace({"CHECKIN": "IN", "CHECK_IN": "IN", "I": "IN", "1": "IN", "CHECKOUT": "OUT", "CHECK_OUT": "OUT", "O": "OUT", "0": "OUT"})
    )
    return cleaned[["employee_id", "punch_time", "punch_type", "site", "device_id"]]


def make_sample_drifted_csv() -> str:
    """Generate a realistic sample CSV with drifted column names and new October 2026 punches."""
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
