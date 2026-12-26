import os
import tempfile
import unittest
from datetime import date, timedelta

from database.db import DatabaseError, get_connection
from database.repository import TripRepository


def trip(**o):
    d = date.today() + timedelta(days=20)
    base = {"start_location": "Hyderabad", "destination": "Goa", "departure_date": d.isoformat(), "return_date": (d + timedelta(days=3)).isoformat(),
            "adults": 2, "children": 1, "budget": 50000, "travel_style": "Family", "transport": "Train", "accommodation_pref": "Hotel",
            "food_prefs": ["Vegetarian"], "interests": ["Beaches", "Food"], "special_requirements": "none"}
    return {**base, **o}


PLAN = {"overview": "Test plan", "destination": {"name": "Goa", "lat": 15.49, "lon": 73.82, "description": "d"},
        "itinerary": [{"day": 1, "date": "2027-01-10", "activities": [{"name": "Fort", "lat": 1.0, "lon": 2.0, "duration_min": 60, "est_cost_pp": 50, "slot": "Morning"},
                                                                     {"name": "Beach", "lat": 1.1, "lon": 2.1, "duration_min": 90}]}],
        "budget": {"categories": {"Food": 100, "Transportation": 200}},
        "accommodation": {"verified_listings": [{"name": "Stay 1", "type": "Hotel", "est_price_range": [1000, 2000], "reason": "close", "verified": True}], "ai_suggestions": []}}


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "t.db")
        self.repo = TripRepository(self.path)

    def tearDown(self):
        self.dir.cleanup()

    def test_create_read_update_delete(self):
        tid = self.repo.create_trip(trip())
        t = self.repo.get_trip(tid)
        self.assertEqual((t["destination"], t["num_travellers"], t["status"]), ("Goa", 3, "Draft"))
        self.assertEqual([x["age_group"] for x in t["travellers"]], ["Adult", "Adult", "Child"])
        self.assertEqual(t["interests"], ["Beaches", "Food"])
        self.assertTrue(self.repo.update_trip(tid, {"adults": 3, "budget": 70000, "status": "Booked"}))
        t = self.repo.get_trip(tid)
        self.assertEqual((t["num_travellers"], t["budget"], t["status"], len(t["travellers"])), (4, 70000, "Booked", 4))
        self.assertTrue(self.repo.delete_trip(tid))
        self.assertIsNone(self.repo.get_trip(tid))
        self.assertFalse(self.repo.delete_trip(tid))

    def test_validation_errors(self):
        for bad in (trip(destination=""), trip(adults=0), trip(budget=-5), trip(return_date="2000-01-01"), trip(departure_date="garbage")):
            with self.assertRaises(ValueError):
                self.repo.create_trip(bad)
        with self.assertRaises(ValueError):
            self.repo.create_trip(trip(), status="Nope")
        tid = self.repo.create_trip(trip())
        with self.assertRaises(ValueError):
            self.repo.update_trip(tid, {"id": 99})
        with self.assertRaises(ValueError):
            self.repo.update_status(tid, "Invalid")
        self.assertFalse(self.repo.update_trip(9999, {"budget": 1}))

    def test_save_and_load_plan_and_normalised_tables(self):
        tid = self.repo.create_trip(trip())
        self.repo.save_plan(tid, PLAN)
        self.assertEqual(self.repo.load_plan(tid)["overview"], "Test plan")
        self.assertEqual(self.repo.get_trip(tid)["status"], "Planned")
        self.assertEqual([r["name"] for r in self.repo.get_itinerary_rows(tid)], ["Fort", "Beach"])
        self.assertEqual({r["category"] for r in self.repo.get_budget_rows(tid)}, {"Food", "Transportation"})
        self.assertEqual(self.repo.get_accommodation_rows(tid)[0]["name"], "Stay 1")
        with self.assertRaises(ValueError):
            self.repo.save_plan(999, PLAN)

    def test_resaving_replaces_budget_and_keeps_latest_plan(self):
        tid = self.repo.create_trip(trip())
        self.repo.save_plan(tid, PLAN)
        self.repo.save_plan(tid, {**PLAN, "overview": "v2", "budget": {"categories": {"Food": 5}}})
        self.assertEqual(self.repo.load_plan(tid)["overview"], "v2")
        self.assertEqual(len(self.repo.get_budget_rows(tid)), 1)

    def test_persistence_across_instances(self):
        tid = self.repo.create_trip(trip(destination="Kerala"))
        self.repo.save_plan(tid, PLAN)
        again = TripRepository(self.path)  # simulates an app restart
        self.assertEqual(again.get_trip(tid)["destination"], "Kerala")
        self.assertIsNotNone(again.load_plan(tid))

    def test_cascade_delete_and_foreign_keys(self):
        tid = self.repo.create_trip(trip())
        self.repo.save_plan(tid, PLAN)
        self.repo.delete_trip(tid)
        with get_connection(self.path) as c:
            for table in ("travellers", "itineraries", "budget_breakdowns", "saved_plans", "accommodation_recommendations"):
                self.assertEqual(c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0, table)

    def test_list_filter_search_and_stats(self):
        a = self.repo.create_trip(trip(destination="Goa"))
        b = self.repo.create_trip(trip(destination="Kerala"), status="Completed")
        self.assertEqual({t["id"] for t in self.repo.list_trips()}, {a, b})
        self.assertEqual([t["id"] for t in self.repo.list_trips("Completed")], [b])
        self.assertEqual([t["id"] for t in self.repo.list_trips(search="Kera")], [b])
        s = self.repo.stats()
        self.assertEqual((s["total_trips"], s["completed"], s["destinations"]), (2, 1, 2))

    def test_saved_destinations_and_preferences(self):
        self.repo.save_destination({"name": "Hampi", "description": "ruins"})
        self.repo.save_destination({"name": "Hampi", "description": "updated"})
        saved = self.repo.list_saved_destinations()
        self.assertEqual((len(saved), saved[0]["description"]), (1, "updated"))
        self.assertTrue(self.repo.delete_destination(saved[0]["id"]))
        with self.assertRaises(ValueError):
            self.repo.save_destination({"name": " "})
        self.repo.set_preference("home_city", "Hyderabad")
        self.repo.set_preference("home_city", "Pune")
        self.assertEqual(self.repo.get_preference("home_city"), "Pune")
        self.assertEqual(self.repo.get_preference("missing", 7), 7)
        self.assertEqual(self.repo.all_preferences(), {"home_city": "Pune"})

    def test_corrupted_plan_and_unopenable_db_raise_database_error(self):
        tid = self.repo.create_trip(trip())
        with get_connection(self.path) as c:
            c.execute("INSERT INTO saved_plans (trip_id, plan_json, created_at) VALUES (?, 'not json', 'x')", (tid,))
        with self.assertRaises(DatabaseError):
            self.repo.load_plan(tid)
        with self.assertRaises(DatabaseError):
            TripRepository(self.dir.name)  # a directory is not a database file


if __name__ == "__main__":
    unittest.main()
