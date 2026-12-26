"""MODULE 6 - Budget analysis and optimisation."""
from __future__ import annotations

import streamlit as st

from agents.budget_agent import add_ai_analysis, compute_budget
from agents.route_agent import intercity_info
from components import cards, charts, plan_view
from components.session import current_plan, set_plan
from config import get_settings
from services.geocoding_service import geocode
from services.http_client import ServiceError
from utils.calculations import estimate_budget
from utils.helpers import fmt_money
from utils.validators import ACCOMMODATION_TYPES, TRANSPORT_MODES, TRAVEL_STYLES


def _trip_budget(plan: dict, sym: str) -> None:
    b = plan["budget"]
    plan_view.render_budget(plan, "bud_page")
    st.subheader("What-if: extra spending")
    c1, c2 = st.columns(2)
    extra_shop, extra_misc = c1.number_input(f"Extra shopping ({sym})", 0, 1_000_000, 0, step=500), c2.number_input(f"Extra miscellaneous ({sym})", 0, 1_000_000, 0, step=500)
    if extra_shop or extra_misc:
        total = b["total"] + extra_shop + extra_misc
        (st.error if total > b["budget"] else st.success)(f"With these extras: {fmt_money(total, sym)} vs budget {fmt_money(b['budget'], sym)} "
                                                           f"({'over' if total > b['budget'] else 'within'} by {fmt_money(abs(b['budget'] - total), sym)}).")
    st.subheader("Cost-saving recommendations")
    cards.show_badges("estimate")
    for t in b.get("savings", []):
        st.write(f"- **{t['category']}**: {t['tip']}" + (f" _(≈ {fmt_money(t['saving'], sym)})_" if t.get("saving") else ""))
    if not b.get("savings"):
        st.write("No major savings stand out.")
    st.subheader("Luxury vs budget comparison")
    st.plotly_chart(charts.style_comparison(b["style_comparison"], b["budget"]), key="bud_styles")
    low = b.get("lower_cost_alternative")
    if low:
        diff = b["total"] - low["total"]
        st.write(f"**Lower-cost alternative** (Budget style, train/bus where sensible): {fmt_money(low['total'], sym)} " +
                 (f"— saves about {fmt_money(diff, sym)}." if diff > 0 else "— your current plan is already cheaper or equal."))
    st.subheader("AI budget analysis")
    if b.get("ai_analysis"):
        cards.show_badges("ai")
        st.write(b["ai_analysis"]["summary"])
        for s in b["ai_analysis"]["where_to_save"]:
            st.write("- " + s)
        for s in b["ai_analysis"].get("risks", []):
            st.caption("Risk: " + s)
    elif st.button("Generate AI analysis"):
        errs: list[str] = []
        new = {**plan, "budget": dict(b)}
        add_ai_analysis(plan["trip"], new["budget"], errs)
        if errs or not new["budget"].get("ai_analysis"):
            st.warning(errs[0] if errs else "Configure an LLM key in Settings to enable AI analysis.")
        else:
            set_plan(new, st.session_state.get("current_trip_id"))
            st.rerun()
    st.divider()
    plan_view.save_controls(plan, "bud")


def _quick_estimator(sym: str) -> None:
    st.markdown("Estimate a trip's cost without generating a full plan.")
    with st.form("quick_budget"):
        c1, c2 = st.columns(2)
        start, dest = c1.text_input("From", "Hyderabad"), c2.text_input("To", "Goa")
        c3, c4, c5, c6 = st.columns(4)
        days, adults, children = c3.number_input("Days", 1, 30, 5), c4.number_input("Adults", 1, 40, 2), c5.number_input("Children", 0, 30, 0)
        budget = c6.number_input(f"Budget ({sym})", 0, 100_000_000, 50000, step=1000)
        c7, c8, c9 = st.columns(3)
        style, transport, acc = c7.selectbox("Style", TRAVEL_STYLES), c8.selectbox("Transport", TRANSPORT_MODES, index=4), c9.selectbox("Stay", ACCOMMODATION_TYPES)
        go = st.form_submit_button("Estimate")
    if not go:
        return
    trip = {"start_location": start, "destination": dest, "adults": adults, "children": children, "budget": budget, "travel_style": style,
            "transport": transport, "accommodation_pref": acc, "num_days": days}
    try:
        g = geocode(dest)
        ic = intercity_info(trip, {"lat": g["lat"], "lon": g["lon"]}) if g else {"available": False, "warnings": [f"Could not find '{dest}'."]}
    except ServiceError as exc:
        ic = {"available": False, "warnings": [str(exc)]}
    road, air = (ic.get("road_km"), ic.get("air_km")) if ic.get("available") else (None, None)
    res = estimate_budget(trip, road, air)
    st.session_state["quick_budget"] = {"res": res, "warn": ic.get("warnings", []), "src": ic.get("source", "")}
    data = st.session_state["quick_budget"]
    for w in data["warn"]:
        st.caption("⚠ " + w)
    cards.show_badges("estimate")
    st.metric("Estimated total", fmt_money(res["total"], sym), f"{fmt_money(res['difference'], sym)} vs budget")
    for a in res["alerts"]:
        st.warning(a["message"])
    st.plotly_chart(charts.budget_donut(res["categories"], sym), key="quick_donut")


def render() -> None:
    sym = get_settings().currency_symbol
    cards.hero("Budget analysis", "Transparent, rate-based estimates - never live prices - with alerts and savings ideas.", brand=False)
    t1, t2 = st.tabs(["My trip budget", "Quick estimator"])
    with t1:
        plan = current_plan()
        if plan:
            _trip_budget(plan, sym)
        else:
            st.info("Generate or load a trip to analyse its budget, or use the Quick estimator.")
    with t2:
        _quick_estimator(sym)
