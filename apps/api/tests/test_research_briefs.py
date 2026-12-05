from copy import deepcopy
from datetime import date
from decimal import Decimal
import json
import os
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx

from apps.api import research_brief_model
from apps.api.main import app
from apps.api.public_boundary import RESEARCH_BRIEFS_PATH
from apps.api.research_briefs import compare_results

CIK = "0001024478"
HIGHLIGHT = {"id": f"{CIK}-value", "kind": "value", "cik": CIK}


def observation(value, fact_id, accession):
    return {
        "period": {"fiscal_year": 2024, "quarter": None, "period_end": date(2024, 9, 30)},
        "metric": {"metric": "cash_capex", "value": Decimal(value), "unit": "USD", "status": "available",
                   "period_start": date(2023, 10, 1), "period_end": date(2024, 9, 30),
                   "reporting_basis": "consolidated", "scope_key": "stable", "fact_ids": [fact_id],
                   "source_accessions": [accession]},
        "company": {"cik": CIK, "ticker": "ROK"},
        "sources": [{"fact_id": fact_id, "accession": accession}],
        "sources_truncated": False,
    }


class BriefComparisonTest(TestCase):
    def test_requires_same_scope_and_complete_evidence(self):
        before = observation("224700000", 1, "old")
        after = observation("225000000", 2, "new")
        self.assertEqual(compare_results(before, after), ("changed", Decimal("300000"), after["sources"]))

        changed_scope = deepcopy(after)
        changed_scope["metric"]["scope_key"] = "different"
        self.assertEqual(compare_results(before, changed_scope)[0], "incompatible")
        lacking_evidence = deepcopy(after)
        lacking_evidence["sources"] = []
        self.assertEqual(compare_results(before, lacking_evidence)[0], "incomplete_evidence")

    def test_unchanged_and_missing_remain_distinct(self):
        before = observation("224700000", 1, "old")
        self.assertEqual(compare_results(before, before), ("unchanged", Decimal(0), []))
        self.assertEqual(compare_results(None, before), ("period_unavailable", None, []))


class BriefModelTest(TestCase):
    def setUp(self):
        self.rows = [{"cik": CIK, "current": observation("225000000", 2, "new"), "delta": None}]

    @patch.dict(os.environ, {"FILING_BRIEF_MODEL_ENABLED": "0"})
    def test_disabled_and_unrequested_requests_do_not_call_provider(self):
        with patch.object(research_brief_model.httpx, "Client") as transport:
            self.assertEqual(research_brief_model.ordered_highlights([HIGHLIGHT], self.rows, False),
                             ([HIGHLIGHT], "local"))
            self.assertEqual(research_brief_model.ordered_highlights([HIGHLIGHT], self.rows, True),
                             ([HIGHLIGHT], "model_unavailable"))
            transport.assert_not_called()

    @patch.dict(os.environ, {"FILING_BRIEF_MODEL_ENABLED": "1", "FILING_BRIEF_MODEL": "fixture",
                            "AI_GATEWAY_API_KEY": "test-only"})
    def test_validates_model_ids_without_accepting_text_or_figures(self):
        cases = (
            ({"ids": [HIGHLIGHT["id"]]}, "model_selected"),
            ({"ids": ["unverified"]}, "model_fallback"),
            ({"ids": [HIGHLIGHT["id"], HIGHLIGHT["id"]]}, "model_fallback"),
            ({"ids": [HIGHLIGHT["id"]], "summary": "unverified"}, "model_fallback"),
        )
        for reply, status in cases:
            with self.subTest(status=status, reply=reply):
                requests = []

                def handler(request):
                    requests.append(request)
                    payload = json.dumps({"choices": [{"message": {"content": json.dumps(reply)}}]}).encode()
                    return httpx.Response(200, stream=httpx.ByteStream(payload))

                client = httpx.Client(transport=httpx.MockTransport(handler))
                with patch.object(research_brief_model.httpx, "Client", return_value=client):
                    self.assertEqual(research_brief_model.ordered_highlights([HIGHLIGHT], self.rows, True),
                                     ([HIGHLIGHT], status))
                self.assertEqual(len(requests), 1)
                body = json.loads(requests[0].content)
                self.assertEqual(body["max_completion_tokens"], 128)
                submitted = json.loads(body["messages"][1]["content"])
                self.assertEqual(set(submitted[0]), {"id", "kind", "cik", "ticker", "metric", "value", "unit", "delta"})


class BriefBoundaryTest(TestCase):
    @patch.dict(os.environ, {"FILING_RUNTIME": "local", "FILING_RESEARCH_TOOLS": "1", "K_SERVICE": ""})
    def test_unknown_fields_and_oversized_requests_never_read_data(self):
        with TestClient(app, client=("127.0.0.1", 12345)) as client, patch("apps.api.main.current_catalog") as catalog:
            params = {"dataset_version": "v0006", "snapshot_id": "a" * 64}
            payload = {"companies": [CIK, "0000049826"], "metric": "cash_capex"}
            self.assertEqual(client.post(RESEARCH_BRIEFS_PATH, params=params,
                                         json={**payload, "instruction": "untrusted"}).status_code, 422)
            self.assertEqual(client.post(RESEARCH_BRIEFS_PATH, params=params,
                                         json={**payload, "companies": [CIK, CIK]}).status_code, 422)
            self.assertEqual(client.post(RESEARCH_BRIEFS_PATH, params=params, content=b"x" * 4097,
                                         headers={"Content-Type": "application/json"}).status_code, 413)
            catalog.assert_not_called()

    @patch.dict(os.environ, {"FILING_RUNTIME": "local", "FILING_RESEARCH_TOOLS": "0", "K_SERVICE": ""})
    def test_off_switch_blocks_brief_before_reading_snapshot(self):
        with TestClient(app, client=("127.0.0.1", 12345)) as client, patch("apps.api.main.current_catalog") as catalog:
            self.assertEqual(client.post(RESEARCH_BRIEFS_PATH, params={"dataset_version": "v0006", "snapshot_id": "a" * 64},
                                         json={"companies": [CIK, "0000049826"], "metric": "cash_capex"}).status_code, 404)
            catalog.assert_not_called()
