from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api import japan
from apps.api.tests.test_japan import BASE, CANDIDATE


class JapanRosterTest(TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(japan.router)
        self.client = TestClient(app)
        self.settings = {
            "FILING_JAPAN_DATASETS": "1",
            "FILING_JAPAN_CANDIDATE": CANDIDATE,
            "FILING_JAPAN_ACTIVE_VERSION": "jp-v0003",
            "FILING_JAPAN_ROSTER_PREVIEW": "1",
        }

    def get(self, route, **params):
        return self.client.get(BASE + route, params=params).raise_for_status().json()

    def test_preview_keeps_archive_bytes_and_snapshot_ids(self):
        choices = [
            {"dataset_version": "jp-v0001", "filed_by": "2026-06-22"},
            {"dataset_version": "jp-v0002", "filed_by": "2026-06-24"},
            {"dataset_version": "jp-v0002", "period_end": "2025-03-31", "filed_by": "2025-07-31"},
        ]
        with patch.dict("os.environ", self.settings | {"FILING_JAPAN_ACTIVE_VERSION": "jp-v0002",
                                                        "FILING_JAPAN_ROSTER_PREVIEW": "0"}):
            old = [self.get("/liquidity", **choice) for choice in choices]
            self.assertEqual(self.client.get(BASE + "/liquidity", params={"dataset_version": "jp-v0003"}).status_code, 404)
        with patch.dict("os.environ", self.settings):
            self.assertEqual([self.get("/liquidity", **choice) for choice in choices], old)
            catalog = self.get("/datasets")
            self.assertEqual(catalog["active_version"], "jp-v0003")
            self.assertEqual([item["status"] for item in catalog["versions"]], ["archived", "archived", "active"])
            version = catalog["versions"][-1]
            self.assertNotEqual(version["snapshot_id"], catalog["versions"][1]["snapshot_id"])
            self.assertEqual(self.client.get(BASE + "/liquidity", params={"expected_snapshot_id": old[1]["snapshot_id"]}).status_code, 409)

    def test_new_originals_use_their_own_tokyo_filing_days_and_citations(self):
        cases = [
            ("2025-03-31", "2025-06-20", "6503", "S100W0EM", 455905, 1900506, "2.03", 117),
            ("2025-03-31", "2025-06-26", "6479", "S100W5ZE", 133672, 426912, "1.89", 89),
            ("2026-03-31", "2026-06-19", "6503", "S100YD3V", 575993, 1745657, "1.77", 113),
            ("2026-03-31", "2026-06-24", "6479", "S100YISS", 94850, 426531, "1.71", 92),
        ]
        with patch.dict("os.environ", self.settings):
            for period, day, ticker, doc, cash_flow, working, ratio, page in cases:
                with self.subTest(period=period, ticker=ticker):
                    before = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
                    prior = {item["ticker"]: item for item in self.get("/liquidity", period_end=period, filed_by=before)["issuers"]}[ticker]
                    self.assertEqual((prior["filings"], prior["facts"], prior["working_capital"]), ([], {}, None))
                    view = self.get("/liquidity", period_end=period, filed_by=day)
                    self.assertEqual(view["cutoff_timezone"], "Asia/Tokyo")
                    self.assertEqual(len(view["issuers"]), 4)
                    shown = {item["ticker"]: item for item in view["issuers"]}[ticker]
                    self.assertEqual(shown["filings"][0]["document_id"], doc)
                    self.assertEqual(shown["working_capital"], working)
                    self.assertEqual(shown["current_ratio"], ratio)
                    self.assertEqual(shown["facts"]["operating_cash_flow"]["amount_jpy_millions"], cash_flow)
                    self.assertTrue(shown["facts"]["operating_cash_flow"]["citation"].endswith(f"#page={page}"))

    def test_successor_preserves_hitachi_amendment_and_history_scope(self):
        with patch.dict("os.environ", self.settings):
            prior = self.get("/liquidity", period_end="2025-03-31", filed_by="2025-07-30")["issuers"][0]
            amended = self.get("/liquidity", period_end="2025-03-31", filed_by="2025-07-31")["issuers"][0]
            self.assertEqual(prior["facts"], amended["facts"])
            self.assertEqual(amended["filings"][-1]["document_id"], "S100WFSJ")
            history = self.get("/history", filed_by="2026-06-23")
            self.assertEqual(len(history["issuers"]), 4)
            minebea = next(item for item in history["issuers"] if item["ticker"] == "6479")
            points = minebea["metrics"][0]["points"]
            self.assertEqual([(point["value"], point["covers_cutoff"]) for point in points],
                             [("133672", False), (None, True)])

    def test_missing_roster_fails_closed_and_can_roll_back(self):
        with patch.dict("os.environ", self.settings), patch.object(japan, "ROSTER", japan.ROSTER.with_name("absent.json")):
            self.assertEqual(self.client.get(BASE + "/datasets").status_code, 503)
            with patch.dict("os.environ", {"FILING_JAPAN_ROSTER_PREVIEW": "0",
                                          "FILING_JAPAN_ACTIVE_VERSION": "jp-v0002"}):
                self.assertEqual(self.get("/datasets")["active_version"], "jp-v0002")
