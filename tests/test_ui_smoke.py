"""Renders every Streamlit page against a fake `streamlit` (see tests/fake_streamlit.py) to catch NameErrors,
bad keys and wrong function signatures.  This does NOT replace opening the real app in a browser."""
import importlib
import importlib.util
import os
import tempfile
import unittest

from tests.fake_services import NetworkMockCase
from tests.fake_streamlit import Rerun, fake_ui

HAS_LANGGRAPH = importlib.util.find_spec("langgraph") is not None
PAGES = ["home", "plan_trip", "explore", "itinerary", "route_optimisation", "budget", "accommodation", "weather", "compare_trips", "assistant", "my_trips", "settings"]


@unittest.skipUnless(HAS_LANGGRAPH, "langgraph is not installed")
class PageSmokeTests(NetworkMockCase):
    def setUp(self):
        super().setUp()
        from agents.graph import run_planning
        self.plan = run_planning(self.form(children=1))
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["ORVEXA_DB_PATH"] = os.path.join(self.tmp.name, "ui.db")

    def tearDown(self):
        os.environ.pop("ORVEXA_DB_PATH", None)
        self.tmp.cleanup()
        super().tearDown()

    def render(self, page, clicks=None, state=None):
        with fake_ui(clicks, state) as st:
            try:
                importlib.import_module(f"pages.{page}").render()
            except Rerun:
                pass
            return st

    def test_every_page_renders_with_and_without_a_plan(self):
        for page in PAGES:
            for state in ({"current_plan": self.plan, "current_trip_id": None}, {}):
                with self.subTest(page=page, plan=bool(state)):
                    self.assertTrue(self.render(page, None, dict(state)).log)

    def test_generating_a_plan_from_the_form_and_saving_it(self):
        pre = {"prefill": {"start_location": "Hyderabad", "destination": "Goa", "departure_date": self.dates[0].isoformat(), "return_date": self.dates[-1].isoformat(), "budget": 50000}}
        st = self.render("plan_trip", {"🚀 Generate travel plan"}, pre)
        plan = st.session_state["current_plan"]
        self.assertEqual(plan["status"], "complete")
        st = self.render("plan_trip", {"💾 Save trip"}, {"current_plan": plan, "current_trip_id": None})
        self.assertTrue(any("Trip saved" in m for k, m in st.log if k == "success"))
        from database.repository import TripRepository
        repo = TripRepository(os.environ["ORVEXA_DB_PATH"])
        self.assertEqual(len(repo.list_trips()), 1)
        self.assertEqual(repo.load_plan(repo.list_trips()[0]["id"])["trip"]["destination"], "Goa")

    def test_edit_actions_update_the_plan(self):
        st = self.render("itinerary", {"Remove activity"}, {"current_plan": self.plan, "current_trip_id": None})
        new = st.session_state["current_plan"]
        before, after = (sum(len(d["activities"]) for d in p["itinerary"]) for p in (self.plan, new))
        self.assertEqual(after, before - 1)

    def test_invalid_form_shows_errors_not_a_plan(self):
        st = self.render("plan_trip", {"🚀 Generate travel plan"}, {})
        self.assertIsNone(st.session_state.get("current_plan"))
        self.assertTrue([m for k, m in st.log if k == "error"])


if __name__ == "__main__":
    unittest.main()
