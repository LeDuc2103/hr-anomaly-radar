"""GenAI Executive Brief & Root-Cause Explainer powered by Google Gemini API.

Automatically falls back to a deterministic, data-driven Executive Brief when
GEMINI_API_KEY is not configured so local demos and Streamlit Cloud never fail.
"""

from __future__ import annotations

import os
import re
from typing import Any

import pandas as pd
from dotenv import load_dotenv

load_dotenv()


def _build_context(anomalies: pd.DataFrame, scope_label: str) -> dict[str, Any]:
    total = len(anomalies)
    critical = int((anomalies["severity"] == "Critical").sum()) if total else 0
    high = int((anomalies["severity"] == "High").sum()) if total else 0
    total_impact = float(anomalies["impact_vnd"].sum()) if total else 0.0

    by_type = (
        anomalies.groupby("anomaly_type")
        .size()
        .sort_values(ascending=False)
        .to_dict()
        if total
        else {}
    )
    by_dept = (
        anomalies.groupby("department")
        .size()
        .sort_values(ascending=False)
        .head(3)
        .to_dict()
        if total
        else {}
    )
    top_cases = (
        anomalies.head(5)[["alert_id", "employee_id", "department", "anomaly_type", "risk_score", "evidence"]]
        .to_dict(orient="records")
        if total
        else []
    )
    return {
        "scope": scope_label,
        "total_alerts": total,
        "critical_alerts": critical,
        "high_alerts": high,
        "payroll_impact_vnd": total_impact,
        "by_type": by_type,
        "top_departments": by_dept,
        "top_cases": top_cases,
    }


def _fallback_brief(ctx: dict[str, Any]) -> str:
    if ctx["total_alerts"] == 0:
        return f"### Executive Audit Brief ({ctx['scope']})\n\nNo attendance or payroll anomalies detected for the selected filters."

    top_dept_str = ", ".join(f"**{k}** ({v} alerts)" for k, v in ctx["top_departments"].items())
    type_lines = "\n".join(
        f"- `{k}`: **{v:,}** flagged cases" for k, v in ctx["by_type"].items()
    )
    case_lines = "\n".join(
        f"- **{c['alert_id']}** (`{c['employee_id']}` - {c['department']}, risk `{c['risk_score']}`): {c['evidence']}"
        for c in ctx["top_cases"]
    )
    return (
        f"### Executive Audit Brief — {ctx['scope']}\n\n"
        f"**Overview:** Detected **{ctx['total_alerts']:,}** anomalies "
        f"(**{ctx['critical_alerts']:,} Critical**, **{ctx['high_alerts']:,} High**), "
        f"with an estimated payroll exposure of **{ctx['payroll_impact_vnd']:,.0f} VND**.\n\n"
        f"**Highest-Risk Departments:** {top_dept_str}\n\n"
        f"**Breakdown by Anomaly Type:**\n{type_lines}\n\n"
        f"**Top Priority Cases to Audit:**\n{case_lines}\n\n"
        f"**Recommended HR & Payroll Actions:**\n"
        f"1. Freeze payout verification for `payroll_mismatch` records exceeding 1,000,000 VND variance.\n"
        f"2. Review gate CCTV / badge logs for `impossible_punch` events to rule out buddy punching or device clock drift.\n"
        f"3. Require department manager sign-off on `phantom_ot` spikes (>2.0 Z-score above personal baseline)."
    )


def _get_secret(key: str, default: str = "") -> str:
    val = os.getenv(key, "").strip()
    if val:
        return val
    try:
        import streamlit as st

        return str(st.secrets.get(key, default)).strip()
    except Exception:
        return default


def _parse_gemini_version(model_name: str) -> float:
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", model_name)
    return float(m.group(1)) if m else 0.0


def list_available_gemini_models() -> list[str]:
    """Dynamically discover generateContent-capable Gemini models sorted newest-version first (e.g. 4.x -> 3.x)."""
    api_key = _get_secret("GEMINI_API_KEY")
    fallback_models = ["gemini-3.5-pro", "gemini-3.5-flash", "gemini-3.0-pro", "gemini-3.0-flash"]
    if not api_key:
        return fallback_models

    try:
        from google import genai

        client = genai.Client(api_key=api_key)
        found: list[str] = []
        for m in client.models.list():
            name = (getattr(m, "name", "") or "").replace("models/", "")
            actions = getattr(m, "supported_actions", None) or getattr(m, "supported_generation_methods", None) or []
            if not name.startswith("gemini-"):
                continue
            if any(
                skip in name
                for skip in (
                    "embedding",
                    "aqa",
                    "imagen",
                    "veo",
                    "tts",
                    "audio",
                    "robotics",
                    "computer-use",
                    "1.0",
                    "1.5",
                    "2.0",
                )
            ):
                continue
            if actions and not any("generateContent" in str(a) for a in actions):
                continue
            found.append(name)

        if found:
            unique = list(set(found))
            # If Gemini 3.x or 4.x models are available, filter out legacy 2.5 models that 404 for new keys
            newer = [x for x in unique if _parse_gemini_version(x) >= 3.0]
            candidates = newer if newer else unique

            def _sort_key(m_name: str) -> tuple[int, float, int, str]:
                ver = _parse_gemini_version(m_name)
                # Prefer Flash models first (free-tier friendly), then Flash-Lite, then Pro/flagship
                if "flash" in m_name and "lite" not in m_name:
                    tier = 0
                elif "flash" in m_name:
                    tier = 1
                else:
                    tier = 2
                is_preview = 1 if ("preview" in m_name or "exp" in m_name) else 0
                return (tier, -ver, is_preview, m_name)

            candidates.sort(key=_sort_key)
            return candidates
    except Exception:
        pass
    return fallback_models


def call_gemini_text(prompt: str, preferred_model: str | None = None) -> tuple[str, str]:
    """Call Gemini generate_content with automatic 404/429 fallback across available live models."""
    api_key = _get_secret("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("No GEMINI_API_KEY configured")

    from google import genai

    client = genai.Client(api_key=api_key)
    live_models = list_available_gemini_models()
    candidates: list[str] = []
    if preferred_model:
        candidates.append(preferred_model.strip())
    for m in live_models:
        if m not in candidates:
            candidates.append(m)

    last_err: Exception | None = None
    for model_name in candidates[:8]:
        try:
            resp = client.models.generate_content(model=model_name, contents=prompt)
            text = (resp.text or "").strip()
            if text:
                return text, model_name
        except Exception as exc:
            last_err = exc
            err_str = str(exc)
            # Retry next available model on 404 (retired) or 429 (quota/free-tier limit on flagship models)
            if any(code in err_str for code in ("404", "NOT_FOUND", "no longer available", "429", "RESOURCE_EXHAUSTED")):
                continue
            raise
    if last_err is not None:
        raise last_err
    raise RuntimeError("Gemini returned empty response")


def generate_executive_brief(
    anomalies: pd.DataFrame,
    scope_label: str = "All Departments",
    model_override: str | None = None,
) -> tuple[str, str]:
    """Return (markdown_brief, source_mode) where source_mode is 'Gemini API' or 'Deterministic Fallback'."""
    ctx = _build_context(anomalies, scope_label)
    api_key = _get_secret("GEMINI_API_KEY")
    model_name = (model_override or _get_secret("GEMINI_MODEL") or "").strip() or None

    if not api_key:
        return _fallback_brief(ctx), "Deterministic Fallback (set GEMINI_API_KEY to enable live Gemini)"

    prompt = (
        "You are a Senior HR Data & Payroll Auditor. Based strictly on the JSON metrics below, "
        "write a concise, executive-ready Markdown audit brief in English with 3 sections:\n"
        "1. Key Risk Findings (cite exact numbers & VND impact)\n"
        "2. Likely Root Causes\n"
        "3. Prioritized Action Plan (3 concrete steps)\n\n"
        f"Metrics JSON:\n{ctx}"
    )

    try:
        text, used_model = call_gemini_text(prompt, preferred_model=model_name)
        return text, f"Gemini API ({used_model})"
    except Exception as exc:  # pragma: no cover - graceful degradation
        return (
            _fallback_brief(ctx) + f"\n\n> *Note: Live Gemini call fell back due to: `{exc}`*",
            "Fallback (Gemini unavailable)",
        )
