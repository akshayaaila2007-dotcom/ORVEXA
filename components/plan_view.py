"""Reusable renderers for each section of a plan (used by Plan Your Trip and the dedicated pages)."""
from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from components import cards, charts
from config import get_settings
from services.maps_service import get_route_geometry
from utils.helpers import fmt_duration, fmt_money
from utils.map_utils import places_map, route_map


def sym() -> str:
    return get_settings().currency_symbol


@st.cache_data(ttl=3600, show_spinner=False)
def day_geometry(coords: tuple, mode: str) -> dict:
    return get_route_geometry(list(coords), mode)


def render_overview(plan: dict) -> None:
    trip, b, dest = plan["trip"], plan.get("budget") or {}, plan.get("destination") or {}
    c = st.columns(4)
    with c[0]:
        cards.stat_card("Duration", f"{b.get('days', len(plan['itinerary']))} days", f"{trip['departure_date']} → {trip['return_date']}")
    with c[1]:
        cards.stat_card("Estimated cost", fmt_money(b.get("total"), sym()), f"Budget {fmt_money(trip['budget'], sym())}")
    with c[2]:
        cards.stat_card("Per person", fmt_money(b.get("per_person"), sym()), f"{trip['travellers']} traveller(s)")
    with c[3]:
        cards.stat_card("Activities", str(sum(len(d['activities']) for d in plan['itinerary'])), "across the itinerary")
    st.write("")
    st.write(plan.get("overview", ""))
    left, right = st.columns([3, 2])
    with left:
        if dest.get("description"):
            st.markdown("**About the destination**")
            cards.show_badges("verified")
            st.write(dest["description"])
            if dest.get("wiki_url"):
                st.caption(f"Source: [Wikipedia]({dest['wiki_url']})")
        ins = dest.get("ai_insights")
        if ins:
            st.markdown("**Why it suits you**")
            cards.show_badges("ai")
            st.write(ins["why_suitable"])
            if ins.get("highlights"):
                st.write("Highlights: " + ", ".join(ins["highlights"]))
            for tip in ins.get("local_tips", []):
                st.write(f"- {tip}")
        if (plan.get("strategy") or {}).get("ai_summary"):
            st.markdown("**Planning strategy**")
            cards.show_badges("ai")
            st.write(plan["strategy"]["ai_summary"])
    with right:
        if dest.get("image_url"):
            st.markdown(f'<img src="{escape(dest["image_url"], quote=True)}" style="width:100%;border-radius:16px">', unsafe_allow_html=True)
        for a in b.get("alerts", []):
            {"error": st.error, "warning": st.warning}.get(a["level"], st.info)(a["message"])
    for w in plan.get("warnings", []):
        st.warning(w)
    if plan.get("errors"):
        with st.expander(f"Notes from external services ({len(plan['errors'])})"):
            for e in plan["errors"]:
                st.write("- " + e)


def render_itinerary(plan: dict) -> None:
    """Render each day as a polished editorial travel card with a clear timeline."""
    itinerary = plan.get("itinerary") or []
    if not itinerary:
        st.info("Your itinerary has not been generated yet.")
        return
    for day in itinerary:
        activities = day.get("activities") or []
        day_no = escape(str(day.get("day", "?")))
        theme = escape(str(day.get("theme") or "Discover the destination"))
        day_date = escape(str(day.get("date") or ""))
        total = escape(str(fmt_money(day.get("est_total", 0), sym())))
        visit = escape(str(fmt_duration(day.get("visit_minutes"))))
        moving = escape(str(fmt_duration(day.get("travel_minutes"))))
        ending = escape(str(day.get("day_end") or "—"))
        header = (f'<section class="ox-day-card"><div class="ox-day-top"><div class="ox-day-index"><span>DAY</span><strong>{day_no}</strong></div>'
                  f'<div class="ox-day-heading"><div class="ox-day-date">{day_date}</div><h3>{theme}</h3><span>{len(activities)} planned stop(s)</span></div>'
                  f'<div class="ox-day-cost"><small>DAY ESTIMATE</small><strong>{total}</strong></div></div>'
                  f'<div class="ox-day-metrics"><div><span>VISITING</span><strong>{visit}</strong></div><div><span>ON THE MOVE</span><strong>{moving}</strong></div><div><span>DAY ENDS</span><strong>{ending}</strong></div></div></section>')
        st.markdown(header, unsafe_allow_html=True)
        if day.get("ai_generated_fields"):
            cards.show_badges("ai")
        if not activities:
            notes = " ".join(str(n) for n in day.get("notes", []))
            st.markdown(f'<div class="ox-empty-day"><strong>A slower day, by design</strong><p>{escape(notes or "No researched stops were available for this day. Add your own places or retry destination research before travelling.")}</p></div>', unsafe_allow_html=True)
        for idx, a in enumerate(activities, start=1):
            name = escape(str(a.get("name") or "Suggested stop"))
            category = escape(str(a.get("category") or "Place to explore").replace("_", " ").title())
            slot = escape(str(a.get("slot") or "Visit"))
            stime, etime = escape(str(a.get("start_time") or "")), escape(str(a.get("end_time") or ""))
            duration = a.get("duration_min")
            duration_label = f"{duration} min" if duration else "Duration not supplied"
            cost = escape(str(fmt_money(a.get("est_cost_pp", 0), sym())))
            travel_min, travel_km = a.get("travel_min"), a.get("travel_km")
            travel = f"{fmt_duration(travel_min)} · {float(travel_km):.1f} km from previous" if travel_min and travel_km is not None else ("First stop" if idx == 1 else "Travel estimate unavailable")
            verified = bool(a.get("verified"))
            source = escape(str("Location data checked" if verified else a.get("source") or "Unverified suggestion"))
            hours = escape(str(a.get("opening_hours") or ""))
            time_range = f'{stime}{" – " if stime and etime else ""}{etime}'
            hours_html = f'<div class="ox-activity-hours">Opening hours: {hours}</div>' if hours else ""
            activity_html = (f'<article class="ox-activity-card"><div class="ox-activity-rail"><span>{idx:02d}</span><i></i></div>'
                f'<div class="ox-activity-main"><div class="ox-activity-meta"><span class="ox-slot-pill">{slot}</span><span>{time_range}</span></div>'
                f'<h4>{name}</h4><div class="ox-activity-tags"><span>{category}</span><span>{escape(str(duration_label))}</span><span>{cost} / person</span></div>'
                f'<div class="ox-activity-travel">↗ {escape(str(travel))}</div>{hours_html}'
                f'<div class="ox-source-note {"is-verified" if verified else "is-unverified"}">{"✓" if verified else "ⓘ"} {source}</div></div></article>')
            st.markdown(activity_html, unsafe_allow_html=True)
        if day.get("lunch_break"):
            lunch = day["lunch_break"]
            st.markdown(f'<div class="ox-meal-break">☼ <span><b>Pause & recharge</b> · Lunch {escape(str(lunch.get("start", "")))}–{escape(str(lunch.get("end", "")))}</span></div>', unsafe_allow_html=True)
        meal_lines = []
        for meal in day.get("meals", []):
            cuisine = f' · {escape(str(meal.get("cuisine")))}' if meal.get("cuisine") else ""
            meal_lines.append(f'<span><b>{escape(str(meal.get("type", "Meal")))}:</b> {escape(str(meal.get("name", "Local dining option")))}{cuisine}</span>')
        if day.get("food_ideas"):
            meal_lines.append('<span><b>Ideas to explore:</b> ' + escape(", ".join(map(str, day["food_ideas"]))) + ' <i>(AI suggestions; verify locally)</i></span>')
        if meal_lines:
            st.markdown('<div class="ox-food-panel"><b>LOCAL FLAVOURS</b>' + "".join(meal_lines) + '</div>', unsafe_allow_html=True)
        if day.get("tip"):
            st.markdown(f'<div class="ox-tip-panel"><b>ORVEXA INSIDER TIP</b><p>{escape(str(day["tip"]))}</p></div>', unsafe_allow_html=True)
        for note in day.get("notes", []):
            st.caption("Note · " + str(note))
    if plan.get("unscheduled"):
        with st.expander(f'{len(plan["unscheduled"])} additional researched places'):
            for place in plan["unscheduled"]:
                st.write("• " + str(place.get("name", place)) if isinstance(place, dict) else "• " + str(place))

def render_route(plan: dict, key: str = "route") -> None:
    routes = plan.get("routes") or {}
    days = routes.get("days", [])
    t = routes.get("totals", {})
    if not days:
        st.info("No route data yet.")
        return
    c = st.columns(4)
    with c[0]:
        cards.stat_card("Stops", str(t.get("total_stops", 0)))
    with c[1]:
        cards.stat_card("Original distance", f"{t.get('total_original_km', 0)} km")
    with c[2]:
        cards.stat_card("Optimised distance", f"{t.get('total_optimised_km', 0)} km", f"{t.get('improvement_pct', 0)}% saved")
    with c[3]:
        cards.stat_card("Travel time", fmt_duration(t.get("total_optimised_min")), f"was {fmt_duration(t.get('total_original_min'))}")
    cards.show_badges("estimate" if t.get("any_estimate") else "verified")
    ic = routes.get("intercity") or {}
    if ic.get("available"):
        st.write(f"**{ic['from']} → {ic['to']}:** about {ic['road_km']} km by road, {fmt_duration(ic['road_min'])} driving "
                 f"({ic['source']}{', ESTIMATE' if ic.get('is_estimate') else ''}); straight-line {ic['air_km']} km.")
    elif ic.get("warnings"):
        st.caption("Intercity distance unavailable: " + "; ".join(ic["warnings"]))
    for w in routes.get("warnings", []):
        st.caption("⚠ " + w)
    st.plotly_chart(charts.route_comparison(days), key=f"{key}_chart")
    choice = st.selectbox("Day to show on the map", [d["day"] for d in plan["itinerary"] if len(d["activities"]) > 0], key=f"{key}_day",
                          format_func=lambda n: f"Day {n}") if any(d["activities"] for d in plan["itinerary"]) else None
    if choice:
        day = next(d for d in plan["itinerary"] if d["day"] == choice)
        info = next((r for r in days if r["day"] == choice), None)
        stops = [{"name": a["name"], "lat": a.get("lat"), "lon": a.get("lon")} for a in day["activities"]]
        by_name = {s["name"]: s for s in stops}
        original = [by_name[n] for n in (info or {}).get("original_order", []) if n in by_name]
        geom = None
        if len([s for s in stops if s["lat"] is not None]) > 1:
            g = day_geometry(tuple((s["lat"], s["lon"]) for s in stops if s["lat"] is not None), "driving")
            geom = g["points"] if not g["is_estimate"] else None
            st.caption(f"Map route source: {g['source']}" + (" (straight lines - no road geometry available)" if g["is_estimate"] else ""))
        st_folium(route_map(stops, original, geom), height=420, key=f"{key}_map_{choice}", returned_objects=[])
        if info and info["alternatives"]:
            st.dataframe(pd.DataFrame(info["alternatives"]).rename(columns={"name": "Algorithm", "km": "Distance (km)", "min": "Time (min)"}), hide_index=True)
        st.caption("Grey dashed = original (popularity) order · teal = optimised order.")


def render_budget(plan: dict, key: str = "budget") -> None:
    b = plan.get("budget") or {}
    if not b:
        st.info("No budget data.")
        return
    cards.show_badges("estimate")
    c = st.columns(4)
    with c[0]:
        cards.stat_card("Estimated total", fmt_money(b["total"], sym()))
    with c[1]:
        cards.stat_card("Per person", fmt_money(b["per_person"], sym()), f"{fmt_money(b['per_person_per_day'], sym())}/day")
    with c[2]:
        cards.stat_card("Your budget", fmt_money(b["budget"], sym()))
    with c[3]:
        cards.stat_card("Difference", fmt_money(b["difference"], sym()), f"{b['utilisation_pct']}% used")
    for a in b.get("alerts", []):
        {"error": st.error, "warning": st.warning}.get(a["level"], st.info)(a["message"])
    l, r = st.columns(2)
    with l:
        st.plotly_chart(charts.budget_donut(b["categories"], sym()), key=f"{key}_donut")
    with r:
        st.plotly_chart(charts.budget_vs_estimate(b["total"], b["budget"], sym()), key=f"{key}_vs")
    df = pd.DataFrame({"Category": list(b["categories"]), "Amount": list(b["categories"].values()), "Share %": [b["percentages"][k] for k in b["categories"]]})
    st.dataframe(df, hide_index=True)
    with st.expander("How this estimate is calculated"):
        for a in b["assumptions"]:
            st.write("- " + a)
        st.caption(f"Distance source: {b.get('intercity_source')}{' (estimate)' if b.get('distance_is_estimate') else ''}")


def render_accommodation(plan: dict, key: str = "acc") -> None:
    acc = plan.get("accommodation") or {}
    if not acc:
        st.info("No accommodation data.")
        return
    st.warning(acc.get("disclaimer", "Availability is not confirmed."))
    lo, hi = acc["est_nightly_range"]
    st.write(f"Estimated room price for your style: **{fmt_money(lo, sym())}–{fmt_money(hi, sym())} per night**, {acc['rooms']} room(s) × {acc['nights']} night(s) ≈ "
             f"**{fmt_money(acc['est_total_range'][0], sym())}–{fmt_money(acc['est_total_range'][1], sym())}** (estimate).")
    for n in acc.get("notes", []):
        st.caption(n)
    if acc.get("verified_listings"):
        st.markdown("**Properties found on OpenStreetMap**")
        cards.show_badges("verified", "estimate")
        for s in acc["verified_listings"]:
            with st.container(border=True):
                st.markdown(f"**{s['name']}** · {s['type']}{' · ' + s['stars'] + '★' if s.get('stars') else ''}")
                st.caption(s["reason"] + f" Estimated {fmt_money(s['est_price_range'][0], sym())}–{fmt_money(s['est_price_range'][1], sym())}/night.")
                links = [f"[Search availability]({s['booking_search_url']})", f"[Map]({s['map_url']})"] + ([f"[Website]({s['website']})"] if s.get("website") else [])
                st.markdown(" · ".join(links))
    if acc.get("ai_suggestions"):
        st.markdown("**Area & property-type ideas**")
        cards.show_badges("ai")
        for s in acc["ai_suggestions"]:
            with st.container(border=True):
                st.markdown(f"**{s['name']}**")
                st.caption(s["reason"])
                st.markdown(f"[Search this area]({s['booking_search_url']})")


def render_weather(plan: dict, key: str = "wx") -> None:
    w = plan.get("weather") or {}
    if not w.get("available") and not w.get("daily"):
        st.info(w.get("note") or "Weather data is unavailable.")
        return
    cards.show_badges("verified")
    cur = w.get("current")
    if cur:
        st.write(f"**Right now:** {cur['temp']:.0f}°C (feels like {cur['feels_like']:.0f}°C), {cur['description']}, humidity {cur['humidity']}%.")
    if w.get("note"):
        st.caption(w["note"])
    if w.get("daily"):
        st.plotly_chart(charts.weather_chart(w["daily"]), key=f"{key}_chart")
        for a in w.get("advice", []):
            icon = "🟢" if a["score"] >= 70 else "🟡" if a["score"] >= 50 else "🔴"
            st.markdown(f"{icon} **Day {a['day']} ({a['date']})** — {a['condition']}, {a['temp_range'][0]}–{a['temp_range'][1]}°C, suitability {a['score']}/100 ({a['label']}). {a['advice']}")
            if a["indoor_alternatives"]:
                st.caption("Indoor alternatives from your researched list: " + ", ".join(a["indoor_alternatives"]))
    for al in w.get("alerts", []):
        st.warning(f"{al['date']}: {al['type']} ({al['detail']})")
    if w.get("alerts"):
        st.caption(w.get("alerts_note", ""))


def render_sources(plan: dict) -> None:
    ds = plan.get("data_sources") or {}
    for title, kind, items in (("Verified external data", "verified", ds.get("verified", [])), ("Estimates", "estimate", ds.get("estimated", [])),
                               ("AI-generated (unverified)", "ai", ds.get("ai_generated", []))):
        if items:
            st.markdown(f"**{title}**")
            cards.show_badges(kind)
            for i in items:
                st.write("- " + i)


def render_validation(plan: dict) -> None:
    v = plan.get("validation") or {}
    if not v:
        return
    (st.success if v.get("passed") else st.error)(f"Validation {'passed' if v.get('passed') else 'found errors'} — {v.get('checks_run', 0)} checks run.")
    for i in v.get("issues", []):
        {"error": st.error, "warning": st.warning}.get(i["severity"], st.info)(i["message"])
    with st.expander("Agent trace (what each agent did)"):
        for t in plan.get("trace", []):
            st.write(f"**{t['agent']}** — {t['message']}")


def render_places_map(places: list[dict], key: str, centre=None) -> None:
    st_folium(places_map(places, centre), height=380, key=key, returned_objects=[])


def save_controls(plan: dict, key: str = "save") -> None:
    """Save/update trip + PDF download."""
    from components.session import get_repo, set_plan
    from database.db import DatabaseError
    from utils.pdf_generator import build_trip_pdf
    repo, trip_id = get_repo(), st.session_state.get("current_trip_id")
    c1, c2, c3 = st.columns([2, 2, 2])
    with c1:
        label = "💾 Update saved trip" if trip_id else "💾 Save trip"
        if st.button(label, key=f"{key}_save"):
            try:
                tid = trip_id or repo.create_trip(plan["trip"], status="Planned")
                repo.save_plan(tid, plan)
                set_plan(plan, tid)
                st.success(f"Trip saved (#{tid}). Find it under My Trips.")
            except (ValueError, DatabaseError) as exc:
                st.error(f"Could not save: {exc}")
    with c2:
        try:
            st.download_button("📄 Download PDF report", build_trip_pdf(plan), file_name=f"ORVEXA_{plan['trip']['destination'].replace(' ', '_')}.pdf",
                               mime="application/pdf", key=f"{key}_pdf")
        except (ValueError, KeyError) as exc:
            st.error(f"PDF unavailable: {exc}")
    with c3:
        st.caption(f"Saved as trip #{trip_id}" if trip_id else "Not saved yet")
