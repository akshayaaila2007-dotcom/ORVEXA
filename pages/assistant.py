"""MODULE 10 - ORVEXA AI Travel Assistant (second LangGraph routes each message to a specialist agent)."""
from __future__ import annotations

import streamlit as st

from agents.assistant_graph import run_assistant
from components import cards
from components.session import current_plan, set_plan
from services.http_client import ServiceError

EXAMPLES = ["Plan a 5-day trip from Hyderabad to Goa", "Find destinations within my budget of 40000 for 4 days", "Make my itinerary more efficient",
            "Reduce my travel expenses", "Suggest alternative attractions", "Change the second day of my itinerary", "Compare Goa and Kerala for a family trip"]


def _handle(message: str) -> None:
    history = st.session_state.setdefault("chat_history", [])
    history.append({"role": "user", "content": message})
    try:
        with st.spinner("Thinking…"):
            out = run_assistant(message, history[:-1], current_plan(), st.session_state.get("chat_pending", {}))
    except ImportError as exc:
        history.append({"role": "assistant", "content": str(exc), "by": "System"})
        return
    except (ServiceError, ValueError, KeyError) as exc:
        history.append({"role": "assistant", "content": f"Sorry, something went wrong: {exc}", "by": "System"})
        return
    st.session_state["chat_pending"] = out["pending"]
    if out["updated_plan"]:
        set_plan(out["updated_plan"], st.session_state.get("current_trip_id"))
    history.append({"role": "assistant", "content": out["reply"], "by": out["handled_by"]})


def render() -> None:
    cards.hero("AI travel assistant", "Ask in plain language. Each message is routed to the right specialist agent and works on your current trip.", brand=False)
    plan = current_plan()
    st.caption(f"Current trip: {plan['trip']['destination']} ({plan['trip']['departure_date']})" if plan else "No trip loaded - ask me to plan one, or open one from My Trips.")
    history = st.session_state.setdefault("chat_history", [])
    top = st.columns([6, 1])
    with top[1]:
        if st.button("Clear chat"):
            st.session_state["chat_history"], st.session_state["chat_pending"] = [], {}
            st.rerun()
    if not history:
        st.markdown("**Try:**")
        for col, ex in zip(st.columns(3), EXAMPLES[:3]):
            if col.button(ex, key=f"ex_{ex}"):
                _handle(ex)
                st.rerun()
    for m in history:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("by"):
                st.caption(f"Handled by: {m['by']}")
    if (msg := st.chat_input("Ask ORVEXA about your trip…")):
        _handle(msg)
        st.rerun()
