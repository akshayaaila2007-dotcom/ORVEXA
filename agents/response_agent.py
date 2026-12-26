"""Agent 10 - Final Response Agent: assembles the structured plan handed to Streamlit."""
from __future__ import annotations

from agents.state import TravelState, trace_entry
from config import get_settings
from utils.helpers import fmt_money, now_iso


def _data_sources(state: TravelState) -> dict:
    dest, route, budget = state.get("destination_info") or {}, state.get("route_info") or {}, state.get("budget_analysis") or {}
    acc, weather = state.get("accommodation") or {}, state.get("weather") or {}
    verified = list(dest.get("sources", []))
    if any(not r.get("is_estimate", True) for r in route.get("days", [])):
        verified.append("Distances & travel times: " + next(r["source"] for r in route["days"] if not r.get("is_estimate", True)))
    if acc.get("verified_listings"):
        verified.append("Accommodation names: OpenStreetMap (crowd-sourced; availability not confirmed)")
    if weather.get("available"):
        verified.append("Weather: OpenWeather (live)")
    estimated = ["Budget figures (rate-based estimate, not live prices)", "Visit durations and entry costs (category defaults)",
                 "Accommodation price ranges (estimate)"]
    if any(r.get("is_estimate") for r in route.get("days", [])) or (route.get("intercity") or {}).get("is_estimate"):
        estimated.append("Some distances/times are straight-line x 1.35 estimates (no live routing)")
    ai = []
    if (state.get("strategy") or {}).get("ai_summary"):
        ai.append("Planning summary")
    if dest.get("ai_insights"):
        ai.append("Destination insights")
    if any(a.get("source", "").startswith("AI") for a in dest.get("attractions", [])):
        ai.append("Some attractions were suggested by AI (locations checked on OpenStreetMap)")
    if any(d.get("ai_generated_fields") for d in state.get("itinerary", [])):
        ai.append("Day themes, tips and food ideas")
    if budget.get("ai_analysis"):
        ai.append("Budget commentary")
    if acc.get("ai_suggestions"):
        ai.append("Area / property-type suggestions")
    return {"verified": verified, "estimated": estimated, "ai_generated": ai}


def response_agent(state: TravelState) -> dict:
    if state.get("status") == "needs_input" or state.get("validation_errors") or state.get("missing_fields"):
        plan = {"status": "needs_input", "generated_at": now_iso(), "missing_fields": state.get("missing_fields", []),
                "validation_errors": state.get("validation_errors", []), "trip": state.get("trip", {}), "errors": list(dict.fromkeys(state.get("errors", []))),
                "trace": state.get("trace", [])}
        return {"final_plan": plan, "trace": [trace_entry("Final Response", "Request incomplete - asking the user for more details.")]}
    trip, budget, dest = state["trip"], state.get("budget_analysis") or {}, state.get("destination_info") or {}
    sym = get_settings().currency_symbol
    n_acts = sum(len(d["activities"]) for d in state.get("itinerary", []))
    totals = (state.get("route_info") or {}).get("totals", {})
    overview = (f"{(state.get('strategy') or {}).get('days', len(state.get('itinerary', [])))}-day {trip['travel_style'].lower()} trip from "
                f"{trip['start_location']} to {trip['destination']} for {trip['travellers']} traveller(s) with {n_acts} planned activities. "
                f"Estimated cost {fmt_money(budget.get('total'), sym)} against a budget of {fmt_money(trip['budget'], sym)} "
                f"({budget.get('status', 'n/a')}). Daily travel by road totals about {totals.get('total_optimised_km', 0)} km after optimisation.")
    report = state.get("validation_report") or {}
    status = "complete" if n_acts and report.get("passed", True) else "partial"
    plan = {
        "plan_version": 1, "status": status, "generated_at": now_iso(), "overview": overview, "trip": trip,
        "strategy": state.get("strategy"), "destination": dest, "itinerary": state.get("itinerary", []),
        "unscheduled": state.get("unscheduled", []), "routes": state.get("route_info"), "budget": budget,
        "accommodation": state.get("accommodation"), "weather": state.get("weather"), "validation": report,
        "data_sources": _data_sources(state), "warnings": state.get("warnings", []),
        "errors": list(dict.fromkeys(state.get("errors", []))), "trace": state.get("trace", []),
    }
    final_trace = trace_entry("Final Response", f"Plan assembled ({status}).")
    plan["trace"] = [*plan["trace"], final_trace]
    return {"final_plan": plan, "trace": [final_trace]}
