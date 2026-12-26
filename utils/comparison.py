"""Trip comparison logic (pure Python so it can be unit-tested)."""
from __future__ import annotations

from typing import Any


def summarise_plan(plan: dict, label: str | None = None) -> dict:
    trip, b, routes = plan["trip"], plan.get("budget") or {}, plan.get("routes") or {}
    cats = b.get("categories", {})
    ic = routes.get("intercity") or {}
    inner_km = (routes.get("totals") or {}).get("total_optimised_km", 0)
    days = b.get("days") or len(plan.get("itinerary", [])) or 1
    avg_transfer = sum(d.get("travel_minutes", 0) for d in plan.get("itinerary", [])) / days
    road_h = (ic.get("road_min") or 0) / 60
    # Transparent heuristic: fewer transfer minutes and a shorter journey = more convenient (0-100).
    convenience = max(0, min(100, round(100 - avg_transfer * 0.25 - road_h * 3)))
    return {
        "Trip": label or f"{trip['destination']} ({trip['departure_date']})", "Destination": trip["destination"], "Days": days,
        "Travellers": trip["travellers"], "Style": trip["travel_style"], "Total estimate": b.get("total", 0), "Per person": b.get("per_person", 0),
        "Budget": trip["budget"], "Within budget": b.get("status") != "over", "Attractions": sum(len(d["activities"]) for d in plan.get("itinerary", [])),
        "Intercity road km": ic.get("road_km") or 0, "In-city km": inner_km, "Transportation": cats.get("Transportation", 0),
        "Accommodation": cats.get("Accommodation", 0), "Activities": cats.get("Activities", 0), "Food": cats.get("Food", 0),
        "Convenience (0-100)": convenience,
    }


def build_comparison(plans: list[tuple[str, dict]]) -> list[dict]:
    return [summarise_plan(p, label) for label, p in plans]


def explain_differences(rows: list[dict], symbol: str = "₹") -> list[str]:
    """Plain-language, number-backed comparison (no LLM needed)."""
    if len(rows) < 2:
        return ["Select at least two trips to compare."]
    out: list[str] = []

    def best(key: str, low: bool = True) -> dict:
        return (min if low else max)(rows, key=lambda r: r[key])

    cheap, dear = best("Total estimate"), best("Total estimate", False)
    out.append(f"**Cheapest:** {cheap['Trip']} at {symbol}{cheap['Total estimate']:,.0f} (about {symbol}{dear['Total estimate'] - cheap['Total estimate']:,.0f} less than {dear['Trip']}).")
    most = best("Attractions", False)
    out.append(f"**Most to do:** {most['Trip']} with {most['Attractions']} planned attractions.")
    conv = best("Convenience (0-100)", False)
    out.append(f"**Most convenient:** {conv['Trip']} (score {conv['Convenience (0-100)']}/100 - based on transfer time and journey length).")
    far = best("Intercity road km", False)
    if far["Intercity road km"]:
        near = best("Intercity road km")
        out.append(f"**Journey length:** {far['Trip']} is the longest trip to reach ({far['Intercity road km']:.0f} km); {near['Trip']} is the shortest ({near['Intercity road km']:.0f} km).")
    over = [r["Trip"] for r in rows if not r["Within budget"]]
    if over:
        out.append("**Over budget:** " + ", ".join(over) + ".")
    pp = best("Per person")
    out.append(f"**Best value per person:** {pp['Trip']} at {symbol}{pp['Per person']:,.0f}.")
    return out


def to_markdown_report(rows: list[dict], explanation: list[str], ai_text: str | None = None) -> str:
    cols = ["Trip", "Days", "Travellers", "Total estimate", "Per person", "Attractions", "Intercity road km", "In-city km", "Transportation", "Accommodation", "Activities", "Convenience (0-100)"]
    head = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols)
    body = "\n".join("| " + " | ".join(f"{r[c]:,.0f}" if isinstance(r[c], (int, float)) and not isinstance(r[c], bool) else str(r[c]) for c in cols) + " |" for r in rows)
    text = "# ORVEXA trip comparison\n\n" + head + "\n" + body + "\n\n## Key differences\n" + "\n".join(f"- {e}" for e in explanation)
    if ai_text:
        text += "\n\n## AI explanation (unverified)\n" + ai_text
    return text + "\n\n_All costs are estimates._\n"
