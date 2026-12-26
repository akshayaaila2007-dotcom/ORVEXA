# ORVEXA — Discover More. Explore Further. Travel Smarter.

A single-homepage AI travel planner built with Streamlit and a LangGraph multi-agent planning workflow.

## What the app includes

- One clean public homepage — no login, registration, authentication, or crowded sidebar.
- Trip form for origin, destination, dates, duration, travellers, budget, travel style, and preferred transport.
- AI-assisted day-wise itinerary generation, destination research, route insights, budget estimates, and weather context.
- Destination photography from Wikipedia's original image where available; graceful fallback if image services are offline.
- Attraction discovery includes common local temples/worship places and public gardens even when OpenStreetMap records do not include Wikipedia tags.
- Route and transport guidance. Bus/train/flight inventory and fares are **not** guaranteed by the current API set; the app links to external sources for live checks rather than inventing schedules or prices.
- Downloadable PDF itinerary after a plan is generated.
- No artificial application-side daily generation counter or expiry timer. External API providers can still enforce quotas, rate limits, or outages.
LIVE SERVER:https://orvexa-fuout54kybhagwtcv2kfje.streamlit.app/

## Requirements

- Python 3.11 or newer (Python 3.12 is supported).
- Internet connection for AI and external destination/routing/weather data.
- API keys: Groq is the primary AI provider. OpenWeather and OpenRouteService are optional integrations; OSRM fallback is enabled by default.

## Windows quick start

1. Extract the ZIP into a folder, for example `C:\Users\user\Desktop\ORVEXA`.
2. Keep your existing `.env` file when replacing the old project. If you do not have one, copy `.env.example` to `.env`.
3. Open `.env` in Notepad and enter your keys:
   - `GROQ_API_KEY=...`
   - `OPENWEATHER_API_KEY=...`
   - `ORS_API_KEY=...`
4. Double-click `start_orvexa.bat`, or run these commands in PowerShell from the project folder:

```powershell
py -3 -m pip install -r requirements.txt
py -3 -m streamlit run app.py
```

If your Windows Python launcher is unavailable, use your explicit Python executable instead:

```powershell
& 'C:\Users\user\AppData\Local\Programs\Python\Python312\python.exe' -m pip install -r requirements.txt
& 'C:\Users\user\AppData\Local\Programs\Python\Python312\python.exe' -m streamlit run app.py
```

## API configuration

The `.env.example` file contains every supported setting. The actual `.env` is intentionally excluded from this ZIP and Git. Never share API keys in screenshots, chat, or source control.

- `LLM_PROVIDER=groq`
- `GROQ_API_KEY` — required for AI generation.
- `OPENWEATHER_API_KEY` — optional weather integration.
- `ORS_API_KEY` — optional OpenRouteService routing; OSRM fallback is enabled by default.
- Gemini is optional and not required when Groq is selected.

## Notes on data quality

ORVEXA separates retrieved/verified data from AI suggestions and estimates in the plan. Transport operators' current availability, schedules, and ticket prices must be checked directly before booking. API provider quotas and service availability are outside the application's control.

## Project structure

- `app.py` — single-page application entry point.
- `pages/home.py` — homepage, trip form, result presentation, and PDF download.
- `agents/` — LangGraph travel-planning agents.
- `services/` — Groq/Gemini REST clients, weather, routing, geocoding, places, and destination data.
- `components/` — reusable plan renderers and styling.
- `utils/pdf_generator.py` — PDF itinerary export.
- `data/destinations_seed.json` — curated destination reference data.

## Run tests

```powershell
py -3 -m pytest -q
```
