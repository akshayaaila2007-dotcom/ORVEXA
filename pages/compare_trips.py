"""MODULE 9 - Trip comparison engine."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from components import cards, charts
from components.session import get_repo
from config import get_settings
from database.db import DatabaseError
from services.http_client import ServiceError
from services.llm_service import get_llm
from utils.comparison import build_comparison, explain_differences, to_markdown_report


def render() -> None:
    sym = get_settings().currency_symbol
    cards.hero("Compare trips", "Put two to four saved plans side by side - costs, distance, attractions and convenience.", brand=False)
    repo = get_repo()
    try:
        saved = [t for t in repo.list_trips() if t["has_plan"]]
    except DatabaseError as exc:
        st.error(str(exc))
        return
    if len(saved) < 2:
        st.info("You need at least two saved trips with plans. Generate plans in **Plan Your Trip** and save them first.")
        return
    chosen = st.multiselect("Trips to compare", saved, default=saved[:2], max_selections=4, format_func=lambda t: f"#{t['id']} {t['title']}")
    if len(chosen) < 2:
        st.warning("Select at least two trips.")
        return
    plans = []
    for t in chosen:
        try:
            plan = repo.load_plan(t["id"])
        except DatabaseError as exc:
            st.error(str(exc))
            return
        if plan:
            plans.append((f"#{t['id']} {t['destination']}", plan))
    rows = build_comparison(plans)
    df = pd.DataFrame(rows).set_index("Trip")
    cards.show_badges("estimate")
    st.dataframe(df.T)
    flat = pd.DataFrame(rows)
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(charts.trip_comparison(flat, "Total estimate", "Total estimated cost"), key="cmp_total")
        st.plotly_chart(charts.trip_comparison(flat, "Attractions", "Planned attractions"), key="cmp_attr")
    with c2:
        long = flat.melt(id_vars="Trip", value_vars=["Transportation", "Accommodation", "Activities", "Food"], var_name="Category", value_name="Amount")
        st.plotly_chart(charts.stacked_categories(long), key="cmp_stack")
        st.plotly_chart(charts.trip_comparison(flat, "Convenience (0-100)", "Convenience score (heuristic)"), key="cmp_conv")
    explanation = explain_differences(rows, sym)
    st.subheader("What differs")
    for e in explanation:
        st.markdown("- " + e)
    ai_text = st.session_state.get("cmp_ai")
    llm = get_llm()
    if llm.enrichment_enabled() and st.button("🤖 Ask AI to explain"):
        try:
            ai_text = llm.complete("You are a travel advisor. In 5 sentences explain the key differences between these trips and which suits which traveller, "
                                   "using ONLY the numbers given. Do not invent prices.", flat.to_string(index=False), max_tokens=500)
            st.session_state["cmp_ai"] = ai_text
        except ServiceError as exc:
            st.error(str(exc))
    if ai_text:
        cards.show_badges("ai")
        st.write(ai_text)
    report = to_markdown_report(rows, explanation, ai_text)
    d1, d2 = st.columns(2)
    d1.download_button("⬇ Comparison report (Markdown)", report, file_name="orvexa_comparison.md", mime="text/markdown")
    d2.download_button("⬇ Comparison table (CSV)", flat.to_csv(index=False), file_name="orvexa_comparison.csv", mime="text/csv")
