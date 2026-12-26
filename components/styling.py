"""Global look & feel (CSS lives in assets/styles/orvexa.css)."""
from __future__ import annotations

import streamlit as st

from config import BASE_DIR

CSS_PATH = BASE_DIR / "assets" / "styles" / "orvexa.css"


def inject_css() -> None:
    try:
        css = CSS_PATH.read_text(encoding="utf-8")
    except OSError:
        css = ""
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
