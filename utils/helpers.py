"""Small, dependency-free helper functions used across ORVEXA."""
from __future__ import annotations

import json
import math
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable

EARTH_RADIUS_KM = 6371.0088
ROAD_FACTOR = 1.35  # straight-line -> typical road distance (an ESTIMATE, not real routing)
FALLBACK_SPEED_KMH = {"driving": 35.0, "walking": 4.5, "cycling": 14.0}
DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y")


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle (straight-line) distance. NOT a road distance."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def estimate_road_km(air_km: float) -> float:
    return round(air_km * ROAD_FACTOR, 2)


def estimate_minutes(road_km: float, mode: str = "driving") -> int:
    speed = FALLBACK_SPEED_KMH.get(mode, FALLBACK_SPEED_KMH["driving"])
    return int(round(road_km / speed * 60))


def parse_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def trip_length_days(departure: date, return_date: date) -> int:
    return (return_date - departure).days + 1


def date_range(departure: date, return_date: date) -> list[date]:
    return [departure + timedelta(days=i) for i in range(trip_length_days(departure, return_date))]


def fmt_money(amount: float | int | None, symbol: str = "₹") -> str:
    if amount is None:
        return "–"
    return f"{symbol}{amount:,.0f}"


def fmt_duration(minutes: float | int | None) -> str:
    if minutes is None:
        return "–"
    minutes = int(round(minutes))
    h, m = divmod(minutes, 60)
    if h and m:
        return f"{h}h {m:02d}m"
    return f"{h}h" if h else f"{m}m"


def hhmm_to_min(text: str) -> int:
    h, m = text.split(":")
    return int(h) * 60 + int(m)


def min_to_hhmm(minutes: int) -> str:
    minutes = int(minutes)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def split_list(value: Any) -> list[str]:
    """Accept a list or a comma/newline separated string; return a clean list."""
    if value is None:
        return []
    if isinstance(value, str):
        value = re.split(r"[,\n;]", value)
    out, seen = [], set()
    for item in value:
        item = str(item).strip()
        if item and item.lower() not in seen:
            seen.add(item.lower())
            out.append(item)
    return out


def extract_json(text: str | None) -> Any:
    """Parse JSON from an LLM reply (tolerates code fences and surrounding prose)."""
    if text is None or not str(text).strip():
        raise ValueError("empty response")
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(text).strip(), flags=re.I)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    candidates = []
    for opener, closer in (("{", "}"), ("[", "]")):
        s, e = cleaned.find(opener), cleaned.rfind(closer)
        if s != -1 and e > s:
            candidates.append((s, e))
    for s, e in sorted(candidates):
        try:
            return json.loads(cleaned[s : e + 1])
        except json.JSONDecodeError:
            continue
    raise ValueError("no valid JSON found in response")


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def safe_get(d: Any, *path: str, default: Any = None) -> Any:
    cur = d
    for key in path:
        if isinstance(cur, dict) and key in cur:
            cur = cur[key]
        else:
            return default
    return cur


def chunked(items: Iterable, size: int) -> list[list]:
    items = list(items)
    return [items[i : i + size] for i in range(0, len(items), size)]
