"""Agent 9 - Travel Validation Agent: checks consistency and flags what the correction agent can fix."""
from __future__ import annotations

from agents.itinerary_agent import MAX_DAY_END, _capacities
from agents.state import TravelState, trace_entry
from utils.helpers import date_range, hhmm_to_min, parse_date, trip_length_days

LONG_LEG_MIN = 180


def validate_plan(trip: dict, itinerary: list[dict], budget: dict | None, max_per_day: int, unscheduled: list, dest: dict | None) -> dict:
    issues: list[dict] = []

    def add(severity: str, code: str, message: str, day: int | None = None, fixable: bool = False):
        issues.append({"severity": severity, "code": code, "message": message, "day": day, "fixable": fixable})

    dep, ret = parse_date(trip.get("departure_date")), parse_date(trip.get("return_date"))
    n_days = trip_length_days(dep, ret) if dep and ret else 0
    checks = 0
    checks += 1
    if len(itinerary) != n_days:
        add("error", "ITINERARY_LENGTH", f"Itinerary has {len(itinerary)} day(s) but the trip lasts {n_days}.")
    else:
        for d, expected in zip(itinerary, date_range(dep, ret)):
            if d.get("date") != expected.isoformat():
                add("error", "DATE_MISMATCH", f"Day {d.get('day')} is dated {d.get('date')}, expected {expected.isoformat()}.", d.get("day"))
    caps = _capacities(max(len(itinerary), 1), max_per_day)
    seen: dict[str, int] = {}
    for i, day in enumerate(itinerary):
        checks += 5
        acts, dn = day.get("activities", []), day.get("day")
        if len(acts) > caps[min(i, len(caps) - 1)]:
            add("warning", "OVERLOADED_DAY", f"Day {dn} has {len(acts)} attractions (limit {caps[min(i, len(caps) - 1)]}).", dn, True)
        if acts and hhmm_to_min(day.get("day_end", "00:00")) > MAX_DAY_END:
            add("warning", "LATE_FINISH", f"Day {dn} runs until {day['day_end']}.", dn, True)
        if not acts and unscheduled:
            add("warning", "EMPTY_DAY", f"Day {dn} has no activities although more attractions are available.", dn, True)
        for a in acts:
            if a.get("lat") is None:
                add("warning", "NO_COORDINATES", f"'{a['name']}' has no coordinates, so routing is approximate.", dn)
            if int(a.get("travel_min", 0) or 0) > LONG_LEG_MIN:
                add("warning", "LONG_TRANSFER", f"Transfer to '{a['name']}' takes {a['travel_min']} min.", dn)
            key = a["name"].lower()
            if key in seen and seen[key] != dn:
                add("warning", "DUPLICATE_ACTIVITY", f"'{a['name']}' appears on days {seen[key]} and {dn}.", dn, True)
            seen.setdefault(key, dn)
    checks += 3
    if budget:
        if abs(sum(budget["categories"].values()) - budget["total"]) > 1:
            add("error", "BUDGET_SUM", "Budget categories do not add up to the total.")
        if budget["status"] == "over":
            add("warning", "BUDGET_EXCEEDED", f"Estimated cost exceeds your budget by {-budget['difference']:,.0f}.")
        elif budget["status"] == "warning":
            add("info", "BUDGET_TIGHT", f"Estimate uses {budget['utilisation_pct']}% of the budget.")
        if budget.get("distance_is_estimate"):
            add("info", "ESTIMATED_DISTANCE", "Intercity transport cost uses an estimated distance (no live routing).")
    else:
        add("error", "NO_BUDGET", "Budget analysis is missing.")
    if not (dest or {}).get("verified"):
        add("warning", "DESTINATION_UNVERIFIED", "The destination could not be verified on a map; the plan is incomplete.")
    if itinerary and not any(d.get("activities") for d in itinerary):
        add("error", "NO_ACTIVITIES", "No activities could be scheduled.")
    return {"passed": not any(i["severity"] == "error" for i in issues), "issues": issues, "checks_run": checks,
            "needs_correction": any(i["fixable"] for i in issues)}


def validation_agent(state: TravelState) -> dict:
    report = validate_plan(state["trip"], state.get("itinerary", []), state.get("budget_analysis"),
                           (state.get("strategy") or {}).get("max_per_day", 4), state.get("unscheduled", []), state.get("destination_info"))
    counts = {s: sum(1 for i in report["issues"] if i["severity"] == s) for s in ("error", "warning", "info")}
    return {"validation_report": report,
            "trace": [trace_entry("Travel Validation", f"{report['checks_run']} checks: {counts['error']} error(s), {counts['warning']} warning(s), {counts['info']} note(s).")]}
