"""Verify the local agent-facing read-only tool boundary and the snapshot contract."""

import os
from unittest import TestCase, skipUnless
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx

from apps.api.main import app
from apps.api.public_boundary import RESEARCH_TOOLS_PATH

TOOLS = {"search_filings", "get_metric", "calculate_funding_scenario"}


class ResearchToolBoundary(TestCase):
    def setUp(self):
        self.local = TestClient(app, client=("127.0.0.1", 12345))
        self.addCleanup(self.local.close)

    @patch.dict(os.environ, {"FILING_RUNTIME": "local", "FILING_RESEARCH_TOOLS": "0", "K_SERVICE": ""})
    def test_feature_disabled_by_default(self):
        self.assertEqual(self.local.get(RESEARCH_TOOLS_PATH).status_code, 404)

    @patch.dict(os.environ, {"FILING_RUNTIME": "hosted", "FILING_RESEARCH_TOOLS": "1"})
    def test_hosted_runtime_cannot_enable_the_tools(self):
        self.assertEqual(self.local.get(RESEARCH_TOOLS_PATH).status_code, 404)

    @patch.dict(os.environ, {"FILING_RUNTIME": "local", "FILING_RESEARCH_TOOLS": "1", "K_SERVICE": ""})
    def test_manifest_and_execution_boundary(self):
        manifest = self.local.get(RESEARCH_TOOLS_PATH).json()
        self.assertEqual({entry["name"] for entry in manifest}, TOOLS)
        self.assertTrue(all(entry["input_schema"]["additionalProperties"] is False for entry in manifest))
        with TestClient(app, client=("203.0.113.1", 12345)) as remote:
            self.assertEqual(remote.get(RESEARCH_TOOLS_PATH, headers={"X-Forwarded-For": "127.0.0.1"}).status_code, 404)

        params = {"dataset_version": "v0006", "snapshot_id": "a" * 64}
        request = {"tool": "get_metric", "arguments": {"cik": "0000091142", "metric": "free_cash_flow"}}
        with patch("apps.api.main.current_catalog") as catalog:
            cases = (
                ({"tool": "write_workspace", "arguments": {}}, 422),
                ({**request, "arguments": {**request["arguments"], "dataset_version": "v0003"}}, 422),
                ({"tool": "get_metric", "arguments": {"cik": "0000091142", "metric": "cash_ratio", "quarter": 3}}, 422),
                ({"tool": "search_filings", "arguments": {"cik": "0000091142", "limit": 9}}, 422),
                ({"tool": "search_filings", "arguments": {"cik": "0000091142", "topic": "revolving_credit",
                                                          "query": "credit facility"}}, 422),
            )
            for payload, status in cases:
                with self.subTest(payload=payload):
                    self.assertEqual(self.local.post(RESEARCH_TOOLS_PATH, params=params, json=payload).status_code, status)
            self.assertEqual(self.local.post(RESEARCH_TOOLS_PATH, params=params,
                                             content=b"x" * 4097, headers={"Content-Type": "application/json"}).status_code, 413)
            catalog.assert_not_called()


@skipUnless(os.environ.get("FILING_TEST_RESEARCH_TOOLS") == "1", "Use the enabled local v0006 tool service")
class ResearchToolIntegration(TestCase):
    def setUp(self):
        self.client = httpx.Client(base_url=os.environ.get("FILING_API_ORIGIN", "http://127.0.0.1:8000"), timeout=15)
        self.addCleanup(self.client.close)
        response = self.client.get("/api/v1/datasets")
        response.raise_for_status()
        self.snapshots = {record["version"]: record for record in response.json()["versions"]}

    def run_tool(self, tool, arguments, version="v0006", cutoff=None, snapshot_id=None):
        params = {"dataset_version": version, "snapshot_id": snapshot_id or self.snapshots[version]["snapshot_id"]}
        if cutoff is not None:
            params["filed_by"] = cutoff
        return self.client.post(RESEARCH_TOOLS_PATH, params=params, json={"tool": tool, "arguments": arguments})

    def test_filing_availability_respects_new_york_cutoff_and_reviewed_topics(self):
        arguments = {"cik": "0000091142", "query": "0000091142-26-000104", "form": "10-Q"}
        before = self.run_tool("search_filings", arguments, cutoff="2026-10-28").json()
        after = self.run_tool("search_filings", arguments, cutoff="2026-10-29").json()
        self.assertEqual(before["result"]["status"], "no_results")
        self.assertEqual(after["snapshot_id"], self.snapshots["v0006"]["snapshot_id"])
        self.assertEqual(after["result"]["filings"][0]["accession"], "0000091142-26-000104")

        note = self.run_tool("search_filings", {"cik": "0000049826", "topic": "debt_maturities", "limit": 3}).json()
        self.assertEqual(note["result"]["status"], "available")
        self.assertEqual(len(note["result"]["citations"]), 3)
        self.assertTrue(note["result"]["truncated"])
        self.assertTrue(all(citation["url"].startswith("https://www.sec.gov/Archives/")
                            for citation in note["result"]["citations"]))
        archived = self.run_tool("search_filings", {"cik": "0000049826", "topic": "debt_maturities"}, version="v0003")
        self.assertEqual(archived.json()["result"]["status"], "not_in_snapshot")

    def test_metric_keeps_exact_values_and_source_cutoffs(self):
        arguments = {"cik": "0000091142", "metric": "free_cash_flow"}
        reply = self.run_tool("get_metric", arguments).json()
        self.assertEqual(reply["result"]["metric"]["value"], "162900000")
        self.assertEqual(reply["result"]["period"]["period_end"], "2026-09-30")
        self.assertTrue(reply["result"]["sources"])
        past = self.run_tool("get_metric", arguments, cutoff="2026-10-28").json()
        self.assertEqual(past["context"]["mode"], "filed_by")
        self.assertEqual(past["result"]["period"]["period_end"], "2026-06-30")
        self.assertTrue(all(fact["filed_on"] <= "2026-10-28" for fact in past["result"]["sources"]))
        missing = self.run_tool("get_metric", {"cik": "0000030625", "metric": "cash_ratio"}).json()["result"]
        self.assertEqual((missing["status"], missing["metric"]["value"]), ("unavailable", None))
        self.assertEqual(self.run_tool("get_metric", arguments, snapshot_id="1" * 64).status_code, 409)
        self.assertEqual(self.run_tool("get_metric", arguments, cutoff="2026-11-20").status_code, 422)

    def test_funding_uses_existing_engine_and_preserves_debt_evidence(self):
        parameters = {"principal_usd": "100000000", "repricing_share": ".25", "shock_bps": "-100",
                      "horizon_years": "1", "spread_bps": "125", "curve_date": "2026-11-15"}
        response = self.run_tool("calculate_funding_scenario", parameters)
        response.raise_for_status()
        result = response.json()["result"]
        self.assertEqual(result["incremental_interest_usd"], "-250000")
        self.assertEqual(result["curve"]["observation_date"], "2026-11-13")
        self.assertTrue(result["curve"]["source_url"].startswith("https://"))

        debt = {"maturity_source": {"cik": "0000049826", "accession": "0000049826-26-000008",
                                   "fiscal_year": 2027, "dataset_version": "v0006"},
                "repricing_share": ".5", "shock_bps": "100", "horizon_years": "1"}
        result = self.run_tool("calculate_funding_scenario", debt, cutoff="2026-02-13").json()["result"]
        self.assertEqual(result["incremental_interest_usd"], "7335000")
        self.assertTrue(result["maturity_source"]["url"].endswith("#f-1131"))
