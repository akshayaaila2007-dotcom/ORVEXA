"""Folium map builders."""
from __future__ import annotations

import folium

TEAL, GREY, NAVY = "#14B8A6", "#94A3B8", "#0B1F3A"


def _numbered(n: int, color: str) -> folium.DivIcon:
    return folium.DivIcon(html=f'<div style="background:{color};color:#fff;border-radius:50%;width:26px;height:26px;line-height:26px;text-align:center;'
                               f'font-weight:700;border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.4)">{n}</div>', icon_size=(26, 26), icon_anchor=(13, 13))


def route_map(stops: list[dict], original: list[dict] | None = None, geometry: list[tuple[float, float]] | None = None, zoom: int = 12) -> folium.Map:
    """``stops`` are in OPTIMISED order (dicts with name/lat/lon).  ``original`` draws the un-optimised path as a dashed grey line."""
    pts = [(s["lat"], s["lon"]) for s in stops if s.get("lat") is not None]
    m = folium.Map(location=pts[0] if pts else (20.5937, 78.9629), zoom_start=zoom if pts else 4, tiles="OpenStreetMap")
    if original and len(original) > 1:
        folium.PolyLine([(s["lat"], s["lon"]) for s in original], color=GREY, weight=3, dash_array="6 8", tooltip="Original order").add_to(m)
    if geometry and len(geometry) > 1:
        folium.PolyLine(geometry, color=TEAL, weight=5, opacity=0.85, tooltip="Optimised route (road)").add_to(m)
    elif len(pts) > 1:
        folium.PolyLine(pts, color=TEAL, weight=4, opacity=0.85, tooltip="Optimised order (straight lines)").add_to(m)
    for i, s in enumerate(stops, 1):
        if s.get("lat") is None:
            continue
        folium.Marker((s["lat"], s["lon"]), icon=_numbered(i, NAVY), tooltip=f"{i}. {s['name']}", popup=folium.Popup(f"<b>{i}. {s['name']}</b>", max_width=220)).add_to(m)
    if len(pts) > 1:
        m.fit_bounds(pts, padding=(30, 30))
    return m


def places_map(places: list[dict], centre: tuple[float, float] | None = None, color: str = TEAL) -> folium.Map:
    pts = [(p["lat"], p["lon"]) for p in places if p.get("lat") is not None]
    m = folium.Map(location=centre or (pts[0] if pts else (20.5937, 78.9629)), zoom_start=11 if pts or centre else 4)
    for p in places:
        if p.get("lat") is None:
            continue
        folium.CircleMarker((p["lat"], p["lon"]), radius=7, color=NAVY, fill=True, fill_color=color, fill_opacity=0.9,
                            tooltip=p["name"], popup=folium.Popup(f"<b>{p['name']}</b><br>{p.get('category', p.get('type', ''))}", max_width=220)).add_to(m)
    if len(pts) > 1:
        m.fit_bounds(pts, padding=(30, 30))
    return m
