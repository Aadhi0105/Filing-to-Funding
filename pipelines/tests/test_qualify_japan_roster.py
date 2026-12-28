from copy import deepcopy
from datetime import date
import json
from os import environ
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from apps.api.japan import ROSTER, ROSTER_ID
from pipelines.ingest_japan import replay_filings
from pipelines.qualify_japan_roster import REVIEW, build_roster, read_roster, validate_period


class JapanRosterQualificationTest(TestCase):
    def test_pin_detects_tampering(self):
        roster = json.loads(ROSTER.read_bytes())
        period = roster["periods"]["2025-03-31"]
        period["filings"][0]["facts"]["cash"]["amount_jpy_millions"] += 1
        with TemporaryDirectory() as directory:
            altered = Path(directory) / "altered.json"
            altered.write_text(json.dumps(roster))
            with self.assertRaisesRegex(ValueError, "identity"):
                read_roster(altered, ROSTER_ID)

    def test_value_changing_amendment_updates_only_its_fact_from_its_own_day(self):
        period = read_roster(ROSTER, ROSTER_ID)["2025-03-31"]
        original = period["filings"][0]
        amended = deepcopy(original)
        amended.update(document_type="130", document_id="S100TEST",
                       filed_at="2025-07-09T15:00:00+09:00", eligible_on="2025-07-10",
                       parent_document_id=original["document_id"], amendment_scope="cash",
                       facts={"cash": {"amount_jpy_millions": 42, "pdf_page": 2}})
        amended["source"]["edinet_pdf_url"] = amended["source"]["edinet_pdf_url"].replace(original["document_id"], "S100TEST")
        period["filings"].append(amended)
        validate_period(period)
        issuer = original["issuer_id"]
        before = replay_filings({issuer: {}}, [original, amended], date(2025, 7, 9))[issuer]
        after = replay_filings({issuer: {}}, [original, amended], date(2025, 7, 10))[issuer]
        self.assertNotEqual(before["facts"]["cash"], after["facts"]["cash"])
        self.assertEqual(after["facts"]["cash"]["amount_jpy_millions"], 42)
        self.assertEqual(after["facts"]["current_assets"], before["facts"]["current_assets"])
        self.assertEqual(after["working_capital"], before["working_capital"])
        self.assertEqual(len(after["filings"]), 2)
        amended["parent_document_id"] = "S100WRONG"
        with self.assertRaisesRegex(ValueError, "invalid amendment parent"):
            validate_period(period)

    @skipUnless(environ.get("FILING_TEST_JAPAN_ROSTER_EVIDENCE"), "Requires the four reviewed statutory PDFs")
    def test_originals_reconcile_repeatably_and_reject_wrong_or_missing_inputs(self):
        review = json.loads(REVIEW.read_bytes())
        source = Path(environ["FILING_TEST_JAPAN_ROSTER_EVIDENCE"])
        expected = json.loads(ROSTER.read_bytes())
        self.assertEqual(build_roster(review, source), expected)
        self.assertEqual(build_roster(review, source), expected)
        with TemporaryDirectory() as directory:
            with self.assertRaises(FileNotFoundError):
                build_roster(review, Path(directory))
        wrong = deepcopy(review)
        wrong["periods"][0]["filings"][0]["cover_page"] = 1
        with self.assertRaisesRegex(ValueError, "cover or issuer identity"):
            build_roster(wrong, source)
        wrong = deepcopy(review)
        wrong["periods"][0]["filings"][0]["facts"]["cash"]["amount"] += 1
        with self.assertRaisesRegex(ValueError, "differs from the qualification"):
            build_roster(wrong, source)
