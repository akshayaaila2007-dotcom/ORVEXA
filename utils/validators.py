"""Input validation for trip requests (used by the UI, the agents and the database layer)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from utils.helpers import parse_date, split_list, trip_length_days

TRAVEL_STYLES = ["Budget", "Luxury", "Adventure", "Family", "Romantic", "Solo", "Cultural", "Nature and relaxation"]
TRANSPORT_MODES = ["Flight", "Train", "Bus", "Car", "Mixed"]  # intercity transport; Mixed = no preference
ACCOMMODATION_TYPES = ["No preference", "Hotel", "Resort", "Hostel", "Homestay / Guest house", "Apartment / Villa"]
FOOD_PREFERENCES = ["Vegetarian", "Non-vegetarian", "Vegan", "Jain", "Halal", "Seafood", "No preference"]
INTEREST_OPTIONS = [
    "Beaches", "History", "Temples & religion", "Museums & art", "Nature", "Wildlife",
    "Adventure", "Shopping", "Nightlife", "Food", "Photography", "Relaxation",
]
TRIP_STATUSES = ["Draft", "Planned", "Booked", "Ongoing", "Completed", "Cancelled"]

REQUIRED_FIELDS = ["start_location", "destination", "departure_date", "return_date", "budget"]
FIELD_LABELS = {
    "start_location": "starting location", "destination": "destination",
    "departure_date": "departure date", "return_date": "return date", "budget": "total budget",
}
MAX_TRIP_DAYS = 30
MAX_TRAVELLERS = 50
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


@dataclass
class ValidationResult:
    cleaned: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors and not self.missing


def clean_text(value: Any, max_len: int = 120) -> str:
    return _CONTROL.sub(" ", str(value or "")).strip()[:max_len]


def _match_choice(value: Any, choices: list[str]) -> str | None:
    text = clean_text(value).lower()
    for choice in choices:
        if choice.lower() == text:
            return choice
    return None


def _to_int(value: Any, default: int | None = None) -> int | None:
    if value in (None, ""):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return int(number) if number == int(number) else None


def _to_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None


def validate_dates(departure: Any, return_date: Any, today: date | None = None) -> tuple[date | None, date | None, list[str]]:
    """Return parsed dates plus a list of error messages."""
    today = today or date.today()
    errors: list[str] = []
    dep, ret = parse_date(departure), parse_date(return_date)
    if departure not in (None, "") and dep is None:
        errors.append("Departure date is not a valid date (use YYYY-MM-DD).")
    if return_date not in (None, "") and ret is None:
        errors.append("Return date is not a valid date (use YYYY-MM-DD).")
    if dep and dep < today:
        errors.append("Departure date is in the past.")
    if dep and ret:
        if ret < dep:
            errors.append("Return date must be on or after the departure date.")
        elif trip_length_days(dep, ret) > MAX_TRIP_DAYS:
            errors.append(f"Trips longer than {MAX_TRIP_DAYS} days are not supported.")
    return dep, ret, errors


def validate_trip_input(data: dict, today: date | None = None) -> ValidationResult:
    """Validate and normalise a trip request.

    ``data`` may use ``num_days`` instead of ``return_date`` and ``travellers``
    instead of ``adults``.  Unknown keys are ignored.
    """
    res = ValidationResult()
    data = dict(data or {})
    out: dict[str, Any] = {}

    for key in ("start_location", "destination"):
        out[key] = clean_text(data.get(key))
    if out["start_location"] and out["destination"] and out["start_location"].lower() == out["destination"].lower():
        res.errors.append("Starting location and destination must be different.")

    # Dates (allow num_days when return date is missing)
    dep = parse_date(data.get("departure_date"))
    if dep and not data.get("return_date") and data.get("num_days"):
        days = _to_int(data.get("num_days"))
        if days and 1 <= days <= MAX_TRIP_DAYS:
            from datetime import timedelta
            data["return_date"] = (dep + timedelta(days=days - 1)).isoformat()
    dep, ret, date_errors = validate_dates(data.get("departure_date"), data.get("return_date"), today)
    res.errors.extend(date_errors)
    out["departure_date"] = dep.isoformat() if dep else ""
    out["return_date"] = ret.isoformat() if ret else ""

    # Travellers
    children = _to_int(data.get("children"), 0)
    adults = _to_int(data.get("adults"))
    if adults is None and data.get("travellers") not in (None, ""):
        total = _to_int(data.get("travellers"))
        adults = None if total is None else total - (children or 0)
    if adults is None:
        adults = 1 if data.get("adults") in (None, "") and data.get("travellers") in (None, "") else None
    if adults is None or children is None:
        res.errors.append("Number of travellers must be a whole number.")
        adults, children = adults or 1, children or 0
    if adults < 1:
        res.errors.append("At least one adult traveller is required.")
        adults = max(adults, 1)
    if children < 0:
        res.errors.append("Number of children cannot be negative.")
        children = 0
    if adults + children > MAX_TRAVELLERS:
        res.errors.append(f"At most {MAX_TRAVELLERS} travellers are supported.")
    out.update(adults=adults, children=children, travellers=adults + children)

    # Budget
    budget = _to_float(data.get("budget"))
    if data.get("budget") not in (None, "") and budget is None:
        res.errors.append("Budget must be a number.")
    elif budget is not None and budget <= 0:
        res.errors.append("Budget must be greater than zero.")
    elif budget is not None and budget > 1e9:
        res.errors.append("Budget is unrealistically large.")
    out["budget"] = budget or 0.0

    # Choices
    for key, choices, default, label in (
        ("travel_style", TRAVEL_STYLES, "Budget", "travel style"),
        ("transport", TRANSPORT_MODES, "Mixed", "transportation"),
        ("accommodation_pref", ACCOMMODATION_TYPES, "No preference", "accommodation preference"),
    ):
        raw = data.get(key)
        if raw in (None, ""):
            out[key] = default
            continue
        match = _match_choice(raw, choices)
        if match is None:
            res.errors.append(f"Unknown {label}: '{clean_text(raw, 40)}'. Choose one of: {', '.join(choices)}.")
            match = default
        out[key] = match
    out["food_prefs"] = [clean_text(x, 40) for x in split_list(data.get("food_prefs"))] or ["No preference"]
    out["interests"] = [clean_text(x, 40) for x in split_list(data.get("interests"))]
    out["special_requirements"] = clean_text(data.get("special_requirements"), 500)

    # Missing required fields (reported separately so the assistant can ask for them)
    res.missing = [k for k in REQUIRED_FIELDS if not out.get(k)]
    # A bad date already produced an error; don't also report it as missing.
    if any("date" in e.lower() for e in res.errors):
        res.missing = [m for m in res.missing if m not in ("departure_date", "return_date")]
    if out["budget"] and dep and ret and not res.errors:
        per_person_day = out["budget"] / max(out["travellers"], 1) / trip_length_days(dep, ret)
        if per_person_day < 500:
            res.warnings.append("Your budget works out to under 500 per person per day; the plan may be very tight.")
    res.cleaned = out
    return res


def describe_missing(missing: list[str]) -> str:
    return ", ".join(FIELD_LABELS.get(m, m) for m in missing)
