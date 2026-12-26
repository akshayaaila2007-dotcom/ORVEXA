"""Live weather from OpenWeather (current + 5-day/3-hour forecast).  Never invents data."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta, timezone

from config import get_settings
from services.http_client import ServiceError, request_json
from utils.helpers import parse_date

BASE = "https://api.openweathermap.org/data/2.5"


def suitability(day: dict) -> tuple[int, str]:
    """0-100 outdoor-travel suitability score from temperature, rain and wind."""
    score = 100
    tmax, tmin, rain, pop, wind = day["temp_max"], day["temp_min"], day["rain_mm"], day["pop"], day.get("wind_max", 0)
    if tmax > 35:
        score -= min(40, (tmax - 35) * 8)
    if tmin < 8:
        score -= min(30, (8 - tmin) * 5)
    score -= min(40, rain * 2) + pop * 20
    if wind > 10:
        score -= min(20, (wind - 10) * 3)
    score = int(max(0, min(100, round(score))))
    label = "Excellent" if score >= 80 else "Good" if score >= 60 else "Fair" if score >= 40 else "Poor"
    return score, label


def derive_alerts(daily: list[dict]) -> list[dict]:
    """Rule-based warnings from forecast values (NOT official government alerts)."""
    alerts = []
    for d in daily:
        if d["rain_mm"] >= 20 or d["pop"] >= 0.8:
            alerts.append({"date": d["date"], "type": "Heavy rain likely", "detail": f"{d['rain_mm']:.0f} mm, {d['pop']:.0%} chance"})
        if d["temp_max"] >= 38:
            alerts.append({"date": d["date"], "type": "Extreme heat", "detail": f"up to {d['temp_max']:.0f}°C"})
        if d["temp_min"] <= 3:
            alerts.append({"date": d["date"], "type": "Very cold", "detail": f"down to {d['temp_min']:.0f}°C"})
        if d.get("wind_max", 0) >= 14:
            alerts.append({"date": d["date"], "type": "Strong wind", "detail": f"{d['wind_max']:.0f} m/s"})
    return alerts


def aggregate_forecast(payload: dict) -> list[dict]:
    """Collapse OpenWeather's 3-hourly entries into local-date daily summaries."""
    tz = timedelta(seconds=(payload.get("city") or {}).get("timezone", 0))
    days: dict[str, list[dict]] = {}
    for e in payload.get("list", []):
        try:
            local = datetime.fromtimestamp(e["dt"], tz=timezone.utc) + tz
            main = e["main"]
            entry = {"tmin": main["temp_min"], "tmax": main["temp_max"], "rain": (e.get("rain") or {}).get("3h", 0.0),
                     "pop": e.get("pop", 0.0), "cond": e["weather"][0]["main"], "desc": e["weather"][0]["description"],
                     "wind": (e.get("wind") or {}).get("speed", 0.0)}
        except (KeyError, IndexError, TypeError):
            continue
        days.setdefault(local.date().isoformat(), []).append(entry)
    out = []
    for dt, items in sorted(days.items()):
        cond = Counter(i["cond"] for i in items).most_common(1)[0][0]
        day = {"date": dt, "temp_min": min(i["tmin"] for i in items), "temp_max": max(i["tmax"] for i in items),
               "rain_mm": round(sum(i["rain"] for i in items), 1), "pop": max(i["pop"] for i in items),
               "condition": cond, "description": next(i["desc"] for i in items if i["cond"] == cond),
               "wind_max": max(i["wind"] for i in items), "partial_day": len(items) < 6}
        day["suitability"], day["label"] = suitability(day)
        out.append(day)
    return out


def get_weather(lat: float, lon: float, start: date | str | None = None, end: date | str | None = None) -> dict:
    s = get_settings()
    base = {"available": False, "current": None, "daily": [], "alerts": [], "forecast_window": [],
            "source": "OpenWeather", "note": "", "alerts_note": "Alerts are derived from forecast values; they are not official warnings."}
    if not s.has_weather:
        base["note"] = "OpenWeather API key not configured - add OPENWEATHER_API_KEY to see live weather."
        return base
    try:
        cur = request_json("GET", f"{BASE}/weather", "OpenWeather", retries=1,
                           params={"lat": lat, "lon": lon, "units": "metric", "appid": s.openweather_api_key})
        fc = request_json("GET", f"{BASE}/forecast", "OpenWeather", retries=1,
                          params={"lat": lat, "lon": lon, "units": "metric", "appid": s.openweather_api_key})
    except ServiceError as exc:
        base["note"] = str(exc)
        return base
    try:
        base["current"] = {"temp": cur["main"]["temp"], "feels_like": cur["main"]["feels_like"],
                           "humidity": cur["main"]["humidity"], "condition": cur["weather"][0]["main"],
                           "description": cur["weather"][0]["description"], "wind": (cur.get("wind") or {}).get("speed", 0)}
    except (KeyError, IndexError, TypeError):
        base["note"] = "OpenWeather returned an unexpected current-weather format."
    allowed = aggregate_forecast(fc) if isinstance(fc, dict) else []
    base["forecast_window"] = [d["date"] for d in allowed]
    sd, ed = parse_date(start), parse_date(end)
    daily = [d for d in allowed if (not sd or d["date"] >= sd.isoformat()) and (not ed or d["date"] <= ed.isoformat())]
    base["available"] = bool(base["current"] or daily)
    base["daily"], base["alerts"] = daily, derive_alerts(daily)
    if sd and ed and not daily:
        base["note"] = (f"The free forecast only covers about the next 5 days ({allowed[0]['date']} to {allowed[-1]['date']}); "
                        "your travel dates are outside that window, so no forecast is shown." if allowed else "No forecast data returned.")
    elif sd and ed and len(daily) < (ed - sd).days + 1:
        base["note"] = "Forecast is only available for part of your travel dates."
    return base
