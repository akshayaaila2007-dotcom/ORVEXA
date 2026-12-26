"""API failure handling: every integration must return a useful error (never crash) and never invent data."""
import unittest
from unittest import mock

import requests

from services import accommodation_service, geocoding_service, places_service, weather_service
from services.http_client import NotConfiguredError, ServiceError, request_json
from services.llm_service import LLMService
from tests.fake_services import FakeResponse, NetworkMockCase

PATCH = "services.http_client.requests.request"


class HttpClientTests(unittest.TestCase):
    def setUp(self):
        p = mock.patch("services.http_client.time.sleep")
        p.start()
        self.addCleanup(p.stop)

    def call(self, **kw):
        return request_json("GET", "https://x.test", "TestAPI", **kw)

    def test_timeout_message(self):
        with mock.patch(PATCH, side_effect=requests.Timeout()):
            with self.assertRaisesRegex(ServiceError, "timed out"):
                self.call(retries=0)

    def test_network_error_message(self):
        with mock.patch(PATCH, side_effect=requests.ConnectionError()):
            with self.assertRaisesRegex(ServiceError, "network error"):
                self.call(retries=0)

    def test_auth_error_not_retried(self):
        with mock.patch(PATCH, return_value=FakeResponse({}, 401)) as req:
            with self.assertRaisesRegex(ServiceError, "API key"):
                self.call(retries=3)
        self.assertEqual(req.call_count, 1)

    def test_rate_limit_retried_then_succeeds(self):
        with mock.patch(PATCH, side_effect=[FakeResponse({}, 429), FakeResponse({"ok": 1})]) as req:
            self.assertEqual(self.call(retries=1), {"ok": 1})
        self.assertEqual(req.call_count, 2)

    def test_persistent_server_error_and_bad_json_and_4xx(self):
        with mock.patch(PATCH, return_value=FakeResponse({}, 503)):
            with self.assertRaisesRegex(ServiceError, "503"):
                self.call(retries=1)
        with mock.patch(PATCH, return_value=FakeResponse(ValueError)):
            with self.assertRaisesRegex(ServiceError, "invalid JSON"):
                self.call()
        with mock.patch(PATCH, return_value=FakeResponse({}, 404)):
            with self.assertRaises(ServiceError) as cm:
                self.call()
            self.assertEqual(cm.exception.status, 404)


class LlmTests(unittest.TestCase):
    def test_missing_key_gives_clear_error(self):
        with mock.patch.dict("os.environ", {"GROQ_API_KEY": "", "GEMINI_API_KEY": ""}):
            llm = LLMService()
            self.assertFalse(llm.is_configured())
            with self.assertRaisesRegex(NotConfiguredError, "No API key"):
                llm.complete("s", "u")

    def test_groq_request_shape_and_parsing(self):
        ok = FakeResponse({"choices": [{"message": {"content": '```json\n{"a": 1}\n```'}}]})
        with mock.patch.dict("os.environ", {"GROQ_API_KEY": "secret", "LLM_PROVIDER": "groq"}), mock.patch(PATCH, return_value=ok) as req:
            self.assertEqual(LLMService().complete_json("sys", "usr", required_keys=["a"]), {"a": 1})
        kw = req.call_args.kwargs
        self.assertEqual(kw["headers"]["Authorization"], "Bearer secret")
        self.assertEqual(kw["json"]["response_format"], {"type": "json_object"})
        self.assertIn("seed", kw["json"])

    def test_gemini_provider(self):
        ok = FakeResponse({"candidates": [{"content": {"parts": [{"text": '{"b": 2}'}]}}]})
        with mock.patch.dict("os.environ", {"GEMINI_API_KEY": "gk", "LLM_PROVIDER": "gemini"}), mock.patch(PATCH, return_value=ok) as req:
            self.assertEqual(LLMService().complete_json("s", "u"), {"b": 2})
        self.assertEqual(req.call_args.kwargs["headers"]["x-goog-api-key"], "gk")
        blocked = FakeResponse({"candidates": []})
        with mock.patch.dict("os.environ", {"GEMINI_API_KEY": "gk", "LLM_PROVIDER": "gemini"}), mock.patch(PATCH, return_value=blocked):
            with self.assertRaisesRegex(ServiceError, "no text"):
                LLMService().complete("s", "u")

    def test_missing_required_keys_retries_then_fails(self):
        bad = FakeResponse({"choices": [{"message": {"content": '{"x": 1}'}}]})
        with mock.patch.dict("os.environ", {"GROQ_API_KEY": "k"}), mock.patch(PATCH, return_value=bad) as req:
            with self.assertRaisesRegex(ServiceError, "valid JSON"):
                LLMService().complete_json("s", "u", required_keys=["needed"])
        self.assertEqual(req.call_count, 2)


class ExternalServiceTests(NetworkMockCase):
    def test_geocode_found_not_found_and_cached(self):
        self.assertAlmostEqual(geocoding_service.geocode("Goa")["lat"], 15.4909)
        self.assertIsNone(geocoding_service.geocode("Nowhere"))
        n = len(self.calls)
        geocoding_service.geocode("Goa")
        self.assertEqual(len(self.calls), n)                 # cached
        self.assertIsNone(geocoding_service.geocode("   "))

    def test_geocode_validates_response(self):
        geocoding_service.clear_cache()
        for payload in ({"not": "a list"}, [{"lat": "abc", "lon": "1"}]):
            with mock.patch(PATCH, return_value=FakeResponse(payload)):
                with self.assertRaises(ServiceError):
                    geocoding_service.geocode("Somewhere " + str(payload))

    def test_places_parsing_dedup_and_ranking(self):
        els = [{"type": "node", "lat": 1, "lon": 2, "tags": {"name": "A", "tourism": "museum"}},
               {"type": "way", "center": {"lat": 1.5, "lon": 2.5}, "tags": {"name": "B", "historic": "fort", "wikipedia": "en:B"}},
               {"type": "node", "lat": 1, "lon": 2, "tags": {"name": "a", "tourism": "museum"}},      # duplicate
               {"type": "node", "lat": 1, "lon": 2, "tags": {"tourism": "museum"}},                    # no name
               {"type": "node", "tags": {"name": "C"}}]                                                # no coordinates
        with mock.patch(PATCH, return_value=FakeResponse({"elements": els})):
            res = places_service.get_attractions(1, 2)
        self.assertEqual([p["name"] for p in res], ["B", "A"])
        self.assertEqual(res[1]["category"], "museum")
        with mock.patch(PATCH, return_value=FakeResponse({"oops": 1})):
            with self.assertRaises(ServiceError):
                places_service.get_attractions(1, 2)

    def test_attraction_search_includes_common_unmapped_local_places(self):
        # Many real temples and public gardens are not tagged with a Wikipedia link.
        with mock.patch("services.places_service._overpass", return_value=[]) as overpass:
            places_service.get_attractions(13.6, 79.4)
        query = overpass.call_args.args[0]
        self.assertIn('"amenity"="place_of_worship"]["name"]', query)
        self.assertIn('"leisure"~"^(park|garden|nature_reserve)$"]["name"]', query)
        self.assertNotIn('["name"]["wikipedia"]', query)

    def test_wikipedia_404_returns_none_and_disambiguation_skipped(self):
        def fake(method, url, **kw):
            if "summary" in url:
                return FakeResponse({}, 404)
            return FakeResponse({"pages": []})
        with mock.patch(PATCH, side_effect=fake):
            self.assertIsNone(places_service.wikipedia_lookup("zzzz"))
        disamb = FakeResponse({"title": "X", "extract": "may refer to", "type": "disambiguation"})
        with mock.patch(PATCH, side_effect=[disamb, FakeResponse({"pages": []})]):
            self.assertIsNone(places_service.wikipedia_lookup("X"))

    def test_weather_without_key_never_fabricates(self):
        with mock.patch.dict("os.environ", {"OPENWEATHER_API_KEY": ""}):
            w = weather_service.get_weather(15, 74, self.dates[0], self.dates[-1])
        self.assertFalse(w["available"])
        self.assertEqual((w["daily"], w["alerts"], w["current"]), ([], [], None))
        self.assertIn("not configured", w["note"])

    def test_weather_outside_forecast_window_and_api_failure(self):
        far = self.dates[0] + timedelta_days(60)
        w = weather_service.get_weather(15, 74, far, far)
        self.assertEqual(w["daily"], [])
        self.assertIn("5 days", w["note"])
        with mock.patch(PATCH, side_effect=requests.Timeout()):
            w = weather_service.get_weather(15, 74, self.dates[0], self.dates[-1])
        self.assertFalse(w["available"])
        self.assertIn("timed out", w["note"])
        with mock.patch(PATCH, return_value=FakeResponse({}, 401)):
            self.assertIn("API key", weather_service.get_weather(15, 74)["note"])

    def test_accommodation_listings_are_estimates_without_availability(self):
        stays = accommodation_service.find_osm_stays(15.49, 73.82)
        self.assertTrue(stays and all(s["verified"] and "price" not in s for s in stays))
        lo, hi = accommodation_service.estimate_nightly_range("Luxury", "Resort")
        self.assertLess(lo, hi)
        self.assertIn("searchresults", accommodation_service.booking_search_url("Stay 1", "Goa"))


def timedelta_days(n):
    from datetime import timedelta
    return timedelta(days=n)


if __name__ == "__main__":
    unittest.main()
