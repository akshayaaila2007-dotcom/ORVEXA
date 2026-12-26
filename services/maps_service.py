"""Distances, durations and route geometry.

Priority: OpenRouteService (key) -> OSRM public demo server (driving only, optional) ->
straight-line x road-factor ESTIMATE.  Every result says which source was used and
whether it is an estimate, because straight-line distance is NOT road distance.
"""
from __future__ import annotations

from config import get_settings
from services.http_client import ServiceError, request_json
from utils.helpers import estimate_minutes, estimate_road_km, haversine_km

ORS_BASE = "https://api.openrouteservice.org/v2"
OSRM_BASE = "https://router.project-osrm.org"
PROFILES = {"driving": "driving-car", "walking": "foot-walking", "cycling": "cycling-regular"}


def _valid(coords: list[tuple[float, float]]) -> None:
    for lat, lon in coords:
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"Invalid coordinate: {lat}, {lon}")


def haversine_matrix(coords: list[tuple[float, float]], mode: str = "driving") -> dict:
    n = len(coords)
    dist = [[0.0] * n for _ in range(n)]
    dur = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i != j:
                km = estimate_road_km(haversine_km(*coords[i], *coords[j]))
                dist[i][j], dur[i][j] = km, float(estimate_minutes(km, mode))
    return {"distances_km": dist, "durations_min": dur}


def _check_matrix(d, n) -> bool:
    return (isinstance(d, list) and len(d) == n and all(isinstance(r, list) and len(r) == n for r in d)
            and all(v is not None for r in d for v in r))


def get_distance_matrix(coords: list[tuple[float, float]], mode: str = "driving") -> dict:
    """Return {distances_km, durations_min, source, is_estimate, warnings}."""
    _valid(coords)
    n, s, warnings = len(coords), get_settings(), []
    mode = mode if mode in PROFILES else "driving"
    if n < 2:
        return {"distances_km": [[0.0] * n for _ in range(n)], "durations_min": [[0.0] * n for _ in range(n)],
                "source": "none", "is_estimate": False, "warnings": []}
    if s.has_ors:
        try:
            body = {"locations": [[lon, lat] for lat, lon in coords], "metrics": ["distance", "duration"], "units": "m"}
            d = request_json("POST", f"{ORS_BASE}/matrix/{PROFILES[mode]}", "OpenRouteService", json_body=body,
                             headers={"Authorization": s.ors_api_key}, retries=1)
            if isinstance(d, dict) and _check_matrix(d.get("distances"), n) and _check_matrix(d.get("durations"), n):
                return {"distances_km": [[v / 1000 for v in r] for r in d["distances"]],
                        "durations_min": [[v / 60 for v in r] for r in d["durations"]],
                        "source": "OpenRouteService", "is_estimate": False, "warnings": warnings}
            warnings.append("OpenRouteService returned an incomplete matrix (some points may be unroutable).")
        except ServiceError as exc:
            warnings.append(str(exc))
    if s.use_osrm_fallback and mode == "driving":
        try:
            path = ";".join(f"{lon},{lat}" for lat, lon in coords)
            d = request_json("GET", f"{OSRM_BASE}/table/v1/driving/{path}", "OSRM demo server",
                             params={"annotations": "duration,distance"}, retries=1)
            if isinstance(d, dict) and d.get("code") == "Ok" and _check_matrix(d.get("distances"), n) and _check_matrix(d.get("durations"), n):
                return {"distances_km": [[v / 1000 for v in r] for r in d["distances"]],
                        "durations_min": [[v / 60 for v in r] for r in d["durations"]],
                        "source": "OSRM public demo server", "is_estimate": False, "warnings": warnings}
            warnings.append("OSRM returned no usable matrix.")
        except ServiceError as exc:
            warnings.append(str(exc))
    elif mode != "driving":
        warnings.append(f"No routing service configured for '{mode}'; using estimates.")
    warnings.append("Using straight-line distance x 1.35 as an ESTIMATE of road distance.")
    m = haversine_matrix(coords, mode)
    return {**m, "source": "Estimate (straight-line x 1.35)", "is_estimate": True, "warnings": warnings}


def get_route_geometry(coords: list[tuple[float, float]], mode: str = "driving") -> dict:
    """Road geometry through the points in the given order: {points:[(lat,lon)], distance_km, duration_min, source, is_estimate, warnings}."""
    _valid(coords)
    s, warnings = get_settings(), []
    mode = mode if mode in PROFILES else "driving"
    if len(coords) >= 2 and s.has_ors:
        try:
            d = request_json("POST", f"{ORS_BASE}/directions/{PROFILES[mode]}/geojson", "OpenRouteService",
                             json_body={"coordinates": [[lon, lat] for lat, lon in coords]},
                             headers={"Authorization": s.ors_api_key}, retries=1)
            feat = d["features"][0]
            pts = [(la, lo) for lo, la in feat["geometry"]["coordinates"]]
            summ = feat["properties"]["summary"]
            return {"points": pts, "distance_km": summ["distance"] / 1000, "duration_min": summ["duration"] / 60,
                    "source": "OpenRouteService", "is_estimate": False, "warnings": warnings}
        except (ServiceError, KeyError, IndexError, TypeError) as exc:
            warnings.append(str(exc) if isinstance(exc, ServiceError) else "OpenRouteService: unexpected directions response.")
    if len(coords) >= 2 and s.use_osrm_fallback and mode == "driving":
        try:
            path = ";".join(f"{lon},{lat}" for lat, lon in coords)
            d = request_json("GET", f"{OSRM_BASE}/route/v1/driving/{path}", "OSRM demo server",
                             params={"overview": "full", "geometries": "geojson"}, retries=1)
            if d.get("code") == "Ok":
                r = d["routes"][0]
                return {"points": [(la, lo) for lo, la in r["geometry"]["coordinates"]],
                        "distance_km": r["distance"] / 1000, "duration_min": r["duration"] / 60,
                        "source": "OSRM public demo server", "is_estimate": False, "warnings": warnings}
        except (ServiceError, KeyError, IndexError, TypeError, AttributeError) as exc:
            warnings.append(str(exc) if isinstance(exc, ServiceError) else "OSRM: unexpected route response.")
    km = sum(estimate_road_km(haversine_km(*a, *b)) for a, b in zip(coords, coords[1:]))
    warnings.append("Road geometry unavailable - drawing straight lines between stops (ESTIMATE).")
    return {"points": list(coords), "distance_km": km, "duration_min": float(estimate_minutes(km, mode)),
            "source": "Estimate (straight lines)", "is_estimate": True, "warnings": warnings}
