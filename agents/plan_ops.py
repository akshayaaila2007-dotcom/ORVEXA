"""Operations that edit an existing plan (used by the Smart Itinerary page and the AI assistant).
Every function returns a NEW plan dict and never mutates its input."""
from __future__ import annotations

from copy import deepcopy

from agents.budget_agent import compute_budget
from agents.itinerary_agent import _capacities, make_activity, recalc_day_costs, schedule_day
from agents.route_agent import optimise_day, summarise_routes
from agents.validation_agent import validate_plan
from agents.weather_agent import weather_advice
from services.geocoding_service import geocode
from services.places_service import CATEGORY_DEFAULTS
from utils.helpers import haversine_km, now_iso


def _day(plan: dict, day_no: int) -> dict:
    for d in plan["itinerary"]:
        if d["day"] == day_no:
            return d
    raise ValueError(f"Day {day_no} does not exist.")


def refresh_plan(plan: dict, optimise: bool = True, mode: str = "driving") -> dict:
    """Recompute routes, times, costs, budget, weather advice and validation after an edit."""
    plan = deepcopy(plan)
    trip, routes_by_day = plan["trip"], {r["day"]: r for r in (plan.get("routes") or {}).get("days", [])}
    for day in plan["itinerary"]:
        if optimise:
            routes_by_day[day["day"]] = optimise_day(day, mode)
        else:
            schedule_day(day)
        recalc_day_costs(day, trip)
    routes = plan.setdefault("routes", {"days": [], "intercity": {}, "warnings": []})
    routes["days"] = [routes_by_day[d["day"]] for d in plan["itinerary"] if d["day"] in routes_by_day]
    routes["totals"] = summarise_routes(routes["days"])
    old_ai = (plan.get("budget") or {}).get("ai_analysis")
    plan["budget"] = compute_budget(trip, plan["itinerary"], routes)
    plan["budget"]["ai_analysis"] = old_ai
    if (plan.get("weather") or {}).get("daily"):
        plan["weather"]["advice"] = weather_advice(plan["weather"], plan["itinerary"], (plan.get("destination") or {}).get("attractions", []))
    plan["validation"] = validate_plan(trip, plan["itinerary"], plan["budget"], (plan.get("strategy") or {}).get("max_per_day", 4),
                                       plan.get("unscheduled", []), plan.get("destination"))
    plan["modified_at"] = now_iso()
    return plan


def remove_activity(plan: dict, day_no: int, name: str) -> dict:
    plan = deepcopy(plan)
    day = _day(plan, day_no)
    gone = [a for a in day["activities"] if a["name"] == name]
    if not gone:
        raise ValueError(f"'{name}' is not on day {day_no}.")
    day["activities"] = [a for a in day["activities"] if a["name"] != name]
    plan.setdefault("unscheduled", []).extend(gone)
    return refresh_plan(plan)


def move_activity(plan: dict, name: str, from_day: int, to_day: int) -> dict:
    plan = deepcopy(plan)
    src, dst = _day(plan, from_day), _day(plan, to_day)
    act = next((a for a in src["activities"] if a["name"] == name), None)
    if act is None:
        raise ValueError(f"'{name}' is not on day {from_day}.")
    src["activities"].remove(act)
    dst["activities"].append(act)
    return refresh_plan(plan)


def add_attraction_from_pool(plan: dict, day_no: int, name: str) -> dict:
    plan = deepcopy(plan)
    pool = [*plan.get("unscheduled", []), *(plan.get("destination") or {}).get("attractions", [])]
    item = next((p for p in pool if p["name"] == name), None)
    if item is None:
        raise ValueError(f"'{name}' is not in the attraction pool.")
    scheduled = {a["name"] for d in plan["itinerary"] for a in d["activities"]}
    if name in scheduled:
        raise ValueError(f"'{name}' is already in the itinerary.")
    _day(plan, day_no)["activities"].append(item if "travel_min" in item else make_activity(item))
    plan["unscheduled"] = [p for p in plan.get("unscheduled", []) if p["name"] != name]
    return refresh_plan(plan)


def add_custom_activity(plan: dict, day_no: int, place: str, duration_min: int = 90, cost_pp: float = 0) -> dict:
    """Add any place the user types; it is geocoded on OpenStreetMap so it can be routed."""
    if not place.strip():
        raise ValueError("Enter a place name.")
    dest = (plan.get("destination") or {}).get("name", "")
    geo = geocode(f"{place}, {dest}") or geocode(place)
    if not geo:
        raise ValueError(f"Could not find '{place}' on the map.")
    plan = deepcopy(plan)
    act = make_activity({"name": place.strip(), "lat": geo["lat"], "lon": geo["lon"], "category": "attraction", "duration_min": int(duration_min),
                         "est_cost_pp": float(cost_pp), "source": "Added by you (location found on OpenStreetMap)", "verified": False})
    act["custom"] = True
    _day(plan, day_no)["activities"].append(act)
    return refresh_plan(plan)


def update_activity(plan: dict, day_no: int, name: str, duration_min: int | None = None, cost_pp: float | None = None) -> dict:
    plan = deepcopy(plan)
    act = next((a for a in _day(plan, day_no)["activities"] if a["name"] == name), None)
    if act is None:
        raise ValueError(f"'{name}' is not on day {day_no}.")
    if duration_min is not None:
        if not 10 <= int(duration_min) <= 600:
            raise ValueError("Duration must be between 10 and 600 minutes.")
        act["duration_min"] = int(duration_min)
    if cost_pp is not None:
        if cost_pp < 0:
            raise ValueError("Cost cannot be negative.")
        act["est_cost_pp"] = float(cost_pp)
    return refresh_plan(plan, optimise=False)


def alternative_attractions(plan: dict, day_no: int | None = None, limit: int = 6) -> list[dict]:
    """Unscheduled attractions, nearest to the given day's activities (or best-scored overall)."""
    scheduled = {a["name"].lower() for d in plan["itinerary"] for a in d["activities"]}
    pool = [p for p in [*plan.get("unscheduled", []), *(plan.get("destination") or {}).get("attractions", [])]
            if p["name"].lower() not in scheduled and p.get("lat") is not None]
    uniq = list({p["name"].lower(): p for p in pool}.values())
    if day_no:
        pts = [(a["lat"], a["lon"]) for a in _day(plan, day_no)["activities"] if a.get("lat") is not None]
        if pts:
            c = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
            return sorted(uniq, key=lambda p: haversine_km(*c, p["lat"], p["lon"]))[:limit]
    return sorted(uniq, key=lambda p: -p.get("score", 0))[:limit]
