import json
import unittest
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pipelines import prepare_coverage_candidate as candidate

DETAILS = {"sec_filing_cutoff": "2026-11-19", "treasury_window": ["2020-01-01", "2026-11-19"]}
CURVES = (b"Date,2 Yr,5 Yr,10 Yr\n11/19/2026,4.76,4.86,5.04\n11/20/2026,4.80,4.90,5.10\n"
          b"12/24/2026,4.85,4.86,5.04\n12/28/2026,4.90,4.91,5.09\n")
SOURCE = {"year": 2026, "source_url": "https://home.treasury.gov/rates.csv", "sha256": "a" * 64, "byte_count": 10,
          "storage_key": "sources/a.csv", "retrieved_at": "2026-12-29T00:15:00+00:00"}


class CoverageCandidateTest(unittest.TestCase):
    def review(self, *, findings=(), changed=(), version="v0006", verified="2026-12-24"):
        summary = {"verified_through": verified, "treasury": {"published_observations_changed": list(changed)}}
        with (
            TemporaryDirectory() as folder,
            patch.object(candidate.coverage_backlog, "published_curves", return_value={}),
            patch.object(candidate.coverage_backlog, "backlog", return_value=(list(findings), summary)),
            patch.object(candidate.coverage_backlog, "payload", return_value=CURVES),
        ):
            check = Path(folder) / "check.json"
            check.write_text(json.dumps({"reviewed_version": version, "sec": [], "treasury": [SOURCE]}))
            return candidate.review_evidence(check, Path(folder), check, Path(folder), DETAILS)

    def test_adds_only_new_observations_inside_the_verified_interval(self):
        source, _, rates, _ = self.review()
        self.assertEqual(list(rates), [date(2026, 11, 20), date(2026, 12, 24)])
        document = candidate.treasury_document(source, rates)
        self.assertEqual(document["rates"][0], {"observation_date": "2026-11-20", "maturity_months": 24,
                                                "yield_percent": "4.80"})
        self.assertEqual(len(document["rates"]), 6)

    def test_unreviewed_evidence_is_refused(self):
        for options, message in (({"findings": [{"finding": "later_filing"}]}, "filing evidence"),
                                 ({"version": "v0005"}, "filing evidence"),
                                 ({"changed": ["2026-11-18"]}, "Treasury yields changed"),
                                 ({"verified": "2026-11-19"}, "no Treasury observations")):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.review(**options)

    def test_published_rows_must_stay_identical(self):
        before = Counter(["core.reported_facts\t{1}", "core.filings\t{2}"])
        rates = {date(2026, 11, 20): {24: Decimal("4.80")}}
        added = Counter(["raw.source_payloads\tp", "raw.source_fetches\tf",
                         *(f"core.treasury_yield_observations\t{month}" for month in (24, 60, 120))])
        candidate.verify_additions(before, before + added, rates)
        with self.assertRaisesRegex(ValueError, "changed or removed"):
            candidate.verify_additions(before, added + Counter(["core.reported_facts\t{9}", "core.filings\t{2}"]), rates)
        with self.assertRaisesRegex(ValueError, "outside the reviewed"):
            candidate.verify_additions(before, before + added + Counter(["core.reported_facts\t{3}"]), rates)

    def test_peer_check_changes_only_the_treasury_total(self):
        original = candidate.PEER_CHECK.read_text().splitlines()
        extended = candidate.extended_peer_check(72).splitlines()
        changed = [(old.strip(), new.strip()) for old, new in zip(original, extended, strict=True) if old != new]
        self.assertEqual(changed, [("OR (SELECT count(*) FROM core.treasury_yield_observations) <> 5181",
                                    "OR (SELECT count(*) FROM core.treasury_yield_observations) <> 5253")])


if __name__ == "__main__":
    unittest.main()
