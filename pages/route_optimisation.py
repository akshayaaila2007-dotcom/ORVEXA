"""MODULE 5 - Route Optimisation Agent UI."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from agents.plan_ops import refresh_plan
from components import cards, plan_view
from components.session import current_plan, set_plan
from services.geocoding_service import geocode
from services.http_client import ServiceError
from services.maps_service import get_distance_matrix, get_route_geometry
from utils.helpers import fmt_duration
from utils.map_utils import route_map
from utils.route_algorithms import optimise_route, path_cost

MODES = {"Driving": "driving", "Walking": "walking", "Cycling": "cycling"}


def _custom_optimiser() -> None:
    st.markdown("Enter places (one per line). The **first line is your starting point** unless you let ORVEXA choose.")
    text = st.text_area("Stops", "Calangute Beach, Goa\nFort Aguada, Goa\nBasilica of Bom Jesus, Goa\nDudhsagar Falls, Goa\nPanjim Church, Goa", height=150, key="custom_stops")
    c1, c2, c3 = st.columns(3)
    mode_label = c1.selectbox("Transport mode", list(MODES))
    free_start = c2.checkbox("Let ORVEXA choose the best start", value=False)
    loop = c3.checkbox("Return to the start", value=False)
    if st.button("Optimise route"):
        names = [n.strip() for n in text.splitlines() if n.strip()]
        if len(names) < 2:
            st.error("Enter at least two places.")
            return
        if len(names) > 12:
            st.error("Please use at most 12 stops.")
            return
        stops, bar = [], st.progress(0.0, "Locating places…")
        try:
            for i, n in enumerate(names):
                g = geocode(n)
                if g:
                    stops.append({"name": n, "lat": g["lat"], "lon": g["lon"]})
                else:
                    st.warning(f"Could not find '{n}' - skipped.")
                bar.progress((i + 1) / len(names), f"Located {i + 1}/{len(names)}")
            if len(stops) < 2:
                st.error("Fewer than two places could be located.")
                return
            mode = MODES[mode_label]
            mat = get_distance_matrix([(s["lat"], s["lon"]) for s in stops], mode)
            res = optimise_route(mat["distances_km"], list(range(len(stops))), None if free_start else 0, loop)
            best = res["best"]
            geo = get_route_geometry([(stops[i]["lat"], stops[i]["lon"]) for i in best], mode)
        except (ServiceError, ValueError) as exc:
            st.error(str(exc))
            return
        finally:
            bar.empty()
        st.session_state["custom_route"] = {"stops": stops, "mat": mat, "res": res, "geo": geo, "loop": loop}
    data = st.session_state.get("custom_route")
    if not data:
        return
    stops, mat, res, geo, loop = data["stops"], data["mat"], data["res"], data["geo"], data["loop"]
    best, orig = res["best"], list(range(len(stops)))
    o_km, b_km = path_cost(orig, mat["distances_km"], loop), path_cost(best, mat["distances_km"], loop)
    o_min, b_min = path_cost(orig, mat["durations_min"], loop), path_cost(best, mat["durations_min"], loop)
    cols = st.columns(5)
    for col, (l, v, h) in zip(cols, [("Stops", len(stops), ""), ("Original", f"{o_km:.1f} km", fmt_duration(o_min)), ("Optimised", f"{b_km:.1f} km", fmt_duration(b_min)),
                                     ("Improvement", f"{res['improvement_pct']}%", res["best_name"]), ("Data", "Estimate" if mat["is_estimate"] else "Real roads", mat["source"])]):
        with col:
            cards.stat_card(l, str(v), h)
    for w in mat["warnings"]:
        st.caption("⚠ " + w)
    ordered = [stops[i] for i in best]
    st_folium(route_map(ordered, [stops[i] for i in orig], geo["points"] if not geo["is_estimate"] else None), height=450, key="custom_route_map", returned_objects=[])
    st.dataframe(pd.DataFrame({"Order": range(1, len(ordered) + 1), "Stop": [s["name"] for s in ordered]}), hide_index=True)
    alt = pd.DataFrame([{"Algorithm": n, "Distance (km)": round(path_cost(v["order"], mat["distances_km"], loop), 1), "Time (min)": round(path_cost(v["order"], mat["durations_min"], loop))}
                        for n, v in res["alternatives"].items()])
    st.markdown("**Alternative route comparison**")
    st.dataframe(alt, hide_index=True)
    st.caption("Distances come from the routing source shown above - straight-line distance is never presented as road distance.")


def render() -> None:
    cards.hero("Route optimisation", "Reorder stops to cut travel and backtracking. Real routing is used when available; estimates are always flagged.", brand=False)
    tab1, tab2 = st.tabs(["My trip's daily routes", "Custom multi-stop optimiser"])
    with tab1:
        plan = current_plan()
        if not plan:
            st.info("Generate or load a trip to see its daily routes. You can still use the custom optimiser.")
        else:
            if st.button("♻️ Re-optimise all days"):
                with st.spinner("Re-optimising…"):
                    set_plan(refresh_plan(plan, True), st.session_state.get("current_trip_id"))
                st.rerun()
            plan_view.render_route(plan, "route_page")
    with tab2:
        _custom_optimiser()
