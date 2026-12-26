"""Mocked external APIs for automated tests (no real network calls, no fabricated 'live' data shown to users)."""
from __future__ import annotations

import math
import os
import random
import importlib.util
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

import requests

from services import geocoding_service

PLACES = {"hyderabad": (17.385, 78.4867), "goa": (15.4909, 73.8278), "kerala": (10.8505, 76.2711)}
CATEGORIES = [("tourism", "attraction"), ("historic", "fort"), ("tourism", "museum"), ("natural", "beach"), ("tourism", "viewpoint"), ("leisure", "park")]


requires_langgraph = unittest.skipUnless(importlib.util.find_spec("langgraph") is not None, "langgraph is not installed (pip install -r requirements.txt)")


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload, self.status_code = payload, status
        self.text = str(payload)[:200]

    def json(self):
        if self._payload is ValueError:
            raise ValueError("bad json")
        return self._payload


def _attractions(n=16, centre=PLACES["goa"], seed=7):
    rnd = random.Random(seed)
    els = []
    for i in range(n):
        key, val = CATEGORIES[i % len(CATEGORIES)]
        tags = {"name": f"Sight {i + 1}", key: val}
        if tags.get("leisure") == "park":
            tags["wikipedia"] = "en:Park"
        if i % 3 == 0:
            tags["wikipedia"] = f"en:Sight {i + 1}"
        els.append({"type": "node", "id": i, "lat": centre[0] + rnd.uniform(-0.12, 0.12), "lon": centre[1] + rnd.uniform(-0.12, 0.12), "tags": tags})
    return els


def _restaurants(n=10, centre=PLACES["goa"], seed=3):
    rnd = random.Random(seed)
    return [{"type": "node", "id": 100 + i, "lat": centre[0] + rnd.uniform(-0.1, 0.1), "lon": centre[1] + rnd.uniform(-0.1, 0.1),
             "tags": {"name": f"Cafe {i + 1}", "amenity": "restaurant", "cuisine": "indian", **({"diet:vegetarian": "yes"} if i % 2 else {})}} for i in range(n)]


def _stays(n=6, centre=PLACES["goa"], seed=5):
    rnd = random.Random(seed)
    types = ["hotel", "guest_house", "hostel", "resort", "hotel", "apartment"]
    return [{"type": "node", "id": 200 + i, "lat": centre[0] + rnd.uniform(-0.05, 0.05), "lon": centre[1] + rnd.uniform(-0.05, 0.05),
             "tags": {"name": f"Stay {i + 1}", "tourism": types[i % len(types)], **({"website": "https://example.org"} if i % 2 == 0 else {})}} for i in range(n)]


def make_fake_request(fail: set[str] | None = None, weather_dates: list[date] | None = None, calls: list | None = None):
    """Return a replacement for ``requests.request``.  ``fail`` may contain: nominatim, overpass, wikipedia, osrm, openweather, groq."""
    fail = fail or set()

    def fake(method, url, params=None, json=None, data=None, headers=None, timeout=None):
        if calls is not None:
            calls.append((method, url))
        for name in fail:
            if name in url or (name == "overpass" and "overpass" in url):
                raise requests.ConnectionError("simulated outage")
        params = params or {}
        if "nominatim" in url:
            q = params.get("q", "").lower()
            for key, (lat, lon) in PLACES.items():
                if q.startswith(key):
                    return FakeResponse([{"lat": str(lat), "lon": str(lon), "name": key.title(), "display_name": f"{key.title()}, India", "address": {"country": "India"}}])
            if "nowhere" in q:
                return FakeResponse([])
            h = abs(hash(q)) % 1000 / 10000
            return FakeResponse([{"lat": str(PLACES["goa"][0] + h), "lon": str(PLACES["goa"][1] + h), "name": q.split(",")[0], "display_name": q, "address": {"country": "India"}}])
        if "overpass" in url:
            query = (data or {}).get("data", "")
            if "restaurant" in query:
                return FakeResponse({"elements": _restaurants()})
            if "hotel" in query:
                return FakeResponse({"elements": _stays()})
            return FakeResponse({"elements": _attractions()})
        if "wikipedia.org/api/rest_v1/page/summary" in url:
            return FakeResponse({"title": "Goa", "extract": "Goa is a state on the western coast of India.", "type": "standard",
                                 "thumbnail": {"source": "https://upload.example/goa.jpg"}, "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Goa"}}})
        if "router.project-osrm.org/table" in url:
            pts = [tuple(map(float, p.split(",")))[::-1] for p in url.split("/driving/")[1].split(";")]
            n = len(pts)

            def hav(a, b):
                p1, p2, dl = math.radians(a[0]), math.radians(b[0]), math.radians(b[1] - a[1])
                x = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
                return 2 * 6371 * math.asin(math.sqrt(x))
            dist = [[hav(pts[i], pts[j]) * 1.3 * 1000 for j in range(n)] for i in range(n)]
            return FakeResponse({"code": "Ok", "distances": dist, "durations": [[d / 1000 / 40 * 3600 for d in r] for r in dist]})
        if "api.openweathermap.org/data/2.5/weather" in url:
            return FakeResponse({"main": {"temp": 29.0, "feels_like": 32.0, "humidity": 70}, "weather": [{"main": "Clouds", "description": "scattered clouds"}], "wind": {"speed": 3.1}})
        if "api.openweathermap.org/data/2.5/forecast" in url:
            entries = []
            for d in weather_dates or []:
                for hour in (3, 9, 12, 15, 18, 21):
                    rainy = d.day % 3 == 0
                    ts = int(datetime(d.year, d.month, d.day, hour, tzinfo=timezone.utc).timestamp())
                    entries.append({"dt": ts, "main": {"temp_min": 24, "temp_max": 31 if not rainy else 26}, "weather": [{"main": "Rain" if rainy else "Clear", "description": "heavy rain" if rainy else "clear sky"}],
                                    "pop": 0.9 if rainy else 0.05, "rain": {"3h": 6.0} if rainy else {}, "wind": {"speed": 4}})
            return FakeResponse({"list": entries, "city": {"timezone": 19800}})
        if "api.groq.com" in url:
            return FakeResponse({"choices": [{"message": {"content": '{"summary": "ok", "days": [], "suggestions": []}'}}]})
        return FakeResponse({}, 404)

    return fake


class NetworkMockCase(unittest.TestCase):
    """Base class: patches HTTP, removes sleeps/caches and sets test API keys."""
    env = {"OPENWEATHER_API_KEY": "test-weather-key", "ORS_API_KEY": "", "GROQ_API_KEY": "", "GEMINI_API_KEY": "", "ORVEXA_LLM_ENRICHMENT": "false"}
    fail: set[str] = set()

    def setUp(self):
        self.calls: list = []
        self.trip_start = date.today() + timedelta(days=2)
        self.dates = [self.trip_start + timedelta(days=i) for i in range(4)]
        self._patches = [
            mock.patch("services.http_client.requests.request", side_effect=make_fake_request(self.fail, self.dates, self.calls)),
            mock.patch.dict(os.environ, self.env),
            mock.patch.object(geocoding_service, "MIN_INTERVAL", 0),
            mock.patch("services.http_client.time.sleep"),
        ]
        for p in self._patches:
            p.start()
        geocoding_service.clear_cache()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        geocoding_service.clear_cache()

    def form(self, **over):
        base = {"start_location": "Hyderabad", "destination": "Goa", "departure_date": self.dates[0].isoformat(),
                "return_date": self.dates[-1].isoformat(), "adults": 2, "children": 0, "budget": 60000, "travel_style": "Cultural",
                "transport": "Mixed", "accommodation_pref": "Hotel", "food_prefs": ["Vegetarian"], "interests": ["History"]}
        return {**base, **over}
