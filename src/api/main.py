"""Level 3 Multi-Tenant FastAPI Service for HR Attendance & Payroll Anomaly Radar.

Run locally or in Docker:
    uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
from io import BytesIO
from typing import Any

import pandas as pd
from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from src.ai.explainer import _get_secret
from src.billing.sepay import ORDER_CODE_RE
from src.billing.store import BillingStore

from src.etl.client_onboarding import (
    get_tenant_paths,
    list_tenants,
    onboard_and_audit_client,
    parse_multisheet_excel,
    purge_tenant_workspace,
    sanitize_tenant_id,
)
from src.etl.connectors import normalize_attendance_df
from src.etl.pipeline import ingest_incremental_logs
from src.export.excel_report import build_audit_excel_bytes
from src.ml.detector import detect_anomalies

app = FastAPI(
    title="HR Attendance & Payroll Anomaly Radar API",
    version="1.0.0",
    description=(
        "Multi-tenant REST API for Vietnamese SME Attendance & Payroll Auditing "
        "(Vietnam Labor Code 2019, Decree 13/2023 PII Pseudonymization & Incremental Sync)."
    ),
)


def tenant_api_key(admin_key: str, tenant_id: str) -> str:
    """Stateless per-tenant key: give a customer this, never RADAR_API_KEY itself."""
    return hmac.new(admin_key.encode(), sanitize_tenant_id(tenant_id).encode(), hashlib.sha256).hexdigest()


def verify_api_key(request: Request, x_api_key: str | None = Header(default=None)) -> None:
    """Admin key opens everything; a tenant key opens only its own tenant. No RADAR_API_KEY = API closed."""
    admin = os.getenv("RADAR_API_KEY", "").strip()
    if not admin:
        raise HTTPException(status_code=503, detail="API disabled: RADAR_API_KEY is not configured.")
    allowed = [admin]
    tenant_id = request.path_params.get("tenant_id")
    if tenant_id is not None:
        try:
            allowed.append(tenant_api_key(admin, tenant_id))
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err
    provided = (x_api_key or "").encode()
    if not any(hmac.compare_digest(provided, key.encode()) for key in allowed):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header.")


class PunchEvent(BaseModel):
    employee_id: str | None = None
    punch_time: str
    punch_type: str
    site: str = "OFFICE_Q1"
    device_id: str = "WEBHOOK_01"


class WebhookSyncPayload(BaseModel):
    source_system: str = Field(default="paradise_hr", description="Origin HRIS/timekeeper (paradise_hr, zkteco, etc.)")
    events: list[PunchEvent] = Field(..., min_length=1)


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "version": "1.0.0"}


@app.get("/api/v1/tenants", dependencies=[Depends(verify_api_key)])
def get_tenants() -> dict[str, list[str]]:
    return {"tenants": list_tenants()}


@app.post("/api/v1/tenants/{tenant_id}/audit/upload", dependencies=[Depends(verify_api_key)])
async def upload_company_excel(
    tenant_id: str,
    file: UploadFile = File(..., description="Multi-sheet .xlsx containing Employees, Attendance, Payroll (+ optional Approved_OT_Leave)"),
    pseudonymize_pii: bool = Query(default=True, description="Mask employee names per Vietnam Decree 13/2023/ND-CP"),
    default_std_days: int = Query(default=22, ge=20, le=30),
    default_shift: str = Query(default="ADMIN"),
) -> dict[str, Any]:
    """Level 1/2 API endpoint: ingest a company's multi-sheet Excel workbook into an isolated tenant workspace."""
    try:
        tid = sanitize_tenant_id(tenant_id)
        content = await file.read()
        sheets = parse_multisheet_excel(content)
        summary = onboard_and_audit_client(
            tenant_id=tid,
            raw_employees=sheets["employees"],
            raw_attendance=sheets["attendance"],
            raw_payroll=sheets["payroll"],
            raw_approved=sheets.get("approved"),
            pseudonymize=pseudonymize_pii,
            default_std_days=default_std_days,
            default_shift=default_shift,
        )
        return summary
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@app.post("/api/v1/tenants/{tenant_id}/sync/webhook", dependencies=[Depends(verify_api_key)])
def sync_attendance_webhook(tenant_id: str, payload: WebhookSyncPayload) -> dict[str, Any]:
    """Level 3 Auto-Sync endpoint: receive incremental attendance punch batches from on-prem HRIS/timekeeper agents."""
    tid = sanitize_tenant_id(tenant_id)
    paths = get_tenant_paths(tid)
    if not (paths["bronze"] / "raw_attendance_logs.parquet").exists():
        raise HTTPException(
            status_code=404,
            detail=f"Tenant '{tid}' is not onboarded yet. Upload initial company workbook first.",
        )

    raw_df = pd.DataFrame([e.model_dump() for e in payload.events])
    norm_df, _ = normalize_attendance_df(raw_df)
    res = ingest_incremental_logs(
        norm_df,
        bronze_dir=paths["bronze"],
        silver_dir=paths["silver"],
        gold_dir=paths["gold"],
        db_path=paths["db"],
    )
    if res["status"] == "INGESTED":
        alerts_df, _ = detect_anomalies(gold_dir=paths["gold"], bronze_dir=paths["bronze"])
        res["total_flagged_anomalies"] = len(alerts_df)
    res["source_system"] = payload.source_system
    res["tenant_id"] = tid
    return res


@app.get("/api/v1/tenants/{tenant_id}/anomalies", dependencies=[Depends(verify_api_key)])
def get_tenant_anomalies(
    tenant_id: str,
    severity: str | None = Query(default=None),
    anomaly_type: str | None = Query(default=None),
    department: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=1000),
) -> dict[str, Any]:
    tid = sanitize_tenant_id(tenant_id)
    paths = get_tenant_paths(tid)
    anom_path = paths["gold"] / "gold_anomalies.parquet"
    if not anom_path.exists():
        raise HTTPException(status_code=404, detail=f"No audit results found for tenant '{tid}'.")

    df = pd.read_parquet(anom_path)
    if severity:
        df = df[df["severity"].str.lower() == severity.lower()]
    if anomaly_type:
        df = df[df["anomaly_type"].str.lower() == anomaly_type.lower()]
    if department:
        df = df[df["department"].str.lower() == department.lower()]

    records = df.head(limit).copy()
    if "work_date" in records.columns:
        records["work_date"] = records["work_date"].astype(str)
    return {
        "tenant_id": tid,
        "total_matching": len(df),
        "returned": len(records),
        "items": records.to_dict(orient="records"),
    }


@app.get("/api/v1/tenants/{tenant_id}/report/excel", dependencies=[Depends(verify_api_key)])
def download_tenant_excel(tenant_id: str) -> StreamingResponse:
    tid = sanitize_tenant_id(tenant_id)
    paths = get_tenant_paths(tid)
    if not (paths["gold"] / "gold_anomalies.parquet").exists():
        raise HTTPException(status_code=404, detail=f"No audit results found for tenant '{tid}'.")

    daily = pd.read_parquet(paths["gold"] / "gold_daily_kpi.parquet")
    payroll = pd.read_parquet(paths["gold"] / "gold_monthly_payroll_audit.parquet")
    anomalies = pd.read_parquet(paths["gold"] / "gold_anomalies.parquet")
    dq = pd.read_parquet(paths["gold"] / "gold_data_quality_summary.parquet")
    metrics_path = paths["gold"] / "gold_model_metrics.parquet"
    metrics = pd.read_parquet(metrics_path) if metrics_path.exists() else pd.DataFrame()

    xlsx = build_audit_excel_bytes(daily, payroll, anomalies, dq, metrics)
    return StreamingResponse(
        BytesIO(xlsx),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{tid}_HR_Audit_Pack.xlsx"'},
    )


@app.delete("/api/v1/tenants/{tenant_id}", dependencies=[Depends(verify_api_key)])
def delete_tenant(tenant_id: str) -> dict[str, Any]:
    """Vietnam Decree 13/2023/ND-CP Right-to-Erasure: permanently remove all tenant data."""
    tid = sanitize_tenant_id(tenant_id)
    deleted = purge_tenant_workspace(tid)
    return {"tenant_id": tid, "purged": deleted}


@app.post("/api/v1/webhooks/sepay")
def sepay_payment_webhook(
    payload: dict[str, Any],
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """Optional FastAPI mirror of Supabase Edge Function for SePay VietQR auto-unlock (idempotent)."""
    expected = _get_secret("SEPAY_WEBHOOK_TOKEN")
    provided = re.sub(r"^Apikey\s+", "", authorization or "", flags=re.IGNORECASE).strip()
    if not expected or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Unauthorized SePay webhook token.")

    if str(payload.get("transferType", "in")).lower() != "in":
        return {"success": True, "ignored": "outgoing_transfer"}

    content = str(payload.get("content") or payload.get("description") or "")
    match = ORDER_CODE_RE.search(content)
    tx_id = str(payload.get("id") or payload.get("referenceCode") or "")
    amount = int(float(payload.get("transferAmount") or 0))
    if not match or not tx_id:
        logging.warning("SePay transfer without matching order code: tx_id=%s amount=%s", tx_id, amount)
        return {"success": True, "ignored": "no_matching_order_code"}

    store = BillingStore()
    result = store.confirm_payment_idempotent(
        order_code=match.group(1).upper(),
        sepay_tx_id=tx_id,
        transfer_amount=amount,
        raw_payload=payload,
    )
    return {"success": True, "result": result}
