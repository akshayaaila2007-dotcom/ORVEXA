
import re
import html
import asyncio
import threading
import unicodedata
from io import BytesIO
from datetime import date, timedelta
from urllib.parse import quote_plus

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from teams.travel_team import create_travel_team


# ============================================================
# PAGE CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="ORVEXA | AI Travel Planner",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="collapsed"
)


# ============================================================
# THEME AND CUSTOM CSS
# ============================================================

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Playfair+Display:wght@600;700;800&display=swap');

    :root {
        --navy: #071321;
        --navy-light: #101f31;
        --navy-card: #122438;
        --input-bg: #142638;
        --teal: #16b8a6;
        --teal-dark: #0e8f83;
        --gold: #c9a66b;
        --gold-light: #e4c58e;
        --white: #f5f7fa;
        --muted: #a8b5c4;
        --border: #294257;
    }

    html, body,
    [data-testid="stAppViewContainer"],
    [data-testid="stMain"],
    [data-testid="stMainBlockContainer"] {
        background: var(--navy) !important;
        color: var(--white) !important;
        font-family: 'DM Sans', sans-serif;
    }

    [data-testid="stHeader"] {
        background: rgba(7, 19, 33, 0.95) !important;
    }

    .block-container {
        max-width: 1250px;
        padding-top: 1.5rem;
        padding-bottom: 2rem;
    }

    h1, h2, h3, h4, p, label {
        font-family: 'DM Sans', sans-serif;
    }

    /* HERO */

    .hero {
        text-align: center;
        padding: 38px 20px 32px;
        margin-bottom: 30px;
        border: 1px solid rgba(201, 166, 107, 0.35);
        border-radius: 20px;
        background:
            radial-gradient(
                circle at top,
                rgba(22, 184, 166, 0.15),
                transparent 55%
            ),
            linear-gradient(135deg, #10243a, #071321);
        box-shadow: 0 12px 35px rgba(0, 0, 0, 0.22);
    }

    .hero h1 {
        font-family: 'Playfair Display', serif;
        color: var(--gold-light);
        font-size: clamp(2.8rem, 6vw, 4.5rem);
        letter-spacing: 5px;
        margin: 0;
        font-weight: 800;
    }

    .hero p {
        color: var(--teal);
        letter-spacing: 2px;
        font-size: 1rem;
        margin-top: 8px;
        text-transform: uppercase;
    }

    .hero small {
        display: block;
        color: var(--muted);
        margin-top: 14px;
        font-size: 0.82rem;
    }

    .section-heading {
        color: var(--gold-light);
        font-family: 'Playfair Display', serif;
        font-size: 1.8rem;
        font-weight: 700;
        margin: 22px 0 18px;
    }

    /* FORM */

    [data-testid="stForm"] {
        background: linear-gradient(145deg, #102238, #0b1929) !important;
        border: 1px solid var(--border) !important;
        border-radius: 18px !important;
        padding: 25px !important;
    }

    [data-testid="stWidgetLabel"] label {
        color: #e6d4b2 !important;
        font-weight: 600 !important;
    }

    /* ========================================================
       ALL INPUT FIELDS - FIX BLACK BACKGROUNDS
       Covers text input, number input, date input,
       text area and select box.
       ======================================================== */

    [data-testid="stTextInput"] [data-baseweb="input"],
    [data-testid="stNumberInput"] [data-baseweb="input"],
    [data-testid="stDateInput"] [data-baseweb="input"],
    [data-testid="stTextArea"] [data-baseweb="textarea"],
    [data-testid="stSelectbox"] [data-baseweb="select"] > div,
    [data-testid="stTextInput"] [data-baseweb="base-input"],
    [data-testid="stNumberInput"] [data-baseweb="base-input"],
    [data-testid="stDateInput"] [data-baseweb="base-input"] {
        background: #142638 !important;
        background-color: #142638 !important;
        border: 1px solid #345064 !important;
        border-radius: 10px !important;
        box-shadow: none !important;
    }

    /* Actual typing areas */

    [data-testid="stTextInput"] input,
    [data-testid="stNumberInput"] input,
    [data-testid="stDateInput"] input,
    [data-testid="stTextArea"] textarea,
    [data-testid="stSelectbox"] input {
        background: #142638 !important;
        background-color: #142638 !important;
        color: #f5f7fa !important;
        -webkit-text-fill-color: #f5f7fa !important;
        border: none !important;
        box-shadow: none !important;
        caret-color: #16b8a6 !important;
    }

    /* Text area wrapper */

    [data-testid="stTextArea"] [data-baseweb="textarea"] {
        background: #142638 !important;
        background-color: #142638 !important;
        border: 1px solid #345064 !important;
        border-radius: 10px !important;
    }

    /* Text area itself */

    [data-testid="stTextArea"] textarea {
        background: #142638 !important;
        background-color: #142638 !important;
        color: #f5f7fa !important;
        -webkit-text-fill-color: #f5f7fa !important;
        caret-color: #16b8a6 !important;
    }

    /* Placeholder text */

    [data-testid="stTextInput"] input::placeholder,
    [data-testid="stTextArea"] textarea::placeholder {
        color: #a8b5c4 !important;
        -webkit-text-fill-color: #a8b5c4 !important;
        opacity: 1 !important;
    }

    /* Number input controls */

    [data-testid="stNumberInput"] button {
        background: #142638 !important;
        background-color: #142638 !important;
        color: #e4c58e !important;
        border-color: #345064 !important;
    }

    /* Select box arrow */

    [data-testid="stSelectbox"] svg {
        fill: #e4c58e !important;
        color: #e4c58e !important;
    }

    /* Focus effect */

    [data-testid="stTextInput"] [data-baseweb="input"]:focus-within,
    [data-testid="stNumberInput"] [data-baseweb="input"]:focus-within,
    [data-testid="stDateInput"] [data-baseweb="input"]:focus-within,
    [data-testid="stTextArea"] [data-baseweb="textarea"]:focus-within,
    [data-testid="stSelectbox"] [data-baseweb="select"]:focus-within {
        border: 1px solid #16b8a6 !important;
        box-shadow: 0 0 0 1px #16b8a6 !important;
    }

    /* Chrome autofill */

    input:-webkit-autofill,
    input:-webkit-autofill:hover,
    input:-webkit-autofill:focus,
    textarea:-webkit-autofill {
        -webkit-text-fill-color: #f5f7fa !important;
        -webkit-box-shadow: 0 0 0 1000px #142638 inset !important;
        transition: background-color 9999s ease-in-out 0s;
    }

    /* DATE INPUT */

    [data-testid="stDateInput"],
    [data-testid="stDateInput"] > div {
        width: 100% !important;
    }

    [data-testid="stDateInput"] button {
        color: #e4c58e !important;
        background: transparent !important;
        border: none !important;
    }

    [data-testid="stDateInput"] svg {
        fill: #e4c58e !important;
        color: #e4c58e !important;
    }

    /* DROPDOWN */

    div[role="listbox"],
    div[role="option"] {
        background: #102238 !important;
        color: #f5f7fa !important;
    }

    div[role="option"]:hover {
        background: #164153 !important;
    }

    /* BUTTONS */

    .stButton > button,
    .stFormSubmitButton > button,
    div[data-testid="stDownloadButton"] > button {
        background: linear-gradient(100deg, #0e8f83, #16b8a6) !important;
        color: #ffffff !important;
        border: 1px solid rgba(201, 166, 107, 0.65) !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
        min-height: 45px;
        transition: 0.2s ease;
    }

    .stButton > button:hover,
    .stFormSubmitButton > button:hover,
    div[data-testid="stDownloadButton"] > button:hover {
        background: linear-gradient(100deg, #16b8a6, #20cbb8) !important;
        border-color: var(--gold-light) !important;
        transform: translateY(-1px);
    }

    /* TABS */

    button[data-baseweb="tab"] {
        color: var(--muted) !important;
        font-weight: 600 !important;
    }

    button[data-baseweb="tab"][aria-selected="true"] {
        color: var(--gold-light) !important;
        border-bottom-color: var(--teal) !important;
    }

    [data-baseweb="tab-highlight"] {
        background-color: var(--teal) !important;
    }

    /* METRICS */

    [data-testid="stMetric"] {
        background: #102238 !important;
        border: 1px solid var(--border);
        border-radius: 12px;
        padding: 15px;
    }

    [data-testid="stMetricLabel"] {
        color: var(--gold-light) !important;
    }

    [data-testid="stMetricValue"] {
        color: #ffffff !important;
    }

    /* EXPANDERS */

    [data-testid="stExpander"] {
        background: #102238 !important;
        border: 1px solid var(--border);
        border-radius: 12px;
    }

    [data-testid="stExpander"] summary {
        color: var(--gold-light) !important;
    }

    /* GENERAL */

    [data-testid="stAlert"] {
        border-radius: 10px;
    }

    [data-testid="stCaptionContainer"] {
        color: var(--muted) !important;
    }

    hr {
        border-color: var(--border) !important;
    }

    .footer {
        text-align: center;
        padding: 22px 10px;
        margin-top: 45px;
        color: var(--gold-light);
        border-top: 1px solid var(--border);
        letter-spacing: 1.5px;
        font-size: 0.78rem;
    }

    /* MOBILE */

    @media (max-width: 700px) {
        .hero {
            padding: 28px 12px;
        }

        .hero p {
            font-size: 0.8rem;
            letter-spacing: 1px;
        }

        [data-testid="stForm"] {
            padding: 15px !important;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# HERO
# ============================================================

st.markdown(
    """
    <div class="hero">
        <h1>ORVEXA ✈️</h1>
        <p>Discover More. Explore Further. Travel Smarter.</p>
        <small>Your AI-powered personal travel planning companion</small>
    </div>
    """,
    unsafe_allow_html=True,
)


# ============================================================
# SESSION STATE
# ============================================================

if "travel_plan" not in st.session_state:
    st.session_state.travel_plan = ""

if "travel_details" not in st.session_state:
    st.session_state.travel_details = {}

if "debug_messages" not in st.session_state:
    st.session_state.debug_messages = []

if "generation_error" not in st.session_state:
    st.session_state.generation_error = None


# ============================================================
# ASYNC AI GENERATION
# ============================================================


# ============================================================
# PERSISTENT ASYNC EVENT LOOP FOR AUTOGEN
# ============================================================

@st.cache_resource
def get_async_runtime():
    """
    Create one persistent event loop for AutoGen.
    Keep it running across Streamlit reruns.
    """

    loop = asyncio.new_event_loop()
    ready = threading.Event()

    def loop_worker():
        asyncio.set_event_loop(loop)
        ready.set()
        loop.run_forever()

    thread = threading.Thread(
        target=loop_worker,
        daemon=True,
        name="ORVEXA-AsyncLoop"
    )

    thread.start()
    ready.wait()

    # Agents are shared, so serialize their execution.
    lock = threading.Lock()

    return loop, lock


def run_async_task(coroutine):
    """
    Submit AutoGen tasks to the persistent event loop.
    Avoid closing the loop after every generation.
    """

    loop, lock = get_async_runtime()

    if loop.is_closed() or not loop.is_running():
        coroutine.close()
        raise RuntimeError(
            "ORVEXA background event loop is not running. "
            "Please restart the Streamlit application."
        )

    with lock:

        future = asyncio.run_coroutine_threadsafe(
            coroutine,
            loop
        )

        try:
            return future.result()

        except Exception:
            future.cancel()
            raise


async def generate_plan_async(prompt):
    team = create_travel_team()

    result = await team.run(task=prompt)

    messages = getattr(result, "messages", [])

    debug = []

    for message in messages:
        content = getattr(message, "content", "")

        if isinstance(content, str) and content.strip():
            debug.append(
                f"{getattr(message, 'source', 'agent')}:\n{content}"
            )

    usable_messages = []

    for message in messages:
        content = getattr(message, "content", "")

        if isinstance(content, str) and content.strip():
            usable_messages.append(content.strip())

    if not usable_messages:
        raise RuntimeError(
            "The AI team did not return a usable travel plan."
        )

    return usable_messages[-1], debug


# ============================================================
# PROMPT BUILDER
# ============================================================

def build_prompt(details):

    return f"""
You are ORVEXA, an expert AI travel planner.

Create a complete, practical and visually organized travel plan.

TRAVELLER DETAILS:

Starting location: {details['origin']}
Destination: {details['destination']}
Departure date: {details['departure']}
Return date: {details['return']}
Duration: {details['duration']} days
Number of travellers: {details['travellers']}
Total group budget: INR {details['budget']}
Transport preference: {details['transport']}
Travel style: {details['style']}
Accommodation preference: {details['accommodation']}
Additional preferences: {details['preferences']}

IMPORTANT INSTRUCTIONS:

1. Respect the user's total group budget.
2. Use the requested dates and duration.
3. Provide realistic travel suggestions.
4. Do not invent confirmed bookings, hotel availability,
   transport schedules or exact live prices.
5. Mark uncertain prices as estimates.
6. Give practical suggestions for the selected destination.
7. Keep the answer concise, structured and useful.
8. Do not use HTML.
9. Do not use Markdown tables.
10. Make the plan easy to display in a travel dashboard.

USE THESE EXACT SECTION HEADINGS:

Trip Overview

Destination Highlights

Day-Wise Itinerary

Journey Connections

Accommodation

Food Recommendations

Budget Breakdown

Travel Tips

IMAGE SEARCH KEYWORDS

MAP LOCATIONS

CONTENT REQUIREMENTS:

Trip Overview:
Give a short introduction, destination, duration and trip summary.

Destination Highlights:
Suggest important attractions and experiences.

Day-Wise Itinerary:
Organize activities day by day.
Include morning, afternoon and evening suggestions.
Include food suggestions and approximate daily expenses.

Journey Connections:
Explain practical ways to travel from the starting location
to the destination and between major locations.

Accommodation:
Suggest suitable accommodation areas and types.
Do not claim availability or confirmed prices.

Food Recommendations:
Suggest local dishes and food experiences.

Budget Breakdown:
Include transport, accommodation, food, activities,
local travel and miscellaneous expenses.
The total must be mathematically consistent with the group budget.
Clearly distinguish estimates from verified prices.

Travel Tips:
Include weather, packing, safety, local transport and useful advice.

IMAGE SEARCH KEYWORDS:
Provide 4 to 6 image-search phrases related to the destination.

MAP LOCATIONS:
List important places in the recommended visit order.

Finish the final response with the word stop.
"""


# ============================================================
# RESPONSE CLEANING AND SECTION EXTRACTION
# ============================================================

SECTION_NAMES = [
    "Trip Overview",
    "Destination Highlights",
    "Day-Wise Itinerary",
    "Journey Connections",
    "Accommodation",
    "Food Recommendations",
    "Budget Breakdown",
    "Travel Tips",
    "IMAGE SEARCH KEYWORDS",
    "MAP LOCATIONS",
]


def clean_response(text):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    text = re.sub(r"```(?:markdown)?", "", text)
    text = text.replace("```", "")
    text = re.sub(r"(?im)^\s*stop\s*$", "", text)
    return text.strip()


def normalize_heading(line):
    cleaned = re.sub(r"[*#:`]", "", line).strip()
    cleaned = cleaned.rstrip(":").strip()

    for name in SECTION_NAMES:
        if cleaned.lower() == name.lower():
            return name

    return None


def extract_sections(text):

    sections = {}
    current_section = None
    buffer = []

    for line in text.splitlines():

        heading = normalize_heading(line)

        if heading:

            if current_section:
                sections[current_section] = "\n".join(buffer).strip()

            current_section = heading
            buffer = []

        elif current_section:
            buffer.append(line)

    if current_section:
        sections[current_section] = "\n".join(buffer).strip()

    return sections


def add_fallback_sections(sections, original_text):

    if not sections.get("Trip Overview"):
        sections["Trip Overview"] = (
            "Your personalized ORVEXA travel plan is ready.\n\n"
            + original_text[:1200]
        )

    for section in SECTION_NAMES:
        if section not in sections:
            sections[section] = (
                "Suggestions for this section are included "
                "in the overall travel plan."
            )

    return sections


# ============================================================
# CONTENT DISPLAY HELPERS
# ============================================================

def display_content(content):

    if not content:
        st.info("No information available for this section.")
        return

    lines = content.splitlines()

    for line in lines:

        line = line.strip()

        if not line:
            continue

        line = re.sub(r"^\s*[-*•]\s*", "", line)

        if re.match(r"(?i)^day\s+\d+", line):
            st.markdown(
                f"### <span style='color:#e4c58e'>{html.escape(line)}</span>",
                unsafe_allow_html=True
            )

        elif re.match(r"(?i)^(morning|afternoon|evening|night)\b", line):
            st.markdown(
                f"**<span style='color:#16b8a6'>{html.escape(line)}</span>**",
                unsafe_allow_html=True
            )

        else:
            st.markdown("- " + line)


def display_section(title, content):

    st.markdown(
        f"""
        <h3 style="
            color:#e4c58e;
            font-family:'Playfair Display',serif;
            margin-top:15px;">
            {html.escape(title)}
        </h3>
        """,
        unsafe_allow_html=True
    )

    display_content(content)


# ============================================================
# IMAGE AND MAP HELPERS
# ============================================================

def get_image_keywords(content):

    keywords = []

    for line in content.splitlines():

        line = re.sub(r"^\s*[-*•\d.]+\s*", "", line).strip()

        if line and len(line) > 2:
            keywords.append(line)

    return keywords[:6]


def get_map_stops(content):

    stops = []

    for line in content.splitlines():

        line = re.sub(r"^\s*[-*•\d.]+\s*", "", line).strip()

        if line and len(line) > 2:
            stops.append(line)

    return stops[:10]


def create_google_maps_url(destination):

    return (
        "https://www.google.com/maps/search/?api=1&query="
        + quote_plus(destination)
    )


# ============================================================
# PDF TEXT SAFETY
# ============================================================

def pdf_safe_text(value):
    """
    Make text safe for ReportLab's built-in Helvetica fonts.
    This avoids many PDF failures caused by unsupported
    emoji and Unicode characters.
    """
    value = str(value)

    replacements = {
        "₹": "INR ",
        "—": "-",
        "–": "-",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "•": "-",
        "→": "->",
        "✈️": "",
        "📍": "",
        "📸": "",
        "💰": "",
    }

    for old, new in replacements.items():
        value = value.replace(old, new)

    value = unicodedata.normalize("NFKD", value)
    value = value.encode("ascii", "replace").decode("ascii")

    return html.escape(value, quote=False)


# ============================================================
# PDF GENERATION
# ============================================================




def create_pdf(details, plan):

    from io import BytesIO
    import re
    import unicodedata
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer,
        PageBreak,
        HRFlowable,
        Table,
        TableStyle,
        KeepTogether,
    )

    buffer = BytesIO()

    # =====================================================
    # ORVEXA COLOURS
    # =====================================================

    navy = colors.HexColor("#071321")
    navy_light = colors.HexColor("#122438")
    teal = colors.HexColor("#16B8A6")
    gold = colors.HexColor("#C9A66B")
    light_gold = colors.HexColor("#E4C58E")

    dark_text = colors.HexColor("#263445")
    muted = colors.HexColor("#64748B")
    light_bg = colors.HexColor("#F4F7F8")
    white = colors.white
    border = colors.HexColor("#DCE5EA")

    # =====================================================
    # TEXT CLEANING
    # =====================================================

    def clean_text(value):

        value = str(value or "")
        value = unicodedata.normalize("NFKD", value)

        replacements = {
            "₹": "INR ",
            "€": "EUR ",
            "£": "GBP ",
            "»": "approximately ",
            "→": " to ",
            "–": "-",
            "—": "-",
            "’": "'",
            "‘": "'",
            "“": '"',
            "”": '"',
            "…": "...",
            "\u00a0": " ",
            "\u200b": "",
            "\ufeff": "",
            "\t": " ",
            "✓": "Yes",
            "✔": "Yes",
            "✗": "No",
            "×": "x",
            "•": "- ",
            "●": "- ",
            "▪": "- ",
            "▫": "- ",
            "◦": "- ",
            "‣": "- ",
            "⁃": "- ",
            "∙": "",
            "·": "",
        }

        for old, new in replacements.items():
            value = value.replace(old, new)

        # Remove emoji and unsupported characters.
        # This prevents missing-glyph boxes and unclear symbols
        # when using standard ReportLab Helvetica fonts.
        value = value.encode("ascii", "ignore").decode("ascii")

        # Repair known corrupted words.
        word_fixes = {
            "cottonnloom": "cotton-loom",
            "checknin": "check-in",
            "homencooked": "home-cooked",
            "autonrickshaw": "auto-rickshaw",
            "roundntrip": "round-trip",
            "interncity": "intercity",
            "familyncooked": "family-cooked",
            "guestnhouse": "guesthouse",
            "budgetnfriendly": "budget-friendly",
            "midnrange": "mid-range",
            "selfndrive": "self-drive",
            "ennroute": "en-route",
            "airnconditioned": "air-conditioned",
            "highwa": "highway",
            "WinFi": "Wi-Fi",
            "2nstar": "2-star",
            "hotelnarranged": "hotel-arranged",
        }

        for old, new in word_fixes.items():
            value = re.sub(
                re.escape(old),
                new,
                value,
                flags=re.IGNORECASE
            )

        value = re.sub(
            r"\bBudget\s*n\s*friendly\b",
            "Budget-friendly",
            value,
            flags=re.IGNORECASE
        )

        value = re.sub(
            r"\bcheck\s*n\s*in\b",
            "check-in",
            value,
            flags=re.IGNORECASE
        )

        # Remove unwanted control characters.
        value = "".join(
            char for char in value
            if char in "\n\r" or ord(char) >= 32
        )

        # Normalize spaces without damaging line breaks.
        value = re.sub(r"[ ]{2,}", " ", value)

        return value.strip()

    # =====================================================
    # MARKDOWN FORMATTING
    # =====================================================

    def format_markdown(value):

        value = clean_text(value)
        value = escape(value)

        value = re.sub(
            r"\*\*(.+?)\*\*",
            r"<b>\1</b>",
            value
        )

        value = re.sub(
            r"(?<!\*)\*([^*]+)\*(?!\*)",
            r"<i>\1</i>",
            value
        )

        value = value.replace("**", "")
        value = value.replace("__", "")
        value = value.replace("`", "")

        return value

    # =====================================================
    # BUDGET FORMATTING
    # =====================================================

    def format_budget(value):

        value = str(value or "0").strip()

        if not value:
            return "INR 0"

        if re.search(r"[A-Za-z]", value):
            return clean_text(value)

        number = re.sub(r"[^\d.]", "", value)

        try:
            return "INR {:,}".format(int(float(number)))
        except (ValueError, TypeError):
            return clean_text(value)

    # =====================================================
    # PAGE HEADER, FOOTER AND WATERMARK
    # =====================================================

    def page_design(canvas, doc):

        canvas.saveState()

        width, height = A4

        # Light diagonal watermark behind page content.
        canvas.saveState()

        try:
            canvas.setFillAlpha(0.012)
        except AttributeError:
            pass

        canvas.setFillColor(colors.HexColor("#AAB8C2"))
        canvas.setFont("Helvetica-Bold", 38)

        canvas.translate(width / 2, height / 2)
        canvas.rotate(35)
        canvas.drawCentredString(0, 0, "ORVEXA")

        canvas.restoreState()
        # Top header.
        canvas.setFillColor(navy)
        canvas.rect(
            0,
            height - 19 * mm,
            width,
            19 * mm,
            fill=1,
            stroke=0
        )

        canvas.setFillColor(light_gold)
        canvas.setFont("Helvetica-Bold", 14)

        canvas.drawString(
            20 * mm,
            height - 12 * mm,
            "ORVEXA"
        )

        canvas.setFillColor(teal)
        canvas.setFont("Helvetica", 8)

        canvas.drawRightString(
            width - 20 * mm,
            height - 12 * mm,
            "AI TRAVEL PLANNER"
        )

        # Footer line.
        canvas.setStrokeColor(gold)
        canvas.setLineWidth(0.7)

        canvas.line(
            20 * mm,
            16 * mm,
            width - 20 * mm,
            16 * mm
        )

        # Footer text.
        canvas.setFillColor(muted)
        canvas.setFont("Helvetica", 7)

        canvas.drawString(
            20 * mm,
            10 * mm,
            "DISCOVER MORE. EXPLORE FURTHER. TRAVEL SMARTER."
        )

        canvas.drawRightString(
            width - 20 * mm,
            10 * mm,
            "PAGE " + str(doc.page)
        )

        canvas.restoreState()

    # =====================================================
    # PDF STYLES
    # =====================================================

    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="ORVEXACover",
        fontName="Helvetica-Bold",
        fontSize=28,
        leading=37,
        alignment=TA_CENTER,
        textColor=navy,
        spaceAfter=14
    ))

    styles.add(ParagraphStyle(
        name="ORVEXASubtitle",
        fontName="Helvetica",
        fontSize=10,
        leading=16,
        alignment=TA_CENTER,
        textColor=muted
    ))

    styles.add(ParagraphStyle(
        name="ORVEXASection",
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=19,
        textColor=navy,
        spaceBefore=15,
        spaceAfter=9,
        keepWithNext=True
    ))

    styles.add(ParagraphStyle(
        name="ORVEXADay",
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=15,
        textColor=teal,
        spaceBefore=9,
        spaceAfter=5,
        keepWithNext=True
    ))

    styles.add(ParagraphStyle(
        name="ORVEXABody",
        fontName="Helvetica",
        fontSize=9,
        leading=14,
        textColor=dark_text,
        alignment=TA_LEFT,
        spaceAfter=6,
        splitLongWords=1,
        allowWidows=0,
        allowOrphans=0
    ))

    styles.add(ParagraphStyle(
        name="ORVEXABullet",
        fontName="Helvetica",
        fontSize=9,
        leading=14,
        textColor=dark_text,
        leftIndent=12,
        firstLineIndent=-8,
        spaceAfter=5
    ))

    styles.add(ParagraphStyle(
        name="ORVEXATableHeader",
        fontName="Helvetica-Bold",
        fontSize=7.5,
        leading=10,
        textColor=white
    ))

    styles.add(ParagraphStyle(
        name="ORVEXATableCell",
        fontName="Helvetica",
        fontSize=7.5,
        leading=10,
        textColor=dark_text,
        splitLongWords=1
    ))

    styles.add(ParagraphStyle(
        name="ORVEXASmall",
        fontName="Helvetica",
        fontSize=8,
        leading=12,
        textColor=muted
    ))

    styles.add(ParagraphStyle(
        name="ORVEXAClosing",
        fontName="Helvetica-Bold",
        fontSize=30,
        leading=38,
        alignment=TA_CENTER,
        textColor=teal
    ))

    # =====================================================
    # MARKDOWN TABLE CONVERSION
    # =====================================================

    def make_pdf_table(lines):

        rows = []

        for line in lines:

            line = line.strip()

            if not line.startswith("|"):
                continue

            cells = [
                cell.strip()
                for cell in line.strip("|").split("|")
            ]

            if all(
                re.fullmatch(r"[\s:-]+", cell or "-")
                for cell in cells
            ):
                continue

            rows.append(cells)

        if not rows:
            return None

        column_count = max(len(row) for row in rows)

        normalized_rows = []

        for row_index, row in enumerate(rows):

            row = row + [""] * (column_count - len(row))
            formatted_row = []

            for cell in row:

                cell_style = (
                    styles["ORVEXATableHeader"]
                    if row_index == 0
                    else styles["ORVEXATableCell"]
                )

                formatted_row.append(
                    Paragraph(
                        format_markdown(cell),
                        cell_style
                    )
                )

            normalized_rows.append(formatted_row)

        available_width = A4[0] - 40 * mm

        # Keep columns equal and within the page width.
        column_width = available_width / column_count

        table = Table(
            normalized_rows,
            colWidths=[column_width] * column_count,
            repeatRows=1,
            hAlign="LEFT",
            splitByRow=1
        )

        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("BACKGROUND", (0, 1), (-1, -1), white),
            ("GRID", (0, 0), (-1, -1), 0.4, border),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [white, light_bg]),
        ]))

        return table

    # =====================================================
    # CONTENT BUILDER
    # =====================================================

    def add_content(story, content):

        lines = str(content or "").splitlines()
        index = 0

        while index < len(lines):

            line = lines[index].strip()

            if not line:
                index += 1
                continue

            if re.fullmatch(r"[-_=*]{3,}", line):
                index += 1
                continue

            # Markdown tables.
            if line.startswith("|"):

                table_lines = []

                while (
                    index < len(lines)
                    and lines[index].strip().startswith("|")
                ):
                    table_lines.append(lines[index])
                    index += 1

                pdf_table = make_pdf_table(table_lines)

                if pdf_table:
                    story.append(Spacer(1, 4))
                    story.append(pdf_table)
                    story.append(Spacer(1, 9))

                continue

            # Markdown headings.
            heading_match = re.match(
                r"^#{1,6}\s+(.+)",
                line
            )

            if heading_match:

                story.append(Paragraph(
                    format_markdown(heading_match.group(1)),
                    styles["ORVEXADay"]
                ))

                index += 1
                continue

            # Detect bullet points.
            bullet_match = re.match(
                r"^\s*(?:[-*+•●▪▫◦‣⁃])\s+(.+)$",
                line
            )

            if bullet_match:

                bullet_text = format_markdown(
                    bullet_match.group(1)
                )

                story.append(Paragraph(
                    "- " + bullet_text,
                    styles["ORVEXABullet"]
                ))

                index += 1
                continue

            # Day headings.
            day_match = re.match(
                r"^(?:\*\*)?(Day\s+\d+|\d{1,2}\s+[A-Za-z]+)"
                r"\s*[-:]\s*(.*?)"
                r"(?:\*\*)?$",
                line,
                re.IGNORECASE
            )

            if day_match:

                day_title = (
                    day_match.group(1)
                    + " - "
                    + day_match.group(2)
                )

                story.append(Paragraph(
                    format_markdown(day_title),
                    styles["ORVEXADay"]
                ))

                index += 1
                continue

            # Labels such as Morning, Afternoon and Evening.
            label_match = re.match(
                r"^([^:]{2,35}):\s*(.+)$",
                line
            )

            if label_match:

                label = format_markdown(label_match.group(1))
                description = format_markdown(label_match.group(2))

                story.append(Paragraph(
                    "<b>" + label + ":</b> " + description,
                    styles["ORVEXABody"]
                ))

                index += 1
                continue

            # Normal paragraphs.
            story.append(Paragraph(
                format_markdown(line),
                styles["ORVEXABody"]
            ))

            index += 1

    # =====================================================
    # COVER PAGE
    # =====================================================

    story = []

    story.append(Spacer(1, 31 * mm))

    story.append(HRFlowable(
        width="30%",
        thickness=2,
        color=gold,
        hAlign="CENTER"
    ))

    story.append(Spacer(1, 13 * mm))

    story.append(Paragraph(
        "YOUR NEXT JOURNEY<br/>STARTS HERE",
        styles["ORVEXACover"]
    ))

    story.append(Paragraph(
        "A personalized travel plan prepared by ORVEXA",
        styles["ORVEXASubtitle"]
    ))

    story.append(Spacer(1, 15 * mm))

    story.append(HRFlowable(
        width="65%",
        thickness=2,
        color=teal,
        hAlign="CENTER"
    ))

    story.append(Spacer(1, 15 * mm))

    cover_items = [
        ("DESTINATION", details.get("destination", "")),
        ("STARTING LOCATION", details.get("origin", "")),
        (
            "TRAVEL DATES",
            str(details.get("departure", ""))
            + " to "
            + str(details.get("return", ""))
        ),
        ("TRAVELLERS", details.get("travellers", "")),
        ("GROUP BUDGET", format_budget(details.get("budget", 0))),
    ]

    for label, value in cover_items:

        story.append(Paragraph(
            escape(str(label)),
            ParagraphStyle(
                name="ORVEXACoverLabel" + str(len(story)),
                fontName="Helvetica-Bold",
                fontSize=8,
                leading=12,
                alignment=TA_CENTER,
                textColor=gold,
                spaceAfter=3
            )
        ))

        story.append(Paragraph(
            format_markdown(value),
            styles["ORVEXASubtitle"]
        ))

        story.append(Spacer(1, 4 * mm))

    story.append(Spacer(1, 9 * mm))

    story.append(Paragraph(
        "DISCOVER MORE. EXPLORE FURTHER. TRAVEL SMARTER.",
        styles["ORVEXASubtitle"]
    ))

    story.append(Spacer(1, 12 * mm))

    story.append(HRFlowable(
        width="30%",
        thickness=2,
        color=gold,
        hAlign="CENTER"
    ))

    story.append(PageBreak())

    # =====================================================
    # TRIP OVERVIEW
    # =====================================================

    story.append(Paragraph(
        "YOUR TRAVEL PLAN",
        styles["ORVEXASection"]
    ))

    overview_items = [
        ("Destination", details.get("destination", "")),
        ("Starting location", details.get("origin", "")),
        ("Duration", str(details.get("duration", "")) + " days"),
        ("Transport", details.get("transport", "")),
        ("Travel style", details.get("style", "")),
    ]

    for label, value in overview_items:

        if value:

            story.append(Paragraph(
                "<b>" + escape(str(label)) + ":</b> "
                + format_markdown(value),
                styles["ORVEXABody"]
            ))

    story.append(Spacer(1, 4 * mm))

    story.append(HRFlowable(
        width="100%",
        thickness=0.8,
        color=gold
    ))

    # =====================================================
    # GENERATED TRAVEL SECTIONS
    # =====================================================

    cleaned_plan = clean_response(plan)
    sections = extract_sections(cleaned_plan)

    for section in SECTION_NAMES:

        content = sections.get(section, "")

        if not content:
            continue

        if section.strip().upper() in (
            "IMAGE SEARCH KEYWORDS",
            "MAP LOCATIONS"
        ):
            continue

        story.append(Paragraph(
            format_markdown(section),
            styles["ORVEXASection"]
        ))

        add_content(story, content)

    # =====================================================
    # IMPORTANT TRAVEL NOTE
    # =====================================================

    story.append(Spacer(1, 8 * mm))

    story.append(HRFlowable(
        width="100%",
        thickness=0.8,
        color=gold
    ))

    story.append(Spacer(1, 5 * mm))

    story.append(Paragraph(
        "<b>Important travel note:</b> Estimated prices, "
        "availability, transport schedules and booking details "
        "may change. Confirm important details with the relevant "
        "providers before departure.",
        styles["ORVEXASmall"]
    ))

    # =====================================================
    # HAPPY JOURNEY CLOSING PAGE
    # =====================================================

    story.append(PageBreak())

    story.append(Spacer(1, 37 * mm))

    story.append(HRFlowable(
        width="65%",
        thickness=2,
        color=gold,
        hAlign="CENTER"
    ))

    story.append(Spacer(1, 18 * mm))

    story.append(Paragraph(
        "HAPPY JOURNEY!",
        styles["ORVEXAClosing"]
    ))

    story.append(Spacer(1, 8 * mm))

    story.append(Paragraph(
        "Your next adventure is waiting.",
        ParagraphStyle(
            name="ORVEXAClosingSubtitle",
            fontName="Helvetica",
            fontSize=13,
            leading=20,
            alignment=TA_CENTER,
            textColor=navy
        )
    ))

    story.append(Spacer(1, 5 * mm))

    story.append(Paragraph(
        "Thank you for planning your journey with ORVEXA.",
        styles["ORVEXASubtitle"]
    ))

    story.append(Spacer(1, 20 * mm))

    # Decorative closing panel.
    closing_panel = Table(
        [[
            Paragraph(
                "DISCOVER MORE.<br/>"
                "EXPLORE FURTHER.<br/>"
                "TRAVEL SMARTER.",
                ParagraphStyle(
                    name="ORVEXAFinalBrand",
                    fontName="Helvetica-Bold",
                    fontSize=14,
                    leading=23,
                    alignment=TA_CENTER,
                    textColor=light_gold
                )
            )
        ]],
        colWidths=[125 * mm],
        rowHeights=[43 * mm],
        hAlign="CENTER"
    )

    closing_panel.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), navy),
        ("BOX", (0, 0), (-1, -1), 1, gold),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
    ]))

    story.append(closing_panel)

    story.append(Spacer(1, 20 * mm))

    story.append(HRFlowable(
        width="65%",
        thickness=2,
        color=gold,
        hAlign="CENTER"
    ))

    # =====================================================
    # BUILD PDF
    # =====================================================

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=27 * mm,
        bottomMargin=24 * mm,
        title="ORVEXA - AI Travel Plan",
        author="ORVEXA AI Travel Planner",
        subject="Personalized AI Travel Plan"
    )

    doc.build(
        story,
        onFirstPage=page_design,
        onLaterPages=page_design
    )

    buffer.seek(0)

    return buffer


# ============================================================
# TRAVEL PLANNING FORM
# ============================================================

st.markdown(
    '<div class="section-heading">✈️ Plan Your Next Journey</div>',
    unsafe_allow_html=True
)

with st.form("travel_form"):

    st.markdown("### 📍 Your Destination")

    col1, col2 = st.columns(2)

    with col1:
        origin = st.text_input(
            "Starting Location",
            placeholder="Enter your starting city"
        )

    with col2:
        destination = st.text_input(
            "Destination",
            placeholder="Where do you want to travel?"
        )

    col3, col4 = st.columns(2)

    with col3:
        departure = st.date_input(
            "Departure Date",
            value=date.today() + timedelta(days=7),
            min_value=date.today()
        )

    with col4:
        return_date = st.date_input(
            "Return Date",
            value=date.today() + timedelta(days=10),
            min_value=date.today()
        )

    st.markdown("### 👥 Travellers and Budget")

    col5, col6 = st.columns(2)

    with col5:
        travellers = st.number_input(
            "Number of Travellers",
            min_value=1,
            max_value=50,
            value=2,
            step=1
        )

    with col6:
        budget = st.number_input(
            "Total Group Budget (₹)",
            min_value=1000,
            max_value=10000000,
            value=100000,
            step=5000
        )

    st.markdown("### 🚘 Travel Preferences")

    col7, col8 = st.columns(2)

    with col7:
        transport = st.selectbox(
            "Preferred Transport",
            [
                "Any suitable transport",
                "Flight",
                "Train",
                "Bus",
                "Car / Road Trip"
            ]
        )

    with col8:
        style = st.selectbox(
            "Travel Style",
            [
                "Balanced",
                "Adventure",
                "Relaxation",
                "Luxury",
                "Budget Friendly",
                "Family Trip",
                "Cultural and Heritage"
            ]
        )

    accommodation = st.selectbox(
        "Accommodation Preference",
        [
            "Any suitable accommodation",
            "Budget Hotel",
            "Mid-range Hotel",
            "Luxury Hotel",
            "Resort",
            "Homestay",
            "Hostel"
        ]
    )

    preferences = st.text_area(
        "Additional Preferences",
        placeholder=(
            "Example: scenic locations, local food, "
            "nature, shopping, family-friendly activities..."
        ),
        height=100
    )

    submitted = st.form_submit_button(
        "✨ GENERATE MY TRAVEL PLAN",
        use_container_width=True
    )


# ============================================================
# FORM SUBMISSION AND VALIDATION
# ============================================================

if submitted:

    if not origin.strip():
        st.error("Please enter your starting location.")

    elif not destination.strip():
        st.error("Please enter your destination.")

    elif origin.strip().lower() == destination.strip().lower():
        st.error("Starting location and destination must be different.")

    elif return_date <= departure:
        st.error("Return date must be after the departure date.")

    else:

        duration = (return_date - departure).days + 1

        details = {
            "origin": origin.strip(),
            "destination": destination.strip(),
            "departure": departure.strftime("%d %B %Y"),
            "return": return_date.strftime("%d %B %Y"),
            "duration": duration,
            "travellers": int(travellers),
            "budget": int(budget),
            "transport": transport,
            "style": style,
            "accommodation": accommodation,
            "preferences": preferences.strip() or "No additional preferences"
        }

        prompt = build_prompt(details)

        st.session_state.travel_plan = ""
        st.session_state.travel_details = details
        st.session_state.debug_messages = []
        st.session_state.generation_error = None

        with st.spinner(
            "ORVEXA is researching and creating your personalized journey..."
        ):

            try:

                plan, debug = run_async_task(
                    generate_plan_async(prompt)
                )

                plan = clean_response(plan)

                if not plan:
                    raise RuntimeError(
                        "The AI returned an empty travel plan."
                    )

                st.session_state.travel_plan = plan
                st.session_state.debug_messages = debug

            except Exception as exc:

                st.session_state.generation_error = str(exc)


# ============================================================
# DISPLAY ERRORS
# ============================================================

if st.session_state.generation_error:

    st.error(
        "Unable to generate your travel plan. "
        "Please check your API configuration and try again."
    )

    with st.expander("Technical error details"):
        st.code(st.session_state.generation_error)


# ============================================================
# GENERATED TRAVEL PLAN
# ============================================================

if st.session_state.travel_plan:

    plan = st.session_state.travel_plan
    details = st.session_state.travel_details

    sections = extract_sections(plan)
    sections = add_fallback_sections(sections, plan)

    st.divider()

    st.markdown(
        f"""
        <div style="
            padding:22px;
            border:1px solid #294257;
            border-radius:16px;
            background:linear-gradient(135deg,#10243a,#0b1929);
            margin-bottom:20px;">
            <h2 style="
                color:#e4c58e;
                font-family:'Playfair Display',serif;
                margin:0;">
                ✈️ Your ORVEXA Travel Plan
            </h2>
            <p style="color:#16b8a6;margin-top:8px;">
                {html.escape(details['destination'])}
                &nbsp; | &nbsp;
                {details['duration']} days
                &nbsp; | &nbsp;
                {details['travellers']} travellers
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )

    # METRICS

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Destination", details["destination"])
    c2.metric("Duration", f"{details['duration']} days")
    c3.metric("Travellers", details["travellers"])
    c4.metric("Group Budget", f"₹{details['budget']:,}")

    # TABS

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        [
            "🌍 Overview",
            "🗓️ Itinerary",
            "📸 Photos",
            "📍 Map",
            "💰 Budget"
        ]
    )

    # --------------------------------------------------------
    # OVERVIEW
    # --------------------------------------------------------

    with tab1:

        display_section(
            "Trip Overview",
            sections["Trip Overview"]
        )

        display_section(
            "Destination Highlights",
            sections["Destination Highlights"]
        )

        display_section(
            "Accommodation",
            sections["Accommodation"]
        )

        display_section(
            "Food Recommendations",
            sections["Food Recommendations"]
        )

        display_section(
            "Travel Tips",
            sections["Travel Tips"]
        )

    # --------------------------------------------------------
    # ITINERARY
    # --------------------------------------------------------

    with tab2:

        display_section(
            "Day-Wise Itinerary",
            sections["Day-Wise Itinerary"]
        )

        display_section(
            "Journey Connections",
            sections["Journey Connections"]
        )

    # --------------------------------------------------------
    # PHOTOS
    # --------------------------------------------------------

    with tab3:

        st.markdown("### 📸 Explore Your Destination")

        keywords = get_image_keywords(
            sections["IMAGE SEARCH KEYWORDS"]
        )

        if keywords:

            for keyword in keywords:

                search_url = (
                    "https://www.google.com/search?tbm=isch&q="
                    + quote_plus(keyword)
                )

                st.markdown(
                    f"""
                    <div style="
                        background:#102238;
                        border:1px solid #294257;
                        padding:15px;
                        border-radius:10px;
                        margin-bottom:10px;">
                        <span style="color:#e4c58e;">
                            📷 {html.escape(keyword)}
                        </span>
                        <br/>
                        <a href="{search_url}" target="_blank"
                           style="color:#16b8a6;">
                           Explore destination photos →
                        </a>
                    </div>
                    """,
                    unsafe_allow_html=True
                )

        else:

            st.markdown(
                f"""
                [Explore {html.escape(details['destination'])} photos]
                (https://www.google.com/search?tbm=isch&q={quote_plus(details['destination'])})
                """
            )

    # --------------------------------------------------------
    # MAP
    # --------------------------------------------------------

    with tab4:

        st.markdown("### 📍 Explore Your Route")

        st.markdown(
            f"""
            **Starting location:** {html.escape(details['origin'])}

            **Destination:** {html.escape(details['destination'])}
            """
        )

        map_url = create_google_maps_url(
            f"{details['origin']} to {details['destination']}"
        )

        st.link_button(
            "🗺️ Open Route in Google Maps",
            map_url,
            use_container_width=True
        )

        stops = get_map_stops(
            sections["MAP LOCATIONS"]
        )

        if stops:

            st.markdown("### Suggested Places to Visit")

            for index, stop in enumerate(stops, 1):

                stop_url = create_google_maps_url(stop)

                st.markdown(
                    f"""
                    <div style="
                        padding:13px;
                        margin-bottom:8px;
                        border:1px solid #294257;
                        border-radius:10px;
                        background:#102238;">
                        <span style="color:#e4c58e;">
                            {index}. {html.escape(stop)}
                        </span>
                        <br/>
                        <a href="{stop_url}" target="_blank"
                           style="color:#16b8a6;">
                           View location →
                        </a>
                    </div>
                    """,
                    unsafe_allow_html=True
                )

    # --------------------------------------------------------
    # BUDGET
    # --------------------------------------------------------

    with tab5:

        display_section(
            "Budget Breakdown",
            sections["Budget Breakdown"]
        )

        st.markdown("### 💰 Your Group Budget")

        st.metric(
            "Total Available Budget",
            f"₹{details['budget']:,}"
        )

        st.caption(
            "Use the AI-generated budget breakdown above as an "
            "estimated planning guide. Verify actual prices before booking."
        )

    # --------------------------------------------------------
    # PDF DOWNLOAD
    # --------------------------------------------------------

    st.divider()

    st.markdown(
        """
        <h3 style="
            color:#e4c58e;
            font-family:'Playfair Display',serif;">
            📄 Download Your Travel Plan
        </h3>
        <p style="color:#a8b5c4;">
            Get your personalized ORVEXA travel plan as a professionally
            formatted PDF.
        </p>
        """,
        unsafe_allow_html=True
    )

    try:

        pdf_file = create_pdf(details, plan)

        st.download_button(
            label="⬇️ DOWNLOAD TRAVEL PLAN PDF",
            data=pdf_file,
            file_name=(
                "ORVEXA_"
                + re.sub(
                    r"[^A-Za-z0-9]+",
                    "_",
                    details["destination"]
                )
                + "_Travel_Plan.pdf"
            ),
            mime="application/pdf",
            use_container_width=True
        )

    except Exception as exc:

        st.error("PDF creation failed.")

        with st.expander("PDF error details"):
            st.code(str(exc))

    # --------------------------------------------------------
    # DEBUG INFORMATION
    # --------------------------------------------------------

    with st.expander("🔧 AI Generation Details"):

        for message in st.session_state.debug_messages:
            st.text(message[:5000])

    # --------------------------------------------------------
    # RESET
    # --------------------------------------------------------

    if st.button(
        "🔄 PLAN ANOTHER JOURNEY",
        use_container_width=True
    ):

        st.session_state.travel_plan = ""
        st.session_state.travel_details = {}
        st.session_state.debug_messages = []
        st.session_state.generation_error = None

        st.rerun()


# ============================================================
# FOOTER
# ============================================================

st.markdown(
    """
    <div class="footer">
        ORVEXA ✈️ &nbsp; | &nbsp;
        DISCOVER MORE. EXPLORE FURTHER. TRAVEL SMARTER.
    </div>
    """,
    unsafe_allow_html=True,
)
