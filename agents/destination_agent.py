"""Agent 2 - Destination Research Agent: verified data (OSM, Wikipedia) + optional AI insights."""
from __future__ import annotations

from agents.state import TravelState, trace_entry
from config import get_settings
from services.geocoding_service import geocode
from services.http_client import ServiceError
from services.llm_service import get_llm
from services.places_service import CATEGORY_DEFAULTS, get_attractions, get_restaurants, wikipedia_lookup
from utils.helpers import haversine_km, parse_date, trip_length_days


def research_destination(name: str, days: int, interests: list[str] | None = None, style: str = "Budget",
                         use_llm: bool = True) -> tuple[dict, list[str]]:
    """Shared by the planner, the Explore page and the assistant.  Returns (info, errors)."""
    errors: list[str] = []
    info: dict = {"name": name, "verified": False, "lat": None, "lon": None, "description": "", "image_url": "",
                  "wiki_url": "", "country": "", "attractions": [], "restaurants": [], "ai_insights": None, "sources": []}
    try:
        geo = geocode(name)
    except ServiceError as exc:
        return info, [str(exc)]
    if not geo:
        return info, [f"Could not find '{name}' on OpenStreetMap. Try a more specific name, e.g. 'Panaji, Goa'."]
    info.update(name=name, lat=geo["lat"], lon=geo["lon"], country=geo["country"], display_name=geo["display_name"], verified=True)
    info["sources"].append("Coordinates: OpenStreetMap Nominatim")
    try:
        wiki = wikipedia_lookup(name)
        if wiki:
            info.update(description=wiki["extract"], image_url=wiki["image_url"], wiki_url=wiki["url"])
            info["sources"].append("Description & image: Wikipedia")
    except ServiceError as exc:
        errors.append(str(exc))
    try:
        info["attractions"] = get_attractions(geo["lat"], geo["lon"])
        info["sources"].append("Attractions: OpenStreetMap Overpass")
    except ServiceError as exc:
        errors.append(str(exc))
    try:
        info["restaurants"] = get_restaurants(geo["lat"], geo["lon"])
        info["sources"].append("Restaurants: OpenStreetMap Overpass")
    except ServiceError as exc:
        errors.append(str(exc))

    llm = get_llm()
    if use_llm and llm.enrichment_enabled():
        need_extra = len(info["attractions"]) < max(days * 2, 4)
        try:
            data = llm.complete_json(
                "You are a destination expert. Return JSON {\"why_suitable\": string, \"highlights\": [string], \"local_tips\": [string], "
                "\"extra_attractions\": [string]}. extra_attractions are real, well-known attraction names in or near the destination "
                "(empty list if unsure). Never invent prices or opening hours.",
                f"Destination: {name}. Trip length: {days} days. Style: {style}. Interests: {interests or 'general'}. "
                f"Need extra attractions: {need_extra}. Already known: {[a['name'] for a in info['attractions'][:15]]}.",
                required_keys=["why_suitable", "highlights"])
            info["ai_insights"] = {"why_suitable": str(data.get("why_suitable", ""))[:700],
                                   "highlights": [str(x) for x in data.get("highlights", [])][:6],
                                   "local_tips": [str(x) for x in data.get("local_tips", [])][:5], "source": "AI-generated (unverified)"}
            if need_extra:
                _add_ai_attractions(info, [str(x) for x in data.get("extra_attractions", [])][:8], errors)
        except ServiceError as exc:
            errors.append(f"AI destination insights skipped: {exc}")
    return info, errors


def _add_ai_attractions(info: dict, names: list[str], errors: list[str]) -> None:
    """Geocode AI-suggested names; keep only those that resolve near the destination."""
    known = {a["name"].lower() for a in info["attractions"]}
    radius = get_settings().places_radius_km * 1.5
    for nm in names:
        if nm.lower() in known:
            continue
        try:
            geo = geocode(f"{nm}, {info['name']}")
        except ServiceError as exc:
            errors.append(str(exc))
            break
        if geo and haversine_km(info["lat"], info["lon"], geo["lat"], geo["lon"]) <= radius:
            dur, cost = CATEGORY_DEFAULTS["attraction"]
            info["attractions"].append({"name": nm, "lat": geo["lat"], "lon": geo["lon"], "category": "attraction", "opening_hours": "",
                                        "website": "", "wikipedia": "", "duration_min": dur, "est_cost_pp": cost, "score": 0,
                                        "verified": False, "source": "AI suggestion (location found on OpenStreetMap)"})
            known.add(nm.lower())


def destination_agent(state: TravelState) -> dict:
    trip = state["trip"]
    days = trip_length_days(parse_date(trip["departure_date"]), parse_date(trip["return_date"]))
    info, errors = research_destination(trip["destination"], days, trip.get("interests"), trip["travel_style"])
    msg = (f"Found {len(info['attractions'])} attractions and {len(info['restaurants'])} restaurants."
           if info["verified"] else "Destination could not be verified.")
    return {"destination_info": info, "errors": errors, "trace": [trace_entry("Destination Research", msg)]}
