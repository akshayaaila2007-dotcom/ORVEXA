"""SQLite schema for ORVEXA (kept as SQL so beginners can read it)."""
from __future__ import annotations

from dataclasses import dataclass

SCHEMA = """
CREATE TABLE IF NOT EXISTS trips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    start_location TEXT NOT NULL,
    destination TEXT NOT NULL,
    departure_date TEXT NOT NULL,
    return_date TEXT NOT NULL,
    num_travellers INTEGER NOT NULL DEFAULT 1,
    adults INTEGER NOT NULL DEFAULT 1,
    children INTEGER NOT NULL DEFAULT 0,
    budget REAL NOT NULL DEFAULT 0,
    travel_style TEXT NOT NULL DEFAULT 'Budget',
    transport TEXT NOT NULL DEFAULT 'Mixed',
    accommodation_pref TEXT NOT NULL DEFAULT 'No preference',
    food_prefs TEXT NOT NULL DEFAULT '',
    interests TEXT NOT NULL DEFAULT '',
    special_requirements TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Draft',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS travellers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    age_group TEXT NOT NULL DEFAULT 'Adult'
);
CREATE TABLE IF NOT EXISTS itineraries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    version INTEGER NOT NULL DEFAULT 1,
    summary TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS itinerary_activities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    itinerary_id INTEGER NOT NULL REFERENCES itineraries(id) ON DELETE CASCADE,
    day_number INTEGER NOT NULL,
    day_date TEXT NOT NULL DEFAULT '',
    position INTEGER NOT NULL DEFAULT 0,
    slot TEXT NOT NULL DEFAULT '',
    start_time TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    lat REAL, lon REAL,
    duration_min INTEGER NOT NULL DEFAULT 0,
    travel_min INTEGER NOT NULL DEFAULT 0,
    est_cost REAL NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS destinations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT '',
    lat REAL, lon REAL,
    description TEXT NOT NULL DEFAULT '',
    image_url TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    saved INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    UNIQUE(name)
);
CREATE TABLE IF NOT EXISTS budget_breakdowns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    amount REAL NOT NULL,
    is_estimate INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS accommodation_recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    acc_type TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    est_price_low REAL, est_price_high REAL,
    reason TEXT NOT NULL DEFAULT '',
    booking_link TEXT NOT NULL DEFAULT '',
    verified INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS saved_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    plan_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_preferences (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_activities_itin ON itinerary_activities(itinerary_id, day_number, position);
CREATE INDEX IF NOT EXISTS idx_plans_trip ON saved_plans(trip_id, id);
"""

TRIP_COLUMNS = [
    "title", "start_location", "destination", "departure_date", "return_date", "num_travellers", "adults",
    "children", "budget", "travel_style", "transport", "accommodation_pref", "food_prefs", "interests",
    "special_requirements", "status",
]
EDITABLE_TRIP_FIELDS = set(TRIP_COLUMNS) - {"num_travellers"}


@dataclass
class TripSummary:
    """Lightweight view used by list screens."""
    id: int
    title: str
    destination: str
    departure_date: str
    return_date: str
    budget: float
    status: str
