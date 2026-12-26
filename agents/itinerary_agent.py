"""Agent 4 - Itinerary Generation Agent.

Deterministic core (so it works without an LLM): rank real attractions, group them
geographically into days, cap the number per day, pick nearby restaurants, and schedule
times with a lunch break.  The LLM only adds optional day themes / food ideas.
"""
from __future__ import annotations

import math
from copy import deepcopy

from agents.state import TravelState, trace_entry
from services.http_client import ServiceError
from services.llm_service import get_llm
from utils.calculations import DAILY_RATES, LOCAL_CAB_PER_KM, traveller_units
from utils.helpers import date_range, haversine_km, hhmm_to_min, min_to_hhmm, parse_date

DAY_START = 9 * 60
LUNCH_FROM = 12 * 60 + 30
MAX_DAY_END = 21 * 60 + 30
Place = dict


def _units(trip: dict) -> float:
    return traveller_units(int(trip.get("adults", 1)), int(trip.get("children", 0)))


def attraction_score(att: Place, strategy: dict) -> float:
    s = float(att.get("score", 0))
    if att.get("category") in strategy.get("interest_categories", []):
        s += 3
    if att.get("category") in strategy.get("style_categories", []):
        s += 1
    return s


def make_activity(att: Place) -> dict:
    return {"name": att["name"], "category": att.get("category", "attraction"), "lat": att.get("lat"), "lon": att.get("lon"),
            "duration_min": int(att.get("duration_min", 90)), "travel_min": 0, "travel_km": 0.0,
            "est_cost_pp": float(att.get("est_cost_pp", 0)), "opening_hours": att.get("opening_hours", ""),
            "website": att.get("website", ""), "source": att.get("source", ""), "verified": bool(att.get("verified")),
            "description": att.get("description", ""), "score": att.get("score", 0), "custom": False}


def _centroid(items: list[Place], fallback: tuple[float, float] | None) -> tuple[float, float] | None:
    pts = [(i["lat"], i["lon"]) for i in items if i.get("lat") is not None]
    if not pts:
        return fallback
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def _diet_match(r: Place, prefs: list[str]) -> bool:
    p = {x.lower() for x in prefs}
    cuisine = (r.get("cuisine") or "").lower()
    yes = ("yes", "only")
    if "vegan" in p:
        return r.get("vegan") in yes
    if p & {"vegetarian", "jain"}:
        return r.get("vegetarian") in yes or r.get("vegan") in yes or "vegetarian" in cuisine
    if "halal" in p:
        return r.get("halal") in yes
    if "seafood" in p:
        return "seafood" in cuisine or "fish" in cuisine
    return True


def pick_meals(restaurants: list[Place], centre: tuple[float, float] | None, prefs: list[str], used: set[str]) -> list[dict]:
    """Two real restaurants (lunch, dinner) nearest to the day's activities, honouring diet tags when present."""
    if not restaurants or not centre:
        return []
    pool = [r for r in restaurants if r["name"].lower() not in used]
    ranked = sorted(pool, key=lambda r: haversine_km(*centre, r["lat"], r["lon"]) - 0.2 * r.get("score", 0))
    matching = [r for r in ranked if _diet_match(r, prefs)]
    chosen = (matching[:2] + [r for r in ranked if r not in matching])[:2]
    meals = []
    for kind, r in zip(("Lunch", "Dinner"), chosen):
        used.add(r["name"].lower())
        meals.append({"type": kind, "name": r["name"], "cuisine": r.get("cuisine", ""), "lat": r["lat"], "lon": r["lon"],
                      "website": r.get("website", ""), "diet_match": _diet_match(r, prefs), "source": r.get("source", ""),
                      "verified": True})
    return meals


def schedule_day(day: dict) -> dict:
    """Assign start/end times and Morning/Afternoon/Evening slots; add a lunch break.  Mutates and returns ``day``."""
    t, lunch_done = DAY_START, False
    day["lunch_break"] = None
    for i, act in enumerate(day["activities"]):
        if i > 0:
            t += int(act.get("travel_min", 0) or 0)
        act["start_time"] = min_to_hhmm(t)
        t += int(act["duration_min"])
        act["end_time"] = min_to_hhmm(t)
        act["slot"] = "Morning" if hhmm_to_min(act["start_time"]) < 12 * 60 else "Afternoon" if hhmm_to_min(act["start_time"]) < 17 * 60 else "Evening"
        if not lunch_done and t >= LUNCH_FROM:
            day["lunch_break"] = {"start": min_to_hhmm(t), "end": min_to_hhmm(t + 60)}
            t, lunch_done = t + 60, True
    if not lunch_done:
        day["lunch_break"] = {"start": "13:00", "end": "14:00"}
    day["day_end"] = min_to_hhmm(t)
    day["visit_minutes"] = sum(int(a["duration_min"]) for a in day["activities"])
    day["travel_minutes"] = sum(int(a.get("travel_min", 0) or 0) for a in day["activities"][1:])
    day["rest_note"] = f"Lunch & rest {day['lunch_break']['start']}-{day['lunch_break']['end']}; keep evenings flexible."
    return day


def recalc_day_costs(day: dict, trip: dict) -> dict:
    """Estimated day expenses for the whole group (ESTIMATES)."""
    units = _units(trip)
    style = trip.get("travel_style", "Budget")
    day["est_activity_cost"] = round(sum(a.get("est_cost_pp", 0) for a in day["activities"]) * units)
    day["est_food_cost"] = round(DAILY_RATES.get(style, DAILY_RATES["Budget"])["Food"] * units)
    day["est_local_cost"] = round(sum(a.get("travel_km", 0) or 0 for a in day["activities"]) * LOCAL_CAB_PER_KM)
    day["est_total"] = day["est_activity_cost"] + day["est_food_cost"] + day["est_local_cost"]
    return day


def _capacities(n_days: int, max_per_day: int) -> list[int]:
    caps = [max_per_day] * n_days
    if n_days == 1:
        caps[0] = min(3, max_per_day)
    else:
        caps[0], caps[-1] = min(2, max_per_day), min(2, max_per_day)  # arrival / departure days
    return caps


def _group(remaining: list[Place], cap: int, strategy: dict) -> list[Place]:
    """Best-scored seed + its nearest neighbours -> geographically tight group.

    The group is returned in popularity order: that is the "original" (un-optimised) visiting
    order which the Route Optimisation agent then improves."""
    seed = remaining[0]
    near = sorted(remaining[1:], key=lambda a: haversine_km(seed["lat"], seed["lon"], a["lat"], a["lon"]))[: max(cap - 1, 0)]
    return sorted([seed, *near], key=lambda a: -attraction_score(a, strategy))


def build_itinerary(trip: dict, attractions: list[Place], restaurants: list[Place], strategy: dict,
                    centre: tuple[float, float] | None = None) -> tuple[list[dict], list[Place]]:
    dates = date_range(parse_date(trip["departure_date"]), parse_date(trip["return_date"]))
    n = len(dates)
    caps = _capacities(n, strategy.get("max_per_day", 4))
    ranked = sorted((a for a in attractions if a.get("lat") is not None), key=lambda a: -attraction_score(a, strategy))
    chosen = ranked[: sum(caps)]
    leftovers = ranked[sum(caps):]
    remaining, groups = list(chosen), [[] for _ in range(n)]
    order = sorted(range(n), key=lambda i: (-caps[i], i))
    for left, d in zip(range(n, 0, -1), order):
        if not remaining:
            break
        cap = min(caps[d], math.ceil(len(remaining) / left))
        groups[d] = _group(remaining, cap, strategy)
        remaining = [a for a in remaining if a not in groups[d]]
    used_meals: set[str] = set()
    days = []
    for i, (dt, group) in enumerate(zip(dates, groups)):
        day = {"day": i + 1, "date": dt.isoformat(), "theme": "", "tip": "", "food_ideas": [],
               "activities": [make_activity(a) for a in group], "meals": [], "notes": []}
        for a in day["activities"]:  # rough estimate until the route agent replaces it
            a["travel_min"] = 0
        day["meals"] = pick_meals(restaurants, _centroid(group, centre), trip.get("food_prefs", []), used_meals)
        day["theme"] = _default_theme(day)
        if i == 0:
            day["notes"].append("Arrival day - kept light to allow for travel and check-in.")
        if i == n - 1 and n > 1:
            day["notes"].append("Departure day - keep time for checkout and the journey home.")
        if not group:
            day["notes"].append("No verified attractions available for this day - free day / explore locally.")
        schedule_day(day)
        recalc_day_costs(day, trip)
        days.append(day)
    return days, leftovers + remaining


def _default_theme(day: dict) -> str:
    cats = [a["category"] for a in day["activities"]]
    if not cats:
        return "Free day"
    top = max(set(cats), key=cats.count).replace(" / ", " & ")
    return f"{top.capitalize()} highlights"


def enrich_with_llm(trip: dict, days: list[dict], errors: list[str]) -> None:
    llm = get_llm()
    if not llm.enrichment_enabled() or not days:
        return
    outline = [{"day": d["day"], "activities": [a["name"] for a in d["activities"]]} for d in days]
    try:
        data = llm.complete_json(
            "You are a travel editor. For each day return a short theme (max 6 words), one practical tip, and up to 3 local "
            "dishes or food types worth trying at the destination. Return JSON {\"days\": [{\"day\": int, \"theme\": str, "
            "\"tip\": str, \"food_ideas\": [str]}]}. Never invent opening hours or prices.",
            f"Destination: {trip['destination']}. Style: {trip['travel_style']}. Food preferences: {trip.get('food_prefs')}. Days: {outline}",
            required_keys=["days"])
        by_day = {int(x.get("day", 0)): x for x in data["days"] if isinstance(x, dict)}
        for d in days:
            extra = by_day.get(d["day"])
            if extra:
                d["theme"] = str(extra.get("theme") or d["theme"])[:60]
                d["tip"] = str(extra.get("tip", ""))[:240]
                d["food_ideas"] = [str(x)[:60] for x in extra.get("food_ideas", [])][:3]
                d["ai_generated_fields"] = ["theme", "tip", "food_ideas"]
    except (ServiceError, ValueError, TypeError) as exc:
        errors.append(f"AI itinerary notes skipped: {exc}")


def itinerary_agent(state: TravelState) -> dict:
    trip, strategy, info = state["trip"], state["strategy"], state.get("destination_info") or {}
    centre = (info["lat"], info["lon"]) if info.get("lat") is not None else None
    errors: list[str] = []
    days, left = build_itinerary(trip, info.get("attractions", []), info.get("restaurants", []), strategy, centre)
    if not info.get("attractions"):
        errors.append("No attractions were found for this destination, so days are empty. Check your internet connection or configure an LLM key and try again.")
    enrich_with_llm(trip, days, errors)
    n_act = sum(len(d["activities"]) for d in days)
    return {"itinerary": days, "unscheduled": left, "errors": errors,
            "trace": [trace_entry("Itinerary Generation", f"Scheduled {n_act} activities over {len(days)} day(s); {len(left)} left in the pool.")]}


def regenerate_day(plan: dict, day_number: int, mode: str = "driving", prefer_categories: list[str] | None = None) -> dict:
    """Rebuild ONE day with different attractions from the plan's pool.  Returns a new plan (copy)."""
    plan = deepcopy(plan)
    trip = plan["trip"]
    pool = (plan.get("destination") or {}).get("attractions", [])
    days = plan["itinerary"]
    idx = next((i for i, d in enumerate(days) if d["day"] == day_number), None)
    if idx is None:
        raise ValueError(f"Day {day_number} does not exist.")
    day = days[idx]
    elsewhere = {a["name"].lower() for d in days if d is not day for a in d["activities"]}
    current = {a["name"].lower() for a in day["activities"]}
    strategy = plan.get("strategy", {})
    fresh = [a for a in pool if a["name"].lower() not in elsewhere | current and a.get("lat") is not None]
    if len(fresh) < 1:  # nothing new: allow reusing today's own pool
        fresh = [a for a in pool if a["name"].lower() not in elsewhere and a.get("lat") is not None]
    prefer = set(prefer_categories or [])
    fresh.sort(key=lambda a: (-(a.get("category") in prefer), -attraction_score(a, strategy)))
    cap = max(len(day["activities"]), 1) if day["activities"] else strategy.get("max_per_day", 3)
    if not fresh:
        day["notes"].append("No other attractions available to regenerate this day.")
        return plan
    day["activities"] = [make_activity(a) for a in _group(fresh, cap, strategy)]
    day["theme"] = _default_theme(day)
    day["tip"], day["food_ideas"] = "", []
    from agents.route_agent import optimise_day  # local import avoids a circular dependency
    route = optimise_day(day, mode)
    recalc_day_costs(day, trip)
    plan["routes"]["days"] = [route if r["day"] == day_number else r for r in plan["routes"].get("days", [])]
    return plan
