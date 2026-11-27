"""Multi-sheet formatted Excel (.xlsx) HR Audit Pack exporter."""

from __future__ import annotations

from io import BytesIO

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def _style_sheet(ws, highlight_col: str | None = None) -> None:
    header_fill = PatternFill("solid", fgColor="0F172A")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    crit_fill = PatternFill("solid", fgColor="FEE2E2")
    high_fill = PatternFill("solid", fgColor="FEF3C7")

    headers = [cell.value for cell in ws[1]]
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    hl_idx = headers.index(highlight_col) + 1 if highlight_col and highlight_col in headers else None
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        if hl_idx:
            val = str(row[hl_idx - 1].value or "")
            if val == "Critical":
                for c in row:
                    c.fill = crit_fill
            elif val == "High":
                for c in row:
                    c.fill = high_fill

    for col_idx, col_cells in enumerate(ws.columns, start=1):
        max_len = max(len(str(c.value or "")) for c in col_cells)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(45, max(12, max_len + 3))
    ws.freeze_panes = "A2"


def build_audit_excel_bytes(
    daily_df: pd.DataFrame,
    payroll_df: pd.DataFrame,
    anomalies_df: pd.DataFrame,
    dq_df: pd.DataFrame,
    metrics_df: pd.DataFrame,
) -> bytes:
    """Create a 4-sheet styled Excel Audit Pack and return raw bytes for download."""
    buf = BytesIO()

    dept_summary = (
        daily_df.groupby("department", as_index=False)
        .agg(
            daily_records=("employee_id", "count"),
            total_ot_hours=("ot_hours", "sum"),
            avg_late_minutes=("late_minutes", "mean"),
        )
        .round(2)
    )
    if not anomalies_df.empty:
        anom_dept = (
            anomalies_df.groupby("department", as_index=False)
            .agg(flagged_alerts=("alert_id", "count"), payroll_exposure_vnd=("impact_vnd", "sum"))
        )
        dept_summary = dept_summary.merge(anom_dept, on="department", how="left").fillna(0)

    pay_flagged = payroll_df[payroll_df["payroll_variance_vnd"].abs() >= 1_000_000].sort_values(
        "payroll_variance_vnd", ascending=False
    )

    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        dept_summary.to_excel(writer, sheet_name="Executive_Summary", index=False)
        anomalies_df.head(500).to_excel(writer, sheet_name="Priority_Anomalies", index=False)
        pay_flagged.to_excel(writer, sheet_name="Payroll_Reconciliation", index=False)
        dq_df.to_excel(writer, sheet_name="Data_Quality", index=False)
        if not metrics_df.empty:
            metrics_df.to_excel(writer, sheet_name="ML_Model_Metrics", index=False)

        _style_sheet(writer.sheets["Executive_Summary"])
        _style_sheet(writer.sheets["Priority_Anomalies"], highlight_col="severity")
        _style_sheet(writer.sheets["Payroll_Reconciliation"])
        _style_sheet(writer.sheets["Data_Quality"])
        if "ML_Model_Metrics" in writer.sheets:
            _style_sheet(writer.sheets["ML_Model_Metrics"])

    buf.seek(0)
    return buf.getvalue()
