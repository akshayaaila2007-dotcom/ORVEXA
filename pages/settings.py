"""Settings: API configuration status, keys (session or .env), preferences, database."""
from __future__ import annotations

import streamlit as st

from components import cards
from components.session import get_repo
from config import BASE_DIR, get_settings, mask_secret, provider_status, set_env_value
from services.geocoding_service import geocode
from services.http_client import ServiceError
from services.llm_service import get_llm
from services.weather_service import get_weather

KEYS = [("GROQ_API_KEY", "Groq API key", "https://console.groq.com/keys"), ("GEMINI_API_KEY", "Gemini API key (optional)", "https://aistudio.google.com/app/apikey"),
        ("OPENWEATHER_API_KEY", "OpenWeather API key", "https://home.openweathermap.org/api_keys"), ("ORS_API_KEY", "OpenRouteService API key", "https://openrouteservice.org/dev/#/signup")]


def render() -> None:
    cards.hero("Settings", "Everything works without optional keys - features that need one say so clearly.", brand=False)
    s = get_settings()
    st.subheader("Service status")
    for name, ok in provider_status().items():
        st.write(("🟢 " if ok else "⚪ ") + name)

    st.subheader("API keys")
    st.caption("Keys entered here are kept for this running session. Tick 'Save to .env' to store them in the local .env file (never committed to Git).")
    persist = st.checkbox("Save to .env file")
    for env, label, url in KEYS:
        current = {"GROQ_API_KEY": s.groq_api_key, "GEMINI_API_KEY": s.gemini_api_key, "OPENWEATHER_API_KEY": s.openweather_api_key, "ORS_API_KEY": s.ors_api_key}[env]
        c1, c2 = st.columns([4, 1])
        val = c1.text_input(f"{label}  ·  current: {mask_secret(current)}", type="password", key=f"key_{env}", help=f"Get a key: {url}")
        if c2.button("Apply", key=f"apply_{env}") and val.strip():
            set_env_value(env, val.strip(), persist)
            st.success(f"{label} updated" + (" and saved to .env" if persist else " for this session"))
            st.rerun()

    st.subheader("AI model")
    c1, c2, c3 = st.columns(3)
    provider = c1.selectbox("LLM provider", ["groq", "gemini"], index=["groq", "gemini"].index(s.llm_provider))
    groq_model = c2.text_input("Groq model", s.groq_model)
    gem_model = c3.text_input("Gemini model", s.gemini_model)
    enrich = st.checkbox("Use the LLM for optional enrichment inside the planning graph (themes, tips, insights)", value=s.llm_enrichment)
    sym = st.text_input("Currency symbol", s.currency_symbol, max_chars=3)
    if st.button("Apply model & display settings"):
        for k, v in (("LLM_PROVIDER", provider), ("GROQ_MODEL", groq_model), ("GEMINI_MODEL", gem_model), ("ORVEXA_LLM_ENRICHMENT", str(enrich).lower()), ("ORVEXA_CURRENCY", sym or "₹")):
            set_env_value(k, v, persist)
        st.success("Settings applied.")
        st.rerun()

    st.subheader("Test connections")
    t = st.columns(3)
    if t[0].button("Test LLM"):
        try:
            st.success("LLM replied: " + get_llm().complete("Reply with the single word OK.", "ping", max_tokens=10)[:40])
        except ServiceError as exc:
            st.error(str(exc))
    if t[1].button("Test geocoding"):
        try:
            g = geocode("Hyderabad")
            st.success(f"Found: {g['display_name']}" if g else "No result")
        except ServiceError as exc:
            st.error(str(exc))
    if t[2].button("Test weather"):
        w = get_weather(17.385, 78.4867)
        (st.success if w["available"] else st.warning)(f"Current: {w['current']['temp']:.0f}°C" if w["current"] else w["note"])

    st.subheader("Preferences")
    repo = get_repo()
    home = st.text_input("Default starting city", repo.get_preference("home_city", ""))
    if st.button("Save preferences"):
        repo.set_preference("home_city", home.strip())
        st.success("Saved.")

    st.subheader("Database")
    st.code(s.db_path)
    st.caption(f"Project folder: {BASE_DIR}")
