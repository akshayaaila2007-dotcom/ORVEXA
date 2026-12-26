"""Conditional correction node: fixes what the validation agent flagged as fixable, then the graph re-validates.
Bounded by ``max_correction_rounds`` so the graph can never loop forever."""
from __future__ import annotations

from copy import deepcopy

from agents.budget_agent import compute_budget
from agents.itinerary_agent import MAX_DAY_END, _capacities, attraction_score, make_activity, recalc_day_costs
from agents.route_agent import optimise_day, summarise_routes
from agents.state import TravelState, trace_entry
from agents.weather_agent import weather_advice
from utils.helpers import haversine_km, hhmm_to_min


def _centre(day: dict):
    pts = [(a["lat"], a["lon"]) for a in day["activities"] if a.get("lat") is not None]
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)) if pts else None


def apply_corrections(trip: dict, itinerary: list[dict], unscheduled: list[dict], strategy: dict, dest: dict) -> tuple[list[dict], list[dict], list[str], set[int]]:
    days, pool, fixes, touched = deepcopy(itinerary), list(unscheduled), [], set()
    caps = _capacities(max(len(days), 1), strategy.get("max_per_day", 4))

    seen: set[str] = set()                                   # 1) duplicates
    for day in days:
        keep = []
        for a in day["activities"]:
            if a["name"].lower() in seen:
                fixes.append(f"Removed duplicate '{a['name']}' from day {day['day']}.")
                touched.add(day["day"])
            else:
                seen.add(a["name"].lower())
                keep.append(a)
        day["activities"] = keep

    for i, day in enumerate(days):                           # 2) overloaded / late days
        def too_full(d=day, c=caps[i]):
            late = d["activities"] and hhmm_to_min(d.get("day_end", "00:00")) > MAX_DAY_END
            return len(d["activities"]) > c or late
        while len(day["activities"]) > 1 and too_full():
            weakest = min(day["activities"], key=lambda a: attraction_score(a, strategy))
            day["activities"].remove(weakest)
            target = next((d for j, d in sorted(enumerate(days), key=lambda t: haversine_km(*(_centre(day) or (0, 0)), *(_centre(t[1]) or (0, 0))))
                           if d is not day and len(d["activities"]) < caps[j]), None)
            if target:
                target["activities"].append(weakest)
                touched.add(target["day"])
                fixes.append(f"Moved '{weakest['name']}' from day {day['day']} to day {target['day']} (less crowded).")
            else:
                pool.append(weakest)
                fixes.append(f"Dropped '{weakest['name']}' from day {day['day']} (no room elsewhere) - it stays available in the attraction pool.")
            touched.add(day["day"])
            optimise_day(day)  # recompute times so the loop condition sees the new end time

    names_used = {a["name"].lower() for d in days for a in d["activities"]}   # 3) empty days
    pool = [p for p in pool if p["name"].lower() not in names_used]
    for i, day in enumerate(days):
        if not day["activities"] and pool:
            ref = (dest.get("lat"), dest.get("lon")) if dest.get("lat") is not None else None
            cand = sorted((p for p in pool if p.get("lat") is not None), key=lambda p: (-attraction_score(p, strategy), haversine_km(*ref, p["lat"], p["lon"]) if ref else 0))
            take = cand[: min(caps[i], 2)]
            day["activities"] = [a if "est_cost_pp" in a and "travel_min" in a else make_activity(a) for a in take]
            pool = [p for p in pool if p not in take]
            fixes.append(f"Filled empty day {day['day']} with {len(take)} unused attraction(s).")
            touched.add(day["day"])
    return days, pool, fixes, touched


def correction_agent(state: TravelState) -> dict:
    trip, strategy, dest = state["trip"], state.get("strategy") or {}, state.get("destination_info") or {}
    days, pool, fixes, touched = apply_corrections(trip, state["itinerary"], state.get("unscheduled", []), strategy, dest)
    route = deepcopy(state.get("route_info") or {"days": [], "intercity": {}, "warnings": []})
    by_day = {r["day"]: r for r in route.get("days", [])}
    for day in days:
        if day["day"] in touched:
            by_day[day["day"]] = optimise_day(day)
        recalc_day_costs(day, trip)
    route["days"] = [by_day[d["day"]] for d in days if d["day"] in by_day]
    route["totals"] = summarise_routes(route["days"])
    budget = compute_budget(trip, days, route)
    budget["ai_analysis"] = (state.get("budget_analysis") or {}).get("ai_analysis")
    weather = deepcopy(state.get("weather") or {})
    if weather.get("daily"):
        weather["advice"] = weather_advice(weather, days, dest.get("attractions", []))
    rounds = state.get("retry_count", 0) + 1
    return {"itinerary": days, "unscheduled": pool, "route_info": route, "budget_analysis": budget, "weather": weather,
            "retry_count": rounds,
            "trace": [trace_entry("Correction", f"Round {rounds}: " + ("; ".join(fixes) if fixes else "nothing could be fixed automatically."), fixes=fixes)]}
