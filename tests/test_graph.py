import importlib.util
import unittest
from datetime import timedelta
from unittest import mock

from tests.fake_services import NetworkMockCase

HAS_LANGGRAPH = importlib.util.find_spec("langgraph") is not None


@unittest.skipUnless(HAS_LANGGRAPH, "langgraph is not installed (pip install -r requirements.txt)")
class GraphTests(NetworkMockCase):
    def setUp(self):
        super().setUp()
        import agents.graph as g
        g._GRAPH = None  # rebuild for each test
        self.g = g

    def test_full_workflow_order_and_parallel_join(self):
        order = [n for n, _ in self.g.stream_planning(self.form())]
        self.assertEqual(order[:6], ["input_agent", "input_validator", "planning_agent", "destination_agent", "itinerary_agent", "route_agent"])
        self.assertEqual(set(order[6:9]), {"budget_agent", "accommodation_agent", "weather_agent"})  # fan-out
        self.assertEqual(order[9], "validation_agent")                                              # join
        self.assertEqual(order[-1], "response_agent")
        self.assertEqual(order.count("validation_agent"), 1)

    def test_final_plan_structure(self):
        plan = self.g.run_planning(self.form())
        self.assertEqual(plan["status"], "complete")
        for key in ("trip", "strategy", "destination", "itinerary", "routes", "budget", "accommodation", "weather", "validation", "data_sources", "trace"):
            self.assertIn(key, plan)
        self.assertTrue(plan["validation"]["passed"])
        self.assertEqual(plan["trace"][-1]["agent"], "Final Response")
        self.assertTrue(plan["weather"]["available"])
        self.assertEqual(len(plan["weather"]["daily"]), 4)

    def test_invalid_input_short_circuits_to_needs_input(self):
        order = [n for n, _ in self.g.stream_planning({"destination": "Goa"})]
        self.assertEqual(order, ["input_agent", "input_validator", "response_agent"])
        plan = self.g.run_planning({"destination": "Goa"})
        self.assertEqual(plan["status"], "needs_input")
        self.assertIn("budget", plan["missing_fields"])
        self.assertEqual(self.g.run_planning(self.form(return_date=(self.trip_start - timedelta(days=1)).isoformat()))["status"], "needs_input")

    def test_correction_loop_is_bounded(self):
        # Validation always sees a cap of 1 attraction per day, the correction agent cannot satisfy it -> must stop after N rounds.
        with mock.patch("agents.validation_agent._capacities", side_effect=lambda n, m: [1] * n):
            order = [n for n, _ in self.g.stream_planning(self.form())]
        rounds = self.g.get_settings().max_correction_rounds
        self.assertEqual(order.count("correction_agent"), rounds)
        self.assertEqual(order.count("validation_agent"), rounds + 1)
        self.assertEqual(order[-1], "response_agent")

    def test_unknown_destination_returns_partial_plan_with_errors(self):
        plan = self.g.run_planning(self.form(destination="Nowhere Land"))
        self.assertEqual(plan["status"], "partial")
        self.assertTrue(any("Could not find" in e for e in plan["errors"]))
        self.assertFalse(plan["destination"]["verified"])

    def test_missing_weather_key_does_not_break_plan(self):
        with mock.patch.dict("os.environ", {"OPENWEATHER_API_KEY": ""}):
            plan = self.g.run_planning(self.form())
        self.assertEqual(plan["status"], "complete")
        self.assertFalse(plan["weather"]["available"])
        self.assertIn("not configured", plan["weather"]["note"])
        self.assertEqual(plan["weather"]["daily"], [])           # nothing invented

    def test_places_outage_gives_empty_days_not_fake_ones(self):
        self.fail = {"overpass"}
        with mock.patch("services.http_client.requests.request", side_effect=__import__("tests.fake_services", fromlist=["x"]).make_fake_request({"overpass"}, self.dates)):
            plan = self.g.run_planning(self.form())
        self.assertEqual(sum(len(d["activities"]) for d in plan["itinerary"]), 0)
        self.assertEqual(plan["status"], "partial")
        self.assertTrue(any("Overpass" in e for e in plan["errors"]))

    def test_routing_outage_falls_back_to_flagged_estimates(self):
        with mock.patch("services.http_client.requests.request", side_effect=__import__("tests.fake_services", fromlist=["x"]).make_fake_request({"osrm"}, self.dates)):
            plan = self.g.run_planning(self.form())
        self.assertEqual(plan["status"], "complete")
        self.assertTrue(plan["routes"]["totals"]["any_estimate"])
        self.assertTrue(plan["budget"]["distance_is_estimate"])
        self.assertTrue(any("ESTIMATE" in w for w in plan["routes"]["warnings"]))
        self.assertTrue(any("straight-line" in s for s in plan["data_sources"]["estimated"]))

    def test_same_input_gives_same_plan(self):
        a, b = self.g.run_planning(self.form()), self.g.run_planning(self.form())
        names = lambda p: [[x["name"] for x in d["activities"]] for d in p["itinerary"]]  # noqa: E731
        self.assertEqual(names(a), names(b))
        self.assertEqual(a["budget"]["total"], b["budget"]["total"])

    def test_graph_uses_langgraph_state_graph(self):
        compiled = self.g.get_graph()
        self.assertTrue(hasattr(compiled, "invoke") and hasattr(compiled, "stream"))


if __name__ == "__main__":
    unittest.main()
