"""Unit & security tests for Phase 1 & 2 Billing: Auth, Quotas, VietQR, Idempotency & Webhook."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.billing.sepay import build_vietqr_url
from src.billing.store import BillingStore


def test_auth_paywall_quotas_and_vietqr_idempotency(tmp_path: Path) -> None:
    store = BillingStore(supabase_url="", supabase_anon_key="", supabase_service_key="", local_db_path=tmp_path / "bill.duckdb")

    # 1. Sign up & sign in
    user = store.sign_up("founder@sme.vn", "secret123")
    assert user["plan"] == "free"
    uid = user["user_id"]

    with pytest.raises(ValueError, match="already exists"):
        store.sign_up("founder@sme.vn", "secret123")
    with pytest.raises(ValueError, match="Invalid"):
        store.sign_in("founder@sme.vn", "wrongpw")

    signed = store.sign_in("founder@sme.vn", "secret123")
    assert signed["user_id"] == uid

    # 2. Free plan limits: <=30 employees, 1 real audit/mo, 3 AI queries/mo
    ok, _ = store.check_real_audit_allowed(uid, 25)
    assert ok is True
    ok_over, msg_over = store.check_real_audit_allowed(uid, 45)
    assert ok_over is False
    assert "30" in msg_over

    store.record_usage(uid, "real_audit")
    ok_2nd, _ = store.check_real_audit_allowed(uid, 10)
    assert ok_2nd is False  # 1/1 real audit used in current VN month

    for _ in range(3):
        assert store.check_ai_query_allowed(uid)[0] is True
        store.record_usage(uid, "ai_query")
    assert store.check_ai_query_allowed(uid)[0] is False  # 3/3 AI queries used

    # 3. Create Pro VietQR order & build QR URL
    order = store.create_order(uid, "pro")
    assert order["order_code"].startswith("HRR")
    assert order["amount_vnd"] == 299_000
    qr = build_vietqr_url(order["order_code"], order["amount_vnd"])
    assert order["order_code"] in qr["qr_url"]
    assert "299000" in qr["qr_url"]

    # 4. Underpaid transfer must be REJECTED (user stays free!)
    under = store.confirm_payment_idempotent(order["order_code"], "TX_UNDER_1", 100_000)
    assert under["ok"] is False
    assert under["status"] == "underpaid"
    assert store.get_entitlement(uid)["plan"] == "free"

    # 5. Full payment activates Pro (+30 days)
    act = store.confirm_payment_idempotent(order["order_code"], "TX_VALID_999", 299_000)
    assert act["ok"] is True
    assert act["status"] == "activated"
    ent1 = store.get_entitlement(uid)
    assert ent1["plan"] == "pro"
    assert ent1["spec"].can_export_excel is True
    assert ent1["spec"].max_employees_per_audit == 150
    first_expiry = ent1["plan_expires_at"]

    # 6. Idempotent webhook replay: same TX ID must NOT double-extend expiry!
    replay = store.confirm_payment_idempotent(order["order_code"], "TX_VALID_999", 299_000)
    assert replay["ok"] is True
    assert replay["status"] == "already_processed"
    assert store.get_entitlement(uid)["plan_expires_at"] == first_expiry

    # 7. Pro unlocks 150 employees, unlimited audits, 100 AI queries
    assert store.check_real_audit_allowed(uid, 120)[0] is True
    assert store.check_ai_query_allowed(uid)[0] is True

    # 8. Expired Pro auto-downgrades cleanly back to Free
    con = store._local_con()
    try:
        past = (datetime.now(timezone.utc) - timedelta(days=1)).replace(tzinfo=None)
        con.execute("UPDATE local_users SET plan_expires_at = ? WHERE user_id = ?", [past, uid])
    finally:
        con.close()
    assert store.get_entitlement(uid)["plan"] == "free"


def test_sepay_webhook_endpoint_auth_and_activation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "wh_bill.duckdb"
    monkeypatch.setenv("SEPAY_WEBHOOK_TOKEN", "super_secret_sepay_token")
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "")
    monkeypatch.setattr("src.billing.store.LOCAL_BILLING_DB", db_file)

    store = BillingStore(supabase_url="", supabase_anon_key="", supabase_service_key="", local_db_path=db_file)
    user = store.sign_up("buyer@agency.vn", "pass1234")
    order = store.create_order(user["user_id"], "pro")

    client = TestClient(app)

    # Unauthorized webhook must return 401
    bad_resp = client.post(
        "/api/v1/webhooks/sepay",
        headers={"Authorization": "Apikey wrong_token"},
        json={"id": "999", "transferType": "in", "transferAmount": 299000, "content": order["order_code"]},
    )
    assert bad_resp.status_code == 401

    # Valid SePay webhook activates Pro (header scheme is case-insensitive)
    ok_resp = client.post(
        "/api/v1/webhooks/sepay",
        headers={"Authorization": "APIKEY super_secret_sepay_token"},
        json={
            "id": "SEPAY_888777",
            "transferType": "in",
            "transferAmount": 299000,
            "content": f"MBVCB Thanh toan goi Pro {order['order_code']} chodev",
        },
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["result"]["status"] == "activated"
    assert store.get_entitlement(user["user_id"])["plan"] == "pro"


def test_supabase_sign_up_requires_email_confirmation(monkeypatch: pytest.MonkeyPatch) -> None:
    # "Confirm Email" enabled: Supabase returns the user but no access_token
    monkeypatch.setattr(httpx.Client, "post", lambda *a, **k: httpx.Response(200, json={"id": "uid-1"}))
    store = BillingStore(supabase_url="https://x.supabase.co", supabase_anon_key="anon", supabase_service_key="")
    with pytest.raises(ValueError, match="confirm your email"):
        store.sign_up("new@sme.vn", "secret123")
