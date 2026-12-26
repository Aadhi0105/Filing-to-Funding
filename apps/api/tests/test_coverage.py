import os
import unittest
from contextlib import contextmanager
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from apps.api import dataset_access, main
from apps.api.dataset_access import Dataset

CUTOFF, VERIFIED = date(2026, 11, 19), date(2026, 12, 24)
RECORD = {"version": "v0006", "verified_through": "2026-12-24", "outcome": "extended",
          "checked_at": "2026-12-26T00:15:18+00:00"}
STATUS = {"sources": {"result": "review_required", "started_at": "2026-12-26T00:15:18+00:00",
                      "last_success_at": "2026-12-26T00:15:25+00:00", "new_sec_filings": 0,
                      "treasury_latest": "2026-12-24"}}


def dataset(version="v0006"):
    return Dataset(version, version[-1] * 64, "b" * 64, CUTOFF, "2026-12-03T00:00:00Z", date(2020, 1, 1), CUTOFF,
                   True, (), {})


class CoverageTest(unittest.TestCase):
    def catalog(self, record=RECORD, active="v0006"):
        versions = [dataset("v0004"), dataset_access.with_coverage(dataset(), record)]
        return patch.object(main, "catalog_state", return_value=(active, versions, STATUS))

    def test_extension_moves_only_the_active_view(self):
        with self.catalog():
            _, latest = main.selection()
            self.assertEqual((latest.filing_cutoff, latest.verified_through), (CUTOFF, VERIFIED))
            _, dated = main.selection(mode="filed_by", filed_by=VERIFIED)
            self.assertEqual(dated.filed_by, VERIFIED)
            with self.assertRaises(main.HTTPException) as error:
                main.selection(mode="filed_by", filed_by=date(2026, 12, 25))
            self.assertEqual(error.exception.status_code, 422)
            for version in ("v0004", "v0006"):
                _, archive = main.selection(mode="platform_snapshot", dataset_version=version)
                self.assertEqual((archive.filing_cutoff, archive.verified_through), (CUTOFF, None))
            with self.assertRaises(main.HTTPException):
                main.pin_research_snapshot("v0006", "6" * 64, VERIFIED)

    def test_rollback_does_not_borrow_another_snapshots_coverage(self):
        with self.catalog(active="v0004"):
            _, context = main.selection()
            self.assertEqual((context.dataset_version, context.verified_through), ("v0004", None))
            with self.assertRaises(main.HTTPException):
                main.selection(mode="filed_by", filed_by=VERIFIED)

    def test_treasury_never_moves_past_its_published_window(self):
        release = lambda end: SimpleNamespace(treasury_end=end)
        context = main.Context(dataset_version="v0006", methodology_version="reviewed", mode="latest", filed_by=None,
                               filing_cutoff=CUTOFF, verified_through=VERIFIED)
        self.assertEqual(main.treasury_cutoff(release(CUTOFF), context, None), CUTOFF)
        self.assertEqual(main.treasury_cutoff(release(VERIFIED), context, None), VERIFIED)
        with self.assertRaisesRegex(ValueError, "2026-11-19"):
            main.treasury_cutoff(release(CUTOFF), context, date(2026, 11, 20))
        context.verified_through = None
        self.assertEqual(main.treasury_cutoff(release(VERIFIED), context, None), CUTOFF)

    def test_status_separates_checks_filings_and_treasury(self):
        clock = patch("pipelines.refresh_dataset.now", return_value=datetime(2026, 12, 26, 12, tzinfo=timezone.utc))
        with self.catalog(), clock, TestClient(main.app) as client:
            body = client.get("/api/v1/datasets").json()
        refresh = body["refresh"]
        self.assertEqual([row["verified_through"] for row in body["versions"]], [None, "2026-12-24"])
        self.assertEqual({row["filing_cutoff"] for row in body["versions"]}, {"2026-11-19"})
        self.assertEqual((refresh["filing_coverage_stale"], refresh["treasury_coverage_stale"]), (False, True))
        self.assertEqual((refresh["filings_awaiting_review"], refresh["treasury_available_through"]), (0, "2026-12-24"))
        self.assertEqual(refresh["coverage_outcome"], "extended")

    def test_coverage_must_match_the_snapshot(self):
        for change in ({"version": "v0005"}, {"verified_through": "2026-11-18"}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "does not match"):
                dataset_access.with_coverage(dataset(), RECORD | change)

    def test_coverage_log_is_read_only_when_enabled(self):
        queries = []

        @contextmanager
        def reader(_):
            row = {"catalog": {"format_version": 1, "active_version": "v0006", "versions": []}, "snapshots": {},
                   "refresh_status": {}}
            yield SimpleNamespace(execute=lambda query: queries.append(query) or SimpleNamespace(fetchone=lambda: row))

        with patch.object(dataset_access, "hosted_reader", reader):
            for enabled in ("0", "1"):
                with patch.dict(os.environ, {"FILING_RUNTIME": "hosted", "FILING_COVERAGE_LOG": enabled,
                                             "FILING_ROLLBACK_DRILL": "1"}):
                    dataset_access.catalog_state()
        self.assertEqual(["coverage_log" in query for query in queries], [False, True])
        self.assertIn("ftf_release_drill.coverage_log", queries[1])


if __name__ == "__main__":
    unittest.main()
