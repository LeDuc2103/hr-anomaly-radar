"""Phase 1 & 2 Billing Store: Supabase REST (Production) with DuckDB Local Fallback (Dev/Test).

Uses existing `httpx` (zero extra SDK bloat). Automatically computes monthly quota periods
in Vietnam ICT (Asia/Ho_Chi_Minh, UTC+7) so late-night audits never land in the wrong month.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import duckdb
import httpx

from src.ai.explainer import _get_secret
from src.billing.plans import PlanSpec, get_plan_spec
from src.config import DATA_DIR

ICT_TZ = timezone(timedelta(hours=7))
LOCAL_BILLING_DB = DATA_DIR / "local_billing.duckdb"


def current_vn_year_month() -> str:
    """Return current YYYY-MM in Vietnam timezone (UTC+7)."""
    return datetime.now(ICT_TZ).strftime("%Y-%m")


def generate_order_code() -> str:
    """Generate collision-resistant, bank-memo-safe VietQR order code (e.g. HRR9F2A1C8E4B)."""
    return f"HRR{secrets.token_hex(5).upper()}"


def _hash_password(password: str, salt: str) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return dk.hex()


class BillingStore:
    """Unified Auth, Entitlement, Quota & VietQR Order store (Supabase live or Local DuckDB)."""

    def __init__(
        self,
        supabase_url: str | None = None,
        supabase_anon_key: str | None = None,
        supabase_service_key: str | None = None,
        local_db_path: Path | None = None,
    ) -> None:
        self.supabase_url = (supabase_url if supabase_url is not None else _get_secret("SUPABASE_URL")).rstrip("/")
        self.anon_key = supabase_anon_key if supabase_anon_key is not None else _get_secret("SUPABASE_ANON_KEY")
        self.service_key = (
            supabase_service_key if supabase_service_key is not None else _get_secret("SUPABASE_SERVICE_ROLE_KEY")
        )
        self.local_db_path = local_db_path or LOCAL_BILLING_DB

    @property
    def is_supabase_live(self) -> bool:
        return bool(self.supabase_url and self.anon_key)

    @property
    def is_misconfigured(self) -> bool:
        """Live Supabase without the service key: quotas and payments cannot be written."""
        return self.is_supabase_live and not self.service_key

    @property
    def is_sandbox(self) -> bool:
        """Simulated payments need an explicit opt-in, so a public deploy never gives away paid plans."""
        return not self.is_supabase_live and _get_secret("BILLING_SANDBOX") == "1"

    @property
    def checkout_enabled(self) -> bool:
        live = self.is_supabase_live and bool(self.service_key) and bool(_get_secret("SEPAY_ACCOUNT_NO"))
        return live or self.is_sandbox

    @property
    def backend_label(self) -> str:
        return "Supabase Cloud (Live)" if self.is_supabase_live else "Local Sandbox Billing (DuckDB)"

    # ------------------------------------------------------------------
    # Local DuckDB Initialization (Dev / Test / Zero-Config Demo)
    # ------------------------------------------------------------------
    def _local_con(self) -> duckdb.DuckDBPyConnection:
        self.local_db_path.parent.mkdir(parents=True, exist_ok=True)
        con = duckdb.connect(str(self.local_db_path))
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS local_users (
                user_id VARCHAR PRIMARY KEY,
                email VARCHAR UNIQUE NOT NULL,
                password_salt VARCHAR NOT NULL,
                password_hash VARCHAR NOT NULL,
                plan VARCHAR NOT NULL DEFAULT 'free',
                plan_expires_at TIMESTAMP,
                created_at TIMESTAMP NOT NULL
            );
            CREATE TABLE IF NOT EXISTS local_orders (
                order_code VARCHAR PRIMARY KEY,
                user_id VARCHAR NOT NULL,
                target_plan VARCHAR NOT NULL,
                amount_vnd INTEGER NOT NULL,
                status VARCHAR NOT NULL DEFAULT 'pending',
                sepay_tx_id VARCHAR UNIQUE,
                paid_at TIMESTAMP,
                created_at TIMESTAMP NOT NULL
            );
            CREATE TABLE IF NOT EXISTS local_usage (
                user_id VARCHAR NOT NULL,
                event_type VARCHAR NOT NULL,
                year_month VARCHAR NOT NULL,
                created_at TIMESTAMP NOT NULL
            );
            """
        )
        return con

    def _sb_headers(self, service: bool = False) -> dict[str, str]:
        if service and not self.service_key:
            raise RuntimeError("SUPABASE_SERVICE_ROLE_KEY is not configured.")
        key = self.service_key if service else self.anon_key
        return {
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }

    # ------------------------------------------------------------------
    # Authentication (Email + Password)
    # ------------------------------------------------------------------
    def sign_up(self, email: str, password: str) -> dict[str, Any]:
        clean_email = email.strip().lower()
        if "@" not in clean_email or len(password) < 6:
            raise ValueError("Please enter a valid email and a password of at least 6 characters.")

        if self.is_supabase_live:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    f"{self.supabase_url}/auth/v1/signup",
                    headers=self._sb_headers(),
                    json={"email": clean_email, "password": password},
                )
            data = resp.json()
            if resp.status_code >= 400:
                raise ValueError(data.get("msg") or data.get("error_description") or str(data))
            user_obj = data.get("user") or data
            uid = user_obj.get("id")
            # No access_token means Supabase "Confirm Email" is on: do not sign the user in yet.
            if not uid or not data.get("access_token"):
                raise ValueError("Sign-up succeeded; please confirm your email before signing in.")
            return {"user_id": str(uid), "email": clean_email, "plan": "free"}

        con = self._local_con()
        try:
            exists = con.execute("SELECT 1 FROM local_users WHERE email = ?", [clean_email]).fetchone()
            if exists:
                raise ValueError("Account already exists. Please sign in instead.")
            uid = f"usr_{secrets.token_hex(8)}"
            salt = secrets.token_hex(8)
            pw_hash = _hash_password(password, salt)
            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            con.execute(
                "INSERT INTO local_users VALUES (?, ?, ?, ?, 'free', NULL, ?)",
                [uid, clean_email, salt, pw_hash, now_utc],
            )
            return {"user_id": uid, "email": clean_email, "plan": "free"}
        finally:
            con.close()

    def sign_in(self, email: str, password: str) -> dict[str, Any]:
        clean_email = email.strip().lower()
        if self.is_supabase_live:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    f"{self.supabase_url}/auth/v1/token?grant_type=password",
                    headers=self._sb_headers(),
                    json={"email": clean_email, "password": password},
                )
            data = resp.json()
            if resp.status_code >= 400:
                raise ValueError(data.get("error_description") or data.get("msg") or "Invalid email or password.")
            user_obj = data.get("user") or {}
            uid = str(user_obj["id"])
            ent = self.get_entitlement(uid)
            return {"user_id": uid, "email": clean_email, "plan": ent["plan"]}

        con = self._local_con()
        try:
            row = con.execute(
                "SELECT user_id, password_salt, password_hash FROM local_users WHERE email = ?",
                [clean_email],
            ).fetchone()
            if not row:
                raise ValueError("Invalid email or password.")
            uid, salt, stored_hash = row
            if not hmac.compare_digest(_hash_password(password, salt), stored_hash):
                raise ValueError("Invalid email or password.")
            ent = self.get_entitlement(uid)
            return {"user_id": str(uid), "email": clean_email, "plan": ent["plan"]}
        finally:
            con.close()

    # ------------------------------------------------------------------
    # Entitlements & Expiry Resolution
    # ------------------------------------------------------------------
    def get_entitlement(self, user_id: str) -> dict[str, Any]:
        """Return effective plan (auto-downgrading expired paid plans to 'free') + PlanSpec + monthly usage."""
        now_utc = datetime.now(timezone.utc)
        plan = "free"
        expires_at: datetime | None = None

        if self.is_supabase_live:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(
                    f"{self.supabase_url}/rest/v1/user_profiles",
                    headers=self._sb_headers(service=True),
                    params={"user_id": f"eq.{user_id}", "select": "plan,plan_expires_at"},
                )
            if resp.status_code == 200 and resp.json():
                row = resp.json()[0]
                plan = str(row.get("plan") or "free")
                raw_exp = row.get("plan_expires_at")
                if raw_exp:
                    expires_at = datetime.fromisoformat(str(raw_exp).replace("Z", "+00:00"))
        else:
            con = self._local_con()
            try:
                row = con.execute(
                    "SELECT plan, plan_expires_at FROM local_users WHERE user_id = ?",
                    [user_id],
                ).fetchone()
                if row:
                    plan = str(row[0] or "free")
                    if row[1] is not None:
                        expires_at = row[1].replace(tzinfo=timezone.utc)
            finally:
                con.close()

        if plan != "free" and expires_at is not None and expires_at < now_utc:
            plan = "free"

        spec: PlanSpec = get_plan_spec(plan)
        ym = current_vn_year_month()
        audits_used = self.get_monthly_usage(user_id, "real_audit", ym)
        ai_used = self.get_monthly_usage(user_id, "ai_query", ym)

        return {
            "user_id": user_id,
            "plan": spec.plan_id,
            "spec": spec,
            "plan_expires_at": expires_at.isoformat() if expires_at else None,
            "year_month": ym,
            "real_audits_used": audits_used,
            "ai_queries_used": ai_used,
        }

    # ------------------------------------------------------------------
    # Monthly Usage Quota Counters
    # ------------------------------------------------------------------
    def get_monthly_usage(self, user_id: str, event_type: str, year_month: str | None = None) -> int:
        ym = year_month or current_vn_year_month()
        if self.is_supabase_live:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(
                    f"{self.supabase_url}/rest/v1/usage_events",
                    headers={**self._sb_headers(service=True), "Prefer": "count=exact"},
                    params={
                        "user_id": f"eq.{user_id}",
                        "event_type": f"eq.{event_type}",
                        "year_month": f"eq.{ym}",
                        "select": "id",
                        "limit": "1",
                    },
                )
            resp.raise_for_status()
            content_range = resp.headers.get("content-range", "0/0")
            total_str = content_range.split("/")[-1]
            return int(total_str) if total_str.isdigit() else 0

        con = self._local_con()
        try:
            row = con.execute(
                "SELECT COUNT(*) FROM local_usage WHERE user_id = ? AND event_type = ? AND year_month = ?",
                [user_id, event_type, ym],
            ).fetchone()
            return int(row[0]) if row else 0
        finally:
            con.close()

    def record_usage(self, user_id: str, event_type: str, year_month: str | None = None) -> None:
        ym = year_month or current_vn_year_month()
        if self.is_supabase_live:
            with httpx.Client(timeout=15.0) as client:
                client.post(
                    f"{self.supabase_url}/rest/v1/usage_events",
                    headers=self._sb_headers(service=True),
                    json={"user_id": user_id, "event_type": event_type, "year_month": ym},
                ).raise_for_status()
            return

        con = self._local_con()
        try:
            con.execute(
                "INSERT INTO local_usage VALUES (?, ?, ?, ?)",
                [user_id, event_type, ym, datetime.now(timezone.utc).replace(tzinfo=None)],
            )
        finally:
            con.close()

    def check_real_audit_allowed(self, user_id: str, n_employees: int) -> tuple[bool, str]:
        ent = self.get_entitlement(user_id)
        spec: PlanSpec = ent["spec"]
        if n_employees > spec.max_employees_per_audit:
            return (
                False,
                f"Gói **{spec.display_name}** giới hạn tối đa **{spec.max_employees_per_audit} nhân viên/lần** "
                f"(file của anh có **{n_employees} nhân viên**). Vui lòng nâng cấp Pro (150 NV) hoặc Business (500 NV).",
            )
        if spec.max_real_audits_per_month >= 0 and ent["real_audits_used"] >= spec.max_real_audits_per_month:
            return (
                False,
                f"Gói **{spec.display_name}** đã dùng hết **{ent['real_audits_used']}/{spec.max_real_audits_per_month}** "
                f"lượt kiểm toán dữ liệu thật trong tháng `{ent['year_month']}`. Nâng cấp Pro để kiểm toán không giới hạn.",
            )
        return True, "OK"

    def check_ai_query_allowed(self, user_id: str) -> tuple[bool, str]:
        ent = self.get_entitlement(user_id)
        spec: PlanSpec = ent["spec"]
        if spec.max_ai_queries_per_month >= 0 and ent["ai_queries_used"] >= spec.max_ai_queries_per_month:
            return (
                False,
                f"Gói **{spec.display_name}** đã dùng hết **{ent['ai_queries_used']}/{spec.max_ai_queries_per_month}** "
                f"lượt hỏi AI trong tháng `{ent['year_month']}`. Nâng cấp Pro để mở khóa 100 lượt/tháng.",
            )
        return True, "OK"

    # ------------------------------------------------------------------
    # VietQR Payment Orders & Idempotent Confirmation
    # ------------------------------------------------------------------
    def create_order(self, user_id: str, target_plan: str) -> dict[str, Any]:
        if target_plan not in ("pro", "business"):
            raise ValueError("target_plan must be 'pro' or 'business'.")
        current = self.get_entitlement(user_id)["plan"]
        if current not in ("free", target_plan):
            raise ValueError(
                f"Gói {get_plan_spec(current).display_name} còn hạn. Chỉ gia hạn cùng gói; đổi gói sau khi hết hạn."
            )
        spec = get_plan_spec(target_plan)
        order_code = generate_order_code()

        if self.is_supabase_live:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    f"{self.supabase_url}/rest/v1/payment_orders",
                    headers={**self._sb_headers(service=True), "Prefer": "return=representation"},
                    json={
                        "order_code": order_code,
                        "user_id": user_id,
                        "target_plan": target_plan,
                        "amount_vnd": spec.monthly_price_vnd,
                        "status": "pending",
                    },
                )
            if resp.status_code >= 400:
                raise RuntimeError(f"Supabase create_order failed: {resp.text}")
            return resp.json()[0]

        con = self._local_con()
        try:
            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            con.execute(
                "INSERT INTO local_orders VALUES (?, ?, ?, ?, 'pending', NULL, NULL, ?)",
                [order_code, user_id, target_plan, spec.monthly_price_vnd, now_utc],
            )
            return {
                "order_code": order_code,
                "user_id": user_id,
                "target_plan": target_plan,
                "amount_vnd": spec.monthly_price_vnd,
                "status": "pending",
            }
        finally:
            con.close()

    def confirm_payment_idempotent(
        self,
        order_code: str,
        sepay_tx_id: str,
        transfer_amount: int,
        raw_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Atomically mark an order paid and extend subscription (+30 days). Safe under retries/races."""
        clean_code = order_code.strip().upper()
        if self.is_supabase_live:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    f"{self.supabase_url}/rest/v1/rpc/confirm_sepay_payment",
                    headers=self._sb_headers(service=True),
                    json={
                        "p_order_code": clean_code,
                        "p_sepay_tx_id": str(sepay_tx_id),
                        "p_transfer_amount": int(transfer_amount),
                        "p_raw_payload": raw_payload or {},
                    },
                )
            if resp.status_code >= 400:
                raise RuntimeError(f"confirm_sepay_payment RPC failed: {resp.text}")
            return resp.json()

        con = self._local_con()
        try:
            con.execute("BEGIN TRANSACTION")
            dup = con.execute("SELECT order_code FROM local_orders WHERE sepay_tx_id = ?", [str(sepay_tx_id)]).fetchone()
            if dup:
                con.execute("COMMIT")
                return {"ok": True, "status": "already_processed", "order_code": dup[0]}

            row = con.execute(
                "SELECT order_code, user_id, target_plan, amount_vnd, status FROM local_orders WHERE order_code = ?",
                [clean_code],
            ).fetchone()
            if not row:
                con.execute("ROLLBACK")
                return {"ok": False, "status": "order_not_found", "order_code": clean_code}

            o_code, uid, target_plan, expected_amt, status = row
            if status == "paid":
                con.execute("COMMIT")
                return {"ok": True, "status": "already_paid", "order_code": o_code}

            if int(transfer_amount) < int(expected_amt):
                con.execute("ROLLBACK")
                return {"ok": False, "status": "underpaid", "expected": expected_amt, "received": transfer_amount}

            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            con.execute(
                "UPDATE local_orders SET status = 'paid', sepay_tx_id = ?, paid_at = ? WHERE order_code = ?",
                [str(sepay_tx_id), now_utc, o_code],
            )
            cur = con.execute("SELECT plan, plan_expires_at FROM local_users WHERE user_id = ?", [uid]).fetchone()
            cur_plan, cur_exp = cur if cur else ("free", None)
            if cur_plan not in ("free", target_plan) and (cur_exp is None or cur_exp > now_utc):
                con.execute("ROLLBACK")
                return {
                    "ok": False,
                    "status": "plan_conflict",
                    "order_code": o_code,
                    "message": "Đã nhận tiền nhưng bạn đang có gói khác còn hạn. Vui lòng liên hệ hỗ trợ.",
                }
            base_dt = cur_exp if (cur_exp and cur_exp > now_utc) else now_utc
            new_exp = base_dt + timedelta(days=30)
            con.execute(
                "UPDATE local_users SET plan = ?, plan_expires_at = ? WHERE user_id = ?",
                [target_plan, new_exp, uid],
            )
            con.execute("COMMIT")
            return {"ok": True, "status": "activated", "order_code": o_code, "plan": target_plan, "plan_expires_at": new_exp.isoformat()}
        except Exception:
            con.execute("ROLLBACK")
            raise
        finally:
            con.close()
