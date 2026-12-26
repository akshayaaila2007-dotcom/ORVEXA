# ORVEXA build verification

This ZIP was inspected and updated from the source archive supplied for this session.

## Changes made
- Expanded OpenStreetMap attraction discovery to include named places of worship and named parks/gardens even when they have no Wikipedia tag. These are common gaps in community-mapped destination data.
- Added a regression test for those query conditions.
- Improved form-control text and label contrast in the Midnight Luxury theme.

## Checks run in the build environment
- Python bytecode compilation: passed.
- Pytest: 69 passed, 24 skipped.
- The 24 skipped tests require LangGraph, which is not installed in this build environment. They have not been represented as passing.
- `pip check` reports a pre-existing environment-level conflict: installed `moviepy 2.2.1` requests `pillow<12`, while the build environment has `pillow 12.3.0`. Pillow/moviepy are not declared by ORVEXA's requirements file.

## Important runtime limits
- This environment could not run the full Streamlit/LangGraph application because LangGraph is not installed here.
- The widened OpenStreetMap query can improve attraction coverage, but it cannot guarantee complete results: Overpass coverage and availability vary by destination.
- Bus/train/flight live schedules, seat availability, and fares are not provided by the current API integrations. Confirm those with the operator before booking.
- API keys and `.env` are intentionally excluded. Keep your existing local `.env` file and place it in the extracted project folder.

## Start on Windows
1. Extract the ZIP.
2. Copy your existing `.env` into the extracted `ORVEXA` folder (do not upload or share it).
3. Run `start_orvexa.bat`, or use the PowerShell commands in `README.md`.
