"""Single source of truth for Freemium SaaS plan limits, pricing & entitlements."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PlanSpec:
    plan_id: str
    display_name: str
    monthly_price_vnd: int
    original_price_vnd: int
    max_employees_per_audit: int
    max_real_audits_per_month: int  # -1 = unlimited
    max_ai_queries_per_month: int   # -1 = unlimited
    max_visible_alerts: int         # -1 = unlimited
    can_export_excel: bool
    can_use_xai_audit: bool
    can_use_approved_ot: bool
    can_use_webhook_api: bool


PLANS: dict[str, PlanSpec] = {
    "free": PlanSpec(
        plan_id="free",
        display_name="Free (Dùng thử)",
        monthly_price_vnd=0,
        original_price_vnd=0,
        max_employees_per_audit=30,
        max_real_audits_per_month=1,
        max_ai_queries_per_month=3,
        max_visible_alerts=5,
        can_export_excel=False,
        can_use_xai_audit=False,
        can_use_approved_ot=False,
        can_use_webhook_api=False,
    ),
    "pro": PlanSpec(
        plan_id="pro",
        display_name="Pro Early-Bird (chodev.pro)",
        monthly_price_vnd=299_000,
        original_price_vnd=499_000,
        max_employees_per_audit=150,
        max_real_audits_per_month=-1,
        max_ai_queries_per_month=100,
        max_visible_alerts=-1,
        can_export_excel=True,
        can_use_xai_audit=True,
        can_use_approved_ot=True,
        can_use_webhook_api=False,
    ),
    "business": PlanSpec(
        plan_id="business",
        display_name="Business / Factory",
        monthly_price_vnd=1_990_000,
        original_price_vnd=2_900_000,
        max_employees_per_audit=500,
        max_real_audits_per_month=-1,
        max_ai_queries_per_month=-1,
        max_visible_alerts=-1,
        can_export_excel=True,
        can_use_xai_audit=True,
        can_use_approved_ot=True,
        can_use_webhook_api=True,
    ),
}


def get_plan_spec(plan_id: str | None) -> PlanSpec:
    return PLANS.get((plan_id or "free").lower(), PLANS["free"])
