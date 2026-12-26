"""Agent 3 - Travel Planning Agent: turns preferences into a high-level strategy."""
from __future__ import annotations

from agents.state import TravelState, trace_entry
from services.http_client import ServiceError
from services.llm_service import get_llm
from utils.helpers import trip_length_days, parse_date

# (pace, max attractions per full day)
STYLE_PACE = {"Budget": ("balanced", 4), "Luxury": ("relaxed", 3), "Adventure": ("packed", 4), "Family": ("relaxed", 3),
              "Romantic": ("relaxed", 3), "Solo": ("balanced", 4), "Cultural": ("balanced", 4), "Nature and relaxation": ("relaxed", 3)}
STYLE_CATEGORIES = {
    "Cultural": ["historic", "museum", "gallery", "temple / worship"], "Adventure": ["peak", "waterfall", "nature", "theme_park", "viewpoint"],
    "Nature and relaxation": ["park / garden", "nature", "beach", "viewpoint", "waterfall"], "Romantic": ["viewpoint", "beach", "park / garden", "historic"],
    "Family": ["zoo", "theme_park", "aquarium", "park / garden", "museum"], "Luxury": ["attraction", "historic", "viewpoint"],
    "Budget": ["viewpoint", "park / garden", "beach", "temple / worship", "historic"], "Solo": ["museum", "historic", "attraction", "viewpoint"],
}
INTEREST_CATEGORIES = {
    "beaches": ["beach"], "history": ["historic", "museum"], "temples & religion": ["temple / worship"],
    "museums & art": ["museum", "gallery"], "nature": ["park / garden", "nature", "waterfall", "viewpoint"],
    "wildlife": ["zoo", "nature"], "adventure": ["peak", "waterfall", "theme_park"], "relaxation": ["beach", "park / garden"],
    "photography": ["viewpoint", "historic"], "shopping": [], "nightlife": [], "food": [],
}


def build_strategy(trip: dict) -> dict:
    """Deterministic strategy (no LLM needed)."""
    style = trip["travel_style"]
    pace, per_day = STYLE_PACE.get(style, ("balanced", 4))
    if trip.get("children", 0) > 0:
        per_day, pace = min(per_day, 3), "relaxed" if pace == "packed" else pace
    days = trip_length_days(parse_date(trip["departure_date"]), parse_date(trip["return_date"]))
    interest_cats: list[str] = []
    for interest in trip.get("interests", []):
        interest_cats += INTEREST_CATEGORIES.get(interest.lower(), [])
    notes = []
    if trip.get("children"):
        notes.append("Children on board: at most 3 sights per day with a long lunch break.")
    if trip.get("special_requirements"):
        notes.append(f"Special requirements to respect: {trip['special_requirements']}")
    if days == 1:
        notes.append("Single-day trip: only the top highlights are scheduled.")
    return {
        "style": style, "pace": pace, "max_per_day": per_day, "days": days,
        "budget_per_day": round(trip["budget"] / days) if days else trip["budget"],
        "budget_per_person_per_day": round(trip["budget"] / max(trip["travellers"], 1) / days) if days else 0,
        "interest_categories": list(dict.fromkeys(interest_cats)),
        "style_categories": STYLE_CATEGORIES.get(style, []), "notes": notes, "ai_summary": "",
    }


def planning_agent(state: TravelState) -> dict:
    trip = state["trip"]
    strategy, errors = build_strategy(trip), []
    llm = get_llm()
    if llm.enrichment_enabled():
        try:
            data = llm.complete_json(
                "You are a senior travel planner. Write a 2-3 sentence planning strategy for this trip in plain language. "
                "Do not invent prices, opening hours or specific venues. Return JSON {\"summary\": string}.",
                f"Trip: {trip}. Pace: {strategy['pace']}. Max sights/day: {strategy['max_per_day']}.", required_keys=["summary"])
            strategy["ai_summary"] = str(data["summary"])[:600]
        except ServiceError as exc:
            errors.append(f"Planning summary skipped: {exc}")
    return {"strategy": strategy, "errors": errors,
            "trace": [trace_entry("Travel Planning", f"Strategy: {strategy['pace']} pace, {strategy['max_per_day']} sights/day.")]}
