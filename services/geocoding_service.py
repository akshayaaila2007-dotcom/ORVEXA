"""Geocoding through OpenStreetMap Nominatim (free, no key; max 1 request/second)."""
from __future__ import annotations

import threading
import time

from config import get_settings
from services.http_client import ServiceError, request_json

_CACHE: dict[str, dict | None] = {}
_LOCK = threading.Lock()
_last_call = 0.0
MIN_INTERVAL = 1.1  # Nominatim usage policy


def clear_cache() -> None:
    _CACHE.clear()


def geocode(query: str, country_hint: str | None = None) -> dict | None:
    """Return {name, lat, lon, display_name, country, source} or None when nothing is found."""
    global _last_call
    query = (query or "").strip()
    if not query:
        return None
    full = f"{query}, {country_hint}" if country_hint and country_hint.lower() not in query.lower() else query
    key = full.lower()
    if key in _CACHE:
        return _CACHE[key]
    with _LOCK:  # serialise calls to respect the 1 req/s policy
        wait = MIN_INTERVAL - (time.time() - _last_call)
        if wait > 0:
            time.sleep(wait)
        try:
            data = request_json("GET", get_settings().nominatim_url, "OpenStreetMap Nominatim",
                                params={"q": full, "format": "jsonv2", "limit": 1, "addressdetails": 1}, retries=1)
        finally:
            _last_call = time.time()
    if not isinstance(data, list):
        raise ServiceError("OpenStreetMap Nominatim: unexpected response format.", "Nominatim")
    result = None
    if data:
        item = data[0]
        try:
            lat, lon = float(item["lat"]), float(item["lon"])
        except (KeyError, TypeError, ValueError):
            raise ServiceError("OpenStreetMap Nominatim: result had no coordinates.", "Nominatim") from None
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            result = {"name": item.get("name") or query, "lat": lat, "lon": lon,
                      "display_name": item.get("display_name", query),
                      "country": (item.get("address") or {}).get("country", ""),
                      "source": "OpenStreetMap Nominatim"}
    _CACHE[key] = result
    return result
