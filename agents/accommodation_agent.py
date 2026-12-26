"""Agent 7 - Accommodation Agent.  Real names come from OpenStreetMap; prices are ESTIMATES;
availability is never claimed."""
from __future__ import annotations

from agents.itinerary_agent import _centroid
from agents.state import TravelState, trace_entry
from services.accommodation_service import booking_search_url, estimate_nightly_range, find_osm_stays, map_url
from services.http_client import ServiceError
from services.llm_service import get_llm
from utils.calculations import rooms_needed
from utils.helpers import haversine_km, trip_length_days, parse_date

DISCLAIMER = "Availability and live prices are NOT confirmed. Price ranges are estimates; use the search links to check real offers."


def recommend_stays(trip: dict, dest: dict, itinerary: list[dict], stays: list[dict] | None = None, limit: int = 6) -> dict:
    """Rank OSM stays by type match, listing quality and closeness to the planned activities."""
    style, pref = trip["travel_style"], trip.get("accommodation_pref", "No preference")
    nights = max(trip_length_days(parse_date(trip["departure_date"]), parse_date(trip["return_date"])) - 1, 0)
    rooms = rooms_needed(trip.get("adults", 1), trip.get("children", 0))
    acts = [a for d in itinerary for a in d.get("activities", [])]
    centre = _centroid(acts, (dest.get("lat"), dest.get("lon")) if dest.get("lat") is not None else None)
    listings = []
    for s in stays or []:
        km = haversine_km(*centre, s["lat"], s["lon"]) if centre else None
        type_match = pref in ("No preference", s["type"])
        score = (3 if type_match else 0) + s.get("score", 0) + (1.5 if s.get("stars") else 0) - (min(km, 15) / 3 if km is not None else 0)
        lo, hi = estimate_nightly_range(style, s["type"] if pref == "No preference" else pref)
        reasons = []
        if km is not None:
            reasons.append(f"about {km:.1f} km (straight line) from the centre of your planned activities")
        reasons.append(f"matches your '{pref}' preference" if pref != "No preference" and type_match else f"listed as {s['type']}")
        if s.get("website"):
            reasons.append("has a website listed on OpenStreetMap")
        listings.append({**s, "distance_to_activities_km": round(km, 1) if km is not None else None, "rank_score": round(score, 2),
                         "est_price_range": [lo, hi], "est_total_range": [lo * rooms * nights, hi * rooms * nights],
                         "reason": "; ".join(reasons).capitalize() + ".", "booking_search_url": booking_search_url(s["name"], trip["destination"]),
                         "map_url": map_url(s["lat"], s["lon"])})
    listings.sort(key=lambda x: -x["rank_score"])
    lo, hi = estimate_nightly_range(style, pref)
    return {"verified_listings": listings[:limit], "ai_suggestions": [], "rooms": rooms, "nights": nights,
            "est_nightly_range": [lo, hi], "est_total_range": [lo * rooms * nights, hi * rooms * nights],
            "disclaimer": DISCLAIMER, "notes": []}


def add_ai_area_suggestions(trip: dict, result: dict, errors: list[str]) -> None:
    llm = get_llm()
    if not llm.enrichment_enabled():
        return
    try:
        data = llm.complete_json(
            "You are an accommodation advisor. Suggest 3 neighbourhoods/areas and property TYPES to look at. Do NOT invent hotel names, "
            "prices or availability. Return JSON {\"suggestions\": [{\"area\": string, \"type\": string, \"reason\": string}]}.",
            f"Destination: {trip['destination']}. Style: {trip['travel_style']}. Travellers: {trip['travellers']} "
            f"({trip.get('children', 0)} children). Preference: {trip.get('accommodation_pref')}. Interests: {trip.get('interests')}.",
            required_keys=["suggestions"])
        for s in data["suggestions"][:3]:
            if isinstance(s, dict) and s.get("area"):
                result["ai_suggestions"].append({"name": f"{s.get('type', 'Stay')} in {s['area']}", "area": str(s["area"])[:80],
                                                 "type": str(s.get("type", ""))[:60], "reason": str(s.get("reason", ""))[:300],
                                                 "verified": False, "est_price_range": result["est_nightly_range"],
                                                 "booking_search_url": booking_search_url(str(s["area"]), trip["destination"]),
                                                 "source": "AI suggestion (not a verified listing)"})
    except ServiceError as exc:
        errors.append(f"AI accommodation suggestions skipped: {exc}")


def accommodation_agent(state: TravelState) -> dict:
    trip, dest, errors = state["trip"], state.get("destination_info") or {}, []
    stays: list[dict] = []
    if dest.get("lat") is not None:
        try:
            stays = find_osm_stays(dest["lat"], dest["lon"])
        except ServiceError as exc:
            errors.append(str(exc))
    result = recommend_stays(trip, dest, state.get("itinerary", []), stays)
    if not stays:
        result["notes"].append("No verified listings found from OpenStreetMap; showing estimates and AI suggestions (if configured) only.")
    add_ai_area_suggestions(trip, result, errors)
    return {"accommodation": result, "errors": errors,
            "trace": [trace_entry("Accommodation", f"{len(result['verified_listings'])} OSM listings, {len(result['ai_suggestions'])} AI suggestions.")]}
