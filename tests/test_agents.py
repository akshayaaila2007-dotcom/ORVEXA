import json
import unittest
from datetime import date, timedelta
from unittest import mock

from agents import budget_agent, destination_agent, input_agent, itinerary_agent, planning_agent, route_agent
from agents.correction_agent import apply_corrections
from agents.itinerary_agent import _capacities, build_itinerary, regenerate_day, schedule_day
from agents.planning_agent import build_strategy
from agents.state import initial_state
from agents.validation_agent import validate_plan
from tests.fake_services import NetworkMockCase, requires_langgraph
from utils.helpers import hhmm_to_min
from utils.validators import validate_trip_input

TODAY = date(2026, 12, 21)


def form(**o):
    base = {"start_location": "Hyderabad", "destination": "Goa", "departure_date": "2027-01-10", "return_date": "2027-01-13", "adults": 2, "children": 0,
            "budget": 50000, "travel_style": "Cultural", "food_prefs": ["Vegetarian"], "interests": ["History"]}
    return {**base, **o}


class InputValidationTests(unittest.TestCase):
    def check(self, **o):
        return validate_trip_input(form(**o), today=TODAY)

    def test_valid_input_is_normalised(self):
        r = self.check(travel_style="family", adults="2", children="1", budget="60,000")
        self.assertTrue(r.ok, r.errors)
        self.assertEqual((r.cleaned["travel_style"], r.cleaned["travellers"], r.cleaned["budget"]), ("Family", 3, 60000.0))

    def test_travel_date_rules(self):
        self.assertTrue(any("past" in e for e in self.check(departure_date="2026-12-01", return_date="2026-12-05").errors))
        self.assertTrue(any("on or after" in e for e in self.check(return_date="2027-01-05").errors))
        self.assertTrue(any("30 days" in e for e in self.check(return_date="2027-03-30").errors))
        self.assertTrue(any("valid date" in e for e in self.check(departure_date="tomorrow").errors))
        self.assertTrue(self.check(departure_date="2026-12-21", return_date="2026-12-21").ok)  # today, one-day trip

    def test_num_days_fills_return_date(self):
        r = validate_trip_input({**form(), "return_date": "", "num_days": 5}, today=TODAY)
        self.assertEqual(r.cleaned["return_date"], "2027-01-14")

    def test_missing_and_bad_fields(self):
        r = validate_trip_input({"destination": "Goa"}, today=TODAY)
        self.assertEqual(set(r.missing), {"start_location", "departure_date", "return_date", "budget"})
        self.assertFalse(r.ok)
        self.assertTrue(any("different" in e for e in self.check(destination="hyderabad").errors))
        self.assertTrue(any("Budget" in e for e in self.check(budget="abc").errors))
        self.assertTrue(any("greater than zero" in e for e in self.check(budget=0).errors))
        self.assertTrue(any("travel style" in e for e in self.check(travel_style="Space").errors))
        self.assertTrue(any("adult" in e for e in self.check(adults=0).errors))

    def test_control_characters_stripped(self):
        self.assertEqual(self.check(destination="Go\x00a\n").cleaned["destination"], "Go a")

    def test_tight_budget_warning(self):
        self.assertTrue(self.check(budget=1500).warnings)


class InputAgentTests(unittest.TestCase):
    def test_heuristic_extraction(self):
        r = input_agent.heuristic_extract("Plan a 4 day trip from Pune to Jaipur for 3 people, budget Rs 80k, family")
        self.assertEqual((r["start_location"], r["destination"], r["num_days"], r["adults"], r["budget"], r["travel_style"]), ("Pune", "Jaipur", 4, 3, 80000.0, "Family"))
        self.assertNotIn("travel_style", input_agent.heuristic_extract("budget of 5000 to Goa"))

    def test_form_overrides_free_text_and_missing_is_reported(self):
        with mock.patch.dict("os.environ", {"GROQ_API_KEY": ""}):
            s = initial_state({"destination": "Kerala"}, "trip from Delhi to Goa for 3 days")
            raw = input_agent.input_agent(s)["trip_raw"]
        self.assertEqual((raw["destination"], raw["start_location"]), ("Kerala", "Delhi"))
        out = input_agent.input_validator({"trip_raw": raw})
        self.assertEqual(out["status"], "needs_input")
        self.assertIn("departure_date", out["missing_fields"])
        self.assertEqual(input_agent.after_input_validation(out), "invalid")


class PipelineAgentTests(NetworkMockCase):
    """Runs each agent in turn, feeding the previous agent's structured output into the next (agent communication)."""

    def run_chain(self, **over):
        state = initial_state(self.form(**over))
        merged = dict(state)
        for fn in (input_agent.input_agent, input_agent.input_validator, planning_agent.planning_agent, destination_agent.destination_agent,
                   itinerary_agent.itinerary_agent, route_agent.route_agent, budget_agent.budget_agent):
            update = fn(merged)
            for k, v in update.items():
                merged[k] = (merged.get(k, []) + v) if k in ("errors", "trace") else v
        return merged

    def test_agents_exchange_structured_state(self):
        s = self.run_chain()
        self.assertEqual(s["status"], "ok")
        self.assertEqual(s["strategy"]["days"], 4)
        self.assertTrue(s["destination_info"]["verified"])
        self.assertEqual(len(s["destination_info"]["attractions"]), 16)
        self.assertEqual(len(s["itinerary"]), 4)
        self.assertTrue(all(a["lat"] is not None for d in s["itinerary"] for a in d["activities"]))
        self.assertEqual(len(s["route_info"]["days"]), 4)
        self.assertEqual(sum(s["budget_analysis"]["categories"].values()), s["budget_analysis"]["total"])
        self.assertEqual([t["agent"] for t in s["trace"]][:3], ["Input Understanding", "Input Validation", "Travel Planning"])

    def test_itinerary_rules(self):
        s = self.run_chain(children=1)
        self.assertEqual(s["strategy"]["max_per_day"], 3)  # children -> relaxed
        names = [a["name"] for d in s["itinerary"] for a in d["activities"]]
        self.assertEqual(len(names), len(set(names)), "no attraction scheduled twice")
        caps = _capacities(4, 3)
        for d, cap in zip(s["itinerary"], caps):
            self.assertLessEqual(len(d["activities"]), cap)
            self.assertLessEqual(hhmm_to_min(d["day_end"]), 21 * 60 + 30)
            self.assertIn("lunch_break", d)
            self.assertEqual([a["start_time"] for a in d["activities"]], sorted(a["start_time"] for a in d["activities"]))
        self.assertEqual([d["date"] for d in s["itinerary"]], [(self.trip_start + timedelta(days=i)).isoformat() for i in range(4)])

    def test_vegetarian_meals_prefer_matching_restaurants(self):
        s = self.run_chain()
        meals = [m for d in s["itinerary"] for m in d["meals"]]
        self.assertTrue(meals)
        self.assertTrue(all(m["verified"] for m in meals))
        self.assertGreater(sum(m["diet_match"] for m in meals), 0)

    def test_route_agent_reduces_or_keeps_distance(self):
        s = self.run_chain()
        for r in s["route_info"]["days"]:
            self.assertLessEqual(r["optimised_km"], r["original_km"] + 1e-6)
            self.assertFalse(r["is_estimate"])
        self.assertEqual(s["route_info"]["intercity"]["source"], "OSRM public demo server")

    def test_regenerate_single_day_changes_only_that_day(self):
        s = self.run_chain()
        plan = {"trip": s["trip"], "strategy": s["strategy"], "destination": s["destination_info"], "itinerary": s["itinerary"],
                "routes": {"days": s["route_info"]["days"]}}
        new = regenerate_day(plan, 2)
        old_names = lambda p, i: [a["name"] for a in p["itinerary"][i]["activities"]]  # noqa: E731
        self.assertNotEqual(old_names(new, 1), old_names(plan, 1))
        for i in (0, 2, 3):
            self.assertEqual(old_names(new, i), old_names(plan, i))
        with self.assertRaises(ValueError):
            regenerate_day(plan, 99)

    def test_no_attractions_is_reported_not_faked(self):
        with mock.patch("agents.destination_agent.get_attractions", return_value=[]):
            s = self.run_chain()
        self.assertTrue(all(not d["activities"] for d in s["itinerary"]))
        self.assertTrue(any("No attractions" in e for e in s["errors"]))

    def test_validation_and_correction(self):
        s = self.run_chain()
        days = [dict(d, activities=list(d["activities"])) for d in s["itinerary"]]
        pool = s["destination_info"]["attractions"]
        extra = [itinerary_agent.make_activity(a) for a in pool[:5]]
        days[1]["activities"] = extra  # 5 activities > cap, and duplicates of others possible
        schedule_day(days[1])
        report = validate_plan(s["trip"], days, s["budget_analysis"], 4, [], s["destination_info"])
        codes = {i["code"] for i in report["issues"]}
        self.assertIn("OVERLOADED_DAY", codes)
        self.assertTrue(report["needs_correction"])
        fixed, pool_left, fixes, touched = apply_corrections(s["trip"], days, [], s["strategy"], s["destination_info"])
        self.assertTrue(fixes)
        for d, cap in zip(fixed, _capacities(4, 4)):
            self.assertLessEqual(len(d["activities"]), cap)
        names = [a["name"] for d in fixed for a in d["activities"]]
        self.assertEqual(len(names), len(set(names)))

    def test_budget_mismatch_is_an_error(self):
        s = self.run_chain()
        bad = dict(s["budget_analysis"], total=s["budget_analysis"]["total"] + 999)
        rep = validate_plan(s["trip"], s["itinerary"], bad, 4, [], s["destination_info"])
        self.assertFalse(rep["passed"])
        self.assertIn("BUDGET_SUM", {i["code"] for i in rep["issues"]})
        self.assertIn("NO_BUDGET", {i["code"] for i in validate_plan(s["trip"], s["itinerary"], None, 4, [], s["destination_info"])["issues"]})


@requires_langgraph
class LlmEnrichmentTests(NetworkMockCase):
    env = {**NetworkMockCase.env, "GROQ_API_KEY": "gk", "ORVEXA_LLM_ENRICHMENT": "true"}

    def fake_complete(self, system, user, **kw):
        if "planning strategy" in system:
            return json.dumps({"summary": "Relaxed cultural trip."})
        if "destination expert" in system:
            return json.dumps({"why_suitable": "Great beaches and heritage.", "highlights": ["Forts"], "local_tips": ["Rent a scooter"], "extra_attractions": []})
        if "travel editor" in system:
            return json.dumps({"days": [{"day": 1, "theme": "Arrival & beaches", "tip": "Carry water", "food_ideas": ["Fish curry"]}]})
        if "budget analyst" in system:
            return json.dumps({"summary": "Mostly accommodation.", "where_to_save": ["Choose guest houses"], "risks": []})
        if "accommodation advisor" in system:
            return json.dumps({"suggestions": [{"area": "Candolim", "type": "Guest house", "reason": "Quiet and central"}]})
        return "{}"

    def test_ai_content_is_used_and_labelled(self):
        from agents.graph import run_planning
        with mock.patch("services.llm_service.LLMService.complete", side_effect=self.fake_complete):
            plan = run_planning(self.form())
        ai = plan["data_sources"]["ai_generated"]
        for expected in ("Planning summary", "Destination insights", "Day themes, tips and food ideas", "Budget commentary", "Area / property-type suggestions"):
            self.assertIn(expected, ai)
        self.assertEqual(plan["itinerary"][0]["theme"], "Arrival & beaches")
        self.assertFalse(plan["accommodation"]["ai_suggestions"][0]["verified"])
        self.assertIn("not a verified listing", plan["accommodation"]["ai_suggestions"][0]["source"])

    def test_invalid_llm_json_is_retried_then_skipped_gracefully(self):
        from agents.graph import run_planning
        with mock.patch("services.llm_service.LLMService.complete", return_value="sorry, no json here") as c:
            plan = run_planning(self.form())
        self.assertEqual(plan["status"], "complete")          # the plan still completes
        self.assertTrue(any("skipped" in e for e in plan["errors"]))
        self.assertGreaterEqual(c.call_count, 2)               # retried with a repair prompt
        self.assertEqual(plan["data_sources"]["ai_generated"], [])

    def test_ai_extra_attractions_are_verified_on_the_map(self):
        info_fn = destination_agent.research_destination
        def complete(system, user, **kw):
            return json.dumps({"why_suitable": "x", "highlights": ["a"], "local_tips": [], "extra_attractions": ["Imaginary Palace", "Nowhere Fort"]})
        with mock.patch("agents.destination_agent.get_attractions", return_value=[]), mock.patch("services.llm_service.LLMService.complete", side_effect=complete):
            info, errors = info_fn("Goa", 3, [], "Budget")
        names = {a["name"]: a for a in info["attractions"]}
        self.assertIn("Imaginary Palace", names)                 # geocoded near Goa by the fake Nominatim
        self.assertNotIn("Nowhere Fort", names)                  # Nominatim finds nothing -> dropped
        self.assertFalse(names["Imaginary Palace"]["verified"])
        self.assertTrue(names["Imaginary Palace"]["source"].startswith("AI suggestion"))


if __name__ == "__main__":
    unittest.main()
