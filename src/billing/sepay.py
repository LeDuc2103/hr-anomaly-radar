"""Phase 2 SePay VietQR Helper: Dynamic QR Code URL & Instant Backup Reconciliation."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx

from src.ai.explainer import _get_secret
from src.billing.store import BillingStore

ORDER_CODE_RE = re.compile(r"\b(HRR[A-Z0-9]{8,14})\b", re.IGNORECASE)


def build_vietqr_url(order_code: str, amount_vnd: int) -> dict[str, str]:
    """Build dynamic SePay VietQR image URL (works with any Vietnamese banking app)."""
    bank = _get_secret("SEPAY_BANK_CODE", "MB") or "MB"
    acc = _get_secret("SEPAY_ACCOUNT_NO", "0000000000") or "0000000000"
    acc_name = _get_secret("SEPAY_ACCOUNT_NAME", "HR ANOMALY RADAR") or "HR ANOMALY RADAR"

    qr_url = (
        f"https://qr.sepay.vn/img?acc={quote(acc)}&bank={quote(bank)}"
        f"&amount={int(amount_vnd)}&des={quote(order_code)}&template=compact"
    )
    return {
        "bank_code": bank,
        "account_no": acc,
        "account_name": acc_name,
        "amount_vnd": str(int(amount_vnd)),
        "transfer_memo": order_code,
        "qr_url": qr_url,
        "is_configured": "true" if _get_secret("SEPAY_ACCOUNT_NO") else "false",
    }


def reconcile_order_via_sepay_api(order_code: str, store: BillingStore) -> dict[str, Any]:
    """Backup reconciliation: query SePay recent incoming transactions and confirm matching order immediately."""
    api_token = _get_secret("SEPAY_API_TOKEN")
    if not api_token:
        return {
            "ok": False,
            "status": "sepay_api_not_configured",
            "message": "Chưa cấu hình SEPAY_API_TOKEN. Hãy chờ Webhook hoặc bật Sandbox Test ở chế độ dev.",
        }

    with httpx.Client(timeout=15.0) as client:
        resp = client.get(
            "https://my.sepay.vn/userapi/transactions/list",
            headers={"Authorization": f"Bearer {api_token}"},
            params={"limit": 30},
        )
    if resp.status_code >= 400:
        return {"ok": False, "status": "sepay_http_error", "message": f"SePay API returned {resp.status_code}"}

    txs = resp.json().get("transactions") or []
    target = order_code.strip().upper()
    for tx in txs:
        content = str(tx.get("transaction_content") or tx.get("content") or "")
        amt_in = int(float(tx.get("amount_in") or 0))
        if amt_in <= 0:
            continue
        m = ORDER_CODE_RE.search(content)
        if m and m.group(1).upper() == target:
            tx_id = str(tx.get("id") or tx.get("reference_number") or f"SEPAY_{target}")
            return store.confirm_payment_idempotent(
                order_code=target,
                sepay_tx_id=tx_id,
                transfer_amount=amt_in,
                raw_payload=tx,
            )

    return {
        "ok": False,
        "status": "not_found_yet",
        "message": f"Chưa thấy giao dịch chứa mã `{target}` trong 30 giao dịch gần nhất. Vui lòng thử lại sau 15–30 giây.",
    }
