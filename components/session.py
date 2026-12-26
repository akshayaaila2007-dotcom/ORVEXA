"""Streamlit session helpers: repository, current plan and plan loading."""
from __future__ import annotations

import streamlit as st

from database.db import DatabaseError
from database.repository import TripRepository
from services.http_client import ServiceError
from services.places_service import wikipedia_lookup


@st.cache_resource
def get_repo() -> TripRepository:
    return TripRepository()


@st.cache_data(ttl=86400, show_spinner=False)
def _snapshot(name: str) -> dict | None:
    return wikipedia_lookup(name)  # exceptions are NOT cached, so a transient failure is retried later


def destination_snapshot(name: str) -> dict | None:
    """Wikipedia summary + image for a destination card.  Returns None offline (and stops retrying this session)."""
    if st.session_state.get("_offline_images"):
        return None
    try:
        return _snapshot(name)
    except ServiceError:
        st.session_state["_offline_images"] = True
        return None


def current_plan() -> dict | None:
    plan = st.session_state.get("current_plan")
    return plan if plan and plan.get("status") != "needs_input" else None


def set_plan(plan: dict | None, trip_id: int | None = None) -> None:
    st.session_state["current_plan"] = plan
    st.session_state["current_trip_id"] = trip_id


def goto(page: str) -> None:
    st.session_state["_goto"] = page
    st.rerun()


def require_plan(action: str = "this page") -> dict | None:
    """Return the current plan, or show a loader for saved trips / a link to the planner."""
    plan = current_plan()
    if plan:
        return plan
    st.info(f"No trip is loaded yet. Generate one in **Plan Your Trip**, or load a saved trip to use {action}.")
    try:
        saved = [t for t in get_repo().list_trips() if t["has_plan"]]
    except DatabaseError as exc:
        st.error(str(exc))
        return None
    if saved:
        choice = st.selectbox("Load a saved trip", saved, format_func=lambda t: f"#{t['id']} {t['title']} ({t['departure_date']})", key=f"load_{action}")
        if st.button("Load trip", key=f"loadbtn_{action}"):
            set_plan(get_repo().load_plan(choice["id"]), choice["id"])
            st.rerun()
    if st.button("Go to Plan Your Trip", key=f"gotoplan_{action}"):
        goto("Plan Your Trip")
    return None
