"""MODULE 11 - My trips & travel history."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from components import cards
from components.session import get_repo, goto, set_plan
from config import get_settings
from database.db import DatabaseError
from utils.helpers import fmt_money, parse_date
from utils.pdf_generator import build_trip_pdf
from utils.validators import ACCOMMODATION_TYPES, TRANSPORT_MODES, TRAVEL_STYLES, TRIP_STATUSES


def _edit_form(repo, trip: dict) -> None:
    with st.form(f"edit_{trip['id']}"):
        title = st.text_input("Title", trip["title"])
        c1, c2 = st.columns(2)
        start, dest = c1.text_input("From", trip["start_location"]), c2.text_input("To", trip["destination"])
        c3, c4 = st.columns(2)
        dep, ret = c3.date_input("Departure", parse_date(trip["departure_date"])), c4.date_input("Return", parse_date(trip["return_date"]))
        c5, c6, c7 = st.columns(3)
        adults, children, budget = c5.number_input("Adults", 1, 40, trip["adults"]), c6.number_input("Children", 0, 30, trip["children"]), c7.number_input("Budget", 0, 100_000_000, int(trip["budget"]), step=1000)
        c8, c9, c10 = st.columns(3)
        style = c8.selectbox("Style", TRAVEL_STYLES, index=TRAVEL_STYLES.index(trip["travel_style"]) if trip["travel_style"] in TRAVEL_STYLES else 0)
        transport = c9.selectbox("Transport", TRANSPORT_MODES, index=TRANSPORT_MODES.index(trip["transport"]) if trip["transport"] in TRANSPORT_MODES else 4)
        acc = c10.selectbox("Stay", ACCOMMODATION_TYPES, index=ACCOMMODATION_TYPES.index(trip["accommodation_pref"]) if trip["accommodation_pref"] in ACCOMMODATION_TYPES else 0)
        notes = st.text_area("Special requirements", trip["special_requirements"])
        if st.form_submit_button("Save changes"):
            try:
                repo.update_trip(trip["id"], {"title": title, "start_location": start, "destination": dest, "departure_date": dep.isoformat(), "return_date": ret.isoformat(),
                                              "adults": adults, "children": children, "budget": budget, "travel_style": style, "transport": transport,
                                              "accommodation_pref": acc, "special_requirements": notes})
                st.success("Trip details updated. Re-generate the plan if dates or destination changed.")
                st.rerun()
            except (ValueError, DatabaseError) as exc:
                st.error(str(exc))


def render() -> None:
    sym, repo = get_settings().currency_symbol, get_repo()
    cards.hero("My trips", "Your saved trips, plans and recommendations - stored locally in SQLite, so they survive restarts.", brand=False)
    tab1, tab2 = st.tabs(["Trips", "Saved destinations"])
    with tab1:
        c1, c2 = st.columns([1, 2])
        status = c1.selectbox("Status", ["All", *TRIP_STATUSES])
        search = c2.text_input("Search", placeholder="destination or title")
        try:
            trips = repo.list_trips(status, search or None)
        except DatabaseError as exc:
            st.error(str(exc))
            return
        if not trips:
            st.info("No trips found. Create one in **Plan Your Trip** and press Save.")
        for t in trips:
            with st.expander(f"#{t['id']} · {t['title']} · {t['status']} · {t['departure_date']} → {t['return_date']}"):
                st.write(f"**{t['start_location']} → {t['destination']}** · {t['num_travellers']} traveller(s) · budget {fmt_money(t['budget'], sym)} · {t['travel_style']}")
                c = st.columns(5)
                if c[0].button("Open plan", key=f"open_{t['id']}", disabled=not t["has_plan"]):
                    set_plan(repo.load_plan(t["id"]), t["id"])
                    goto("Smart Itinerary")
                new_status = c[1].selectbox("Status", TRIP_STATUSES, index=TRIP_STATUSES.index(t["status"]), key=f"st_{t['id']}", label_visibility="collapsed")
                if new_status != t["status"]:
                    repo.update_status(t["id"], new_status)
                    st.rerun()
                full = repo.get_trip(t["id"])
                export = {"trip": full, "plan": repo.load_plan(t["id"])}
                c[2].download_button("JSON", json.dumps(export, indent=2, default=str), file_name=f"orvexa_trip_{t['id']}.json", key=f"js_{t['id']}")
                rows = repo.get_itinerary_rows(t["id"])
                if rows:
                    c[3].download_button("CSV", pd.DataFrame(rows).to_csv(index=False), file_name=f"orvexa_trip_{t['id']}.csv", key=f"csv_{t['id']}")
                if t["has_plan"]:
                    try:
                        c[4].download_button("PDF", build_trip_pdf(repo.load_plan(t["id"]), t["title"]), file_name=f"orvexa_trip_{t['id']}.pdf", mime="application/pdf", key=f"pdf_{t['id']}")
                    except (ValueError, KeyError, DatabaseError) as exc:
                        c[4].caption(f"PDF unavailable: {exc}")
                with st.expander("Edit details"):
                    _edit_form(repo, full)
                if st.checkbox("I want to delete this trip", key=f"delchk_{t['id']}") and st.button("🗑 Delete permanently", key=f"del_{t['id']}"):
                    repo.delete_trip(t["id"])
                    if st.session_state.get("current_trip_id") == t["id"]:
                        set_plan(None, None)
                    st.rerun()
    with tab2:
        try:
            dests = repo.list_saved_destinations()
        except DatabaseError as exc:
            st.error(str(exc))
            return
        if not dests:
            st.info("Save destinations from **Explore Destinations** to see them here.")
        for d in dests:
            a, b, c = st.columns([5, 1, 1])
            a.markdown(f"**{d['name']}** — {(d['description'] or '')[:140]}")
            if b.button("Plan", key=f"sd_plan_{d['id']}"):
                st.session_state["prefill"] = {"destination": d["name"]}
                goto("Plan Your Trip")
            if c.button("Remove", key=f"sd_del_{d['id']}"):
                repo.delete_destination(d["id"])
                st.rerun()
