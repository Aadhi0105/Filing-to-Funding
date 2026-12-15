"""Japan source qualification and historical replay regression checks."""

import copy
import hashlib
import json
import os
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from pipelines import ingest_japan as japan

SOURCE_DIR = os.environ.get("FILING_TEST_JAPAN_SOURCE_DIR")


def checked_review():
    return json.loads(japan.REVIEW.read_bytes())


class JapanIngestionTest(unittest.TestCase):
    def setUp(self):
        self.review = checked_review()
        self.candidate = {
            "candidate_id": "test", "cutoff_timezone": "Asia/Tokyo", "currency": "JPY",
            "amount_scale": 1_000_000, "accounting_basis": "IFRS", "scope": "consolidated",
            "period_start": self.review["period_start"], "period_end": self.review["period_end"],
            "reviewed_through": self.review["reviewed_through"], "issuers": self.review["issuers"],
            "filings": [
                {**filing, "source": {"url": f"{japan.EDINET}/{filing['document_id']}.pdf"},
                 "facts": {metric: {"amount_jpy_millions": evidence["amount"], "pdf_page": evidence["page"]}
                           for metric, evidence in filing["facts"].items()}}
                for filing in self.review["filings"]
            ],
            "benchmark": self.review["benchmark"],
        }

    def at(self, cutoff):
        return japan.replay(self.candidate, date.fromisoformat(cutoff))

    def test_tokyo_cutoffs_and_remuneration_only_amendment(self):
        outcomes = (
            ("2025-03-31", False, 0, 0), ("2025-04-01", True, 0, 0),
            ("2025-06-24", True, 0, 0), ("2025-06-25", True, 1, 0),
            ("2025-06-26", True, 1, 0), ("2025-06-27", True, 1, 1),
            ("2025-07-30", True, 1, 1), ("2025-07-31", True, 2, 1),
        )
        for cutoff, rate, hitachi_count, mhi_count in outcomes:
            with self.subTest(cutoff=cutoff):
                result = self.at(cutoff)
                self.assertEqual(result["cutoff_timezone"], "Asia/Tokyo")
                self.assertEqual(result["benchmark"] is not None, rate)
                for issuer_id, count in (("E01737", hitachi_count), ("E02126", mhi_count)):
                    issuer = result["issuers"][issuer_id]
                    self.assertEqual(len(issuer["filings"]), count)
                    self.assertEqual(len(issuer["facts"]), 4 if count else 0)

        hitachi = self.at("2025-07-31")["issuers"]["E01737"]
        self.assertEqual(hitachi["filings"][-1]["document_id"], "S100WFSJ")
        self.assertEqual(hitachi["facts"], self.at("2025-07-30")["issuers"]["E01737"]["facts"])
        self.assertTrue(hitachi["facts"]["cash"]["citation"].endswith("S100W56G.pdf#page=111"))
        self.assertEqual((hitachi["working_capital"], hitachi["current_ratio"]), (689998, "1.12"))
        with self.assertRaisesRegex(ValueError, "within the reviewed period"):
            self.at("2025-08-01")

    def test_value_changing_amendment_applies_on_its_own_eligible_day(self):
        correction = {
            **self.candidate["filings"][-1],
            "document_id": "S100TEST", "filed_at": "2025-07-01T23:59:00+09:00", "eligible_on": "2025-07-02",
            "amendment_scope": "current_liabilities", "source": {"url": f"{japan.EDINET}/S100TEST.pdf"},
            "facts": {"current_liabilities": {"amount_jpy_millions": 6_000_000, "pdf_page": 2}},
        }
        self.candidate["filings"].append(correction)  # Deliberately out of order.
        japan.validate_history(self.candidate["issuers"], self.candidate["filings"],
                               date(2025, 3, 31), date(2025, 7, 31))
        before = self.at("2025-07-01")["issuers"]["E01737"]
        after = self.at("2025-07-02")["issuers"]["E01737"]
        self.assertEqual(before["facts"]["current_liabilities"]["amount_jpy_millions"], 5_907_845)
        self.assertEqual(after["facts"]["current_liabilities"]["amount_jpy_millions"], 6_000_000)
        self.assertTrue(after["facts"]["current_liabilities"]["citation"].endswith("S100TEST.pdf#page=2"))
        self.assertEqual(after["facts"]["cash"], before["facts"]["cash"])
        self.assertEqual((after["working_capital"], after["current_ratio"]), (597843, "1.10"))
        self.assertEqual(self.at("2025-07-31")["issuers"]["E01737"]["facts"], after["facts"])

    def test_missing_and_nonpositive_denominators(self):
        facts = {"current_assets": {"amount_jpy_millions": 4}}
        self.assertEqual(japan.liquidity_metrics(facts), {"working_capital": None, "current_ratio": None})
        for liabilities in (0, -2):
            facts["current_liabilities"] = {"amount_jpy_millions": liabilities}
            self.assertEqual(japan.liquidity_metrics(facts),
                             {"working_capital": 4 - liabilities, "current_ratio": None})

    def test_unresolved_amendments_and_nonpublic_filings_stop_ingestion(self):
        for changes, error in (
            ({"parent_document_id": "S100W6XE"}, "amendment parent"),
            ({"amendment_scope": ""}, "amendment scope"),
            ({"disclosure_status": "withdrawn"}, "disclosure status"),
            ({"eligible_on": "2025-07-30"}, "filing dates"),
            ({"document_id": "S100W56G"}, "duplicate EDINET document"),
        ):
            with self.subTest(changes=changes):
                review = copy.deepcopy(self.review)
                review["filings"][-1].update(changes)
                with self.assertRaisesRegex(ValueError, error):
                    japan.build_candidate(review, Path("unused"))

    def test_mof_fresh_capture_checks_the_selected_row_and_next_session(self):
        review = self.review["benchmark"]
        header = "Interest Rate,,,(Unit : %)\nDate,2Y,5Y,10Y\n"
        observed = "2025/3/31,0.854,1.113,1.497\n"
        next_day = "2025/4/1,0.855,1.122,1.511\n"
        refreshed = "2026-12-16T08:30:00+09:00"
        data = (header + observed + next_day).encode()
        with self.assertRaisesRegex(ValueError, "actual retrieval timestamp"):
            japan.reconcile_benchmark(review, data, hashlib.sha256(data).hexdigest())
        record = japan.reconcile_benchmark(review, data, hashlib.sha256(data).hexdigest(), refreshed)
        self.assertEqual(record["yields_percent"], review["yields_percent"])
        self.assertEqual(record["source"]["retrieved_at"], "2026-12-15T23:30:00+00:00")
        self.assertFalse(record["historical_vintage_verified"])
        for rows, reason in (
            (observed + observed + next_day, "exactly one MOF observation"),
            (observed.replace("1.497", "1.498") + next_day, "yields differ"),
            (observed + next_day.replace("2025/4/1", "2025/4/2"), "next MOF observation"),
        ):
            with self.subTest(reason=reason):
                data = (header + rows).encode()
                with self.assertRaisesRegex(ValueError, reason):
                    japan.reconcile_benchmark(review, data, hashlib.sha256(data).hexdigest(), refreshed)


@unittest.skipUnless(SOURCE_DIR, "Set FILING_TEST_JAPAN_SOURCE_DIR to verify the private source files")
class JapanSourceTest(unittest.TestCase):
    def test_original_pdf_and_csv_reconciliation_is_repeatable(self):
        source_dir = Path(SOURCE_DIR)
        review = checked_review()
        first = japan.build_candidate(review, source_dir)
        second = japan.build_candidate(review, source_dir)
        self.assertEqual(first, second)
        self.assertEqual(len(first["filings"]), 3)
        self.assertEqual(sum(len(filing["facts"]) for filing in first["filings"]), 8)
        mhi = japan.replay(first, date(2025, 7, 31))["issuers"]["E02126"]
        self.assertEqual((mhi["working_capital"], mhi["current_ratio"]), (765333, "1.24"))

    def test_pdf_hash_mismatch_fails_before_extraction(self):
        with patch.object(japan, "source_bytes", return_value=(b"%PDF- changed", "changed")):
            with self.assertRaisesRegex(ValueError, "PDF differs from the reviewed source"):
                japan.build_candidate(checked_review(), Path(SOURCE_DIR))
