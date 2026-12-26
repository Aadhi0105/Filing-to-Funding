"""Metric history contract checks, with optional parity checks against prepared local snapshots."""

import csv
import io
import os
import unittest
from datetime import date
from decimal import Decimal
from typing import get_args
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from pydantic import TypeAdapter

from apps.api import main, metric_history as history
from apps.api.dataset_access import Dataset
from pipelines.audit_metric_history import METRICS

LOCAL_API = os.environ.get("FILING_TEST_LOCAL_API") == "1"
if LOCAL_API:
    import httpx

LEGACY_HEADER = [
    "section", "cik", "ticker", "duration", "metric", "unit", "value", "status", "period_start", "period_end",
    "reporting_basis", "scope_key", "accessions", "dataset_version", "methodology_version", "mode", "filed_by",
    "filing_cutoff",
]


def dataset(version="v0006", annual=True):
    day = date(2026, 11, 19)
    return Dataset(version, "a" * 64, "b" * 64, day, "2026-12-03T00:00:00Z", day, day, annual, (), {})


def quarters(count):
    """Newest first, as the period query returns them."""
    return [{"fiscal_year": 2026 - index // 4, "quarter": 4 - index % 4, "period_start": None,
             "period_end": date(2026 - index // 4, 12 - 3 * (index % 4), 28)} for index in range(count)]


def point(value, status="available", **changes):
    return {"metric": "net_borrowing_debt", "unit": "USD", "value": value, "status": status, "period_start": None,
            "period_end": date(2026, 6, 30), "reporting_basis": "consolidated", "scope_key": "historical_balance_sheet",
            "fact_ids": [], "source_accessions": [], "fiscal_year": 2026, "quarter": 2} | changes


class MetricHistoryContract(unittest.TestCase):
    def request(self, metric=None, points=()):
        selected = (dataset(), main.Context(dataset_version="v0006", methodology_version="b" * 64, mode="latest",
                                            filed_by=None, filing_cutoff=date(2026, 11, 19)))
        base = {"company": {"cik": "0000049826", "ticker": "ITW", "name": "ITW"}, "duration": "quarter",
                "period": quarters(1)[0], "metrics": [], "series": [], "revisions": [], "sources": []}
        with (patch.object(main.company, "analysis", return_value=base),
              patch.object(main.metric_history, "metric_history",
                           return_value={"metric": metric, "unit": "USD", "points": list(points), "sources": []}) as call):
            result = main.analysis_request("0000049826", 2026, 2, "quarter", metric, selected)
        return result, call

    def rows(self, result):
        return list(csv.reader(io.StringIO(main.export(result).body.decode())))

    def test_keys_and_units_match_the_audited_inventory(self):
        self.assertEqual(history.UNITS, METRICS)
        self.assertEqual(set(get_args(history.HistoryMetric)), set(METRICS))

    def test_default_response_and_csv_are_unchanged(self):
        result, call = self.request()
        call.assert_not_called()
        served = TypeAdapter(main.AnalysisWithHistory | main.Analysis).dump_python(result, mode="json")
        self.assertEqual(list(served), ["context", "company", "period", "duration", "metrics", "series", "revisions", "sources"])
        self.assertEqual(self.rows(result), [LEGACY_HEADER])

    def test_history_keeps_sign_zero_and_missing_distinct(self):
        values = [point(Decimal("-12.50")), point(Decimal("0"), debt_basis="finance_leases_deducted"),
                  point(None, "unverified_borrowing_basis")]
        result, call = self.request("net_borrowing_debt", values)
        self.assertEqual(call.call_args.args[-1], "net_borrowing_debt")
        served = TypeAdapter(main.AnalysisWithHistory | main.Analysis).dump_python(result, mode="json")
        self.assertEqual([item["value"] for item in served["history"]["points"]], ["-12.50", "0", None])
        header, *rows = self.rows(result)
        self.assertEqual(header, [*LEGACY_HEADER, "fiscal_year", "quarter", "debt_basis"])
        rows = [dict(zip(header, row, strict=True)) for row in rows]
        self.assertEqual({row["section"] for row in rows}, {"metric_history"})
        self.assertEqual([row["value"] for row in rows], ["-12.50", "0", ""])
        self.assertEqual(rows[1]["debt_basis"], "finance_leases_deducted")
        self.assertEqual(rows[2]["status"], "unverified_borrowing_basis")

    def test_release_change_cannot_mix_versions(self):
        catalogs = [("v0006", [dataset("v0004"), dataset()], None), ("v0004", [dataset("v0004"), dataset()], None)]
        with patch.object(main, "catalog_state", side_effect=catalogs) as state:
            selected = main.selection(expected_dataset_version="v0006")
            with (patch.object(main.company, "analysis", side_effect=ValueError("stop")) as period,
                  self.assertRaises(ValueError)):
                main.analysis_request("0000049826", 2026, 2, "quarter", "cash_ratio", selected)
            self.assertEqual((selected[0].version, period.call_args.args[0].version), ("v0006", "v0006"))
            self.assertEqual(state.call_count, 1)
            with self.assertRaises(HTTPException) as changed:
                main.selection(expected_dataset_version="v0006")
        self.assertEqual(changed.exception.status_code, 409)
        result, call = self.request("cash_ratio")
        self.assertEqual(call.call_args.args[0].version, result.context.dataset_version)

    def test_only_listed_metrics_are_accepted(self):
        parameter = next(item for item in main.app.openapi()["paths"]["/api/v1/companies/{cik}/analysis"]["get"]["parameters"]
                         if item["name"] == "history_metric")
        self.assertFalse(parameter["required"])
        self.assertEqual(set(parameter["schema"]["anyOf"][0]["enum"]), set(METRICS))


class MetricHistoryQuery(unittest.TestCase):
    def read(self, rows, count=12, year=2026, quarter=4, metric="cash_ratio"):
        connection = MagicMock()
        connection.execute.return_value.fetchall.return_value = rows
        with (patch.object(history, "reader") as reader, patch.object(history.company, "require_company"),
              patch.object(history.company, "period_rows", return_value=quarters(count)),
              patch.object(history.company, "sources_for", return_value=[])):
            reader.return_value.__enter__.return_value = connection
            return history.metric_history(dataset(), "0000049826", "quarter", None, year, quarter, metric), connection

    def result_rows(self, count):
        return [{"position": index, "value": Decimal(index), "status": "available", "fact_ids": [], "source_accessions": []}
                for index in range(count, 0, -1)]

    def test_nine_periods_end_at_the_selection_and_use_one_metric_query(self):
        result, connection = self.read(self.result_rows(9))
        self.assertEqual([item["value"] for item in result["points"]], [Decimal(index) for index in range(1, 10)])
        self.assertEqual((result["points"][-1]["fiscal_year"], result["points"][-1]["quarter"]), (2026, 4))
        ends = [item["period_end"] for item in result["points"]]
        self.assertEqual(ends, sorted(ends))
        self.assertEqual(connection.execute.call_count, 2)
        self.assertEqual(connection.execute.call_args_list[0].args, ("SET LOCAL jit = off",))

    def test_missing_result_or_period_is_an_error(self):
        with self.assertRaises(ValueError):
            self.read(self.result_rows(8))
        with self.assertRaises(HTTPException) as missing:
            self.read([], year=2019)
        self.assertEqual(missing.exception.status_code, 404)

    def test_archive_without_annual_support_is_not_filled_in(self):
        period = {"fiscal_year": 2025, "quarter": None, "period_start": date(2025, 1, 1), "period_end": date(2025, 12, 31)}
        for metric in ("free_cash_flow", "fcf_margin"):
            connection = MagicMock()
            (result,) = history.metric_points(connection, dataset("v0001", False), "0000049826", [period], "annual", None, metric)
            self.assertEqual((result["value"], result["status"]), (None, "unsupported_by_snapshot"))
            connection.execute.assert_not_called()


@unittest.skipUnless(LOCAL_API, "Start the prepared local API to run integration checks")
class MetricHistoryIntegration(unittest.TestCase):
    def setUp(self):
        self.client = httpx.Client(base_url=os.environ.get("FILING_API_ORIGIN", "http://127.0.0.1:8000"), timeout=30)
        self.addCleanup(self.client.close)
        if self.client.get("/api/v1/datasets").json()["active_version"] != "v0006":
            self.skipTest("These cases use the reviewed v0006 release")

    def get(self, cik, route="analysis", **params):
        response = self.client.get(f"/api/v1/companies/{cik}/{route}", params=params)
        response.raise_for_status()
        return response

    def test_every_metric_matches_the_period_view_and_export(self):
        selections = (
            ("0000049826", {"fiscal_year": 2026, "quarter": 2, "mode": "filed_by", "filed_by": "2026-08-06"}),
            ("0000029905", {"fiscal_year": 2025, "quarter": 2, "mode": "platform_snapshot", "dataset_version": "v0006"}),
            ("0000030625", {"fiscal_year": 2026, "quarter": 3, "duration": "ttm"}),
            ("0001024478", {"fiscal_year": 2026, "duration": "annual"}),
            ("0000049826", {"fiscal_year": 2025, "duration": "annual", "mode": "platform_snapshot", "dataset_version": "v0001"}),
        )
        for cik, selection in selections:
            default = self.get(cik, **selection).json()
            self.assertNotIn("history", default)
            for metric in METRICS:
                with self.subTest(cik=cik, metric=metric, **selection):
                    body = self.get(cik, **selection, history_metric=metric).json()
                    result = body.pop("history")
                    self.assertEqual(body, default)
                    points = result["points"]
                    self.assertLessEqual(len(points), 9)
                    selected = next(item for item in default["metrics"] if item["metric"] == metric)
                    for key in selected.keys() - {"period_end"}:
                        self.assertEqual(points[-1][key], selected[key], key)
                    if metric == "free_cash_flow":
                        self.assertEqual([(item["value"], item["status"], item["period_end"]) for item in points],
                                         [(item["value"], item["status"], item["period_end"]) for item in default["series"]])
                    sources = {item["fact_id"]: item for item in result["sources"]}
                    self.assertEqual({fact for item in points for fact in item["fact_ids"]}, set(sources))
                    cutoff = selection.get("filed_by", default["context"]["filing_cutoff"])
                    self.assertTrue(all(item["filed_on"] <= cutoff for item in sources.values()))
                    rows = list(csv.DictReader(io.StringIO(self.get(cik, "export.csv", **selection, history_metric=metric).text)))
                    rows = [row for row in rows if row["section"] == "metric_history"]
                    self.assertEqual([(row["metric"], row["unit"], row["value"], row["status"], row["accessions"]) for row in rows],
                                     [(metric, result["unit"], item["value"] or "", item["status"],
                                       "|".join(item["source_accessions"])) for item in points])
                    self.assertEqual({row["dataset_version"] for row in rows}, {default["context"]["dataset_version"]})

    def test_filing_and_scope_boundaries(self):
        args = {"fiscal_year": 2026, "quarter": 2, "history_metric": "fcf_margin", "mode": "filed_by"}
        before = self.get("0000049826", **args, filed_by="2026-08-05").json()["history"]["points"]
        after = self.get("0000049826", **args, filed_by="2026-08-06").json()["history"]["points"]
        # A later comparative can replace an older source without changing the earlier value.
        self.assertEqual([item["value"] for item in before[:-1]], [item["value"] for item in after[:-1]])
        self.assertTrue(all(item["value"] for item in before[:-1]))
        self.assertEqual((before[-1]["value"], before[-1]["status"]), (None, "missing_compatible_operands"))
        self.assertEqual((after[-1]["numerator"], after[-1]["denominator"]), ("631000000", "4301000000"))
        dover = self.get("0000029905", fiscal_year=2024, quarter=4, history_metric="cash_capex").json()["history"]["points"]
        self.assertEqual([item["scope_key"] for item in dover[-3:]], ["dov_including_esg"] + ["dov_excluding_esg"] * 2)

    def test_stale_pin_and_unknown_metric_are_rejected(self):
        for route in ("analysis", "export.csv"):
            path = f"/api/v1/companies/0000049826/{route}"
            args = {"fiscal_year": 2026, "quarter": 2, "history_metric": "cash_ratio"}
            self.assertEqual(self.client.get(path, params=args | {"expected_dataset_version": "v0001"}).status_code, 409)
            self.assertEqual(self.client.get(path, params=args | {"history_metric": "reported_debt"}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
