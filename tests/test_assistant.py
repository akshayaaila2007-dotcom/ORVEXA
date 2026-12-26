import importlib.util
import unittest
from unittest import mock

from agents.assistant_graph import keyword_intent
from tests.fake_services import NetworkMockCase

HAS_LANGGRAPH = importlib.util.find_spec("langgraph") is not None


class IntentTests(unittest.TestCase):
    def test_examples_from_the_spec(self):
        cases = {"Plan a 5-day trip from Hyderabad to Goa": "plan_trip", "Find destinations within my budget": "discover", "Make my itinerary more efficient": "optimise",
                 "Reduce my travel expenses": "reduce_cost", "Suggest alternative attractions": "alternatives", "Change the second day of my itinerary": "modify_day",
                 "Find places near my current destination": "nearby", "Compare Goa and Kerala for a family trip": "compare", "what's the weather like": "weather"}
        for text, intent in cases.items():
            self.assertEqual(keyword_intent(text, False)[0], intent, text)
        self.assertEqual(keyword_intent("Change the second day of my itinerary", False)[1]["day"], 2)
        self.assertEqual(keyword_intent("Compare Goa and Kerala for a family trip", False)[1]["destinations"], ["Goa", "Kerala"])
        self.assertEqual(keyword_intent("1500", True)[0], "plan_trip")     # answer to a pending question
        self.assertEqual(keyword_intent("tell me a joke", False)[0], "general")


@unittest.skipUnless(HAS_LANGGRAPH, "langgraph is not installed")
class AssistantFlowTests(NetworkMockCase):
    def test_multi_turn_planning_then_edits(self):
        from agents.assistant_graph import run_assistant
        pending, plan = {}, None
        r = run_assistant("Plan a 4-day trip from Hyderabad to Goa", [], None, pending)
        self.assertEqual((r["intent"], r["updated_plan"]), ("plan_trip", None))
        self.assertIn("departure date", r["reply"])
        pending = r["pending"]
        r = run_assistant(self.dates[0].isoformat(), [], None, pending)
        self.assertIn("budget", r["reply"])
        r = run_assistant("60000", [], None, r["pending"])
        plan = r["updated_plan"]
        self.assertEqual(plan["status"], "complete")
        self.assertEqual(r["pending"], {})
        r = run_assistant("Change the second day of my itinerary to something with a beach", [], plan, {})
        self.assertEqual(r["intent"], "modify_day")
        self.assertIn("Rebuilt day 2", r["reply"])
        self.assertEqual(r["handled_by"], "Itinerary Generation Agent")
        self.assertNotEqual([a["name"] for a in r["updated_plan"]["itinerary"][1]["activities"]], [a["name"] for a in plan["itinerary"][1]["activities"]])
        self.assertIn("km", run_assistant("Make my itinerary more efficient", [], plan, {})["reply"])
        self.assertIn("estimates", run_assistant("Reduce my travel expenses", [], plan, {})["reply"])
        self.assertIn("| Goa | Kerala |", run_assistant("Compare Goa and Kerala for a family trip", [], plan, {})["reply"])
        self.assertIn("Places near", run_assistant("Find places near Goa", [], plan, {})["reply"])

    def test_plan_dependent_requests_without_plan_ask_for_one(self):
        from agents.assistant_graph import run_assistant
        for text in ("Make my itinerary more efficient", "Reduce my travel expenses", "Suggest alternative attractions"):
            self.assertIn("generate or open a trip", run_assistant(text, [], None, {})["reply"].lower())

    def test_general_question_without_llm_explains_capabilities(self):
        from agents.assistant_graph import run_assistant
        out = run_assistant("hello there", [], None, {})
        self.assertEqual(out["intent"], "general")
        self.assertIn("I can plan a trip", out["reply"])


if __name__ == "__main__":
    unittest.main()
