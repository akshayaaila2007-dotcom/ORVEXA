"""Shared LangGraph state.  Every agent reads from and writes partial updates to this TypedDict.

Keys written by agents that run in PARALLEL (budget / accommodation / weather) are all
different, and ``errors`` / ``trace`` use an ``operator.add`` reducer so parallel nodes can
append safely.
"""
from __future__ import annotations

import operator
from typing import Annotated, TypedDict

from utils.helpers import now_iso


class TravelState(TypedDict, total=False):
    # -- input ---------------------------------------------------------------
    user_request: str            # free-text request (optional)
    form_input: dict             # structured form values (optional)
    trip_raw: dict               # merged raw values (output of the input agent)
    trip: dict                   # validated, normalised trip requirements
    missing_fields: list
    validation_errors: list
    warnings: list
    status: str                  # ok | needs_input
    # -- agent outputs ---------------------------------------------------------
    strategy: dict               # travel planning agent
    destination_info: dict       # destination research agent (includes attraction pool)
    itinerary: list              # itinerary generation agent (list of day dicts)
    unscheduled: list            # attractions that did not fit
    route_info: dict             # route optimisation agent
    budget_analysis: dict        # budget agent
    accommodation: dict          # accommodation agent
    weather: dict                # weather agent
    validation_report: dict      # travel validation agent
    retry_count: int             # correction rounds used (prevents infinite loops)
    final_plan: dict             # final response agent
    # -- reducers --------------------------------------------------------------
    errors: Annotated[list, operator.add]
    trace: Annotated[list, operator.add]


def trace_entry(agent: str, message: str, **extra) -> dict:
    return {"agent": agent, "message": message, "time": now_iso(), **extra}


def initial_state(form_input: dict | None = None, user_request: str = "") -> TravelState:
    return TravelState(user_request=user_request or "", form_input=dict(form_input or {}), retry_count=0,
                       errors=[], trace=[], warnings=[], unscheduled=[])
