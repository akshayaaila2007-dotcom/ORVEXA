"""Agent 6 - Budget Analysis Agent (rate-based ESTIMATES, optional AI commentary)."""
from __future__ import annotations

from agents.state import TravelState, trace_entry
from services.http_client import ServiceError
from services.llm_service import get_llm
from utils.calculations import compare_styles, estimate_budget, lower_cost_alternative, savings_suggestions


def compute_budget(trip: dict, itinerary: list[dict], route_info: dict | None, with_alternatives: bool = True) -> dict:
    """Deterministic budget analysis used by the graph, the Budget page and the correction agent."""
    ic = (route_info or {}).get("intercity") or {}
    road_km, air_km = (ic.get("road_km"), ic.get("air_km")) if ic.get("available") else (None, None)
    activity_total = sum(d.get("est_activity_cost", 0) for d in itinerary) or None
    local_km = sum(a.get("travel_km", 0) or 0 for d in itinerary for a in d.get("activities", [])) or None
    result = estimate_budget(trip, road_km, air_km, activity_total, local_km)
    result["intercity_source"] = ic.get("source") or "unknown"
    result["distance_is_estimate"] = bool(ic.get("is_estimate", True))
    if with_alternatives:
        result["savings"] = savings_suggestions(trip, result, road_km, air_km)
        result["style_comparison"] = compare_styles(trip, road_km, air_km)
        result["lower_cost_alternative"] = lower_cost_alternative(trip, road_km, air_km)
    result["ai_analysis"] = None
    return result


def add_ai_analysis(trip: dict, result: dict, errors: list[str]) -> None:
    llm = get_llm()
    if not llm.enrichment_enabled():
        return
    try:
        data = llm.complete_json(
            "You are a travel budget analyst. Using ONLY the numbers given, explain in plain language where the traveller can save "
            "money. Return JSON {\"summary\": string, \"where_to_save\": [string], \"risks\": [string]}. Do not quote real-world prices.",
            f"Trip: {trip['destination']} for {result['days']} days, {trip['travellers']} travellers, style {result['style']}. "
            f"Budget {result['budget']}. Estimated categories: {result['categories']}. Total {result['total']}.",
            required_keys=["summary", "where_to_save"])
        result["ai_analysis"] = {"summary": str(data["summary"])[:800], "where_to_save": [str(x)[:200] for x in data["where_to_save"]][:6],
                                 "risks": [str(x)[:200] for x in data.get("risks", [])][:4], "source": "AI-generated from the estimates above"}
    except ServiceError as exc:
        errors.append(f"AI budget analysis skipped: {exc}")


def budget_agent(state: TravelState) -> dict:
    trip, errors = state["trip"], []
    result = compute_budget(trip, state.get("itinerary", []), state.get("route_info"))
    add_ai_analysis(trip, result, errors)
    return {"budget_analysis": result, "errors": errors,
            "trace": [trace_entry("Budget Analysis", f"Estimated total {result['total']:,.0f} ({result['utilisation_pct']}% of budget, status: {result['status']}).")]}
