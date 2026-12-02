"""Protect the qualification boundaries used by future debt analytics."""

from copy import deepcopy
from datetime import date
import unittest

from pipelines import debt_note_pilot, debt_note_qualification as qualification


class DebtNoteQualificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.filings = qualification.load_review()["filings"]

    def test_rockwell_annual_rolls_forward_on_the_filing_date(self):
        prior = qualification.annual_inventory(date(2026, 11, 11))
        latest = qualification.annual_inventory(date(2026, 11, 12))
        self.assertEqual(prior["ROK"]["accession"], "0001024478-25-000116")
        self.assertEqual(latest["ROK"]["accession"], self.filings["ROK"]["accession"])

    def test_incomplete_schedules_and_explicit_zero_are_distinct(self):
        aos, rok = (self.filings[ticker]["maturities"] for ticker in ("AOS", "ROK"))
        self.assertEqual([row["fiscal_year"] for row in aos["rows"]], list(range(2026, 2031)))
        self.assertEqual([row["fiscal_year"] for row in rok["rows"]], [2028, 2029, 2031])
        self.assertTrue(all(not row["thereafter"] for report in (aos, rok) for row in report["rows"]))
        self.assertIsNone(aos["reported_total"])
        self.assertIsNone(rok["reported_total"])
        self.assertEqual(self.filings["DOV"]["maturities"]["rows"][4]["amount_usd"], 0)
        self.assertIsNone(self.filings["ROK"]["revolver"]["drawn_at_year_end"])

    def test_net_availability_matches_reported_scope_and_adjustments(self):
        iex = deepcopy(self.filings["IEX"])
        self.assertEqual(iex["revolver"]["reported_net_availability"]["amount_usd"], 568_600_000)
        iex["revolver"]["reported_net_availability"]["amount_usd"] += 2_600_000
        with self.assertRaisesRegex(ValueError, "Revolver amounts do not reconcile"):
            qualification.verify_arithmetic(iex)
        for ticker in ("ITW", "DOV"):
            with self.subTest(ticker=ticker):
                filing = self.filings[ticker]
                _, pilot = debt_note_pilot.load_review()[filing["accession"]]
                self.assertEqual(filing["revolver"]["drawn_at_year_end"]["anchor"], pilot["drawn"]["anchor"])
                self.assertIsNone(filing["revolver"]["reported_net_availability"])

    def test_unresolved_residual_is_not_smoothed_away(self):
        leco = deepcopy(self.filings["LECO"])
        self.assertIsNone(leco["maturities"]["reported_total"])
        self.assertEqual(leco["maturities"]["reconciliation"]["gross_less_schedule_usd"], 4_000)
        leco["maturities"]["reconciliation"]["gross_less_schedule_usd"] = 0
        with self.assertRaisesRegex(ValueError, "Gross debt residual"):
            qualification.verify_arithmetic(leco)
