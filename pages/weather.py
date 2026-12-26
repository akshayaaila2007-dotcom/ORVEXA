"""MODULE 8 - Weather intelligence agent UI."""
from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from agents.plan_ops import refresh_plan
from components import cards, plan_view
from components.session import current_plan, set_plan
from config import get_settings
from services.geocoding_service import geocode
from services.http_client import ServiceError
from services.weather_service import get_weather


def render() -> None:
    cards.hero("Weather intelligence", "Live OpenWeather data (never invented) with activity and schedule advice.", brand=False)
    if not get_settings().has_weather:
        st.warning("OpenWeather is not configured. Add OPENWEATHER_API_KEY in Settings or .env to see live weather.")
    plan = current_plan()
    tab1, tab2 = st.tabs(["My trip's weather", "Check any place"])
    with tab1:
        if not plan:
            st.info("Generate or load a trip first - or use 'Check any place'.")
        else:
            st.write(f"**{plan['trip']['destination']}** · {plan['trip']['departure_date']} → {plan['trip']['return_date']}")
            if st.button("🔄 Refresh weather"):
                dest = plan["destination"]
                w = get_weather(dest["lat"], dest["lon"], plan["trip"]["departure_date"], plan["trip"]["return_date"])
                new = refresh_plan({**plan, "weather": w}, optimise=False)  # also recomputes advice from the new forecast
                from agents.weather_agent import weather_advice
                new["weather"]["advice"] = weather_advice(w, new["itinerary"], dest.get("attractions", []))
                set_plan(new, st.session_state.get("current_trip_id"))
                st.rerun()
            plan_view.render_weather(plan, "wx_page")
            if any(a["indoor_alternatives"] for a in (plan.get("weather") or {}).get("advice", [])):
                st.info("Open **Smart Itinerary** to move outdoor stops or add the indoor alternatives suggested above.")
    with tab2:
        place = st.text_input("Place", "Goa")
        c1, c2 = st.columns(2)
        s, e = c1.date_input("From", date.today()), c2.date_input("To", date.today() + timedelta(days=4))
        if st.button("Get weather"):
            try:
                g = geocode(place)
                if not g:
                    st.error(f"Could not find '{place}'.")
                else:
                    w = get_weather(g["lat"], g["lon"], s, e)
                    st.session_state["wx_any"] = {"daily": w["daily"], "current": w["current"], "alerts": w["alerts"], "available": w["available"],
                                                  "note": w["note"], "advice": [], "alerts_note": w["alerts_note"]}
            except ServiceError as exc:
                st.error(str(exc))
        if st.session_state.get("wx_any"):
            plan_view.render_weather({"weather": st.session_state["wx_any"]}, "wx_any_view")
