"""Accommodation: real property names from OpenStreetMap + clearly-labelled price ESTIMATES.

No booking API is used, so availability and live prices are NEVER claimed.
"""
from __future__ import annotations

from urllib.parse import quote_plus

from services.places_service import _coords, _overpass
from utils.calculations import ACCOMMODATION_TYPE_FACTOR, ROOM_RATE_PER_NIGHT

OSM_TYPE_MAP = {"hotel": "Hotel", "motel": "Hotel", "resort": "Resort", "hostel": "Hostel",
                "guest_house": "Homestay / Guest house", "apartment": "Apartment / Villa", "chalet": "Apartment / Villa"}


def find_osm_stays(lat: float, lon: float, radius_km: float = 8, limit: int = 40) -> list[dict]:
    a = f"(around:{int(radius_km * 1000)},{lat},{lon})"
    query = (f'[out:json][timeout:30];(nwr["tourism"~"^(hotel|guest_house|hostel|motel|apartment|resort|chalet)$"]["name"]{a};'
             ");out center tags 200;")
    out: dict[str, dict] = {}
    for el in _overpass(query):
        tags, pos = el.get("tags") or {}, _coords(el)
        name = (tags.get("name") or "").strip()
        if not name or not pos or name.lower() in out:
            continue
        stars = tags.get("stars", "")
        out[name.lower()] = {
            "name": name, "lat": pos[0], "lon": pos[1], "type": OSM_TYPE_MAP.get(tags.get("tourism"), "Hotel"),
            "stars": stars, "website": tags.get("website", ""), "phone": tags.get("phone", ""),
            "address": ", ".join(x for x in (tags.get("addr:street"), tags.get("addr:city")) if x),
            "score": sum(k in tags for k in ("website", "phone", "stars", "addr:street")),
            "verified": True, "source": "OpenStreetMap (crowd-sourced)",
        }
    return sorted(out.values(), key=lambda p: -p["score"])[:limit]


def estimate_nightly_range(style: str, acc_type: str = "No preference") -> tuple[int, int]:
    """ESTIMATED price per room per night (low, high) - not a live quote."""
    base = ROOM_RATE_PER_NIGHT.get(style, 2500) * ACCOMMODATION_TYPE_FACTOR.get(acc_type, 1.0)
    return int(round(base * 0.8, -1)), int(round(base * 1.25, -1))


def booking_search_url(name: str, destination: str) -> str:
    """A SEARCH link (availability is not confirmed)."""
    return f"https://www.booking.com/searchresults.html?ss={quote_plus(name + ' ' + destination)}"


def map_url(lat: float, lon: float) -> str:
    return f"https://www.google.com/maps/search/?api=1&query={lat},{lon}"
