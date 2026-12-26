"""Agent 5 - Route Optimisation Agent."""
from __future__ import annotations

from copy import deepcopy

from agents.itinerary_agent import recalc_day_costs, schedule_day
from agents.state import TravelState, trace_entry
from services.geocoding_service import geocode
from services.http_client import ServiceError
from services.maps_service import get_distance_matrix
from utils.helpers import estimate_minutes, estimate_road_km, haversine_km
from utils.route_algorithms import optimise_route, path_cost


def optimise_day(day: dict, mode: str = "driving", return_to_start: bool = False) -> dict:
    """Re-order one day's activities to cut travel; update times in place and return a route summary."""
    acts = day["activities"]
    info = {"day": day["day"], "stops": len(acts), "original_order": [a["name"] for a in acts], "optimised_order": [a["name"] for a in acts],
            "original_km": 0.0, "optimised_km": 0.0, "original_min": 0.0, "optimised_min": 0.0, "improvement_pct": 0.0,
            "algorithm": "none", "alternatives": [], "source": "none", "is_estimate": False, "warnings": []}
    if len(acts) < 2 or any(a.get("lat") is None for a in acts):
        if len(acts) >= 2:
            info["warnings"].append("Some stops have no coordinates; order left unchanged.")
        schedule_day(day)
        return info
    coords = [(a["lat"], a["lon"]) for a in acts]
    mat = get_distance_matrix(coords, mode)
    dist, dur = mat["distances_km"], mat["durations_min"]
    res = optimise_route(dist, list(range(len(acts))), start=None, return_to_start=return_to_start)
    best = res["best"]
    reordered = [acts[i] for i in best]
    for k, act in enumerate(reordered):
        if k == 0:
            act["travel_min"], act["travel_km"] = 0, 0.0
        else:
            a, b = best[k - 1], best[k]
            act["travel_min"], act["travel_km"] = int(round(dur[a][b])), round(dist[a][b], 2)
    day["activities"] = reordered
    schedule_day(day)
    recalc_day_costs_safe(day)
    orig = list(range(len(acts)))
    info.update(optimised_order=[a["name"] for a in reordered],
                original_km=round(path_cost(orig, dist, return_to_start), 2), optimised_km=round(path_cost(best, dist, return_to_start), 2),
                original_min=round(path_cost(orig, dur, return_to_start)), optimised_min=round(path_cost(best, dur, return_to_start)),
                improvement_pct=res["improvement_pct"], algorithm=res["best_name"], source=mat["source"],
                is_estimate=mat["is_estimate"], warnings=mat["warnings"],
                alternatives=[{"name": n, "km": round(v["cost"], 2), "min": round(path_cost(v["order"], dur, return_to_start))}
                              for n, v in res["alternatives"].items()])
    return info


def recalc_day_costs_safe(day: dict) -> None:
    """Costs need the trip; the node recalculates them, this keeps single-day edits consistent."""
    day.setdefault("est_local_cost", 0)


def intercity_info(trip: dict, dest: dict) -> dict:
    """Distance between the starting point and the destination (road if routing works, else flagged estimate)."""
    out = {"from": trip["start_location"], "to": trip["destination"], "available": False, "road_km": None, "road_min": None,
           "air_km": None, "source": "", "is_estimate": True, "warnings": []}
    if dest.get("lat") is None:
        out["warnings"].append("Destination coordinates unknown.")
        return out
    try:
        start = geocode(trip["start_location"])
    except ServiceError as exc:
        out["warnings"].append(str(exc))
        return out
    if not start:
        out["warnings"].append(f"Could not locate the starting point '{trip['start_location']}'.")
        return out
    out.update(start_lat=start["lat"], start_lon=start["lon"])
    air = haversine_km(start["lat"], start["lon"], dest["lat"], dest["lon"])
    mat = get_distance_matrix([(start["lat"], start["lon"]), (dest["lat"], dest["lon"])], "driving")
    out.update(available=True, air_km=round(air, 1), road_km=round(mat["distances_km"][0][1], 1),
               road_min=round(mat["durations_min"][0][1]), source=mat["source"], is_estimate=mat["is_estimate"],
               warnings=mat["warnings"])
    return out


def optimise_days(itinerary: list[dict], trip: dict, mode: str = "driving") -> tuple[list[dict], list[dict]]:
    days = deepcopy(itinerary)
    routes = []
    for day in days:
        routes.append(optimise_day(day, mode))
        recalc_day_costs(day, trip)
    return days, routes


def summarise_routes(routes: list[dict]) -> dict:
    return {"total_original_km": round(sum(r["original_km"] for r in routes), 1), "total_optimised_km": round(sum(r["optimised_km"] for r in routes), 1),
            "total_original_min": round(sum(r["original_min"] for r in routes)), "total_optimised_min": round(sum(r["optimised_min"] for r in routes)),
            "total_stops": sum(r["stops"] for r in routes),
            "improvement_pct": round((1 - sum(r["optimised_km"] for r in routes) / sum(r["original_km"] for r in routes)) * 100, 1)
            if sum(r["original_km"] for r in routes) else 0.0,
            "any_estimate": any(r["is_estimate"] for r in routes)}


def route_agent(state: TravelState) -> dict:
    trip, dest = state["trip"], state.get("destination_info") or {}
    days, routes = optimise_days(state.get("itinerary", []), trip)
    intercity = intercity_info(trip, dest)
    totals = summarise_routes(routes)
    warnings = sorted({w for r in routes for w in r["warnings"]} | set(intercity["warnings"]))
    msg = f"Optimised {len(routes)} day(s): {totals['total_original_km']} km -> {totals['total_optimised_km']} km."
    return {"itinerary": days, "route_info": {"days": routes, "totals": totals, "intercity": intercity, "warnings": warnings, "mode": "driving"},
            "trace": [trace_entry("Route Optimisation", msg)]}
