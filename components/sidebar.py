"""Premium ORVEXA navigation panel."""
from __future__ import annotations

import streamlit as st
from config import provider_status

GROUPS = {
    "WORKSPACE": [("Home Dashboard", "⌂"), ("Plan Your Trip", "✦"), ("My Trips", "▤")],
    "DISCOVER & OPTIMISE": [("Explore Destinations", "◎"), ("Smart Itinerary", "▦"), ("Route Optimisation", "⌁"), ("Budget Analysis", "◈"), ("Accommodation", "⌂"), ("Weather Intelligence", "☼"), ("Compare Trips", "⇄")],
    "INTELLIGENCE": [("AI Travel Assistant", "✧")],
    "PREFERENCES": [("Settings", "⚙")],
}


def render_sidebar() -> str:
    if "_goto" in st.session_state:
        st.session_state["nav_page"] = st.session_state.pop("_goto")
    st.session_state.setdefault("nav_page", "Home Dashboard")
    with st.sidebar:
        st.markdown(
            '<div class="orvexa-brand"><div class="orvexa-mark">O</div><div><div class="orvexa-wordmark">ORVEXA</div><div class="orvexa-tagline">TRAVEL, THOUGHTFULLY PLANNED</div></div></div>',
            unsafe_allow_html=True,
        )
        st.markdown('<div class="orvexa-sidebar-rule"></div>', unsafe_allow_html=True)
        for group, items in GROUPS.items():
            st.markdown(f'<div class="orvexa-nav-group">{group}</div>', unsafe_allow_html=True)
            for page, icon in items:
                active = st.session_state["nav_page"] == page
                if st.button(f"{icon}   {page}", key=f"nav_{page}", use_container_width=True,
                             type="primary" if active else "secondary"):
                    st.session_state["nav_page"] = page
                    st.rerun()
        st.markdown('<div class="orvexa-sidebar-rule"></div>', unsafe_allow_html=True)
        plan = st.session_state.get("current_plan")
        if plan and plan.get("trip"):
            trip = plan["trip"]
            destination = trip.get("destination", "Your destination")
            departure = trip.get("departure_date", "")
            st.markdown(
                f'<div class="orvexa-trip-context"><div class="orvexa-context-label">ACTIVE TRIP</div><strong>{destination}</strong><span>{departure}</span></div>',
                unsafe_allow_html=True,
            )
        else:
            st.caption("Your next journey starts here.")
        with st.expander("Platform services"):
            for name, ok in provider_status().items():
                st.write(("● " if ok else "○ ") + name)
        st.markdown('<div class="orvexa-sidebar-foot">ORVEXA · TRAVEL INTELLIGENCE</div>', unsafe_allow_html=True)
    return st.session_state["nav_page"]
