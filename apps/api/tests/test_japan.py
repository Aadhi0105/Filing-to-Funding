from decimal import ROUND_HALF_UP, Decimal
from os import environ
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api import japan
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

    def test_history_uses_one_cutoff_and_reports_earlier_evidence(self):
        # The routes alone, so these reads do not use up the request limit shared by the other tests.
        routes = FastAPI()
        routes.include_router(japan.router)
        self.client = TestClient(routes)
        with patch.dict(environ, {"FILING_JAPAN_DATASETS": "1", "FILING_JAPAN_CANDIDATE": CANDIDATE,
                                  "FILING_JAPAN_ACTIVE_VERSION": "jp-v0002"}):
            def history(query=""):
                return self.client.get(BASE + "/history?" + query).raise_for_status().json()

            def points(result, ticker, metric):
                issuer = next(entry for entry in result["issuers"] if entry["ticker"] == ticker)
                return next(entry for entry in issuer["metrics"] if entry["metric"] == metric)["points"]

            latest = history()
            self.assertEqual(latest["filed_by"], "2026-06-24")
            older, newer = points(latest, "6501", "operating_cash_flow")
            self.assertEqual((older["value"], older["evidence_through"], older["covers_cutoff"]), ("1172240", "2025-07-31", False))
            self.assertEqual((newer["value"], newer["evidence_through"], newer["covers_cutoff"]), ("1668061", "2026-06-24", True))
            self.assertEqual((older["period_start"], points(latest, "6501", "cash")[0]["period_start"]), ("2024-04-01", None))
            ratio = points(latest, "7011", "current_ratio")[1]
            self.assertTrue(ratio["value"].startswith("1.27673"))
            self.assertEqual(len(ratio["citations"]), 2)

            views = {}
            # Every point agrees with the published single-year view on the day its evidence stops.
            for query in ("", "filed_by=2026-06-22", "filed_by=2025-07-30", "filed_by=2025-07-31", "filed_by=2025-06-25",
                          "filed_by=2026-01-15", "filed_by=2026-03-31"):
                result = history(query)
                for issuer in result["issuers"]:
                    for metric in issuer["metrics"]:
                        for point in metric["points"]:
                            with self.subTest(query=query, ticker=issuer["ticker"], metric=metric["metric"], end=point["period_end"]):
                                if point["evidence_through"] is None:
                                    self.assertEqual((point["value"], point["status"]), (None, "period_not_ended"))
                                    self.assertLess(result["filed_by"], point["period_end"])
                                    continue
                                self.assertLessEqual(point["evidence_through"], result["filed_by"])
                                key = (point["period_end"], point["evidence_through"])
                                if key not in views:
                                    views[key] = self.client.get(BASE + "/liquidity", params={
                                        "period_end": key[0], "filed_by": key[1]}).raise_for_status().json()
                                view = views[key]
                                single = next(entry for entry in view["issuers"] if entry["ticker"] == issuer["ticker"])
                                shown = single.get(metric["metric"], single["facts"].get(metric["metric"], {}).get("amount_jpy_millions"))
                                self.assertEqual(point["value"] is None, shown is None)
                                self.assertEqual(point["status"] == "available", shown is not None)
                                if metric["metric"] == "current_ratio" and shown:
                                    self.assertEqual(str(Decimal(point["value"]).quantize(Decimal("0.01"), ROUND_HALF_UP)), shown)
                                elif shown is not None:
                                    self.assertEqual(point["value"], str(shown))
            self.assertEqual(points(history("filed_by=2026-06-22"), "7011", "cash")[1]["status"], "not_filed_by_cutoff")
            self.assertEqual(len(points(history("dataset_version=jp-v0001"), "6501", "cash")), 1)
            for query, status in (("filed_by=2025-03-30", 422), ("filed_by=2026-06-25", 422), ("filed_by=2026-02-30", 422),
                                  ("dataset_version=jp-v0001&filed_by=2025-07-31", 422), ("dataset_version=jp-v0009", 404),
                                  ("expected_snapshot_id=" + "a" * 64, 409), ("filed_by=2026-06-22&filed_by=2026-06-23", 422)):
                with self.subTest(query=query):
                    self.assertEqual(self.client.get(BASE + "/history?" + query).status_code, status)
        with patch.dict(environ, {"FILING_JAPAN_DATASETS": "0"}):
            self.assertEqual(self.client.get(BASE + "/history").status_code, 404)
