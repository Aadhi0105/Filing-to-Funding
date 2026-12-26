import hashlib
import json
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from pipelines import coverage_backlog as review
from pipelines import backfill_sec as sec

CUTOFF = date(2026, 11, 19)
FIELDS = (*sec.FILING_COLUMNS, "items")
NIGHT_CHECK = "2026-12-26T00:15:20+00:00"  # 19:15 on 25 December in New York.


class CoverageBacklogTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.archive = Path(folder.name)
        self.rows = {}
        for cik, filings in review.reviewed_filings().items():
            self.rows[cik] = [
                [accession, row["form_type"], row["report_end"], row["filed_on"], row["accepted_at_utc"],
                 row["filing_url"].rsplit("/", 1)[1], ""] for accession, row in filings.items()
            ]
            self.rows[cik].append(["0000000001-20-000001", "8-K", "2020-01-02", "2020-01-02",
                                   "2020-01-02T12:00:00+00:00", "old.htm", "2.02"])
        self.retrieved = dict.fromkeys(self.rows, NIGHT_CHECK)
        self.history = []
        self.csv = ("Date,2 Yr,5 Yr,10 Yr\n11/19/2026,4.76,4.86,5.04\n11/20/2026,4.70,4.80,5.00\n"
                    "11/24/2026,4.71,4.81,5.01\n")

    def store(self, content, extension):
        digest = hashlib.sha256(content).hexdigest()
        (self.archive / f"{digest}.{extension}").write_bytes(content)
        return {"sha256": digest, "byte_count": len(content), "storage_key": f"sources/{digest}.{extension}"}

    def run_review(self, baseline=None):
        captures = []
        for cik, rows in self.rows.items():
            columns = dict(zip(FIELDS, map(list, zip(*rows))))
            body = json.dumps({"cik": cik, "filings": {"recent": columns, "files": self.history}}).encode()
            captures.append({"cik": cik, "source_kind": "sec_submissions", "retrieved_at": self.retrieved[cik],
                             "source_url": sec.endpoint(cik, "sec_submissions"), **self.store(body, "json")})
        evidence = {"reviewed_version": "v0006", "sec": captures,
                    "treasury": [{"year": 2026, **self.store(self.csv.encode(), "csv")}]}
        return review.backlog(evidence, self.archive, CUTOFF, CUTOFF, baseline)

    def add(self, form, filed, *, end="2026-12-31", items="", cik="0000049826"):
        self.rows[cik].append(["0000049826-26-000999", form, end, filed, f"{filed}T21:00:00+00:00", "new.htm", items])

    def test_quiet_interval_advances_to_the_last_completed_day(self):
        self.add("8-K", "2026-12-10", items="5.02,9.01")
        findings, summary = self.run_review()
        self.assertEqual(findings, [])
        self.assertEqual((summary["issuers_checked"], summary["verified_through"]), (10, "2026-12-24"))
        self.assertEqual(sum(row["reviewed_filings_matched"] for row in summary["issuers"]), 268)
        self.assertEqual(summary["issuers"][0]["other_later_forms"], {"8-K": 1})

    def test_day_completes_after_the_new_york_buffer(self):
        for retrieved, day in (("2026-12-25T10:59:59+00:00", "2026-12-23"), ("2026-12-25T11:00:00+00:00", "2026-12-24"),
                               ("2026-07-02T10:00:00+00:00", "2026-07-01")):
            with self.subTest(retrieved=retrieved):
                self.assertEqual(review.completed_day(retrieved).isoformat(), day)
        with self.assertRaisesRegex(ValueError, "UTC offset"):
            review.completed_day("2026-12-25T11:00:00")

    def test_slowest_issuer_sets_the_verified_day(self):
        self.retrieved["0000030625"] = "2026-12-20T00:15:00+00:00"
        self.assertEqual(self.run_review()[1]["verified_through"], "2026-12-18")

    def test_later_filing_stops_coverage_the_day_before(self):
        for form in ("10-Q", "10-K/A"):
            with self.subTest(form=form):
                self.add(form, "2026-12-10")
                findings, summary = self.run_review()
                self.assertEqual([row["finding"] for row in findings], ["later_filing"])
                self.assertEqual(summary["verified_through"], "2026-12-09")
                self.rows["0000049826"].pop()

    def test_related_disclosures_need_review(self):
        for form, items in (("8-K", "4.02,9.01"), ("10-KT", ""), ("NT 10-Q", "")):
            with self.subTest(form=form):
                self.add(form, "2026-12-10", items=items)
                findings, summary = self.run_review()
                self.assertEqual([row["finding"] for row in findings], ["related_disclosure"])
                self.assertEqual(summary["verified_through"], "2026-12-09")
                self.rows["0000049826"].pop()

    def test_changed_history_holds_the_published_day(self):
        rows = self.rows["0000049826"]
        original = [list(row) for row in rows]
        cases = {
            "reviewed_filing_missing": lambda: rows.pop(-2),
            "reviewed_filing_changed": lambda: rows[-2].__setitem__(3, "2026-10-29"),
            "unreviewed_earlier_filing": lambda: self.add("10-Q/A", "2026-11-18", end="2026-09-30"),
        }
        for finding, change in cases.items():
            with self.subTest(finding=finding):
                change()
                findings, summary = self.run_review()
                self.assertEqual([row["finding"] for row in findings], [finding])
                self.assertEqual(summary["verified_through"], "2026-11-19")
                rows[:] = [list(row) for row in original]

    def test_incomplete_or_altered_evidence_is_rejected(self):
        self.history = [{"filingTo": "2026-12-01"}]
        with self.assertRaisesRegex(ValueError, "does not cover"):
            self.run_review()
        self.history = []
        removed = self.rows.pop("0000030625")
        with self.assertRaisesRegex(ValueError, "ten reviewed issuers"):
            self.run_review()
        self.rows["0000030625"] = removed
        self.run_review()
        source = {"sha256": hashlib.sha256(self.csv.encode()).hexdigest(), "byte_count": len(self.csv)}
        (self.archive / f"{source['sha256']}.csv").write_bytes(self.csv.replace("4.76", "4.77").encode())
        with self.assertRaisesRegex(ValueError, "does not match its receipt"):
            review.payload(source, self.archive, "csv")

    def test_treasury_reports_gaps_and_revised_yields_separately(self):
        published = {CUTOFF: {24: Decimal("4.76"), 60: Decimal("4.86"), 120: Decimal("5.04")}}
        _, summary = self.run_review(published)
        treasury = summary["treasury"]
        self.assertEqual((treasury["latest_observation"], treasury["new_observations"]), ("2026-11-24", 2))
        self.assertEqual(treasury["weekdays_without_observation"], ["2026-11-23"])
        self.assertEqual(treasury["published_observations_changed"], [])
        published[CUTOFF][120] = Decimal("5.05")
        self.assertEqual(self.run_review(published)[1]["treasury"]["published_observations_changed"], ["2026-11-19"])
        self.assertEqual(summary["verified_through"], "2026-12-24")


if __name__ == "__main__":
    unittest.main()
