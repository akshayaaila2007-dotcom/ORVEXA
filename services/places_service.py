"""Destination data: attractions & restaurants (OSM Overpass) and descriptions/images (Wikipedia).

Everything returned here is real third-party data and carries a ``source`` field.
"""
from __future__ import annotations

from urllib.parse import quote

from config import get_settings
from services.http_client import ServiceError, request_json

WIKI_SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/{title}"
WIKI_SEARCH = "https://en.wikipedia.org/w/rest.php/v1/search/title"

# Typical visit length (minutes) and entry cost per person (INR) by category - ESTIMATES.
CATEGORY_DEFAULTS = {
    "museum": (120, 150), "gallery": (75, 100), "zoo": (180, 200), "theme_park": (240, 800),
    "aquarium": (120, 400), "attraction": (90, 100), "viewpoint": (45, 0), "historic": (75, 50),
    "temple / worship": (60, 0), "beach": (120, 0), "park / garden": (75, 20), "nature": (120, 0),
    "waterfall": (90, 0), "peak": (180, 0),
}
OUTDOOR = {"beach", "viewpoint", "park / garden", "nature", "waterfall", "peak", "zoo", "theme_park"}
INDOOR = {"museum", "gallery", "aquarium", "temple / worship", "historic"}


def categorise(tags: dict) -> str:
    if "tourism" in tags and tags["tourism"] in ("museum", "gallery", "zoo", "theme_park", "aquarium", "viewpoint", "attraction"):
        return tags["tourism"]
    if "historic" in tags:
        return "historic"
    nat = tags.get("natural")
    if nat in ("beach", "waterfall", "peak", "hot_spring"):
        return nat if nat in ("beach", "waterfall", "peak") else "nature"
    if tags.get("leisure") in ("park", "garden"):
        return "park / garden"
    if tags.get("leisure") == "nature_reserve":
        return "nature"
    if tags.get("amenity") == "place_of_worship":
        return "temple / worship"
    return "attraction"


def _score(tags: dict) -> int:
    score = 0
    for key, pts in (("wikipedia", 4), ("wikidata", 2), ("website", 1), ("opening_hours", 1), ("heritage", 2)):
        if key in tags:
            score += pts
    if tags.get("tourism") == "attraction":
        score += 1
    return score


def _coords(el: dict) -> tuple[float, float] | None:
    if "lat" in el and "lon" in el:
        return float(el["lat"]), float(el["lon"])
    c = el.get("center")
    return (float(c["lat"]), float(c["lon"])) if c else None


def _overpass(query: str) -> list[dict]:
    data = request_json("POST", get_settings().overpass_url, "OpenStreetMap Overpass",
                        data={"data": query}, timeout=45, retries=1)
    if not isinstance(data, dict) or "elements" not in data:
        raise ServiceError("OpenStreetMap Overpass: unexpected response format.", "Overpass")
    return data["elements"]


def get_attractions(lat: float, lon: float, radius_km: float | None = None, limit: int = 40) -> list[dict]:
    r = int((radius_km or get_settings().places_radius_km) * 1000)
    a = f"(around:{r},{lat},{lon})"
    query = f"""[out:json][timeout:30];(
      nwr["tourism"~"^(attraction|museum|viewpoint|zoo|theme_park|gallery|aquarium)$"]["name"]{a};
      nwr["historic"~"^(monument|castle|fort|palace|memorial|archaeological_site|ruins|temple)$"]["name"]{a};
      nwr["natural"~"^(beach|peak|waterfall|hot_spring)$"]["name"]{a};
      nwr["leisure"~"^(park|garden|nature_reserve)$"]["name"]{a};
      nwr["amenity"="place_of_worship"]["name"]{a};
      nwr["tourism"="camp_site"]["name"]{a};
    );out center tags 200;"""
    found: dict[str, dict] = {}
    for el in _overpass(query):
        tags = el.get("tags") or {}
        name, pos = (tags.get("name:en") or tags.get("name") or "").strip(), _coords(el)
        if not name or not pos or name.lower() in found:
            continue
        cat = categorise(tags)
        dur, cost = CATEGORY_DEFAULTS.get(cat, CATEGORY_DEFAULTS["attraction"])
        found[name.lower()] = {
            "name": name, "lat": pos[0], "lon": pos[1], "category": cat,
            "opening_hours": tags.get("opening_hours", ""), "website": tags.get("website", ""),
            "wikipedia": tags.get("wikipedia", ""), "duration_min": dur, "est_cost_pp": cost,
            "score": _score(tags), "verified": True, "source": "OpenStreetMap (crowd-sourced)",
        }
    return sorted(found.values(), key=lambda p: -p["score"])[:limit]


def get_restaurants(lat: float, lon: float, radius_km: float = 8, limit: int = 60) -> list[dict]:
    a = f"(around:{int(radius_km * 1000)},{lat},{lon})"
    query = f'[out:json][timeout:30];(nwr["amenity"~"^(restaurant|cafe)$"]["name"]{a};);out center tags 150;'
    out: dict[str, dict] = {}
    for el in _overpass(query):
        tags, pos = el.get("tags") or {}, _coords(el)
        name = (tags.get("name") or "").strip()
        if not name or not pos or name.lower() in out:
            continue
        out[name.lower()] = {
            "name": name, "lat": pos[0], "lon": pos[1], "type": tags.get("amenity", "restaurant"),
            "cuisine": tags.get("cuisine", ""), "vegetarian": tags.get("diet:vegetarian", ""),
            "vegan": tags.get("diet:vegan", ""), "halal": tags.get("diet:halal", ""),
            "opening_hours": tags.get("opening_hours", ""), "website": tags.get("website", ""),
            "score": sum(k in tags for k in ("cuisine", "website", "phone", "opening_hours", "diet:vegetarian")),
            "verified": True, "source": "OpenStreetMap (crowd-sourced)",
        }
    return sorted(out.values(), key=lambda p: -p["score"])[:limit]


def wikipedia_lookup(query: str) -> dict | None:
    """Return {title, extract, image_url, url, source} or None."""
    def summary(title: str) -> dict | None:
        try:
            d = request_json("GET", WIKI_SUMMARY.format(title=quote(title.replace(" ", "_"), safe="")), "Wikipedia", retries=1)
        except ServiceError as exc:
            if exc.status == 404:
                return None
            raise
        if not isinstance(d, dict) or not d.get("extract") or d.get("type") == "disambiguation":
            return None
        return {"title": d.get("title", title), "extract": d["extract"],
                "image_url": (d.get("originalimage") or {}).get("source") or (d.get("thumbnail") or {}).get("source", ""),
                "url": ((d.get("content_urls") or {}).get("desktop") or {}).get("page", ""),
                "source": "Wikipedia"}

    query = (query or "").strip()
    if not query:
        return None
    hit = summary(query)
    if hit:
        return hit
    res = request_json("GET", WIKI_SEARCH, "Wikipedia", params={"q": query, "limit": 1}, retries=1)
    pages = res.get("pages") if isinstance(res, dict) else None
    return summary(pages[0]["title"]) if pages else None
