import unittest
from datetime import date, timedelta

from services.weather_service import aggregate_forecast, derive_alerts, suitability
from utils.calculations import compare_styles, estimate_budget, intercity_cost, lower_cost_alternative, rooms_needed, savings_suggestions
from utils.comparison import build_comparison, explain_differences, to_markdown_report


def trip(**o):
    d = date.today() + timedelta(days=10)
    base = {"adults": 2, "children": 0, "budget": 60000, "travel_style": "Family", "transport": "Train", "accommodation_pref": "Hotel",
            "departure_date": d.isoformat(), "return_date": (d + timedelta(days=4)).isoformat()}
    return {**base, **o}


class BudgetTests(unittest.TestCase):
    def test_categories_sum_to_total_and_per_person(self):
        r = estimate_budget(trip(), 700, 520)
        self.assertEqual(sum(r["categories"].values()), r["total"])
        self.assertEqual(r["per_person"], round(r["total"] / 2))
        self.assertTrue(r["is_estimate"])
        self.assertEqual(set(r["categories"]), {"Transportation", "Accommodation", "Food", "Activities", "Shopping", "Local travel", "Miscellaneous"})

    def test_known_values_regression(self):
        # Family style, 5 days, 2 adults, train 700 km: hand-calculated expectations.
        r = estimate_budget(trip(), 700, 520)
        self.assertEqual(r["categories"]["Food"], 900 * 2 * 5)
        self.assertEqual(r["categories"]["Accommodation"], round(3500 * 1.0 * 1 * 4))   # 1 room x 4 nights
        self.assertEqual(r["categories"]["Transportation"], round(max(250, 700 * 1.8) * 2 * 2))
        self.assertEqual((r["days"], r["nights"], r["rooms"]), (5, 4, 1))

    def test_status_and_alerts(self):
        over = estimate_budget(trip(budget=5000), 700, 520)
        self.assertEqual(over["status"], "over")
        self.assertTrue(any(a["level"] == "error" for a in over["alerts"]))
        ok = estimate_budget(trip(budget=10_000_000), 700, 520)
        self.assertEqual(ok["status"], "within")
        self.assertEqual(ok["difference"], round(10_000_000 - ok["total"]))

    def test_children_cost_less_than_adults(self):
        self.assertLess(estimate_budget(trip(adults=2, children=1), 500, 400)["total"], estimate_budget(trip(adults=3, children=0), 500, 400)["total"])

    def test_luxury_costs_more_than_budget(self):
        t = compare_styles(trip(), 600, 450)
        self.assertGreater(t["Luxury"], t["Budget"])
        self.assertEqual(min(t, key=t.get), "Budget")

    def test_itinerary_costs_override_activity_rate(self):
        self.assertEqual(estimate_budget(trip(), 500, 400, activity_cost_total=1234)["categories"]["Activities"], 1234)

    def test_missing_distance_is_reported_not_invented(self):
        r = estimate_budget(trip())
        self.assertEqual(r["categories"]["Transportation"], 0)
        self.assertTrue(any("unknown" in a.lower() for a in r["assumptions"]))

    def test_transport_modes(self):
        flight = intercity_cost("Flight", 900, 700, 2, 0)["amount"]
        train = intercity_cost("Train", 900, 700, 2, 0)["amount"]
        self.assertGreater(flight, train)
        self.assertEqual(intercity_cost("Mixed", 1200, 900, 1, 0)["mode"], "Flight")
        self.assertEqual(intercity_cost("Car", 300, 250, 5, 0)["amount"], round(300 * 2 * 9 * 2))  # 2 vehicles

    def test_rooms(self):
        self.assertEqual((rooms_needed(1, 0), rooms_needed(2, 0), rooms_needed(3, 0), rooms_needed(2, 2)), (1, 1, 2, 2))

    def test_savings_are_quantified_and_lower_cost_is_cheaper(self):
        t = trip(travel_style="Luxury", budget=20000)
        r = estimate_budget(t, 600, 450)
        tips = savings_suggestions(t, r, 600, 450)
        self.assertEqual(tips[0]["category"], "Overall")
        self.assertTrue(any(x["saving"] > 0 for x in tips))
        self.assertLess(lower_cost_alternative(t, 600, 450)["total"], r["total"])


class ComparisonTests(unittest.TestCase):
    def _plan(self, dest, total, acts, km):
        return {"trip": {"destination": dest, "departure_date": "2027-01-01", "travellers": 2, "travel_style": "Budget", "budget": 50000},
                "budget": {"total": total, "per_person": total / 2, "status": "within", "days": 3, "categories": {"Transportation": 1, "Accommodation": 2, "Activities": 3, "Food": 4}},
                "itinerary": [{"activities": [{}] * acts, "travel_minutes": 30}] * 3, "routes": {"intercity": {"road_km": km, "road_min": km}, "totals": {"total_optimised_km": 10}}}

    def test_compare_and_explain(self):
        rows = build_comparison([("A", self._plan("Goa", 20000, 2, 500)), ("B", self._plan("Kerala", 30000, 3, 900))])
        text = " ".join(explain_differences(rows))
        self.assertIn("Cheapest:** A", text)
        self.assertIn("Most to do:** B", text)
        self.assertIn("| A |", to_markdown_report(rows, explain_differences(rows)))
        self.assertEqual(explain_differences(rows[:1]), ["Select at least two trips to compare."])


class WeatherLogicTests(unittest.TestCase):
    def test_suitability_and_alerts(self):
        good = {"temp_max": 28, "temp_min": 20, "rain_mm": 0, "pop": 0.0, "wind_max": 2}
        bad = {"temp_max": 40, "temp_min": 30, "rain_mm": 30, "pop": 0.9, "wind_max": 15, "date": "2027-01-01"}
        self.assertGreaterEqual(suitability(good)[0], 80)
        self.assertLess(suitability(bad)[0], 30)
        types = {a["type"] for a in derive_alerts([bad])}
        self.assertTrue({"Heavy rain likely", "Extreme heat", "Strong wind"} <= types)

    def test_aggregate_uses_local_date(self):
        # 20:00 UTC + 5.5h = next day 01:30 local
        payload = {"city": {"timezone": 19800}, "list": [{"dt": 1798833600, "main": {"temp_min": 20, "temp_max": 25}, "weather": [{"main": "Clear", "description": "clear"}], "pop": 0, "wind": {"speed": 1}}]}
        days = aggregate_forecast(payload)
        self.assertEqual(len(days), 1)
        self.assertEqual(days[0]["date"], "2027-01-02")


if __name__ == "__main__":
    unittest.main()
