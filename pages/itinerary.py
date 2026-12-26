"""MODULE 4 - Smart Itinerary Generator (view + edit + regenerate days)."""
from __future__ import annotations

import streamlit as st

from agents import plan_ops
from agents.itinerary_agent import regenerate_day
from components import cards, plan_view
from components.session import require_plan, set_plan
from services.http_client import ServiceError


def _apply(fn, *args, ok: str, **kw) -> None:
    try:
        new = fn(*args, **kw)
    except (ValueError, ServiceError) as exc:
        st.error(str(exc))
        return
    set_plan(new, st.session_state.get("current_trip_id"))
    st.session_state["flash"] = ok
    st.rerun()


def render() -> None:
    cards.hero("Smart itinerary", "A day-by-day plan grouped by location. Edit it, regenerate a single day, or add your own stops.", brand=False)
    if st.session_state.get("flash"):
        st.success(st.session_state.pop("flash"))
    plan = require_plan("the itinerary")
    if not plan:
        return
    plan_view.render_itinerary(plan)
    days = [d["day"] for d in plan["itinerary"]]
    st.subheader("Edit your itinerary")
    t1, t2, t3, t4 = st.tabs(["Regenerate a day", "Change an activity", "Add a place", "Move / remove"])
    with t1:
        day = st.selectbox("Day", days, key="regen_day", format_func=lambda n: f"Day {n}")
        prefer = st.multiselect("Prefer these kinds of places (optional)", ["beach", "historic", "museum", "temple / worship", "park / garden", "viewpoint", "nature", "zoo", "theme_park"], key="regen_pref")
        if st.button("🔄 Regenerate this day"):
            _apply(lambda p, d: plan_ops.refresh_plan(regenerate_day(p, d, prefer_categories=prefer), optimise=False), plan, day, ok=f"Day {day} regenerated.")
    with t2:
        day2 = st.selectbox("Day", days, key="edit_day", format_func=lambda n: f"Day {n}")
        acts = next(d for d in plan["itinerary"] if d["day"] == day2)["activities"]
        if acts:
            act = st.selectbox("Activity", acts, format_func=lambda a: a["name"], key="edit_act")
            dur = st.number_input("Visit duration (minutes)", 10, 600, int(act["duration_min"]), step=15, key=f"dur_{day2}_{act['name']}")
            cost = st.number_input("Estimated cost per person", 0, 100000, int(act.get("est_cost_pp", 0)), step=50, key=f"cost_{day2}_{act['name']}")
            if st.button("Apply changes"):
                _apply(plan_ops.update_activity, plan, day2, act["name"], dur, float(cost), ok="Activity updated.")
        else:
            st.info("This day has no activities.")
    with t3:
        day3 = st.selectbox("Add to day", days, key="add_day", format_func=lambda n: f"Day {n}")
        alts = plan_ops.alternative_attractions(plan, day3, limit=10)
        if alts:
            pick = st.selectbox("From researched attractions (nearest first)", alts, format_func=lambda a: f"{a['name']} ({a['category']})", key="add_pool")
            if st.button("Add attraction"):
                _apply(plan_ops.add_attraction_from_pool, plan, day3, pick["name"], ok=f"Added {pick['name']}.")
        st.markdown("**Or add any place**")
        place = st.text_input("Place name", key="custom_place")
        c1, c2 = st.columns(2)
        dur_c, cost_c = c1.number_input("Duration (min)", 10, 600, 90, step=15, key="c_dur"), c2.number_input("Cost per person", 0, 100000, 0, step=50, key="c_cost")
        if st.button("Add custom place"):
            _apply(plan_ops.add_custom_activity, plan, day3, place, dur_c, float(cost_c), ok=f"Added {place}.")
    with t4:
        src = st.selectbox("From day", days, key="mv_src", format_func=lambda n: f"Day {n}")
        src_acts = next(d for d in plan["itinerary"] if d["day"] == src)["activities"]
        if src_acts:
            name = st.selectbox("Activity", [a["name"] for a in src_acts], key="mv_act")
            dst = st.selectbox("Move to day", [d for d in days if d != src], key="mv_dst", format_func=lambda n: f"Day {n}") if len(days) > 1 else None
            c1, c2 = st.columns(2)
            if dst and c1.button("Move activity"):
                _apply(plan_ops.move_activity, plan, name, src, dst, ok=f"Moved {name} to day {dst}.")
            if c2.button("Remove activity"):
                _apply(plan_ops.remove_activity, plan, src, name, ok=f"Removed {name}.")
        else:
            st.info("Nothing to move on this day.")
    st.divider()
    plan_view.save_controls(plan, "itin")
