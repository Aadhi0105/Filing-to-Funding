import json
from datetime import date, timedelta
from decimal import Decimal
from os import environ
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api import japan, uk
from apps.api.main import app
from pipelines.qualify_uk import CANDIDATE, CANDIDATE_ID, CORRECTED_ID

BASE = "/api/v1/uk"
SOURCE = json.loads(CANDIDATE.read_bytes())


class UkApiTest(TestCase):
    def setUp(self):
        enabled = patch.dict(environ, {"FILING_UK_DATASETS": "1"})
        enabled.start()
        self.addCleanup(enabled.stop)
        # The routers alone, because the public request limits would refuse this many checks.
        markets = FastAPI()
        markets.include_router(japan.router)
        markets.include_router(uk.router)
        self.client = TestClient(markets)

    def issuers(self, period_end, cutoff):
        report = self.client.get(f"{BASE}/liquidity?period_end={period_end}&filed_by={cutoff}").raise_for_status().json()
        return {issuer["lei"]: issuer for issuer in report["issuers"]}

    def test_disabling_the_uk_leaves_the_japan_market_serving(self):
        settings = {"FILING_JAPAN_DATASETS": "1", "FILING_JAPAN_CANDIDATE": "", "FILING_JAPAN_ACTIVE_VERSION": "jp-v0001"}
        japan = "/api/v1/japan/liquidity"
        with patch.dict(environ, settings):
            before = self.client.get(japan).raise_for_status().content
            for value in ("0", ""):
                with patch.dict(environ, {"FILING_UK_DATASETS": value}):
                    self.assertEqual(self.client.get(BASE + "/datasets").status_code, 404)
                    self.assertEqual(self.client.get(BASE + "/liquidity").status_code, 404)
                    self.assertEqual(self.client.get(japan).raise_for_status().content, before)

    def test_catalog_pins_the_reviewed_candidate(self):
        response = TestClient(app).get(BASE + "/datasets").raise_for_status()
        self.assertEqual(response.headers["cache-control"], "no-store")
        version, = response.json()["versions"]
        self.assertEqual((version["version"], version["snapshot_id"], version["status"]), ("uk-v0001", CANDIDATE_ID, "active"))
        self.assertEqual([period["period_end"] for period in version["periods"]], ["2025-12-31", "2024-12-31"])
        self.assertEqual(self.client.post(BASE + "/liquidity").status_code, 405)

    def test_every_figure_waits_for_its_registry_receipt_day(self):
        self.assertEqual(len(SOURCE["reports"]), 20)
        for source in SOURCE["reports"]:
            received, end = date.fromisoformat(source["eligible_on"]), source["period_end"]
            with self.subTest(document=source["document_id"]):
                early = self.issuers(end, received - timedelta(days=1))
                self.assertEqual(len(early), 10)
                withheld = early[source["lei"]]
                self.assertEqual((withheld["status"], withheld["facts"], withheld["reports"]), ("unavailable", {}, []))
                self.assertIsNone(withheld["working_capital"])
                self.assertIsNone(withheld["current_ratio"])

                shown = self.issuers(end, received)[source["lei"]]
                amounts = {metric: fact["amount_gbp_millions"] for metric, fact in shown["facts"].items()}
                self.assertEqual(amounts, {metric: fact["amount"] for metric, fact in source["facts"].items()})
                self.assertEqual(Decimal(shown["working_capital"]),
                                 Decimal(amounts["current_assets"]) - Decimal(amounts["current_liabilities"]))
                report, = shown["reports"]
                self.assertEqual(report["registry_received_on"], source["statutory"]["received_on"])
                self.assertEqual(report["interest_paid_in"], source["interest_paid_in"])
                self.assertEqual(report["notes"], source["notes"])
                for metric, fact in shown["facts"].items():
                    page = source["facts"][metric].get("page")
                    self.assertEqual(fact["citation"], source["statutory"]["url"] + (f"#page={page}" if page else ""))

    def test_later_restatement_never_replaces_the_original_figure(self):
        travis = "2138001I27OUBAF22K83"
        before = self.issuers("2024-12-31", "2026-06-08")[travis]
        after = self.issuers("2024-12-31", "2026-06-09")[travis]
        self.assertEqual(before["later_comparatives"], [])
        self.assertEqual(after["facts"], before["facts"])
        self.assertEqual(after["facts"]["operating_cash_flow"]["amount_gbp_millions"], "222.5")
        later, = after["later_comparatives"]
        self.assertEqual((later["amount_gbp_millions"], later["eligible_on"]), ("277.4", "2026-06-09"))

    def test_response_labels_and_order(self):
        report = self.client.get(BASE + "/liquidity").raise_for_status().json()
        self.assertEqual((report["currency"], report["amount_scale"], report["cutoff_timezone"], report["availability_basis"]),
                         ("GBP", 1000000, "Europe/London", "companies_house_receipt_day"))
        self.assertEqual((report["period"]["period_end"], report["filed_by"]), ("2025-12-31", "2026-12-28"))
        names = [issuer["name"] for issuer in report["issuers"]]
        self.assertEqual(names, sorted(names))
        self.assertTrue(all(issuer["status"] == "reported" and len(issuer["facts"]) == 4 for issuer in report["issuers"]))

    def test_malformed_unavailable_and_changed_requests_are_distinct(self):
        for query, status in (
            ("filed_by=2026-06-31", 422), ("filed_by=yesterday", 422), ("filed_by=2026-12-29", 422),
            ("filed_by=2025-12-30", 422), ("filed_by=2026-06-01&filed_by=2026-06-02", 422),
            ("period_end=2023-12-31", 422), ("dataset_version=jp-v0003", 422),
            ("dataset_version=uk-v0002", 404), ("expected_snapshot_id=" + "a" * 64, 409),
            ("expected_snapshot_id=" + CANDIDATE_ID, 200),
        ):
            with self.subTest(query=query):
                self.assertEqual(self.client.get(BASE + "/liquidity?" + query).status_code, status)

    def test_changed_or_missing_data_is_withheld(self):
        changed = json.loads(CANDIDATE.read_bytes())
        changed["reports"][0]["facts"]["cash"]["amount"] = "556.5"
        with TemporaryDirectory() as directory:
            path = Path(directory) / "changed.json"
            path.write_text(json.dumps(changed))
            for source in (path, Path(directory) / "missing.json"):
                with self.subTest(source=source.name), patch.dict(uk.DATASETS, {"uk-v0001": (source, CANDIDATE_ID)}):
                    for route in ("/datasets", "/liquidity"):
                        self.assertEqual(self.client.get(BASE + route).status_code, 503)

    def test_company_history_replays_the_same_pinned_archive(self):
        parameters = {"ticker": "TPK", "dataset_version": "uk-v0001", "expected_snapshot_id": CANDIDATE_ID}
        for cutoff, operating, ratios in (
            ("2025-06-02", [None, None], [None, None]),
            ("2025-06-03", ["222.5", None], ["1.68", None]),
            ("2026-06-09", ["222.5", "375.3"], ["1.68", "1.72"]),
        ):
            with self.subTest(cutoff=cutoff):
                report = self.client.get(BASE + "/history", params={**parameters, "filed_by": cutoff})
                history = report.raise_for_status().json()
                self.assertEqual((history["filed_by"], history["snapshot_id"], history["cutoff_timezone"]),
                                 (cutoff, CANDIDATE_ID, "Europe/London"))
                series = {row["metric"]: row for row in history["metrics"]}
                self.assertEqual(len(series), 6)
                self.assertEqual([point["value"] for point in series["operating_cash_flow"]["points"]], operating)
                self.assertEqual([point["value"] for point in series["current_ratio"]["points"]], ratios)
                self.assertEqual(series["operating_cash_flow"]["unit"], "GBP_millions")
                self.assertEqual(series["current_ratio"]["unit"], "x")
                first = series["operating_cash_flow"]["points"][0]
                self.assertEqual(bool(first["citations"]), cutoff >= "2025-06-03")
        for params, status in (
            ({"ticker": "NONE"}, 404), ({"ticker": "TPK", "expected_snapshot_id": "a" * 64}, 409),
            ([("ticker", "TPK"), ("ticker", "WEIR")], 422),
        ):
            self.assertEqual(self.client.get(BASE + "/history", params=params).status_code, status)

    def history(self, ticker, version, cutoff=None):
        params = {"ticker": ticker, "dataset_version": version} | ({"filed_by": cutoff} if cutoff else {})
        report = self.client.get(BASE + "/history", params=params).raise_for_status().json()
        return {row["metric"]: row["points"] for row in report["metrics"]}

    def test_versions_after_the_active_one_are_not_public(self):
        names = list(uk.DATASETS)
        for index, active in enumerate(names):
            with patch.dict(environ, {"FILING_UK_ACTIVE_VERSION": active}):
                catalog = self.client.get(BASE + "/datasets").raise_for_status().json()
                self.assertEqual(catalog["active_version"], active)
                self.assertEqual([(entry["version"], entry["status"]) for entry in catalog["versions"]],
                                 [(name, "active" if name == active else "archived") for name in names[:index + 1]])
                for later in names[index + 1:]:
                    self.assertEqual(self.client.get(f"{BASE}/liquidity?dataset_version={later}").status_code, 404)
        with patch.dict(environ, {"FILING_UK_ACTIVE_VERSION": "uk-v0009"}):
            self.assertEqual(self.client.get(BASE + "/datasets").status_code, 503)

    def test_archives_answer_the_same_whichever_version_is_active(self):
        for version in ("uk-v0001", "uk-v0002"):
            paths = [f"{BASE}/liquidity?dataset_version={version}&period_end=2024-12-31",
                     *(f"{BASE}/history?ticker={issuer['ticker']}&dataset_version={version}"
                       for issuer in SOURCE["issuers"].values())]
            answers = []
            for active in (version, "uk-v0003"):
                with patch.dict(environ, {"FILING_UK_ACTIVE_VERSION": active}):
                    answers.append([self.client.get(path).raise_for_status().content for path in paths])
            self.assertEqual(*answers)

    def test_a_damaged_successor_leaves_the_requested_archive_serving(self):
        path = f"{BASE}/liquidity?dataset_version=uk-v0001"
        with TemporaryDirectory() as folder, patch.dict(environ, {"FILING_UK_ACTIVE_VERSION": "uk-v0003"}):
            before = self.client.get(path).raise_for_status().content
            broken = Path(folder) / "broken.json"
            broken.write_text("{}")
            with patch.dict(uk.DATASETS, {"uk-v0003": (broken, CORRECTED_ID)}):
                self.assertEqual(self.client.get(BASE + "/datasets").status_code, 503)
                self.assertEqual(self.client.get(path).raise_for_status().content, before)

    def test_costain_restatement_waits_for_its_own_report(self):
        costain = "213800PKIJBZ2EDTKC88"
        with patch.dict(environ, {"FILING_UK_ACTIVE_VERSION": "uk-v0003"}):
            before, after = (self.issuers("2023-12-31", day)[costain] for day in ("2025-05-27", "2025-05-28"))
            self.assertEqual(before["later_comparatives"], [])
            self.assertEqual({item["metric"]: item["amount_gbp_millions"] for item in after["later_comparatives"]},
                             {"current_assets": "398.1", "current_liabilities": "306.6", "operating_cash_flow": "69.8"})
            self.assertEqual(before["facts"], after["facts"])
            self.assertEqual(after["facts"]["current_assets"]["amount_gbp_millions"], "324.5")
            early = self.history("COST", "uk-v0003", "2025-05-27")
            self.assertFalse([point for points in early.values() for point in points if point["basis_change"]])

    def test_lines_break_only_for_a_stated_reason_about_that_metric(self):
        breaks, joins = {}, 0
        with patch.dict(environ, {"FILING_UK_ACTIVE_VERSION": "uk-v0003"}):
            for issuer in SOURCE["issuers"].values():
                published = self.history(issuer["ticker"], "uk-v0002")
                for metric, points in self.history(issuer["ticker"], "uk-v0003").items():
                    for old, new in zip(published[metric], points, strict=True):
                        for key in ("value", "status", "eligible_on", "citations"):
                            self.assertEqual(old[key], new[key])
                    self.assertIsNone(points[0]["basis_change"])
                    for prior, point in zip(points, points[1:]):
                        joins += 1
                        self.assertEqual(prior["scope_key"] != point["scope_key"], bool(point["basis_change"]))
                        if point["basis_change"]:
                            breaks.setdefault(metric, set()).add((issuer["ticker"], point["period_end"][:4]))
        balances = {("ESNT", "2022"), ("TPK", "2021"), ("WEIR", "2021")}
        self.assertEqual(joins, 300)
        self.assertEqual(breaks, {
            "cash": {("ESNT", "2022"), ("TPK", "2021")},
            "current_assets": balances | {("COST", "2024")}, "current_liabilities": balances | {("COST", "2024")},
            "current_ratio": balances | {("COST", "2024")},
            "working_capital": balances | {("KLR", "2021"), ("KLR", "2022")},
            "operating_cash_flow": {("COST", "2024"), ("ESNT", "2021"), ("ESNT", "2023"), ("TPK", "2022"),
                                    ("TPK", "2025"), ("WEIR", "2022")},
        })
