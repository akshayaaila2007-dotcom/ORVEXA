"""ORVEXA — a simple, public AI travel planner. Run: streamlit run app.py"""
from __future__ import annotations

import streamlit as st

st.set_page_config(
    page_title="ORVEXA | Discover More. Travel Smarter.",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

from components.styling import inject_css  # noqa: E402
from pages.home import render  # noqa: E402


def main() -> None:
    inject_css()
    render()


# A single hidden Streamlit page keeps the experience focused on one homepage.
st.navigation([st.Page(main, title="ORVEXA", default=True)], position="hidden").run()
