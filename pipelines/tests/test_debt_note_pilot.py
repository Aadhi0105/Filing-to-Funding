"""Point-in-time and review checks for the two-issuer debt-note pilot."""

import unittest
from copy import deepcopy
from datetime import date

from pipelines import debt_note_pilot as pilot


class DebtNotePilotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reviewed = pilot.load_review()

    def report_at(self, cutoff):
        report = pilot.report(self.reviewed, date.fromisoformat(cutoff))
        self.assertEqual(report["cutoff_timezone"], "America/New_York")
        return {issuer["ticker"]: issuer for issuer in report["issuers"]}

    def test_pre_filing_cutoff_has_no_reviewed_note(self):
        rows = self.report_at("2025-02-13")
        self.assertEqual(set(rows), {"DOV", "ITW"})
        self.assertTrue(all(row["status"] == "no_reviewed_filing_by_cutoff" for row in rows.values()))
        self.assertTrue(all("maturities" not in row for row in rows.values()))

    def test_cutoff_selects_original_then_new_disclosures(self):
        first = self.report_at("2025-02-14")
        before_latest = self.report_at("2026-02-12")
        latest = self.report_at("2026-02-13")
        self.assertEqual(first["ITW"]["report_end"], "2024-12-31")
        self.assertEqual(before_latest["ITW"]["accession"], "0000049826-25-000007")
        self.assertEqual(before_latest["DOV"]["accession"], "0000029905-25-000006")
        self.assertEqual(latest["ITW"]["accession"], "0000049826-26-000008")
        self.assertEqual(latest["DOV"]["accession"], "0000029905-26-000009")

    def test_maturity_buckets_retain_reported_scope_and_zero(self):
        rows = self.report_at("2026-02-13")
        for ticker, total, two_years, zero_year in (
            ("ITW", 7_682_000_000, 2_466_000_000, 2029),
            ("DOV", 3_346_214_000, 1_297_476_000, 2030),
        ):
            maturity = rows[ticker]["maturities"]
            self.assertEqual(maturity["reported_total"]["amount_usd"], total)
            self.assertEqual(maturity["first_two_annual_buckets_usd"], two_years)
            self.assertEqual(maturity["buckets"][-1]["from_year"], 2031)
            self.assertTrue(maturity["buckets"][-1]["thereafter"])
            zero = next(item for item in maturity["buckets"] if item["from_year"] == zero_year)
            self.assertEqual(zero["amount_usd"], 0)
            self.assertTrue(zero["citation"].endswith("#" + zero["anchor"]))

    def test_revolver_does_not_equate_nominal_and_net_availability(self):
        rows = self.report_at("2026-02-13")
        for ticker, expected in (("DOV", 1_500_000_000), ("ITW", 3_000_000_000)):
            revolver = rows[ticker]["revolver"]
            self.assertEqual(revolver["drawn_at_report_end"]["amount_usd"], 0)
            self.assertEqual(revolver["nominal_undrawn_at_report_end_usd"], expected)
            self.assertIsNone(revolver["net_availability_usd"])
            self.assertTrue(revolver["supports_commercial_paper"])
        self.assertEqual(len(rows["DOV"]["revolver"]["facilities"]), 2)

    def test_expiry_stays_historical_and_replaced_facility_is_excluded(self):
        old = self.report_at("2025-04-03")["DOV"]["revolver"]["facilities"]
        self.assertEqual(old[-1]["reported_expiry"], "2025-04-03")
        self.assertTrue(old[-1]["reported_expiry_reached_by_cutoff"])
        current = self.report_at("2026-02-13")["DOV"]["revolver"]["facilities"]
        self.assertEqual(current[-1]["reported_expiry"], "2026-04-02")
        self.assertFalse(current[-1]["reported_expiry_reached_by_cutoff"])
        expired = self.report_at("2026-04-02")["DOV"]["revolver"]["facilities"]
        self.assertTrue(expired[-1]["reported_expiry_reached_by_cutoff"])

    def test_unreconciled_schedule_fails_review(self):
        filing, values = deepcopy(self.reviewed["0000049826-26-000008"])
        values["maturities"][0]["amount_usd"] += 1
        with self.assertRaisesRegex(ValueError, "do not reconcile"):
            pilot.validate(filing, values)

    def test_proposal_gate_requires_amounts_units_and_evidence(self):
        filing, reviewed = self.reviewed["0000029905-26-000009"]
        proposal = {
            "accession": filing["accession"],
            "currency": "USD",
            "maturity_rows": pilot.maturity_rows(filing, reviewed["maturities"]),
            "maturity_total": reviewed["maturity_total"],
            "facilities": reviewed["facilities"],
            "drawn": reviewed["drawn"],
            "net_availability_usd": None,
        }
        self.assertTrue(pilot.score_proposal(filing, reviewed, proposal)["passed"])
        wrong = deepcopy(proposal)
        wrong["currency"] = "EUR"
        wrong["maturity_rows"][0]["anchor"] = "f-9999"
        wrong["net_availability_usd"] = 1_500_000_000
        score = pilot.score_proposal(filing, reviewed, wrong)
        self.assertFalse(score["passed"])
        self.assertEqual(score["mismatched_fields"], ["currency", "maturity_rows", "net_availability_usd"])


if __name__ == "__main__":
    unittest.main()
