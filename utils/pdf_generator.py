"""Professional PDF itinerary report (ReportLab).  Standard PDF fonts have no rupee glyph, so ₹ is printed as 'Rs.'"""
from __future__ import annotations

import io
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from config import get_settings

NAVY, TEAL, LIGHT = colors.HexColor("#0B1F3A"), colors.HexColor("#C6A66B"), colors.HexColor("#F7F3EA")


def _safe(text) -> str:
    """Make text safe for the built-in Helvetica font and for Paragraph markup."""
    t = str(text if text is not None else "").replace("₹", "Rs. ").replace("°", " deg ").replace("→", "->")
    t = t.encode("cp1252", "replace").decode("cp1252")
    return escape(t)


def _money(v, sym="Rs.") -> str:
    return "-" if v is None else f"{sym} {v:,.0f}"


def _styles():
    ss = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=ss["Title"], textColor=colors.white, fontSize=26, alignment=TA_CENTER, leading=30),
        "sub": ParagraphStyle("s", parent=ss["Normal"], textColor=colors.white, fontSize=11, alignment=TA_CENTER),
        "h1": ParagraphStyle("h1", parent=ss["Heading1"], textColor=NAVY, fontSize=15, spaceBefore=10, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=ss["Heading2"], textColor=TEAL, fontSize=12, spaceBefore=8, spaceAfter=3),
        "body": ParagraphStyle("b", parent=ss["Normal"], fontSize=9.5, leading=13),
        "small": ParagraphStyle("sm", parent=ss["Normal"], fontSize=8, leading=10, textColor=colors.HexColor("#555555")),
        "cell": ParagraphStyle("c", parent=ss["Normal"], fontSize=8.5, leading=10.5),
    }


def _table(rows, widths, header=True):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [("FONTSIZE", (0, 0), (-1, -1), 8.5), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
             ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT])]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]
    t.setStyle(TableStyle(style))
    return t


def _footer(canvas, doc):
    canvas.saveState()
    # Faint diagonal brand watermark; low contrast keeps report text readable.
    canvas.setFillColor(colors.HexColor("#E9E4D9"))
    canvas.setFillAlpha(0.34)
    canvas.setFont("Helvetica-Bold", 52)
    canvas.translate(A4[0] / 2, A4[1] / 2)
    canvas.rotate(32)
    canvas.drawCentredString(0, 0, "ORVEXA")
    canvas.rotate(-32)
    canvas.translate(-A4[0] / 2, -A4[1] / 2)
    canvas.setFillAlpha(1)
    canvas.setFillColor(NAVY)
    canvas.rect(0, 0, A4[0], 10 * mm, stroke=0, fill=1)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(15 * mm, 4 * mm, "ORVEXA - AI Travel Planning & Optimisation")
    canvas.drawRightString(A4[0] - 15 * mm, 4 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_trip_pdf(plan: dict, title: str | None = None) -> bytes:
    """Return the PDF bytes for a plan produced by the planning graph."""
    if not plan or not plan.get("trip"):
        raise ValueError("Cannot create a PDF: the plan is empty.")
    sym = "Rs." if get_settings().currency_symbol == "₹" else get_settings().currency_symbol
    st = _styles()
    trip, dest = plan["trip"], plan.get("destination") or {}
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=17 * mm,
                            title=title or f"ORVEXA - {trip['destination']}", author="ORVEXA")
    width = A4[0] - 30 * mm
    P = lambda text, style="body": Paragraph(_safe(text), st[style])  # noqa: E731
    story = []

    banner = Table([[Paragraph("ORVEXA", st["title"])], [Paragraph(_safe(title or f"{trip['start_location']} to {trip['destination']}"), st["sub"])],
                    [Paragraph(_safe(f"Generated {datetime.now():%d %b %Y}"), st["sub"])]], colWidths=[width])
    banner.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY), ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                                ("LINEBELOW", (0, -1), (-1, -1), 3, TEAL)]))
    story += [banner, Spacer(1, 8), P("Trip overview", "h1"), P(plan.get("overview", ""))]

    rows = [["Route", f"{trip['start_location']} -> {trip['destination']}"], ["Dates", f"{trip['departure_date']} to {trip['return_date']}"],
            ["Travellers", f"{trip['adults']} adult(s), {trip['children']} child(ren)"], ["Budget", _money(trip["budget"], sym)],
            ["Travel style", trip["travel_style"]], ["Transport", trip["transport"]], ["Stay preference", trip["accommodation_pref"]],
            ["Food", ", ".join(trip.get("food_prefs", []))], ["Interests", ", ".join(trip.get("interests", [])) or "-"]]
    if trip.get("special_requirements"):
        rows.append(["Special requirements", trip["special_requirements"]])
    story += [P("Traveller details", "h1"), _table([[P(a, "cell"), P(b, "cell")] for a, b in rows], [40 * mm, width - 40 * mm], header=False)]

    story.append(P("Destination", "h1"))
    story.append(P(dest.get("description") or "No verified description available."))
    if (dest.get("ai_insights") or {}).get("why_suitable"):
        story.append(P("AI-generated (unverified): " + dest["ai_insights"]["why_suitable"], "small"))

    story += [PageBreak(), P("Day-wise itinerary", "h1")]
    for day in plan.get("itinerary", []):
        block = [P(f"Day {day['day']} - {day['date']} - {day.get('theme', '')}", "h2")]
        if day["activities"]:
            data = [[P(h, "cell") for h in ("Time", "Activity", "Stay", "Travel", "Est. cost p.p.")]]
            for a in day["activities"]:
                data.append([P(f"{a.get('start_time', '')} ({a.get('slot', '')})", "cell"), P(a["name"] + (f" [{a['category']}]" if a.get("category") else ""), "cell"),
                             P(f"{a['duration_min']} min", "cell"), P(f"{a.get('travel_min', 0)} min / {a.get('travel_km', 0):.1f} km" if a.get("travel_min") else "-", "cell"),
                             P(_money(a.get("est_cost_pp", 0), sym), "cell")])
            block.append(_table(data, [30 * mm, 66 * mm, 20 * mm, 36 * mm, width - 152 * mm]))
        else:
            block.append(P("Free day - no verified attractions scheduled."))
        if day.get("lunch_break"):
            block.append(P(f"Lunch & rest: {day['lunch_break']['start']}-{day['lunch_break']['end']}", "small"))
        meals = "; ".join(f"{m['type']}: {m['name']}" + (f" ({m['cuisine']})" if m.get("cuisine") else "") for m in day.get("meals", []))
        if meals:
            block.append(P("Food (from OpenStreetMap): " + meals, "small"))
        if day.get("food_ideas"):
            block.append(P("AI food ideas (unverified): " + ", ".join(day["food_ideas"]), "small"))
        if day.get("tip"):
            block.append(P("Tip (AI-generated): " + day["tip"], "small"))
        block.append(P(f"Estimated day expense: {_money(day.get('est_total', 0), sym)} (activities {_money(day.get('est_activity_cost', 0), sym)}, "
                       f"food {_money(day.get('est_food_cost', 0), sym)}, local travel {_money(day.get('est_local_cost', 0), sym)})", "small"))
        story.append(KeepTogether(block))

    routes = plan.get("routes") or {}
    story.append(P("Route details", "h1"))
    ic = routes.get("intercity") or {}
    if ic.get("available"):
        story.append(P(f"{ic['from']} to {ic['to']}: about {ic['road_km']} km by road ({ic['road_min'] // 60}h {ic['road_min'] % 60:02d}m). Source: {ic['source']}"
                       f"{' (ESTIMATE)' if ic.get('is_estimate') else ''}."))
    rdata = [[P(h, "cell") for h in ("Day", "Stops", "Original km", "Optimised km", "Saved", "Method / source")]]
    for r in routes.get("days", []):
        rdata.append([P(str(r["day"]), "cell"), P(str(r["stops"]), "cell"), P(f"{r['original_km']:.1f}", "cell"), P(f"{r['optimised_km']:.1f}", "cell"),
                      P(f"{r['improvement_pct']:.0f}%", "cell"), P(f"{r['algorithm']} / {r['source']}{' (estimate)' if r['is_estimate'] else ''}", "cell")])
    if len(rdata) > 1:
        story.append(_table(rdata, [14 * mm, 16 * mm, 26 * mm, 28 * mm, 18 * mm, width - 102 * mm]))

    b = plan.get("budget") or {}
    story.append(P("Budget breakdown (estimates)", "h1"))
    if b:
        bdata = [[P("Category", "cell"), P("Amount", "cell"), P("Share", "cell")]]
        for k, v in b["categories"].items():
            bdata.append([P(k, "cell"), P(_money(v, sym), "cell"), P(f"{b['percentages'].get(k, 0)}%", "cell")])
        bdata.append([P("TOTAL", "cell"), P(_money(b["total"], sym), "cell"), P(f"{b['utilisation_pct']}% of budget", "cell")])
        story.append(_table(bdata, [70 * mm, 50 * mm, width - 120 * mm]))
        story.append(P(f"Per person: {_money(b['per_person'], sym)}. Budget {_money(b['budget'], sym)}; difference {_money(b['difference'], sym)}. "
                       "All figures are rate-based ESTIMATES, not live prices.", "small"))
        for a in b.get("alerts", []):
            story.append(P(f"Alert: {a['message']}", "small"))

    acc = plan.get("accommodation") or {}
    story.append(P("Accommodation recommendations", "h1"))
    for s in acc.get("verified_listings", [])[:5]:
        story.append(P(f"{s['name']} ({s['type']}) - est. {_money(s['est_price_range'][0], sym)} to {_money(s['est_price_range'][1], sym)} per night. {s['reason']}", "body"))
    for s in acc.get("ai_suggestions", []):
        story.append(P(f"{s['name']} (AI suggestion, not a verified listing): {s['reason']}", "body"))
    story.append(P(acc.get("disclaimer", "Availability is not confirmed."), "small"))

    story.append(P("Important travel notes", "h1"))
    notes = ["Prices are estimates; check live fares and rates before booking.", "Opening hours come from crowd-sourced OpenStreetMap data and may be wrong - verify locally.",
             "Carry ID, offline maps and travel insurance; check local rules and permits."]
    for d in (plan.get("weather") or {}).get("alerts", []):
        notes.append(f"Weather ({d['date']}): {d['type']} - {d['detail']} (derived from forecast, not an official warning).")
    ds = plan.get("data_sources") or {}
    notes += [f"Verified sources: {'; '.join(ds.get('verified', []))}"] if ds.get("verified") else []
    notes += [f"AI-generated content: {'; '.join(ds.get('ai_generated', []))}"] if ds.get("ai_generated") else []
    for n in notes:
        story.append(P("- " + n, "body"))
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
