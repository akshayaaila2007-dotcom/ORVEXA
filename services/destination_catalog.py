"""Curated static destination reference data (data/destinations_seed.json).

This is NOT live data: it is a hand-written list used to filter and compare ideas.
The UI labels it "Curated reference data".  Live descriptions/images come from Wikipedia.
"""
from __future__ import annotations

import json
from functools import lru_cache

from config import BASE_DIR

CATALOG_PATH = BASE_DIR / "data" / "destinations_seed.json"
SOURCE_LABEL = "Curated reference data (static, not live)"


@lru_cache(maxsize=1)
def load_catalog() -> list[dict]:
    try:
        raw = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        return [d for d in raw.get("destinations", []) if d.get("name")]
    except (OSError, json.JSONDecodeError):
        return []


def find(name: str) -> dict | None:
    name = (name or "").strip().lower()
    return next((d for d in load_catalog() if d["name"].lower() == name or name in d["name"].lower()), None)


def filter_catalog(interests: list[str] | None = None, max_budget_pp_day: float | None = None,
                   days: int | None = None, family_only: bool = False) -> list[dict]:
    """Score destinations by interest overlap; filter by budget, trip length and family suitability."""
    interests = [i.lower() for i in (interests or [])]
    out = []
    for d in load_catalog():
        if family_only and not d.get("family_friendly"):
            continue
        if max_budget_pp_day and d["budget_pp_day"] > max_budget_pp_day:
            continue
        lo, hi = d["days"]
        if days and (days < lo - 1 or days > hi + 2):
            continue
        cats = [c.lower() for c in d["categories"]]
        overlap = sum(1 for i in interests if i in cats)
        if interests and overlap == 0:
            continue
        score = overlap * 10 + (3 if days and lo <= days <= hi else 0) + (2 if max_budget_pp_day and d["budget_pp_day"] <= max_budget_pp_day * 0.8 else 0)
        out.append({**d, "match_score": score, "matched_interests": [c for c in d["categories"] if c.lower() in interests],
                    "source": SOURCE_LABEL})
    return sorted(out, key=lambda d: -d["match_score"])
