import json
import shutil
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
from os import environ
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from pipelines.qualify_uk import (
    CANDIDATE, CANDIDATE_ID, CORRECTED, CORRECTED_ID, CORRECTIONS, HISTORY, HISTORY_ID, HISTORY_REVIEW, REVIEW,
    build_candidate, build_corrected_candidate, corrected_payload, derived_metrics, digest, first_amount, london_day,
    public_report, read_candidate, replay, store_candidate, tagged_facts, validate_review,
)

TPK = "2138001I27OUBAF22K83"
YEARS = ("2024-12-31", "2025-12-31")


def day(value):
    return date.fromisoformat(value)


def pick(document, lei, end):
    return next(report for report in document["reports"] if (report["lei"], report["period_end"]) == (lei, end))


class UkCandidateTest(TestCase):
    def setUp(self):
        self.candidate = read_candidate(CANDIDATE, CANDIDATE_ID)

    def revise(self, kind, facts, eligible="2025-08-01"):
        original = pick(self.candidate, TPK, YEARS[0])
        revised = deepcopy(original)
        revised.update(document_id="SYNTHETIC", kind=kind, parent_document_id=original["document_id"],
                       eligible_on=eligible, facts=facts, scope="Synthetic test event")
        revised["statutory"].update(received_on=eligible, sha256="0" * 64, url=original["statutory"]["url"].replace(
            original["document_id"], "SYNTHETIC"))
        self.candidate["reports"].append(revised)
        return original, revised

    def period(self, cutoff):
        return replay(self.candidate, day(cutoff))[TPK][YEARS[0]]

    def test_qualified_counts_and_values_match_the_review(self):
        review = json.loads(REVIEW.read_bytes())
        self.assertEqual(len(self.candidate["issuers"]), 10)
        self.assertEqual(len(self.candidate["reports"]), 20)
        result = replay(self.candidate, day(self.candidate["reviewed_through"]))
        periods = [result[lei][end] for lei in self.candidate["issuers"] for end in YEARS]
        self.assertEqual(sum(len(period["facts"]) for period in periods), 80)
        self.assertEqual(sum(period[key] is not None for period in periods
                             for key in ("working_capital", "current_ratio")), 40)
        for report in review["reports"]:
            period = result[report["lei"]][report["period_end"]]
            self.assertEqual({key: fact["amount"] for key, fact in period["facts"].items()},
                             {key: fact["amount"] for key, fact in report["facts"].items()})
            self.assertEqual({key: period[key] for key in report["expected_derived"]}, report["expected_derived"])

    def test_every_report_appears_on_its_day_and_not_before(self):
        for report in self.candidate["reports"]:
            eligible = day(report["eligible_on"])
            before = replay(self.candidate, eligible - timedelta(days=1)).get(report["lei"], {})
            self.assertNotIn(report["period_end"], before)
            self.assertIn(report["period_end"], replay(self.candidate, eligible)[report["lei"]])

    def test_later_comparative_never_replaces_the_original(self):
        eligible = pick(self.candidate, TPK, YEARS[1])["eligible_on"]
        before = self.period((day(eligible) - timedelta(days=1)).isoformat())
        after = self.period(eligible)
        self.assertEqual(before["later_comparatives"], [])
        self.assertEqual([item["amount"] for item in after["later_comparatives"]], ["277.4"])
        self.assertEqual(before["facts"], after["facts"])
        self.assertEqual(after["facts"]["operating_cash_flow"]["amount"], "222.5")

    def test_london_day_across_both_clock_changes(self):
        for moment, expected in (
            ("2025-03-29T23:30:00+00:00", "2025-03-29"), ("2025-03-30T22:59:59+00:00", "2025-03-30"),
            ("2025-03-30T23:00:00+00:00", "2025-03-31"), ("2025-10-25T22:59:59+00:00", "2025-10-25"),
            ("2025-10-25T23:00:00+00:00", "2025-10-26"), ("2025-10-26T23:59:59+00:00", "2025-10-26"),
            ("2025-10-27T00:00:00+00:00", "2025-10-27"),
        ):
            self.assertEqual(london_day(moment), day(expected), moment)
        with self.assertRaisesRegex(ValueError, "UTC offset"):
            london_day("2025-03-30T12:00:00")

    def test_replacement_changes_only_its_facts_from_its_own_day(self):
        original, _ = self.revise("replacement", {"cash": {"amount": "1.0", "label": "Cash", "page": 1}})
        validate_review(self.candidate)
        self.assertEqual(self.period("2025-07-31")["facts"]["cash"]["amount"], "244.4")
        after = self.period("2025-08-01")
        self.assertEqual(after["facts"]["cash"]["document_id"], "SYNTHETIC")
        self.assertEqual(after["facts"]["current_assets"]["document_id"], original["document_id"])

    def test_metadata_only_correction_keeps_every_fact(self):
        self.revise("replacement", {})
        validate_review(self.candidate)
        before, after = self.period("2025-07-31"), self.period("2025-08-01")
        self.assertEqual(before["facts"], after["facts"])
        self.assertEqual(len(after["reports"]), 2)

    def test_withdrawal_removes_facts_from_its_own_day(self):
        self.revise("withdrawal", {})
        validate_review(self.candidate)
        self.assertEqual(self.period("2025-07-31")["status"], "reported")
        after = self.period("2025-08-01")
        self.assertEqual((after["status"], after["facts"], after["current_ratio"]), ("withdrawn", {}, None))

    def test_unlinked_or_early_revision_is_rejected(self):
        _, revised = self.revise("replacement", {})
        revised["parent_document_id"] = "WRONG"
        with self.assertRaisesRegex(ValueError, "parent report"):
            validate_review(self.candidate)

    def test_lost_issuer_link_leaves_the_statutory_evidence(self):
        for facts in (period["facts"] for periods in replay(
                self.candidate, day(self.candidate["reviewed_through"])).values() for period in periods.values()):
            for fact in facts.values():
                self.assertTrue(fact["evidence_url"].startswith("https://find-and-update.company-information"))
        self.assertNotIn("issuer_pdf", json.dumps(self.candidate))

    def test_identity_duplicates_and_dates_are_rejected(self):
        def lei_checksum(data):
            data["issuers"]["2138001I27OUBAF22K84"] = data["issuers"].pop(TPK)

        def reused_file(data):
            data["reports"][1]["statutory"]["sha256"] = data["reports"][0]["statutory"]["sha256"]

        def early_date(data):
            data["reports"][0]["eligible_on"] = "2025-04-01"

        def unchecked_publication(data):
            data["reports"][0].update(eligible_on="2025-04-01", availability_basis="first_publication_day",
                                      publication={"checked_by": "script", "source": "x", "published_on": "2025-04-01"})

        for change, message in (
            (lei_checksum, "invalid LEI"), (reused_file, "evidence reused"), (early_date, "receipt day"),
            (unchecked_publication, "publication evidence"),
            (lambda data: data["reports"].append(deepcopy(data["reports"][0])), "duplicate report"),
            (lambda data: data["reports"].pop(), "Every reviewed issuer"),
            (lambda data: data["reports"][0]["facts"].pop("cash"), "incomplete original"),
        ):
            data = deepcopy(self.candidate)
            change(data)
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                validate_review(data)

    def test_ratio_is_suppressed_with_a_reason(self):
        facts = {"current_assets": {"amount": "5.0"}, "current_liabilities": {"amount": "0"}}
        self.assertEqual(derived_metrics(facts)["current_ratio_reason"], "non_positive_denominator")
        facts.pop("current_liabilities")
        self.assertEqual(derived_metrics(facts)["current_ratio_reason"], "missing_input")

    def test_statement_match_rejects_the_prior_year_column(self):
        row = "Total current assets 1,653.5 1,563.2"
        self.assertTrue(first_amount(row, "current assets", "1,653.5"))
        self.assertFalse(first_amount(row, "current assets", "1,563.2"))
        self.assertTrue(first_amount("(754.4) (735.0)", None, "754.4", "735.0"))
        self.assertFalse(first_amount("(735.0) (754.4)", None, "754.4", "735.0"))

    def test_candidate_identity_and_storage_are_immutable(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "candidate.json"
            store_candidate(path, self.candidate)
            store_candidate(path, self.candidate)
            changed = deepcopy(self.candidate)
            changed["reports"][0]["facts"]["cash"]["amount"] = "1.0"
            with self.assertRaisesRegex(ValueError, "different version"):
                store_candidate(path, changed)
            path.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, "identity"):
                read_candidate(path, CANDIDATE_ID)


class UkCorrectionTest(TestCase):
    def setUp(self):
        self.base = read_candidate(HISTORY, HISTORY_ID)
        self.corrected = read_candidate(CORRECTED, CORRECTED_ID)
        self.corrections = json.loads(CORRECTIONS.read_bytes())

    def test_published_files_come_from_the_reviewed_inputs(self):
        self.assertEqual(digest(corrected_payload(self.base, self.corrections)), CORRECTED_ID)
        reviews = [json.loads(path.read_bytes()) for path in (REVIEW, HISTORY_REVIEW)]
        reports = {report["document_id"]: public_report(report) for review in reviews for report in review["reports"]}
        self.assertEqual({report["document_id"]: report for report in self.base["reports"]}, reports)

    def test_only_the_reviewed_corrections_differ(self):
        changed = {"comparatives": [], "notes": []}
        for old, new in zip(self.base["reports"], self.corrected["reports"], strict=True):
            for key in old:
                if old[key] != new[key]:
                    changed[key].append(old["document_id"])
        self.assertEqual(changed, {"comparatives": [self.corrections["comparatives"][0]["document_id"]],
                                   "notes": [self.corrections["notes"][0]["document_id"]]})

    def test_every_material_restatement_or_interest_change_breaks_the_line(self):
        reports = {(report["lei"], report["period_end"]): report for report in self.corrected["reports"]}
        for (lei, end), report in reports.items():
            prior = reports.get((lei, f"{int(end[:4]) - 1}-12-31"))
            if prior is None:
                self.assertEqual(report["basis_changes"], [])
                continue
            filed = {metric: fact["amount"] for metric, fact in prior["facts"].items()}
            restated = filed | {item["metric"]: item["amount"] for item in report["comparatives"]}
            needed = {"operating_cash_flow"} if prior["interest_paid_in"] != report["interest_paid_in"] else set()
            both = [derived_metrics({metric: {"amount": value} for metric, value in values.items()}) | values
                    for values in (filed, restated)]
            for metric in {*filed, "working_capital", "current_ratio"}:
                old, new = (Decimal(values[metric]) for values in both)
                if abs(new - old) >= abs(old) * Decimal("0.05"):
                    needed.add(metric)
            self.assertLessEqual(needed, {item["metric"] for item in report["basis_changes"]}, (lei, end))

    def test_corrections_cannot_replace_published_evidence(self):
        repeated = deepcopy(self.corrections)
        repeated["comparatives"].append(repeated["comparatives"][0])
        unexplained = deepcopy(self.corrections)
        unexplained["basis_changes"][0]["reason"] = " "
        for corrections, message in ((repeated, "already published"), (unexplained, "a reason"),
                                     ({**self.corrections, "base_candidate_id": CANDIDATE_ID}, "different dataset")):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                corrected_payload(self.base, corrections)


@skipUnless(environ.get("FILING_TEST_UK_EVIDENCE"), "Requires the reviewed UK evidence folder")
class UkEvidenceTest(TestCase):
    def setUp(self):
        self.source = Path(environ["FILING_TEST_UK_EVIDENCE"])
        self.review = json.loads(REVIEW.read_bytes())

    def test_rebuild_is_deterministic_and_order_independent(self):
        expected = read_candidate(CANDIDATE, CANDIDATE_ID)
        self.assertEqual(build_candidate(self.review, self.source), expected)
        self.review["reports"].reverse()
        self.assertEqual(build_candidate(self.review, self.source), expected)

    def test_corrected_dataset_rebuilds_and_rejects_a_wrong_comparative(self):
        corrections = json.loads(CORRECTIONS.read_bytes())
        self.assertEqual(build_corrected_candidate(corrections, self.source), read_candidate(CORRECTED, CORRECTED_ID))
        for index in range(len(corrections["comparatives"])):
            wrong = deepcopy(corrections)
            wrong["comparatives"][index]["amount"] = "1.0"
            with self.subTest(index), self.assertRaisesRegex(ValueError, "comparative differs"):
                build_corrected_candidate(wrong, self.source)

    def test_changed_amounts_are_rejected_for_every_report(self):
        for index, report in enumerate(self.review["reports"]):
            for metric in report["facts"]:
                wrong = deepcopy(self.review)
                fact = wrong["reports"][index]["facts"][metric]
                fact["amount"] = str(Decimal(fact["amount"]) + Decimal("0.1"))
                single = deepcopy(wrong)
                single["reports"] = [wrong["reports"][index]]
                single["issuers"] = {report["lei"]: wrong["issuers"][report["lei"]]}
                with self.subTest(report["document_id"], metric=metric), self.assertRaisesRegex(ValueError, "differs"):
                    build_candidate(single, self.source, min_issuers=1)

    def test_missing_or_corrupt_original_creates_no_version(self):
        name = "SPX-2024.zip"
        with TemporaryDirectory() as directory:
            evidence, output = Path(directory) / "evidence", Path(directory) / "candidate.json"
            evidence.mkdir()
            for path in self.source.iterdir():
                (evidence / path.name).symlink_to(path)
            (evidence / name).unlink()
            with self.assertRaises(FileNotFoundError):
                store_candidate(output, build_candidate(self.review, evidence))
            shutil.copy(self.source / name, evidence / name)
            with (evidence / name).open("r+b") as handle:
                handle.truncate(1000)
            with self.assertRaisesRegex(ValueError, "differs from the reviewed evidence"):
                store_candidate(output, build_candidate(self.review, evidence))
            self.assertFalse(output.exists())

    def test_tagged_segment_figures_are_ignored(self):
        path = self.source / "SPX-2024.zip"
        facts = tagged_facts("SPX", path.read_bytes(), "213800WFVZQMHOZP2W17", day("2024-01-01"), day(YEARS[0]))
        self.assertEqual({key: {str(value) for value in values} for key, values in facts.items()}, {
            "cash": {"334.2"}, "current_assets": {"986.9"}, "current_liabilities": {"533.1"},
            "operating_cash_flow": {"312.8"}})

    def test_nine_issuers_hold_the_release_and_the_manifest_alone_restores_ten(self):
        full = deepcopy(self.review)
        self.review["issuers"].pop(TPK)
        self.review["reports"] = [report for report in self.review["reports"] if report["lei"] != TPK]
        with self.assertRaisesRegex(ValueError, "At least 10"):
            build_candidate(self.review, self.source)
        self.assertEqual(len(build_candidate(self.review, self.source, min_issuers=9)["issuers"]), 9)
        self.assertEqual(len(build_candidate(full, self.source)["issuers"]), 10)
