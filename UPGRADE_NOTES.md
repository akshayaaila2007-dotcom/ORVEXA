# ORVEXA — Single-page travel planner redesign

This build changes the previous multi-section dashboard into one focused public homepage and trip-planning flow.

## Main changes
- Removed the custom multi-section sidebar from the application entry point.
- One homepage with ORVEXA introduction, featured destination photography, and the trip planner.
- Form accepts origin, destination, departure date, trip duration, traveller count, transport preference, budget, and optional preferences.
- Existing LangGraph planning workflow, Groq/Gemini REST integration, weather, routing, destination research, budget and itinerary services are retained.
- Generated results are presented in compact tabs on the same page.
- Complete trip PDF download is available after plan generation.
- No login, registration, or authentication flow.
- No artificial application-side daily generation counter or expiry timer.
- Uses original Wikipedia destination image assets where provided, rather than small thumbnails.

## Important provider limitation
The app does not claim unlimited external API availability. Groq, OpenWeather and routing services can enforce quotas or have outages. Current bus/train/flight ticket inventory is not provided by these API keys; ORVEXA links users to external sources for live availability checks and does not invent schedules or fares.

## Validation
- Python compilation passed.
- Test suite: 68 passed, 24 skipped.

## Visual refinement update — 26 Dec 2026
- Rebuilt the day-wise itinerary presentation into clear day summary panels and individual activity timeline cards.
- Added visible visit/travel/day-end metrics, meal and local-flavour panels, insider-tip panels, and clearer verified/unverified source labels.
- Improved contrast for Streamlit navigation tabs, headings, form labels, expanders, captions, metric cards, and Plotly chart labels on the ivory theme.
- Added responsive styling for smaller screens.
- Kept trip calculations, data sources, route logic, and booking verification behavior unchanged; this update is a presentation improvement, not a claim of live booking availability.
