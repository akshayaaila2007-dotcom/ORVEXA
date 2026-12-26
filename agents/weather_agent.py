"""Agent 8 - Weather Intelligence Agent (live OpenWeather data; never invents forecasts)."""
from __future__ import annotations

from agents.state import TravelState, trace_entry
from services.places_service import INDOOR, OUTDOOR
from services.weather_service import get_weather


def weather_advice(weather: dict, itinerary: list[dict], pool: list[dict]) -> list[dict]:
    """Per-day suggestions: keep, or swap outdoor sights for indoor ones when the forecast is poor."""
    by_date = {d["date"]: d for d in weather.get("daily", [])}
    scheduled = {a["name"].lower() for day in itinerary for a in day["activities"]}
    indoor_pool = [a for a in pool if a.get("category") in INDOOR and a["name"].lower() not in scheduled]
    advice = []
    for day in itinerary:
        w = by_date.get(day["date"])
        if not w:
            continue
        outdoor = [a["name"] for a in day["activities"] if a.get("category") in OUTDOOR]
        entry = {"day": day["day"], "date": day["date"], "condition": w["description"], "label": w["label"], "score": w["suitability"],
                 "temp_range": [round(w["temp_min"]), round(w["temp_max"])], "rain_mm": w["rain_mm"], "advice": "", "indoor_alternatives": []}
        if w["suitability"] < 50 and outdoor:
            entry["advice"] = f"Weather looks {w['label'].lower()} - consider moving outdoor stops ({', '.join(outdoor[:3])}) to another day or swapping for indoor places."
            entry["indoor_alternatives"] = [a["name"] for a in indoor_pool[:3]]
        elif w["temp_max"] >= 35:
            entry["advice"] = "Hot day: schedule outdoor sights early morning or late afternoon and carry water."
        elif w["rain_mm"] > 0 or w["pop"] >= 0.4:
            entry["advice"] = "Some rain possible: carry an umbrella and keep an indoor backup nearby."
        else:
            entry["advice"] = "Good conditions for the planned activities."
        advice.append(entry)
    return advice


def weather_agent(state: TravelState) -> dict:
    trip, dest = state["trip"], state.get("destination_info") or {}
    if dest.get("lat") is None:
        w = {"available": False, "daily": [], "alerts": [], "note": "Destination location unknown, so weather could not be fetched.", "advice": []}
    else:
        w = get_weather(dest["lat"], dest["lon"], trip["departure_date"], trip["return_date"])
        w["advice"] = weather_advice(w, state.get("itinerary", []), dest.get("attractions", []))
    msg = f"{len(w.get('daily', []))} forecast day(s) matched." if w.get("available") else (w.get("note") or "Weather unavailable.")
    errors = [w["note"]] if w.get("note") and not w.get("available") and "not configured" not in w["note"] else []
    return {"weather": w, "errors": errors, "trace": [trace_entry("Weather Intelligence", msg)]}
