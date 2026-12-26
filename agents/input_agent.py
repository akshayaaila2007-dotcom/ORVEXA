"""Agents 1a/1b - Travel Input Understanding Agent (+ validation node)."""
from __future__ import annotations

import re
from datetime import date

from agents.state import TravelState, trace_entry
from services.http_client import ServiceError
from services.llm_service import get_llm
from utils.validators import (ACCOMMODATION_TYPES, TRANSPORT_MODES, TRAVEL_STYLES, describe_missing,
                              validate_trip_input)

EXTRACT_KEYS = ["start_location", "destination", "departure_date", "return_date", "num_days", "adults",
                "children", "budget", "travel_style", "transport", "accommodation_pref", "food_prefs",
                "interests", "special_requirements"]


def heuristic_extract(text: str) -> dict:
    """Very small regex fallback used only when no LLM is configured."""
    out: dict = {}
    m = re.search(r"from\s+([A-Za-z][A-Za-z .'-]*?)\s+to\s+([A-Za-z][A-Za-z .'-]*?)(?=\s+(?:for|with|in|on|under|within|budget|by|starting)\b|[,.;!?]|$)", text, re.I)
    if m:
        out["start_location"], out["destination"] = m.group(1).strip(), m.group(2).strip()
    else:
        m = re.search(r"\b(?:trip|travel|visit|go|going|plan)\s+(?:a\s+)?(?:\d+[- ]days?\s+)?(?:trip\s+)?to\s+([A-Za-z][A-Za-z .'-]*?)(?=\s+(?:for|with|in|on|under|within|budget|by|from)\b|[,.;!?]|$)", text, re.I)
        if m:
            out["destination"] = m.group(1).strip()
    if (d := re.search(r"(\d+)\s*[- ]?\s*days?\b", text, re.I)):
        out["num_days"] = int(d.group(1))
    if (p := re.search(r"(\d+)\s*(?:people|persons|travellers|travelers|adults|friends)", text, re.I)):
        out["adults"] = int(p.group(1))
    if (c := re.search(r"(\d+)\s*(?:kids|children|child)", text, re.I)):
        out["children"] = int(c.group(1))
    b = re.search(r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)\s*(k|lakhs?|l)?\b", text, re.I) or \
        re.search(r"budget\s*(?:of|is|:)?\s*([\d,]+(?:\.\d+)?)\s*(k|lakhs?|l)?\b", text, re.I)
    if b:
        value = float(b.group(1).replace(",", ""))
        unit = (b.group(2) or "").lower()
        out["budget"] = value * (1000 if unit == "k" else 100000 if unit.startswith("l") else 1)
    if (iso := re.findall(r"\d{4}-\d{2}-\d{2}", text)):
        out["departure_date"] = iso[0]
        if len(iso) > 1:
            out["return_date"] = iso[1]
    for style in TRAVEL_STYLES:
        if style == "Budget":  # "budget" alone usually means money, not the travel style
            if re.search(r"\b(budget (?:trip|travel|traveller|traveler|style)|low[- ]budget|cheap|backpack\w*)\b", text, re.I):
                out["travel_style"] = style
                break
        elif re.search(rf"\b{re.escape(style.lower())}\b", text, re.I):
            out["travel_style"] = style
            break
    return out


def llm_extract(text: str) -> dict:
    llm = get_llm()
    system = (
        f"You extract travel trip requirements from a user's message. Today is {date.today().isoformat()}. "
        f"Return a JSON object with exactly these keys: {EXTRACT_KEYS}. Use null for anything the user did not say - "
        f"never guess or invent values. Dates must be YYYY-MM-DD. budget is a number in INR. "
        f"travel_style must be one of {TRAVEL_STYLES}; transport one of {TRANSPORT_MODES}; accommodation_pref one of "
        f"{ACCOMMODATION_TYPES}; food_prefs and interests are lists of short strings."
    )
    data = llm.complete_json(system, text, required_keys=["destination"])
    return {k: v for k, v in data.items() if k in EXTRACT_KEYS and v not in (None, "", [])}


def input_agent(state: TravelState) -> dict:
    """Agent 1: understand the request (free text and/or form) and merge into one raw dict."""
    form = {k: v for k, v in (state.get("form_input") or {}).items() if v not in (None, "", [])}
    request = (state.get("user_request") or "").strip()
    extracted: dict = {}
    errors: list[str] = []
    method = "form"
    if request:
        llm = get_llm()
        if llm.is_configured():
            try:
                extracted, method = llm_extract(request), "llm"
            except ServiceError as exc:
                errors.append(f"Could not use the AI to read your request ({exc}); used simple text matching instead.")
        if not extracted:
            extracted, method = heuristic_extract(request), "heuristic"
    raw = {**extracted, **form}  # explicit form values win over free text
    return {"trip_raw": raw, "errors": errors,
            "trace": [trace_entry("Input Understanding", f"Extracted {len(raw)} fields via {method}.")]}


def input_validator(state: TravelState) -> dict:
    """Validation node: normalise values, list missing details, collect errors."""
    result = validate_trip_input(state.get("trip_raw") or {})
    msg = "Input valid." if result.ok else f"Needs attention: {len(result.errors)} error(s), missing: {describe_missing(result.missing) or 'none'}."
    return {"trip": result.cleaned, "missing_fields": result.missing, "validation_errors": result.errors,
            "warnings": result.warnings, "status": "ok" if result.ok else "needs_input",
            "trace": [trace_entry("Input Validation", msg)]}


def after_input_validation(state: TravelState) -> str:
    """Conditional edge: continue only with a complete, valid request."""
    return "invalid" if state.get("validation_errors") or state.get("missing_fields") else "valid"
