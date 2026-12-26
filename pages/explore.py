"""MODULE 3 - AI Destination Discovery."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from agents.destination_agent import research_destination
from components import cards, plan_view
from components.session import destination_snapshot, get_repo, goto
from config import get_settings
from services import destination_catalog
from services.geocoding_service import geocode
from services.http_client import ServiceError
from services.llm_service import get_llm
from utils.helpers import fmt_money
from utils.validators import INTEREST_OPTIONS


def _ai_ideas(interests, per_day, days, sym) -> list[dict]:
    llm = get_llm()
    data = llm.complete_json("You are a destination expert. Suggest 5 real destinations. Return JSON {\"ideas\": [{\"name\": str, \"why\": str}]}. Do not invent prices.",
                             f"Interests: {interests or 'any'}. Trip length: {days} days. Budget about {sym}{per_day:,.0f} per person per day. Prefer destinations in India unless stated.",
                             required_keys=["ideas"])
    ideas = []
    for i in data["ideas"][:5]:
        if isinstance(i, dict) and i.get("name"):
            geo = geocode(str(i["name"]))  # verify it exists
            ideas.append({"name": str(i["name"]), "why": str(i.get("why", "")), "verified": bool(geo), "geo": geo})
    return ideas


def render() -> None:
    sym = get_settings().currency_symbol
    cards.hero("Explore destinations", "Filter ideas by budget, days and interests - verified facts and AI suggestions are always labelled.")
    c1, c2, c3, c4 = st.columns(4)
    interests = c1.multiselect("Interests", INTEREST_OPTIONS)
    days = c2.number_input("Days available", 1, 30, 4)
    budget = c3.number_input(f"Total budget ({sym})", 0, 10_000_000, 40000, step=5000)
    people = c4.number_input("Travellers", 1, 40, 2)
    family = st.checkbox("Family friendly only")
    per_day = budget / people / days if budget else None
    results = destination_catalog.filter_catalog(interests, per_day, days, family)

    st.subheader(f"Curated matches ({len(results)})")
    cards.show_badges("info")
    st.caption(destination_catalog.SOURCE_LABEL + f" · filter ≈ {fmt_money(per_day, sym)} per person per day" if per_day else destination_catalog.SOURCE_LABEL)
    if not results:
        st.info("Nothing matches - try more days, a higher budget or fewer interests.")
    for row in range(0, min(len(results), 9), 3):
        for col, d in zip(st.columns(3), results[row:row + 3]):
            with col:
                snap = destination_snapshot(d["query"].split(",")[0])
                cards.destination_card(d["name"], (snap or {}).get("extract") or ", ".join(d["highlights"]), (snap or {}).get("image_url", ""), d["categories"])
                why = f"Matches: {', '.join(d['matched_interests'])}. " if d.get("matched_interests") else ""
                st.caption(f"{why}{d['days'][0]}–{d['days'][1]} days ideal · ~{fmt_money(d['budget_pp_day'], sym)}/person/day · best {d['best_season']}")
                b1, b2, b3 = st.columns(3)
                if b1.button("Research", key=f"res_{d['name']}"):
                    st.session_state["explore_target"] = d["name"]
                if b2.button("Plan", key=f"plan_{d['name']}"):
                    st.session_state["prefill"] = {"destination": d["name"]}
                    goto("Plan Your Trip")
                if b3.button("Save", key=f"save_{d['name']}"):
                    get_repo().save_destination({"name": d["name"], "description": (snap or {}).get("extract", ""), "image_url": (snap or {}).get("image_url", ""), "source": destination_catalog.SOURCE_LABEL})
                    st.toast(f"Saved {d['name']}")

    st.subheader("🤖 Ask AI for more ideas")
    if not get_llm().enrichment_enabled():
        st.caption("Add an LLM API key in Settings to enable AI destination ideas.")
    elif st.button("Suggest destinations with AI"):
        try:
            st.session_state["ai_ideas"] = _ai_ideas(interests, per_day or 0, days, sym)
        except ServiceError as exc:
            st.error(str(exc))
    for idea in st.session_state.get("ai_ideas", []):
        cards.show_badges("ai")
        st.markdown(f"**{idea['name']}** {'✅ found on map' if idea['verified'] else '⚠ could not be verified on the map'} — {idea['why']}")
        if st.button("Research", key=f"ai_{idea['name']}"):
            st.session_state["explore_target"] = idea["name"]

    target = st.session_state.get("explore_target")
    if target:
        st.divider()
        st.subheader(f"Destination research: {target}")
        with st.spinner("Researching…"):
            info, errors = research_destination(target, int(days), interests, "Cultural", use_llm=True)
        for e in errors:
            st.caption("⚠ " + e)
        if info["verified"]:
            a, b = st.columns([3, 2])
            with a:
                cards.show_badges("verified")
                st.write(info["description"] or "No Wikipedia description found.")
                if info.get("ai_insights"):
                    cards.show_badges("ai")
                    st.write(info["ai_insights"]["why_suitable"])
                    st.write("Highlights: " + ", ".join(info["ai_insights"]["highlights"]))
            with b:
                if info["image_url"]:
                    st.markdown(f'<img src="{info["image_url"]}" style="width:100%;border-radius:16px">', unsafe_allow_html=True)
            st.markdown(f"**Popular attractions** ({len(info['attractions'])} found on OpenStreetMap)")
            if info["attractions"]:
                plan_view.render_places_map(info["attractions"][:30], f"explore_map_{target}", (info["lat"], info["lon"]))
                st.dataframe(pd.DataFrame(info["attractions"][:15])[["name", "category", "opening_hours", "source"]], hide_index=True)
                st.caption("Suggested activities are based on these categories; opening hours are crowd-sourced and may be incomplete.")

    st.subheader("⚖️ Compare alternatives")
    names = st.multiselect("Pick 2-3 curated destinations", [d["name"] for d in destination_catalog.load_catalog()], max_selections=3)
    if len(names) >= 2:
        rows = [destination_catalog.find(n) for n in names]
        df = pd.DataFrame({r["name"]: {"Best for": ", ".join(r["categories"]), "Ideal days": f"{r['days'][0]}–{r['days'][1]}", "Budget/person/day (est.)": fmt_money(r["budget_pp_day"], sym),
                                       "Best season": r["best_season"], "Family friendly": "Yes" if r["family_friendly"] else "Less suited", "Highlights": ", ".join(r["highlights"])} for r in rows})
        st.dataframe(df)
        fit = [f"**{r['name']}**: " + ("fits" if per_day and r["budget_pp_day"] <= per_day else "above" if per_day else "n/a") + " your per-day budget" for r in rows]
        st.write(" · ".join(fit))
