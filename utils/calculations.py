"""Budget model.  EVERYTHING here is an ESTIMATE based on transparent rate assumptions,
never a live price.  Rates are in INR and can be tuned in one place (the tables below)."""
from __future__ import annotations

import math
from copy import deepcopy
from typing import Any

from utils.helpers import haversine_km, parse_date, trip_length_days

CATEGORIES = ["Transportation", "Accommodation", "Food", "Activities", "Shopping", "Local travel", "Miscellaneous"]

# Per person per day (adult).  Accommodation is handled per room, below.
DAILY_RATES = {
    "Budget": {"Food": 450, "Activities": 350, "Local travel": 250, "Shopping": 150, "Miscellaneous": 100},
    "Luxury": {"Food": 2200, "Activities": 1800, "Local travel": 1200, "Shopping": 1500, "Miscellaneous": 500},
    "Adventure": {"Food": 700, "Activities": 1800, "Local travel": 500, "Shopping": 250, "Miscellaneous": 200},
    "Family": {"Food": 900, "Activities": 800, "Local travel": 500, "Shopping": 400, "Miscellaneous": 250},
    "Romantic": {"Food": 1500, "Activities": 900, "Local travel": 600, "Shopping": 500, "Miscellaneous": 250},
    "Solo": {"Food": 550, "Activities": 500, "Local travel": 300, "Shopping": 200, "Miscellaneous": 150},
    "Cultural": {"Food": 650, "Activities": 600, "Local travel": 400, "Shopping": 350, "Miscellaneous": 200},
    "Nature and relaxation": {"Food": 800, "Activities": 700, "Local travel": 450, "Shopping": 250, "Miscellaneous": 200},
}
ROOM_RATE_PER_NIGHT = {
    "Budget": 1200, "Luxury": 10000, "Adventure": 2200, "Family": 3500,
    "Romantic": 5500, "Solo": 1500, "Cultural": 2500, "Nature and relaxation": 3500,
}
ACCOMMODATION_TYPE_FACTOR = {
    "No preference": 1.0, "Hotel": 1.0, "Resort": 1.6, "Hostel": 0.35,
    "Homestay / Guest house": 0.7, "Apartment / Villa": 1.3,
}
CHILD_FACTOR = 0.55
# Intercity transport (one way, per adult, INR) - rough public-fare style assumptions.
PER_KM = {"Train": 1.8, "Bus": 1.6, "Flight": 7.0}
MIN_FARE = {"Train": 250, "Bus": 200, "Flight": 2800}
CAR_COST_PER_KM = 9.0  # fuel + tolls per vehicle
CAR_CAPACITY = 4
CHILD_FARE_FACTOR = 0.75
LOCAL_CAB_PER_KM = 12.0


def rooms_needed(adults: int, children: int) -> int:
    return max(1, math.ceil((adults + children * 0.5) / 2))


def traveller_units(adults: int, children: int, factor: float = CHILD_FACTOR) -> float:
    return adults + children * factor


def intercity_cost(mode: str, road_km: float, air_km: float, adults: int, children: int) -> dict:
    """Round-trip transport estimate between origin and destination."""
    mode = mode if mode in {"Train", "Bus", "Flight", "Car", "Mixed"} else "Mixed"
    if mode == "Mixed":
        # Cheapest sensible option: flights only for long distances.
        mode = "Flight" if road_km > 900 else ("Train" if road_km > 250 else "Bus")
    if mode == "Car":
        vehicles = math.ceil((adults + children) / CAR_CAPACITY)
        amount = road_km * 2 * CAR_COST_PER_KM * vehicles
        basis = f"{vehicles} vehicle(s) x {road_km * 2:,.0f} km round trip x {CAR_COST_PER_KM:g}/km (fuel + tolls)"
    else:
        km = air_km * 1.05 if mode == "Flight" else road_km
        fare = max(MIN_FARE[mode], km * PER_KM[mode])
        amount = fare * 2 * (adults + children * CHILD_FARE_FACTOR)
        basis = f"{mode}: ~{fare:,.0f} one-way per adult x 2 x {adults + children * CHILD_FARE_FACTOR:g} adult-equivalents"
    return {"mode": mode, "amount": round(amount), "basis": basis}


def estimate_budget(
    trip: dict,
    road_km: float | None = None,
    air_km: float | None = None,
    activity_cost_total: float | None = None,
    local_km: float | None = None,
    style_override: str | None = None,
    transport_override: str | None = None,
) -> dict:
    """Return a full budget estimate dict (see keys below)."""
    style = style_override or trip.get("travel_style") or "Budget"
    style = style if style in DAILY_RATES else "Budget"
    adults, children = int(trip.get("adults", 1)), int(trip.get("children", 0))
    people = adults + children
    dep, ret = parse_date(trip.get("departure_date")), parse_date(trip.get("return_date"))
    days = trip_length_days(dep, ret) if dep and ret else int(trip.get("num_days", 1) or 1)
    nights = max(days - 1, 0)
    budget = float(trip.get("budget") or 0)
    assumptions: list[str] = []

    if road_km is None and air_km is None:
        road_km, air_km = 0.0, 0.0
        assumptions.append("Origin-destination distance unknown: transportation set to 0 - add it manually.")
    elif air_km is None:
        air_km = (road_km or 0) / 1.35
    elif road_km is None:
        road_km = air_km * 1.35
        assumptions.append("Road distance estimated as 1.35 x straight-line distance (no routing data).")

    if road_km or air_km:
        transport = intercity_cost(transport_override or trip.get("transport", "Mixed"), road_km or 0, air_km or 0, adults, children)
    else:  # distance unknown: do not invent a fare
        transport = {"mode": transport_override or trip.get("transport", "Mixed"), "amount": 0, "basis": "Transportation not estimated (distance unknown)."}
    rooms = rooms_needed(adults, children)
    acc_type = trip.get("accommodation_pref", "No preference")
    nightly = ROOM_RATE_PER_NIGHT[style] * ACCOMMODATION_TYPE_FACTOR.get(acc_type, 1.0)
    rates = DAILY_RATES[style]
    units = traveller_units(adults, children)

    cats = {
        "Transportation": transport["amount"],
        "Accommodation": round(nightly * rooms * nights),
        "Food": round(rates["Food"] * units * days),
        "Activities": round(rates["Activities"] * units * days),
        "Shopping": round(rates["Shopping"] * units * days),
        "Local travel": round(rates["Local travel"] * units * days),
        "Miscellaneous": round(rates["Miscellaneous"] * units * days),
    }
    if activity_cost_total:
        cats["Activities"] = round(activity_cost_total)
        assumptions.append("Activities use the itinerary's estimated entry/experience costs.")
    if local_km:
        cats["Local travel"] = round(max(cats["Local travel"] * 0.5, local_km * LOCAL_CAB_PER_KM))
        assumptions.append(f"Local travel uses ~{local_km:,.0f} km of in-city routes at {LOCAL_CAB_PER_KM:g}/km.")
    assumptions += [
        f"Style '{style}': room ~{nightly:,.0f}/night x {rooms} room(s) x {nights} night(s).",
        f"Food, activities, shopping and misc use per-person daily rates (children counted at {CHILD_FACTOR:.0%}).",
        transport["basis"],
    ]
    total = sum(cats.values())
    util = (total / budget * 100) if budget else 0.0
    status = "over" if budget and total > budget else ("warning" if budget and util >= 90 else "within")
    alerts = []
    if budget and total > budget:
        alerts.append({"level": "error", "message": f"Estimated cost exceeds your budget by {total - budget:,.0f} ({util - 100:.0f}% over)."})
    elif budget and util >= 90:
        alerts.append({"level": "warning", "message": f"Estimated cost uses {util:.0f}% of your budget - little room for surprises."})
    top = max(cats, key=cats.get)
    if total and cats[top] / total > 0.45:
        alerts.append({"level": "info", "message": f"{top} is {cats[top] / total:.0%} of the estimate - the biggest saving opportunity."})
    return {
        "is_estimate": True, "style": style, "days": days, "nights": nights, "rooms": rooms,
        "categories": cats, "total": total, "per_person": round(total / people) if people else total,
        "per_person_per_day": round(total / people / days) if people and days else 0,
        "budget": budget, "difference": round(budget - total), "utilisation_pct": round(util, 1),
        "status": status, "alerts": alerts, "assumptions": assumptions, "transport_mode_used": transport["mode"],
        "percentages": {k: round(v / total * 100, 1) if total else 0 for k, v in cats.items()},
    }


def compare_styles(trip: dict, road_km: float | None, air_km: float | None, **kw) -> dict[str, int]:
    """Total estimated cost for every travel style (luxury vs budget comparison)."""
    return {s: estimate_budget(trip, road_km, air_km, style_override=s, **kw)["total"] for s in DAILY_RATES}


def savings_suggestions(trip: dict, result: dict, road_km: float | None, air_km: float | None) -> list[dict]:
    """Rule-based, quantified saving ideas (each saving is re-computed, not guessed)."""
    tips: list[dict] = []
    total = result["total"]
    cats = result["categories"]
    base = dict(road_km=road_km, air_km=air_km)

    if (road_km or 0) > 0:
        current = result["transport_mode_used"]
        for mode in ("Train", "Bus"):
            if mode != current and (road_km or 0) <= 1500:
                alt = estimate_budget(trip, transport_override=mode, **base)
                saving = total - alt["total"]
                if saving > total * 0.02:
                    tips.append({"category": "Transportation", "saving": round(saving),
                                 "tip": f"Travel by {mode.lower()} instead of {current.lower()} (estimated saving)."})
        if current == "Flight":
            tips.append({"category": "Transportation", "saving": 0,
                         "tip": "Book flights 4-8 weeks ahead and avoid weekend departures; fares vary a lot."})
    if result["style"] != "Budget":
        step_down = {"Luxury": "Family", "Romantic": "Cultural", "Family": "Budget", "Adventure": "Solo"}.get(result["style"], "Budget")
        alt = estimate_budget(trip, style_override=step_down, **base)
        if total - alt["total"] > total * 0.05:
            tips.append({"category": "Accommodation", "saving": round(total - alt["total"]),
                         "tip": f"Choose '{step_down}'-level stays and meals (estimated saving versus your current style)."})
    if cats["Accommodation"] > total * 0.35:
        tips.append({"category": "Accommodation", "saving": round(cats["Accommodation"] * 0.25),
                     "tip": "Homestays, guest houses or apartments outside the tourist centre typically cost noticeably less (~25% assumed)."})
    if cats["Food"] > total * 0.2:
        tips.append({"category": "Food", "saving": round(cats["Food"] * 0.2),
                     "tip": "Eat where locals eat for lunch and keep restaurant dinners for one or two nights (~20% assumed)."})
    if result["days"] >= 5:
        tips.append({"category": "Activities", "saving": 0,
                     "tip": "Look for combined tickets or free attractions (parks, viewpoints, markets) on some days."})
    if result["status"] == "over":
        tips.insert(0, {"category": "Overall", "saving": 0,
                        "tip": f"You need to cut about {-result['difference']:,.0f} to fit your budget - consider fewer days or a nearer destination."})
    return tips


def lower_cost_alternative(trip: dict, road_km: float | None, air_km: float | None, **kw) -> dict:
    """Cheapest reasonable variant: Budget style, train/bus where distance allows."""
    mode = "Train" if (road_km or 0) <= 1500 else None
    return estimate_budget(trip, road_km, air_km, style_override="Budget", transport_override=mode, **kw)
