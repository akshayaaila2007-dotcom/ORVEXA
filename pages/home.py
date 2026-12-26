"""Single-page ORVEXA homepage and AI trip planner."""
from __future__ import annotations

from datetime import date, timedelta
from urllib.parse import quote_plus

import streamlit as st

from agents.graph import AGENT_LABELS, stream_planning
from components import plan_view
from components.session import current_plan, set_plan, destination_snapshot
from config import get_settings
from services import destination_catalog
from utils.pdf_generator import build_trip_pdf
from utils.validators import (
    FOOD_PREFERENCES,
    INTEREST_OPTIONS,
    TRANSPORT_MODES,
    TRAVEL_STYLES,
    ACCOMMODATION_TYPES,
    validate_trip_input,
    describe_missing,
)

FEATURED = ["Tirupati", "Hyderabad", "Hampi", "Goa", "Kashmir", "Jaipur"]


def _hero() -> None:
    st.markdown(
        """
        <section class="orvexa-hero">
          <div class="hero-top">
            <div class="brand-mark">✧ ORVEXA <span>✈</span></div>
            <div class="hero-nav"><a href="#home">Home</a><a href="#planner">Plan Trip</a><a href="#about">About</a></div>
          </div>
          <div class="hero-copy">
            <div class="eyebrow">YOUR PERSONAL AI TRAVEL COMPANION</div>
            <h1>Your Journey. Your Story.<br><em>Our Intelligence.</em></h1>
            <p>Discover destinations, explore routes and create a journey worth remembering.</p>
            <a class="hero-cta" href="#planner">Plan your next journey&nbsp; →</a>
          </div>
          <div class="hero-foot"><span>✦ AI-powered itineraries</span><span>✦ Destination discovery</span><span>✦ Routes & travel insights</span><span>✦ Downloadable PDF</span></div>
        </section>
        """,
        unsafe_allow_html=True,
    )


def _featured_destinations() -> None:
    st.markdown('<div class="section-kicker">FIND YOUR NEXT ESCAPE</div><h2 class="section-title">Explore inspiring destinations</h2>', unsafe_allow_html=True)
    cols = st.columns(3)
    for i, name in enumerate(FEATURED):
        with cols[i % 3]:
            snap = destination_snapshot(name)
            if snap and snap.get("image_url"):
                st.image(snap["image_url"], use_container_width=True)
            else:
                st.markdown(f'<div class="destination-fallback"><span>✧</span><b>{name}</b><small>Discover this destination</small></div>', unsafe_allow_html=True)
            st.markdown(f'<div class="destination-caption"><b>{name}</b><span>Explore destination ↗</span></div>', unsafe_allow_html=True)


def _run_plan(form: dict) -> dict | None:
    result = None
    with st.status("ORVEXA is building your journey…", expanded=True) as status:
        try:
            for node, update in stream_planning(form, ""):
                st.write(f"✓ {AGENT_LABELS.get(node, node.replace('_', ' ').title())}")
                if node == "response_agent":
                    result = update.get("final_plan")
        except Exception as exc:  # show provider errors without taking down the app
            status.update(label="We couldn't complete this plan", state="error")
            st.error(f"Trip planning encountered a problem: {exc}")
            return None
        status.update(label="Your trip plan is ready" if result and result.get("status") != "needs_input" else "A little more information is needed", state="complete")
    return result


def _planner() -> None:
    st.markdown('<div id="planner"></div><div class="section-kicker">START EXPLORING</div><h2 class="section-title">Plan your next journey</h2><p class="section-subtitle">A few details are all ORVEXA needs to shape your trip, day by day.</p>', unsafe_allow_html=True)
    settings = get_settings()
    with st.form("orvexa_trip_builder", clear_on_submit=False):
        st.markdown("#### Your journey")
        c1, c2 = st.columns(2)
        origin = c1.text_input("Starting location", placeholder="e.g. Hyderabad")
        destination = c2.text_input("Destination", placeholder="e.g. Tirupati")
        c3, c4, c5 = st.columns([1.2, 1, 1])
        departure = c3.date_input("Departure date", value=date.today() + timedelta(days=14), min_value=date.today())
        days = c4.number_input("Trip duration (days)", min_value=1, max_value=30, value=3, step=1)
        travellers = c5.number_input("Travellers", min_value=1, max_value=40, value=2, step=1)
        c6, c7, c8 = st.columns(3)
        transport = c6.selectbox("Preferred transport", TRANSPORT_MODES, index=TRANSPORT_MODES.index("Bus") if "Bus" in TRANSPORT_MODES else 0)
        style = c7.selectbox("Travel style", TRAVEL_STYLES, index=0)
        budget = c8.number_input(f"Total trip budget ({settings.currency_symbol})", min_value=1000, max_value=10000000, value=30000, step=1000)
        with st.expander("Personalise your trip (optional)"):
            c9, c10 = st.columns(2)
            accommodation = c9.selectbox("Stay preference", ACCOMMODATION_TYPES)
            food = c10.multiselect("Food preferences", FOOD_PREFERENCES, default=["No preference"] if "No preference" in FOOD_PREFERENCES else [])
            interests = st.multiselect("What would you like to explore?", INTEREST_OPTIONS)
            special = st.text_area("Anything else ORVEXA should know?", placeholder="Family-friendly places, relaxed pace, accessibility needs…")
        submitted = st.form_submit_button("✦ Generate my travel plan", use_container_width=True)

    if submitted:
        form = {
            "start_location": origin.strip(), "destination": destination.strip(),
            "departure_date": departure.isoformat(),
            "return_date": (departure + timedelta(days=int(days) - 1)).isoformat(),
            "adults": int(travellers), "children": 0, "budget": int(budget),
            "travel_style": style, "transport": transport,
            "accommodation_pref": accommodation, "food_prefs": food or ["No preference"],
            "interests": interests, "special_requirements": special,
        }
        check = validate_trip_input(form)
        if not check.ok:
            for error in check.errors:
                st.error(error)
            if check.missing:
                st.warning("Please provide: " + describe_missing(check.missing))
        else:
            for warning in check.warnings:
                st.warning(warning)
            plan = _run_plan(form)
            if plan and plan.get("status") != "needs_input":
                set_plan(plan, None)
                st.session_state["orvexa_last_form"] = form
                st.rerun()
            elif plan:
                st.warning("ORVEXA needs a little more information: " + " ".join(plan.get("validation_errors", [])))


def _transport_panel(plan: dict) -> None:
    trip = plan.get("trip", {})
    mode = trip.get("transport", "Mixed")
    route = plan.get("routes", {}).get("intercity", {})
    st.markdown("#### Getting there")
    if route.get("available"):
        st.write(f"**{route.get('from', trip.get('start_location'))} → {route.get('to', trip.get('destination'))}**")
        st.write(f"Approx. {route.get('road_km', '—')} km by road · {route.get('road_min', 0) // 60}h {route.get('road_min', 0) % 60:02d}m")
        st.caption(f"Route source: {route.get('source', 'routing service')}{' · estimated' if route.get('is_estimate') else ''}")
    else:
        st.info("A verified route distance is not available for this journey yet.")
    if mode == "Bus":
        q = quote_plus(f"{trip.get('start_location', '')} to {trip.get('destination', '')} bus tickets")
        st.markdown(f"[Check bus services and live fares ↗](https://www.google.com/search?q={q})")
        st.caption("Live bus inventory and fares are not supplied by the current ORVEXA API setup. Confirm schedules and prices with the operator before booking.")
    elif mode == "Train":
        st.markdown("[Check train schedules and availability on IRCTC ↗](https://www.irctc.co.in/)")
    elif mode == "Flight":
        st.markdown("[Compare flight options ↗](https://www.google.com/travel/flights)")
    else:
        st.caption(f"Selected travel preference: {mode}. Confirm current service availability before departure.")


def _render_result() -> None:
    plan = current_plan()
    if not plan:
        return
    trip = plan.get("trip", {})
    st.markdown('<div class="result-heading"><div><div class="section-kicker">YOUR JOURNEY IS READY</div><h2 class="section-title">Your trip, thoughtfully planned.</h2></div></div>', unsafe_allow_html=True)
    st.markdown(f"### {trip.get('start_location', 'Start')}  →  {trip.get('destination', 'Destination')}")
    if plan.get("status") == "partial":
        st.warning("This is a partial plan because one or more live data services were unavailable. Review the source notes before relying on estimates.")
    pdf = build_trip_pdf(plan)
    filename = f"ORVEXA_{str(trip.get('destination', 'Trip')).replace(' ', '_')}_Itinerary.pdf"
    st.download_button("⬇ Download complete trip PDF", data=pdf, file_name=filename, mime="application/pdf", type="primary", use_container_width=True)
    tabs = st.tabs(["Overview", "Day-wise itinerary", "Route & transport", "Budget & weather", "Sources & checks"])
    with tabs[0]:
        plan_view.render_overview(plan)
        dest = plan.get("destination") or {}
        image_url = dest.get("image_url")
        if image_url:
            st.image(image_url, caption=f"Destination inspiration · {trip.get('destination')}", use_container_width=True)
    with tabs[1]:
        plan_view.render_itinerary(plan)
    with tabs[2]:
        plan_view.render_route(plan, "homepage_route")
        _transport_panel(plan)
    with tabs[3]:
        left, right = st.columns(2)
        with left:
            plan_view.render_budget(plan, "homepage_budget")
        with right:
            plan_view.render_weather(plan, "homepage_weather")
    with tabs[4]:
        plan_view.render_sources(plan)
        plan_view.render_validation(plan)
    st.download_button("⬇ Download PDF again", data=pdf, file_name=filename, mime="application/pdf", use_container_width=True)
    if st.button("＋ Plan another journey", use_container_width=True):
        set_plan(None, None)
        st.rerun()


def render() -> None:
    _hero()
    _featured_destinations()
    _planner()
    _render_result()
    st.markdown('<div id="about"></div><section class="about-panel"><div class="section-kicker">ABOUT ORVEXA</div><h2>Travel planning, made clearer.</h2><p>ORVEXA brings destination research, day-wise itinerary building, route insights, weather context and budget estimates into one simple experience. Generate a plan, review the details and take your itinerary with you as a PDF.</p><div class="about-points"><span>✦ Thoughtful day-wise plans</span><span>✦ Route-aware suggestions</span><span>✦ Clear estimates and source notes</span><span>✦ PDF you can save or print</span></div></section><footer class="orvexa-footer"><b>✧ ORVEXA</b><span>Discover More. Explore Further. Travel Smarter.</span><small>Travel information and estimates should be independently confirmed before booking.</small></footer>', unsafe_allow_html=True)
