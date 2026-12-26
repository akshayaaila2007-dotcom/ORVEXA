"""ORVEXA AI Travel Assistant - a second LangGraph that routes a chat message to the right specialist.

START -> classify_agent --(intent)--> one handler node -> END
Handlers reuse the same agents/services as the planner (full planning graph, route/budget/weather/places...).
"""
from __future__ import annotations

import re
from typing import Any, TypedDict

from agents.input_agent import heuristic_extract
from agents.itinerary_agent import regenerate_day
from agents.plan_ops import alternative_attractions, refresh_plan
from config import get_settings
from services import destination_catalog
from services.geocoding_service import geocode
from services.http_client import ServiceError
from services.llm_service import get_llm
from services.places_service import get_attractions, wikipedia_lookup
from services.weather_service import get_weather
from utils.helpers import fmt_money, haversine_km, parse_date
from utils.validators import FIELD_LABELS, validate_trip_input

INTENTS = ["plan_trip", "discover", "optimise", "reduce_cost", "alternatives", "modify_day", "nearby", "compare", "weather", "accommodation", "general"]
CAPABILITIES = ("I can plan a trip, find destinations for your budget, make your itinerary more efficient, cut costs, suggest alternative "
                "attractions, change a day, find places nearby, compare destinations, and answer weather or stay questions.")
CATEGORY_WORDS = {"beach": "beach", "museum": "museum", "temple": "temple / worship", "fort": "historic", "history": "historic", "park": "park / garden",
                  "adventure": "peak", "waterfall": "waterfall", "viewpoint": "viewpoint", "zoo": "zoo"}


class AssistantState(TypedDict, total=False):
    message: str
    history: list
    plan: dict | None
    pending: dict
    intent: str
    params: dict
    reply: str
    handled_by: str
    updated_plan: dict | None
    new_pending: dict
    classified_by: str


# ---------------------------------------------------------------- classification
def keyword_intent(msg: str, has_pending: bool) -> tuple[str, dict]:
    m, params = msg.lower(), {}
    if (day := re.search(r"\bday\s*(\d+)\b|\b(first|second|third|fourth|fifth)\s+day\b", m)):
        words = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
        params["day"] = int(day.group(1)) if day.group(1) else words[day.group(2)]
    if "compare" in m or re.search(r"\bvs\.?\b|\bversus\b", m):
        names = re.split(r"\s+(?:and|vs\.?|versus|with|or)\s+", re.sub(r"^.*?compare\s+", "", m, flags=re.I).split(" for ")[0].strip(" ?."))
        params["destinations"] = [n.strip().title() for n in names if n.strip()][:3]
        return "compare", params
    if params.get("day") and re.search(r"change|replace|modify|swap|redo|different|update|regenerate", m):
        params["instruction"] = msg
        return "modify_day", params
    if re.search(r"reduce|cheaper|save money|lower the cost|cut (?:my )?(?:costs?|expenses?)|expens", m):
        return "reduce_cost", params
    if re.search(r"efficien|optimi[sz]e|shorter route|less travel|backtrack", m):
        return "optimise", params
    if re.search(r"alternative (?:attraction|place|sight)|other (?:attraction|place|sight)|instead of", m):
        return "alternatives", params
    if re.search(r"\bnear(?:by| my| the)?\b|around here|close to", m):
        return "nearby", params
    if re.search(r"destinations?.*(budget|within|under)|where (?:can|should) i (?:go|travel)|suggest (?:a )?destinations?|find destinations?", m):
        return "discover", params
    if re.search(r"weather|rain|forecast|temperature", m):
        return "weather", params
    if re.search(r"hotel|stay|accommodation|hostel|resort", m):
        return "accommodation", params
    if re.search(r"\bplan\b|\btrip\b|itinerary for|\bgo to\b", m) or has_pending:
        return "plan_trip", params
    return "general", params


def classify_agent(state: AssistantState) -> dict:
    msg, has_pending = state["message"], bool(state.get("pending"))
    intent, params = keyword_intent(msg, has_pending)
    by = "keywords"
    llm = get_llm()
    if llm.enrichment_enabled():
        try:
            data = llm.complete_json(
                f"Classify a travel-assistant message. intent must be one of {INTENTS}. Return JSON {{\"intent\": str, \"params\": "
                "{\"destinations\": [str], \"day\": int|null, \"place\": str|null, \"interests\": [str], \"budget\": number|null, \"days\": int|null, "
                "\"instruction\": str|null}}. A short reply that answers a question about trip details while a plan is being collected is plan_trip.",
                f"Plan loaded: {bool(state.get('plan'))}. Collecting trip details: {has_pending}. Message: {msg}", required_keys=["intent"])
            if data.get("intent") in INTENTS:
                intent, by = data["intent"], "llm"
                params = {**params, **{k: v for k, v in (data.get("params") or {}).items() if v not in (None, "", [])}}
        except ServiceError:
            pass
    if intent in {"optimise", "reduce_cost", "alternatives", "modify_day", "accommodation"} and not state.get("plan") and not has_pending:
        pass  # handlers explain that a plan is needed
    return {"intent": intent, "params": params, "classified_by": by}


# ---------------------------------------------------------------- helpers
NEED_PLAN = "Please generate or open a trip first (Plan Your Trip or My Trips), then I can do that for you."


def _reply(text: str, by: str, plan: dict | None = None, pending: dict | None = None) -> dict:
    out: dict[str, Any] = {"reply": text, "handled_by": by}
    if plan is not None:
        out["updated_plan"] = plan
    if pending is not None:
        out["new_pending"] = pending
    return out


def route_intent(state: AssistantState) -> str:
    return state.get("intent", "general")


def _date_from_text(text: str):
    for m in re.finditer(r"\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}", text):
        if (d := parse_date(m.group(0))):
            return d.isoformat()
    return None


# ---------------------------------------------------------------- handlers
def plan_handler(state: AssistantState) -> dict:
    from agents.graph import run_planning  # local import: keeps this module light for tests
    msg, pending = state["message"], dict(state.get("pending") or {})
    extracted = heuristic_extract(msg)
    llm = get_llm()
    if llm.is_configured():
        try:
            from agents.input_agent import llm_extract
            extracted = {**extracted, **llm_extract(msg)}
        except ServiceError:
            pass
    if (d := _date_from_text(msg)) and "departure_date" not in extracted:
        extracted["departure_date"] = d
    check = validate_trip_input({**pending, **extracted})
    for field in check.missing:                        # use a short reply as the answer to the first missing field
        if field == "start_location" and "start_location" not in extracted and re.fullmatch(r"[A-Za-z .'-]{2,40}", msg.strip()):
            extracted["start_location"] = msg.strip()
        elif field == "budget" and "budget" not in extracted and re.fullmatch(r"\s*(?:₹|rs\.?)?\s*[\d,]+\s*", msg, re.I):
            extracted["budget"] = float(re.sub(r"[^\d]", "", msg))
        break
    merged = {**pending, **extracted}
    check = validate_trip_input(merged)
    if check.errors or check.missing:
        asks = [f"**{FIELD_LABELS.get(m, m)}**" for m in check.missing]
        text = ("I need a few more details to plan this: " + ", ".join(asks) + "." if asks else "")
        if check.errors:
            text += " " + " ".join(check.errors)
        return _reply(text.strip(), "Travel Input Understanding Agent", pending=merged)
    plan = run_planning(form_input=merged)
    if plan.get("status") == "needs_input":
        return _reply("I still need: " + ", ".join(plan.get("missing_fields", [])), "Travel Input Understanding Agent", pending=merged)
    sym = get_settings().currency_symbol
    b = plan["budget"]
    text = (f"Here's your plan. {plan['overview']}\n\nOpen the **Smart Itinerary**, **Route Optimisation**, **Budget** and **Weather** pages to explore it. "
            f"Budget status: {b['status']} (estimate {fmt_money(b['total'], sym)}).")
    return _reply(text, "Full planning graph (10 agents)", plan=plan, pending={})


def discover_handler(state: AssistantState) -> dict:
    p, msg = state.get("params", {}), state["message"]
    interests = p.get("interests") or [i for i in ("Beaches", "History", "Nature", "Adventure", "Food", "Temples & religion") if i.lower().split()[0] in msg.lower()]
    extracted = heuristic_extract(msg)
    budget, days = p.get("budget") or extracted.get("budget"), p.get("days") or extracted.get("num_days")
    plan_trip = (state.get("plan") or {}).get("trip", {})
    people = int(extracted.get("adults") or plan_trip.get("travellers") or 1)
    per_day = (budget / max(people, 1) / (days or 4)) if budget else None
    results = destination_catalog.filter_catalog(interests, per_day, days)[:5]
    if not results:
        return _reply("No curated destination matches those filters. Try a larger budget or fewer interests, or use **Explore Destinations**.", "Destination Discovery Agent")
    lines = [f"- **{d['name']}** - {', '.join(d['categories'][:3])}; ~{fmt_money(d['budget_pp_day'])}/person/day; best {d['best_season']}." for d in results]
    note = f" (filter: about {fmt_money(per_day)} per person per day)" if per_day else ""
    return _reply(f"Destinations that fit{note}:\n" + "\n".join(lines) + f"\n\n_{destination_catalog.SOURCE_LABEL}; figures are indicative estimates._", "Destination Discovery Agent")


def optimise_handler(state: AssistantState) -> dict:
    plan = state.get("plan")
    if not plan:
        return _reply(NEED_PLAN, "Route Optimisation Agent")
    before = plan["routes"]["totals"]
    new = refresh_plan(plan, optimise=True)
    after = new["routes"]["totals"]
    return _reply(f"Re-optimised every day's visiting order. In-city distance: **{before['total_optimised_km']} km -> {after['total_optimised_km']} km**, "
                  f"travel time {before['total_optimised_min']} -> {after['total_optimised_min']} min"
                  f"{' (estimates - no live routing)' if after['any_estimate'] else ''}.", "Route Optimisation Agent", plan=new)


def cost_handler(state: AssistantState) -> dict:
    plan = state.get("plan")
    if not plan:
        return _reply(NEED_PLAN, "Budget Analysis Agent")
    b, sym = plan["budget"], get_settings().currency_symbol
    tips = [f"- {t['tip']}" + (f" (about {fmt_money(t['saving'], sym)})" if t.get("saving") else "") for t in b.get("savings", [])[:5]]
    low = b.get("lower_cost_alternative")
    if low and low["total"] < b["total"]:
        extra = f"\n\nA lower-cost variant (Budget style, train/bus where sensible) would be about **{fmt_money(low['total'], sym)}** vs **{fmt_money(b['total'], sym)}** now."
    else:
        extra = "\n\nYour plan is already close to the cheapest variant I can estimate."
    if not tips:
        tips = ["- No big savings stand out; your estimate is already lean."]
    return _reply("Ways to reduce your estimated cost:\n" + "\n".join(tips) + extra + "\n\n_All amounts are estimates._", "Budget Analysis Agent")


def alternatives_handler(state: AssistantState) -> dict:
    plan = state.get("plan")
    if not plan:
        return _reply(NEED_PLAN, "Itinerary Generation Agent")
    alts = alternative_attractions(plan, state.get("params", {}).get("day"))
    if not alts:
        return _reply("There are no other attractions in the researched pool for this destination.", "Itinerary Generation Agent")
    lines = [f"- **{a['name']}** ({a['category']}) - {a.get('source', '')}" for a in alts]
    return _reply("Other attractions you could swap in:\n" + "\n".join(lines) + "\n\nUse the Smart Itinerary page to add one to a day.", "Itinerary Generation Agent")


def modify_day_handler(state: AssistantState) -> dict:
    plan, p = state.get("plan"), state.get("params", {})
    if not plan:
        return _reply(NEED_PLAN, "Itinerary Generation Agent")
    day = p.get("day")
    if not day:
        return _reply("Which day should I change? e.g. 'Change day 2'.", "Itinerary Generation Agent")
    text = (p.get("instruction") or state["message"]).lower()
    prefer = [cat for word, cat in CATEGORY_WORDS.items() if word in text]
    try:
        new = regenerate_day(plan, int(day), prefer_categories=prefer)
    except ValueError as exc:
        return _reply(str(exc), "Itinerary Generation Agent")
    new = refresh_plan(new, optimise=False)
    names = ", ".join(a["name"] for a in next(d for d in new["itinerary"] if d["day"] == int(day))["activities"]) or "no activities"
    return _reply(f"Rebuilt day {day}{' with a focus on ' + ', '.join(prefer) if prefer else ''}: {names}.", "Itinerary Generation Agent", plan=new)


def nearby_handler(state: AssistantState) -> dict:
    p, plan = state.get("params", {}), state.get("plan")
    place = p.get("place") or ((plan or {}).get("destination") or {}).get("name")
    if not place:
        m = re.search(r"\bnear(?:by)?\s+(?:to\s+)?([A-Za-z][A-Za-z .'-]+)", state["message"], re.I)
        place = m.group(1).strip(" ?.") if m else None
    if not place:
        return _reply("Near which place? Tell me a place name or open a trip first.", "Destination Research Agent")
    try:
        geo = geocode(place)
        if not geo:
            return _reply(f"I couldn't find '{place}' on the map.", "Destination Research Agent")
        items = get_attractions(geo["lat"], geo["lon"], radius_km=6, limit=8)
    except ServiceError as exc:
        return _reply(f"I couldn't look that up right now: {exc}", "Destination Research Agent")
    items = sorted(items, key=lambda a: haversine_km(geo["lat"], geo["lon"], a["lat"], a["lon"]))
    lines = [f"- **{a['name']}** ({a['category']}) - {haversine_km(geo['lat'], geo['lon'], a['lat'], a['lon']):.1f} km away (straight line)" for a in items]
    return _reply(f"Places near {place} (OpenStreetMap):\n" + ("\n".join(lines) if lines else "nothing found in 6 km."), "Destination Research Agent")


def compare_handler(state: AssistantState) -> dict:
    names = state.get("params", {}).get("destinations") or []
    rows, missing = [], []
    for n in names:
        d = destination_catalog.find(n)
        (rows if d else missing).append(d or n)
    if len(rows) < 2:
        return _reply("Tell me two destinations to compare, e.g. 'Compare Goa and Kerala for a family trip'. "
                      "I have curated data for: " + ", ".join(d["name"] for d in destination_catalog.load_catalog()) + ".", "Destination Discovery Agent")
    head = "| | " + " | ".join(r["name"] for r in rows) + " |\n|---|" + "---|" * len(rows)
    body = [("Best for", lambda r: ", ".join(r["categories"][:3])), ("Typical days", lambda r: f"{r['days'][0]}-{r['days'][1]}"),
            ("Budget / person / day", lambda r: fmt_money(r["budget_pp_day"])), ("Best season", lambda r: r["best_season"]),
            ("Family friendly", lambda r: "Yes" if r["family_friendly"] else "Less suited"), ("Highlights", lambda r: ", ".join(r["highlights"][:3]))]
    table = head + "\n" + "\n".join(f"| {label} | " + " | ".join(fn(r) for r in rows) + " |" for label, fn in body)
    text = table + f"\n\n_{destination_catalog.SOURCE_LABEL}._"
    llm = get_llm()
    if llm.enrichment_enabled():
        try:
            text += "\n\n**AI comparison (unverified):** " + llm.complete(
                "You are a travel advisor. Compare the destinations in 4-5 sentences using only the table provided and the traveller's context. "
                "Do not invent prices.", f"{state['message']}\n\n{table}", max_tokens=400)
        except ServiceError:
            pass
    if missing:
        text += f"\n\nNo curated data for: {', '.join(missing)}."
    return _reply(text, "Destination Discovery Agent")


def weather_handler(state: AssistantState) -> dict:
    plan = state.get("plan")
    if plan and (plan.get("weather") or {}).get("daily"):
        advice = plan["weather"].get("advice", [])
        lines = [f"- Day {a['day']} ({a['date']}): {a['condition']}, {a['temp_range'][0]}-{a['temp_range'][1]}°C - {a['advice']}" for a in advice]
        return _reply("Forecast for your travel dates (OpenWeather):\n" + "\n".join(lines), "Weather Intelligence Agent")
    place = state.get("params", {}).get("place") or ((plan or {}).get("destination") or {}).get("name")
    if not place:
        return _reply("Which place's weather do you want?", "Weather Intelligence Agent")
    try:
        geo = geocode(place)
        w = get_weather(geo["lat"], geo["lon"]) if geo else None
    except ServiceError as exc:
        return _reply(str(exc), "Weather Intelligence Agent")
    if not w or not w["available"] or not w.get("current"):
        return _reply((w or {}).get("note") or f"Could not find {place}.", "Weather Intelligence Agent")
    c = w["current"]
    return _reply(f"Right now in {place}: {c['temp']:.0f}°C (feels like {c['feels_like']:.0f}°C), {c['description']}.", "Weather Intelligence Agent")


def accommodation_handler(state: AssistantState) -> dict:
    plan = state.get("plan")
    if not plan:
        return _reply(NEED_PLAN, "Accommodation Agent")
    acc, sym = plan.get("accommodation") or {}, get_settings().currency_symbol
    lines = [f"- **{s['name']}** ({s['type']}) - est. {fmt_money(s['est_price_range'][0], sym)}-{fmt_money(s['est_price_range'][1], sym)}/night. {s['reason']}" for s in acc.get("verified_listings", [])[:4]]
    lines += [f"- *{s['name']}* (AI suggestion): {s['reason']}" for s in acc.get("ai_suggestions", [])[:3]]
    return _reply("Stay ideas:\n" + ("\n".join(lines) or "No listings found yet.") + f"\n\n_{acc.get('disclaimer', '')}_", "Accommodation Agent")


def general_handler(state: AssistantState) -> dict:
    llm = get_llm()
    if not llm.is_configured():
        return _reply(f"I'm ORVEXA's travel assistant. {CAPABILITIES} (Add an LLM key in Settings for open-ended travel questions.)", "General travel answer")
    plan = state.get("plan")
    ctx = f"Current trip: {plan['overview']}" if plan else "No trip loaded."
    history = "\n".join(f"{h['role']}: {h['content']}" for h in (state.get("history") or [])[-6:])
    try:
        text = llm.complete(
            "You are ORVEXA's travel assistant. Answer only travel-related questions concisely; if the question is not about travel, "
            "politely say you only help with trip planning. Never invent live prices, availability or weather.",
            f"{ctx}\n\nRecent conversation:\n{history}\n\nUser: {state['message']}", max_tokens=600)
    except ServiceError as exc:
        return _reply(f"I couldn't reach the AI service: {exc}", "General travel answer")
    return _reply(text, "General travel answer (AI, unverified)")


NODES = {"plan_trip": plan_handler, "discover": discover_handler, "optimise": optimise_handler, "reduce_cost": cost_handler,
         "alternatives": alternatives_handler, "modify_day": modify_day_handler, "nearby": nearby_handler, "compare": compare_handler,
         "weather": weather_handler, "accommodation": accommodation_handler, "general": general_handler}
_GRAPH = None


def build_assistant_graph():
    try:
        from langgraph.graph import END, START, StateGraph
    except ImportError as exc:  # pragma: no cover
        raise ImportError("LangGraph is not installed. Run: pip install -r requirements.txt") from exc
    g = StateGraph(AssistantState)
    g.add_node("classify_agent", classify_agent)
    for intent, fn in NODES.items():
        g.add_node(f"{intent}_handler", fn)
    g.add_edge(START, "classify_agent")
    g.add_conditional_edges("classify_agent", route_intent, {i: f"{i}_handler" for i in NODES})
    for intent in NODES:
        g.add_edge(f"{intent}_handler", END)
    return g.compile()


def run_assistant(message: str, history: list | None = None, plan: dict | None = None, pending: dict | None = None) -> dict:
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_assistant_graph()
    out = _GRAPH.invoke({"message": message.strip(), "history": history or [], "plan": plan, "pending": pending or {}}, config={"recursion_limit": 10})
    return {"reply": out.get("reply", ""), "handled_by": out.get("handled_by", ""), "intent": out.get("intent", ""),
            "updated_plan": out.get("updated_plan"), "pending": out.get("new_pending", pending or {})}
