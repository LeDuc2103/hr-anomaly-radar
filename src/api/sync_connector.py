"""Level 3 On-Premise Read-Only Auto-Sync Agent (e.g., Paradise HR SQL Server / ZKTeco -> Radar Webhook).

Designed to run via Windows Task Scheduler or cron on a factory server:
1. Reads ONLY new attendance punches (SELECT read-only, zero mutations on customer HRIS DB).
2. Never sends real employee names/CCCD (only EmployeeID + timestamp + IN/OUT + site/device).
3. Pushes incremental batches to POST /api/v1/tenants/{tenant_id}/sync/webhook.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import httpx
import pandas as pd

# Reference Read-Only SQL template for Paradise HR (SQL Server)
PARADISE_HR_READONLY_QUERY = """
SELECT
    CAST(t.EmployeeID AS NVARCHAR(50)) AS employee_id,
    CONVERT(VARCHAR(19), t.AttTime, 120) AS punch_time,
    CASE WHEN t.InOut IN (0, 'I', 'IN') THEN 'IN' ELSE 'OUT' END AS punch_type,
    COALESCE(CAST(e.BranchID AS NVARCHAR(50)), 'MAIN_PLANT') AS site,
    COALESCE(CAST(t.MachineNo AS NVARCHAR(50)), 'DEVICE_01') AS device_id
FROM dbo.tblTmpAttend t
LEFT JOIN dbo.tblEmployee e ON t.EmployeeID = e.EmployeeID
WHERE t.AttTime > ?
ORDER BY t.AttTime ASC;
""".strip()


def build_webhook_payload(df: pd.DataFrame, source_system: str = "paradise_hr") -> dict[str, Any]:
    """Convert normalized DataFrame into a PII-free webhook payload (no names/salary included)."""
    clean = df[["employee_id", "punch_time", "punch_type", "site", "device_id"]].copy()
    clean["punch_time"] = pd.to_datetime(clean["punch_time"], errors="coerce").dt.strftime("%Y-%m-%d %H:%M:%S")
    return {
        "source_system": source_system,
        "events": clean.to_dict(orient="records"),
    }


def push_csv_batch_to_api(
    csv_path: Path,
    api_base_url: str,
    tenant_id: str,
    api_key: str = "",
    source_system: str = "paradise_hr",
) -> dict[str, Any]:
    """Read a local exported CSV/XLSX batch and push incrementally to the Radar FastAPI webhook."""
    df = pd.read_excel(csv_path) if csv_path.suffix.lower() in (".xlsx", ".xls") else pd.read_csv(csv_path)
    from src.etl.connectors import normalize_attendance_df

    norm_df, _ = normalize_attendance_df(df)
    payload = build_webhook_payload(norm_df, source_system=source_system)
    headers = {"X-API-Key": api_key} if api_key else {}
    url = f"{api_base_url.rstrip('/')}/api/v1/tenants/{tenant_id}/sync/webhook"

    with httpx.Client(timeout=30.0) as client:
        resp = client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        return resp.json()


def main() -> None:
    parser = argparse.ArgumentParser(description="Push an attendance CSV/Excel batch to HR Anomaly Radar Webhook API.")
    parser.add_argument("--file", required=True, help="Path to local exported CSV/XLSX punch log")
    parser.add_argument("--api-url", default="http://localhost:8000", help="Base URL of Radar FastAPI server")
    parser.add_argument("--tenant", required=True, help="Tenant ID (e.g. factory_abc)")
    parser.add_argument("--api-key", default="", help="Optional X-API-Key header")
    parser.add_argument("--source", default="paradise_hr", help="Source system tag")
    args = parser.parse_args()

    result = push_csv_batch_to_api(
        csv_path=Path(args.file),
        api_base_url=args.api_url,
        tenant_id=args.tenant,
        api_key=args.api_key,
        source_system=args.source,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
