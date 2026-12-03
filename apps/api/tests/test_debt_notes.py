"""Integration checks for the published debt-note dataset."""

import os
import unittest

import httpx


@unittest.skipUnless(os.environ.get("FILING_TEST_DEBT_API") == "1", "Start the API against the G7.2 catalog")
class PublishedDebtNotesIntegration(unittest.TestCase):
    def setUp(self):
        origin = os.environ.get("FILING_API_ORIGIN", "http://127.0.0.1:8000")
        self.client = httpx.Client(base_url=f"{origin}/api/v1", timeout=10)
        self.addCleanup(self.client.close)

    def get_note(self, cik, **params):
        return self.client.get(f"/companies/{cik}/debt-notes", params=params).raise_for_status().json()

    def test_archives_replay_only_the_notes_they_published(self):
        archived = self.get_note("0000049826", mode="platform_snapshot", dataset_version="v0004")
        released = self.get_note("0000049826", mode="platform_snapshot", dataset_version="v0005")
        self.assertEqual((archived["status"], archived["note"]), ("not_in_snapshot", None))
        self.assertEqual(released["context"]["dataset_version"], "v0005")
        self.assertEqual(released["status"], "available")
        self.assertEqual(released["note"]["accession"], "0000049826-26-000008")
        self.assertEqual(released["note"]["maturities"]["rows"][0]["amount_usd"], 999_000_000)
        self.assertTrue(released["note"]["maturities"]["rows"][0]["url"].endswith("#f-1130"))

    def test_cutoff_selects_prior_review_until_the_new_filing_date(self):
        route = "0000049826"
        first = self.get_note(route, mode="filed_by", filed_by="2025-02-13")
        prior = self.get_note(route, mode="filed_by", filed_by="2026-02-12")
        latter = self.get_note(route, mode="filed_by", filed_by="2026-02-13")
        self.assertEqual(first["status"], "no_reviewed_note_by_cutoff")
        self.assertEqual((prior["note"]["review"], prior["note"]["filed_on"]), ("g6.1-debt-notes", "2025-02-14"))
        self.assertEqual((latter["note"]["review"], latter["note"]["filed_on"]), ("g7.1-annual-debt", "2026-02-13"))
        rok = self.get_note("0001024478", mode="filed_by", filed_by="2026-11-11")
        self.assertEqual((rok["status"], rok["note"]), ("no_reviewed_note_by_cutoff", None))

    def test_partial_schedules_and_scoped_availability_survive_publication(self):
        rok = self.get_note("0001024478")["note"]
        self.assertEqual(rok["maturities"]["coverage"], "selected_instruments")
        self.assertEqual([row["fiscal_year"] for row in rok["maturities"]["rows"]], [2028, 2029, 2031])
        self.assertIsNone(rok["revolver"]["drawn_at_year_end"])
        self.assertEqual(rok["revolver"]["facilities"][0]["expiry"]["value"], "2030-11")
        iex = self.get_note("0000832101")["note"]["revolver"]
        self.assertEqual(iex["reported_net_availability"]["amount_usd"], 568_600_000)
        self.assertEqual(iex["adjustments"][0]["amount_usd"], 2_600_000)
        leco = self.get_note("0000059527")["note"]["maturities"]
        self.assertIsNone(leco["reported_total"])
        self.assertEqual(leco["reconciliation"]["gross_less_schedule_usd"], 4_000)

    def test_filing_assistant_can_replay_a_snapshot_that_published_the_notes(self):
        answer = self.client.post(
            "/filing-assistant",
            params={"mode": "platform_snapshot", "dataset_version": "v0005"},
            json={"ticker": "ITW", "question": "How much debt comes due in the next two years?"},
        ).raise_for_status().json()
        self.assertEqual(answer["status"], "answered")
        self.assertEqual(answer["evidence_version"], "g7.1-annual-debt")
        self.assertIn("$2,466,000,000", answer["message"])

    def get_active_version(self):
        return self.client.get("/datasets").raise_for_status().json()["active_version"]

    def test_linked_scenario_uses_verified_principal_and_provenance(self):
        reference = {"cik": "0000049826", "accession": "0000049826-26-000008",
                     "fiscal_year": 2027, "dataset_version": "v0005"}
        terms = {"repricing_share": "0.25", "shock_bps": "100", "horizon_years": "1"}
        request = {**terms, "maturity_source": reference}
        snapshot = {"mode": "platform_snapshot", "dataset_version": "v0005"}
        result = self.client.post("/funding/scenario", params=snapshot, json=request).raise_for_status().json()
        self.assertEqual((result["inputs"]["principal_usd"], result["incremental_interest_usd"]),
                         ("1467000000", "3667500"))
        self.assertEqual(result["maturity_source"]["filed_on"], "2026-02-13")
        self.assertTrue(result["maturity_source"]["url"].endswith("#f-1131"))

        scenarios = (
            (snapshot, {**request, "principal_usd": "1"}, 422),
            (snapshot, terms, 422),
            ({"mode": "filed_by", "filed_by": "2026-02-12"},
             {**request, "maturity_source": {**reference, "dataset_version": self.get_active_version()}}, 409),
            ({"mode": "platform_snapshot", "dataset_version": "v0004"}, request, 409),
            ({}, {**terms, "maturity_source": {**reference, "dataset_version": "v0004"}}, 409),
        )
        for params, body, expected in scenarios:
            with self.subTest(params=params, expected=expected):
                self.assertEqual(self.client.post("/funding/scenario", params=params, json=body).status_code, expected)

    def test_scenario_eligibility_excludes_unsupported_buckets(self):
        cases = (
            ("0000049826", "0000049826-26-000008", 2026),  # already underway
            ("0000049826", "0000049826-26-000008", 2029),  # reported zero
            ("0000049826", "0000049826-26-000008", 2031),  # thereafter
            ("0001024478", "0001024478-26-000048", 2028),  # selected instruments
            ("0000059527", "0000059527-26-000006", 2028),  # unresolved reconciliation
        )
        for cik, accession, year in cases:
            with self.subTest(cik=cik, year=year):
                snapshot = {"mode": "platform_snapshot", "dataset_version": "v0005"}
                self.assertNotIn(year, self.get_note(cik, **snapshot)["scenario_eligible_years"])
                response = self.client.post("/funding/scenario", params=snapshot, json={
                    "repricing_share": "0.25", "shock_bps": "100", "horizon_years": "1",
                    "maturity_source": {"cik": cik, "accession": accession, "fiscal_year": year,
                                        "dataset_version": "v0005"},
                })
                self.assertEqual(response.status_code, 422)
        aos = self.get_note("0000091142")
        self.assertIn(2030, aos["scenario_eligible_years"])
