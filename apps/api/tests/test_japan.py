from os import environ
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from apps.api.main import app

CANDIDATE = environ.get("FILING_TEST_JAPAN_CANDIDATE") or str(
    Path(__file__).resolve().parents[1] / "data/japan/march-2025.json"
)
BASE = "/api/v1/japan"


class JapanApiTest(TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_api_is_gated_and_candidate_is_optional(self):
        with patch.dict(environ, {"FILING_JAPAN_DATASETS": "0"}):
            self.assertEqual(self.client.get(BASE + "/datasets").status_code, 404)
            self.assertEqual(self.client.get(BASE + "/liquidity").status_code, 404)
        with patch.dict(environ, {"FILING_JAPAN_DATASETS": "1", "FILING_JAPAN_CANDIDATE": "",
                                  "FILING_JAPAN_ACTIVE_VERSION": "jp-v0001"}):
            response = self.client.get(BASE + "/datasets")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertEqual(response.json()["active_version"], "jp-v0001")
            self.assertEqual([entry["version"] for entry in response.json()["versions"]], ["jp-v0001"])
            self.assertEqual(self.client.get(BASE + "/liquidity?dataset_version=jp-v0002").status_code, 404)
            self.assertEqual(self.client.post(BASE + "/liquidity").status_code, 405)

    def test_g11_cutoffs_and_invalid_selection(self):
        with patch.dict(environ, {"FILING_JAPAN_DATASETS": "1", "FILING_JAPAN_CANDIDATE": "",
                                  "FILING_JAPAN_ACTIVE_VERSION": "jp-v0001"}):
            early = self.client.get(BASE + "/liquidity?filed_by=2026-03-31").raise_for_status().json()
            self.assertIsNone(early["benchmark"]["yields_percent"])
            self.assertTrue(all(not issuer["facts"] for issuer in early["issuers"]))
            day = self.client.get(BASE + "/liquidity?filed_by=2026-06-22").raise_for_status().json()
            self.assertEqual(day["cutoff_timezone"], "Asia/Tokyo")
            self.assertEqual(day["currency"], "JPY")
            self.assertEqual(day["issuers"][0]["facts"]["cash"]["amount_jpy_millions"], 1323480)
            self.assertFalse(day["issuers"][1]["facts"])
            for query, status in (
                ("filed_by=2026-06-31", 422), ("filed_by=2026-06-25", 422),
                ("filed_by=2026-06-20&filed_by=2026-06-22", 422),
                ("dataset_version=jp-v0003", 404), ("period_end=2025-03-31", 422),
                ("expected_snapshot_id=" + "a" * 64, 409),
            ):
                with self.subTest(query=query):
                    self.assertEqual(self.client.get(BASE + "/liquidity?" + query).status_code, status)

    def test_unreadable_candidate_keeps_the_baseline_available(self):
        with patch.dict(environ, {"FILING_JAPAN_DATASETS": "1", "FILING_JAPAN_CANDIDATE": "/missing-japan.json",
                                  "FILING_JAPAN_ACTIVE_VERSION": "jp-v0001"}):
            self.assertEqual(self.client.get(BASE + "/datasets").status_code, 200)
            self.assertEqual(self.client.get(BASE + "/liquidity").status_code, 200)
            failure = self.client.get(BASE + "/liquidity?dataset_version=jp-v0002")
            self.assertEqual(failure.status_code, 503)
            self.assertNotIn("missing-japan", failure.text)

    def test_reviewed_candidate_adds_2025_and_preserves_2026(self):
        self.assertTrue(Path(CANDIDATE).is_file())
        with patch.dict(environ, {"FILING_JAPAN_DATASETS": "1", "FILING_JAPAN_CANDIDATE": CANDIDATE,
                                  "FILING_JAPAN_ACTIVE_VERSION": "jp-v0001"}):
            catalog = self.client.get(BASE + "/datasets").raise_for_status().json()
            baseline, candidate = catalog["versions"]
            self.assertEqual(candidate["status"], "candidate")
            self.assertNotEqual(candidate["snapshot_id"], baseline["snapshot_id"])
            self.assertEqual([p["period_end"] for p in candidate["periods"]], ["2026-03-31", "2025-03-31"])
            original = self.client.get(BASE + "/liquidity?dataset_version=jp-v0001").raise_for_status().json()
            preserved = self.client.get(BASE + "/liquidity?dataset_version=jp-v0002").raise_for_status().json()
            for field in ("period", "filed_by", "issuers", "benchmark"):
                self.assertEqual(original[field], preserved[field])
            route = BASE + "/liquidity?dataset_version=jp-v0002&period_end=2025-03-31"
            before = self.client.get(route + "&filed_by=2025-07-30").raise_for_status().json()
            after = self.client.get(route + "&filed_by=2025-07-31").raise_for_status().json()
            self.assertEqual(after["issuers"][0]["filings"][-1]["document_id"], "S100WFSJ")
            self.assertEqual(after["issuers"][0]["facts"], before["issuers"][0]["facts"])
            self.assertTrue(after["issuers"][0]["facts"]["cash"]["citation"].endswith("S100W56G.pdf#page=111"))
            self.assertEqual(after["benchmark"]["yields_percent"]["10Y"], "1.497")
            self.assertNotIn("retrieved_at", str(after))
