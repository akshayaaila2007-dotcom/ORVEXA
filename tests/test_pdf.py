import re
import unittest

from agents.graph import run_planning
from tests.fake_services import NetworkMockCase, requires_langgraph
from utils.pdf_generator import _safe, build_trip_pdf


def pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", pdf))


@requires_langgraph
class PdfTests(NetworkMockCase):
    def test_pdf_from_real_plan(self):
        plan = run_planning(self.form(children=1, special_requirements="Needs <b>step-free</b> access & quiet rooms"))
        pdf = build_trip_pdf(plan)
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertGreaterEqual(pages(pdf), 2)
        self.assertGreater(len(pdf), 3000)

    def test_unicode_and_markup_are_safe(self):
        self.assertEqual(_safe("₹5,000 <script>"), "Rs. 5,000 &lt;script&gt;")
        self.assertNotIn("₹", _safe("₹"))

    def test_empty_plan_rejected(self):
        with self.assertRaises(ValueError):
            build_trip_pdf({})

    def test_plan_with_no_activities_still_renders(self):
        plan = run_planning(self.form())
        for d in plan["itinerary"]:
            d["activities"], d["meals"] = [], []
        plan["accommodation"] = {}
        plan["weather"] = {}
        self.assertTrue(build_trip_pdf(plan).startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
