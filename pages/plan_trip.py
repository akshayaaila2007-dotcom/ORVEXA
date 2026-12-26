"""MODULE 2 - AI Travel Planner (runs the LangGraph multi-agent workflow)."""
from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from agents.graph import AGENT_LABELS, stream_planning
from components import cards, plan_view
from components.session import current_plan, set_plan
from config import get_settings
from utils.helpers import parse_date
from utils.validators import (ACCOMMODATION_TYPES, FOOD_PREFERENCES, INTEREST_OPTIONS, TRANSPORT_MODES, TRAVEL_STYLES, describe_missing,
                              validate_trip_input)


def _defaults() -> dict:
    base = {"start_location": "", "destination": "", "departure_date": (date.today() + timedelta(days=14)).isoformat(),
            "return_date": (date.today() + timedelta(days=17)).isoformat(), "adults": 2, "children": 0, "budget": 40000, "travel_style": "Budget",
            "transport": "Mixed", "accommodation_pref": "No preference", "food_prefs": ["No preference"], "interests": [], "special_requirements": ""}
    plan = current_plan()
    if plan and st.session_state.pop("edit_current", False):
        base.update(plan["trip"])
    base.update({k: v for k, v in (st.session_state.pop("prefill", None) or {}).items() if v not in (None, "")})
    return base


def run_with_progress(form_input: dict | None = None, request: str = "") -> dict | None:
    """Run the agent graph, showing each agent as it finishes."""
    plan = None
    with st.status("ORVEXA agents are working…", expanded=True) as status:
        try:
            for node, update in stream_planning(form_input, request):
                st.write(f"✅ {AGENT_LABELS.get(node, node)}")
                if node == "response_agent":
                    plan = update.get("final_plan")
        except ImportError as exc:
            status.update(label="LangGraph is not installed", state="error")
            st.error(str(exc))
            return None
        except Exception as exc:  # noqa: BLE001 - show any unexpected agent failure to the user instead of crashing the app
            status.update(label="Planning failed", state="error")
            st.error(f"Planning failed: {exc}")
            return None
        status.update(label="Plan ready!" if plan and plan["status"] != "needs_input" else "More details needed", state="complete")
    return plan


def render() -> None:
    cards.hero("Plan your trip", "Tell ORVEXA what you want - the multi-agent workflow does the research, scheduling, routing and budgeting.")
    d = _defaults()
    sym = get_settings().currency_symbol

    with st.expander("✍️ Or just describe your trip in plain words", expanded=False):
        text = st.text_area("Your request", placeholder="Plan a 5-day family trip from Hyderabad to Goa starting 2027-01-10, budget ₹60,000, vegetarian food", key="nl_request")
        if st.button("Plan from description", key="nl_go") and text.strip():
            plan = run_with_progress(request=text)
            if plan and plan["status"] == "needs_input":
                st.warning("I need more detail: " + (describe_missing(plan["missing_fields"]) or "see below") + ". " + " ".join(plan["validation_errors"]))
                if not get_settings().has_llm:
                    st.caption("Tip: add an LLM API key in Settings for much better understanding of free text.")
            elif plan:
                set_plan(plan, None)
                st.rerun()

    with st.form("trip_form"):
        c1, c2 = st.columns(2)
        start = c1.text_input("Starting location *", d["start_location"], placeholder="Hyderabad")
        dest = c2.text_input("Destination *", d["destination"], placeholder="Goa")
        c3, c4 = st.columns(2)
        dep = c3.date_input("Departure date *", parse_date(d["departure_date"]) or date.today())
        ret = c4.date_input("Return date *", parse_date(d["return_date"]) or date.today())
        c5, c6, c7 = st.columns(3)
        adults = c5.number_input("Adults", 1, 40, int(d["adults"]))
        children = c6.number_input("Children", 0, 30, int(d["children"]))
        budget = c7.number_input(f"Total budget ({sym}) *", 1000, 100_000_000, int(d["budget"]), step=1000)
        c8, c9, c10 = st.columns(3)
        style = c8.selectbox("Travel style", TRAVEL_STYLES, index=TRAVEL_STYLES.index(d["travel_style"]) if d["travel_style"] in TRAVEL_STYLES else 0)
        transport = c9.selectbox("Preferred transport (to destination)", TRANSPORT_MODES, index=TRANSPORT_MODES.index(d["transport"]) if d["transport"] in TRANSPORT_MODES else 4)
        acc = c10.selectbox("Accommodation", ACCOMMODATION_TYPES, index=ACCOMMODATION_TYPES.index(d["accommodation_pref"]) if d["accommodation_pref"] in ACCOMMODATION_TYPES else 0)
        c11, c12 = st.columns(2)
        food = c11.multiselect("Food preferences", FOOD_PREFERENCES, default=[f for f in d["food_prefs"] if f in FOOD_PREFERENCES] or ["No preference"])
        interests = c12.multiselect("Interests & activities", INTEREST_OPTIONS, default=[i for i in d["interests"] if i in INTEREST_OPTIONS])
        special = st.text_area("Special requirements", d["special_requirements"], placeholder="e.g. wheelchair access, early check-in, avoid long walks")
        submitted = st.form_submit_button("🚀 Generate travel plan")

    if submitted:
        form = {"start_location": start, "destination": dest, "departure_date": dep.isoformat(), "return_date": ret.isoformat(), "adults": adults,
                "children": children, "budget": budget, "travel_style": style, "transport": transport, "accommodation_pref": acc,
                "food_prefs": food, "interests": interests, "special_requirements": special}
        check = validate_trip_input(form)
        if not check.ok:
            for e in check.errors:
                st.error(e)
            if check.missing:
                st.error("Please fill in: " + describe_missing(check.missing))
        else:
            for w in check.warnings:
                st.warning(w)
            plan = run_with_progress(form)
            if plan and plan["status"] != "needs_input":
                set_plan(plan, None)
                st.session_state["last_form"] = form
            elif plan:
                st.error(" ".join(plan["validation_errors"]) or "Missing: " + describe_missing(plan["missing_fields"]))

    plan = current_plan()
    if not plan:
        return
    st.divider()
    st.subheader(f"Your plan: {plan['trip']['start_location']} → {plan['trip']['destination']}")
    if plan["status"] == "partial":
        st.warning("This plan is partial - some data could not be retrieved (see notes). You can still edit and save it.")
    a, b = st.columns([1, 1])
    if a.button("🔄 Regenerate plan"):
        new = run_with_progress(plan["trip"])
        if new and new["status"] != "needs_input":
            set_plan(new, st.session_state.get("current_trip_id"))
            st.rerun()
    if b.button("✏️ Modify these details"):
        st.session_state["edit_current"] = True
        st.rerun()
    plan_view.save_controls(plan, "plan")
    tabs = st.tabs(["Overview", "Itinerary", "Routes", "Budget", "Stay", "Weather", "Data sources & checks"])
    with tabs[0]:
        plan_view.render_overview(plan)
    with tabs[1]:
        plan_view.render_itinerary(plan)
    with tabs[2]:
        plan_view.render_route(plan, "plan_route")
    with tabs[3]:
        plan_view.render_budget(plan, "plan_budget")
    with tabs[4]:
        plan_view.render_accommodation(plan, "plan_acc")
    with tabs[5]:
        plan_view.render_weather(plan, "plan_wx")
    with tabs[6]:
        plan_view.render_sources(plan)
        plan_view.render_validation(plan)
