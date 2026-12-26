"""Reusable HTML cards (all dynamic text is HTML-escaped)."""
from __future__ import annotations

from html import escape

import streamlit as st

BADGES = {"verified": ("Verified data", "ox-verified"), "estimate": ("Estimate", "ox-estimate"), "ai": ("AI-generated", "ox-ai"),
          "warn": ("Warning", "ox-warn"), "info": ("Info", "ox-info")}


def badge(kind: str, text: str | None = None) -> str:
    label, css = BADGES.get(kind, BADGES["info"])
    return f'<span class="ox-badge {css}">{escape(text or label)}</span>'


def show_badges(*kinds: str) -> None:
    st.markdown("".join(badge(k) for k in kinds), unsafe_allow_html=True)


def hero(title: str, subtitle: str, brand: bool = True) -> None:
    b = '<div class="ox-brand">ORVEXA</div>' if brand else ""
    st.markdown(f'<div class="ox-hero">{b}<h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>', unsafe_allow_html=True)


def stat_card(label: str, value: str, hint: str = "") -> None:
    st.markdown(f'<div class="ox-stat"><div class="l">{escape(label)}</div><div class="v">{escape(str(value))}</div><div class="h">{escape(hint)}</div></div>',
                unsafe_allow_html=True)


def info_card(title: str, text: str, icon: str = "") -> None:
    st.markdown(f'<div class="ox-card"><h4>{escape(icon)} {escape(title)}</h4><p>{escape(text)}</p></div>', unsafe_allow_html=True)


def destination_card(name: str, text: str, image_url: str = "", tags: list[str] | None = None) -> None:
    img = f"background-image:linear-gradient(rgba(11,31,58,.15),rgba(11,31,58,.35)),url('{escape(image_url, quote=True)}')" if image_url else ""
    chips = "".join(f'<span class="ox-badge ox-info">{escape(t)}</span>' for t in (tags or [])[:4])
    st.markdown(f'<div class="ox-dest"><div class="img" style="{img}"></div><div class="body"><h4>{escape(name)}</h4>'
                f'<div style="margin-top:4px">{chips}</div><p>{escape(text[:150])}{"…" if len(text) > 150 else ""}</p></div></div>', unsafe_allow_html=True)
