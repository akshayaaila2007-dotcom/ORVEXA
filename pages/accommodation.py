"""MODULE 7 - Accommodation recommendation agent UI."""
from __future__ import annotations

import streamlit as st

from agents.accommodation_agent import add_ai_area_suggestions, recommend_stays
from components import cards, plan_view
from components.session import require_plan, set_plan
from services.accommodation_service import find_osm_stays
from services.http_client import ServiceError
from utils.validators import ACCOMMODATION_TYPES, TRAVEL_STYLES


def render() -> None:
    cards.hero("Accommodation", "Real property names from OpenStreetMap with clearly-labelled price estimates. No availability is ever claimed.", brand=False)
    plan = require_plan("accommodation ideas")
    if not plan:
        return
    trip, dest = plan["trip"], plan["destination"]
    with st.expander("Refine recommendations", expanded=False):
        c1, c2, c3 = st.columns(3)
        style = c1.selectbox("Style", TRAVEL_STYLES, index=TRAVEL_STYLES.index(trip["travel_style"]))
        pref = c2.selectbox("Type", ACCOMMODATION_TYPES, index=ACCOMMODATION_TYPES.index(trip["accommodation_pref"]))
        radius = c3.slider("Search radius (km)", 2, 25, 8)
        if st.button("Update recommendations"):
            new_trip = {**trip, "travel_style": style, "accommodation_pref": pref}
            try:
                stays = find_osm_stays(dest["lat"], dest["lon"], radius)
            except ServiceError as exc:
                st.error(str(exc))
                stays = []
            acc = recommend_stays(new_trip, dest, plan["itinerary"], stays)
            add_ai_area_suggestions(new_trip, acc, [])
            set_plan({**plan, "accommodation": acc}, st.session_state.get("current_trip_id"))
            st.rerun()
    plan_view.render_accommodation(plan, "acc_page")
    verified = plan["accommodation"]["verified_listings"]
    if verified:
        st.subheader("Map of recommended stays")
        plan_view.render_places_map(verified, "acc_map", (dest["lat"], dest["lon"]))
    plan_view.save_controls(plan, "acc")
