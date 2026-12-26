r"""LangGraph workflow for ORVEXA.

START -> input_agent -> input_validator --(invalid)--> response_agent -> END
                              |(valid)
        planning_agent -> destination_agent -> itinerary_agent -> route_agent
              -> [budget_agent | accommodation_agent | weather_agent]   (run in PARALLEL, then join)
              -> validation_agent --(fixable issues & rounds left)--> correction_agent -> validation_agent
                                  \--(otherwise)--> response_agent -> END

NOTE: node names must differ from state keys (a LangGraph rule), hence the ``*_agent`` suffix.
"""
from __future__ import annotations

from typing import Any, Iterator

from agents.accommodation_agent import accommodation_agent
from agents.budget_agent import budget_agent
from agents.correction_agent import correction_agent
from agents.destination_agent import destination_agent
from agents.input_agent import after_input_validation, input_agent, input_validator
from agents.itinerary_agent import itinerary_agent
from agents.planning_agent import planning_agent
from agents.response_agent import response_agent
from agents.route_agent import route_agent
from agents.state import TravelState, initial_state
from agents.validation_agent import validation_agent
from agents.weather_agent import weather_agent
from config import get_settings

AGENT_LABELS = {
    "input_agent": "Understanding your request", "input_validator": "Validating input", "planning_agent": "Creating travel strategy",
    "destination_agent": "Researching destination", "itinerary_agent": "Generating itinerary", "route_agent": "Optimising routes",
    "budget_agent": "Analysing budget", "accommodation_agent": "Finding accommodation", "weather_agent": "Checking weather",
    "validation_agent": "Validating the plan", "correction_agent": "Correcting issues", "response_agent": "Preparing final plan",
}
_GRAPH = None


def after_validation(state: TravelState) -> str:
    """Conditional edge: correct only when there are fixable issues AND rounds remain (no infinite loops)."""
    report = state.get("validation_report") or {}
    if report.get("needs_correction") and state.get("retry_count", 0) < get_settings().max_correction_rounds:
        return "correct"
    return "finalise"


def build_graph():
    try:
        from langgraph.graph import END, START, StateGraph
    except ImportError as exc:  # pragma: no cover
        raise ImportError("LangGraph is not installed. Run: pip install -r requirements.txt") from exc
    g = StateGraph(TravelState)
    nodes = {"input_agent": input_agent, "input_validator": input_validator, "planning_agent": planning_agent,
             "destination_agent": destination_agent, "itinerary_agent": itinerary_agent, "route_agent": route_agent,
             "budget_agent": budget_agent, "accommodation_agent": accommodation_agent, "weather_agent": weather_agent,
             "validation_agent": validation_agent, "correction_agent": correction_agent, "response_agent": response_agent}
    for name, fn in nodes.items():
        g.add_node(name, fn)
    g.add_edge(START, "input_agent")
    g.add_edge("input_agent", "input_validator")
    g.add_conditional_edges("input_validator", after_input_validation, {"valid": "planning_agent", "invalid": "response_agent"})
    g.add_edge("planning_agent", "destination_agent")
    g.add_edge("destination_agent", "itinerary_agent")
    g.add_edge("itinerary_agent", "route_agent")
    for parallel in ("budget_agent", "accommodation_agent", "weather_agent"):   # fan-out
        g.add_edge("route_agent", parallel)
    g.add_edge(["budget_agent", "accommodation_agent", "weather_agent"], "validation_agent")  # join
    g.add_conditional_edges("validation_agent", after_validation, {"correct": "correction_agent", "finalise": "response_agent"})
    g.add_edge("correction_agent", "validation_agent")
    g.add_edge("response_agent", END)
    return g.compile()


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


RUN_CONFIG = {"recursion_limit": 40}


def run_planning(form_input: dict | None = None, user_request: str = "") -> dict:
    """Run the whole multi-agent workflow and return the final plan dict."""
    result: dict[str, Any] = get_graph().invoke(initial_state(form_input, user_request), config=RUN_CONFIG)
    return result["final_plan"]


def stream_planning(form_input: dict | None = None, user_request: str = "") -> Iterator[tuple[str, dict]]:
    """Yield (node_name, update) as each agent finishes; the last update of ``response_agent`` holds ``final_plan``."""
    for chunk in get_graph().stream(initial_state(form_input, user_request), config=RUN_CONFIG, stream_mode="updates"):
        for node, update in chunk.items():
            yield node, (update or {})
