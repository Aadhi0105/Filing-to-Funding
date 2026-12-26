"""Tie the metric history cases to reviewed statement evidence and check the audit rules."""

import copy
import csv
import json
import unittest
from decimal import Decimal
from pathlib import Path

from pipelines import audit_metric_history as audit

ROOT = Path(__file__).resolve().parents[2]
CASES = {case["id"]: case for case in json.loads(audit.CASES.read_text())["cases"]}


def pilot(accession, basis="consolidated", ends_on=None):
    """Reviewed statement lines for one pilot filing, in USD."""
    filings = json.loads((ROOT / "testdata/reconciled/sec_pilot.json").read_text())["filings"]
    filing = next(item for item in filings if item["accession"] == accession)
    return {line[0]: line[2] * filing["usd_scale"] for statement in filing["statements"]
            if statement["basis"] == basis and statement.get("ends_on") == ends_on for line in statement["lines"]}


def sampled(accession):
    with (ROOT / "testdata/cohort_expansion/statement_samples.csv").open() as handle:
        return {row["concept"]: int(row["value"]) for row in csv.DictReader(handle) if row["accession"] == accession}


def response():
    """A minimal consistent analysis with one filing."""
    flows = {"operating_cash_flow": "10", "cash_capex": "4", "free_cash_flow": "6"}
    metrics = [{
        "metric": key, "unit": unit, "value": flows.get(key), "status": "available" if key in flows else "mixed_filings",
        "reporting_basis": "consolidated", "scope_key": "s", "debt_basis": None, "fact_ids": [1],
        "source_accessions": ["a"], "numerator": None, "denominator": None,
    } for key, unit in audit.METRICS.items()]
    return {"context": {"dataset_version": "v0006"}, "company": {"ticker": "T"}, "duration": "quarter",
            "period": {"fiscal_year": 2026, "quarter": 2}, "metrics": metrics,
            "sources": [{"fact_id": 1, "accession": "a", "filing_url": "u"}]}


class CaseEvidence(unittest.TestCase):
    def matches(self, case, **amounts):
        for metric, amount in amounts.items():
            expected = CASES[case]["expected"][metric]
            with self.subTest(case=case, metric=metric):
                if isinstance(amount, tuple):
                    self.assertEqual((int(expected["numerator"]), int(expected["denominator"])), amount)
                else:
                    self.assertEqual(int(expected["value"]), amount)

    def liquidity(self, case, balance, cash=True):
        assets, liabilities = balance["current_assets"], balance["current_liabilities"]
        self.matches(case, working_capital=assets - liabilities, current_ratio=(assets, liabilities))
        if cash:
            self.matches(case, cash_ratio=(balance["cash_and_equivalents"], liabilities))

    def test_itw_quarter_is_half_year_less_first_quarter(self):
        first, half = pilot("0000049826-26-000028"), pilot("0000049826-26-000049")
        operating = half["operating_cash_flow"] - first["operating_cash_flow"]
        capex = first["cash_capex_outflow"] - half["cash_capex_outflow"]
        for case in ("itw-2026q2-filing-day", "itw-2026q2-archive"):
            self.matches(case, operating_cash_flow=operating, cash_capex=capex, free_cash_flow=operating - capex)
            self.liquidity(case, half)

    def test_dover_quarter_uses_the_later_continuing_comparative(self):
        nine = pilot("0000029905-24-000045", "continuing_operations")
        half = pilot("0000029905-25-000024", "continuing_operations", "2024-06-30")
        operating = nine["operating_cash_flow"] - half["operating_cash_flow"]
        capex = half["cash_capex_outflow"] - nine["cash_capex_outflow"]
        self.matches("dov-2024q3-comparative-day", operating_cash_flow=operating, cash_capex=capex,
                     free_cash_flow=operating - capex)
        for case, accession in (("dov-2024q3-comparative-day", "0000029905-24-000045"),
                                ("dov-2024q3-before-comparative", "0000029905-24-000045"),
                                ("dov-2024q2-scope-boundary", "0000029905-24-000035")):
            balance = pilot(accession)
            self.matches(case, working_capital=balance["current_assets"] - balance["current_liabilities"])

    def test_rockwell_borrowing_debt_deducts_finance_leases_once(self):
        year = pilot("0001024478-26-000048")
        debt = (year["short_term_debt"] + year["current_portion_long_term_debt"] + year["noncurrent_debt"]
                - year["finance_lease_liabilities"])
        cash = year["cash_and_equivalents"]
        self.matches("rok-2026-borrowing-basis", borrowing_debt=debt, net_borrowing_debt=debt - cash,
                     cash_to_debt=(cash, debt), operating_cash_flow=year["operating_cash_flow"],
                     cash_capex=-year["cash_capex_outflow"],
                     free_cash_flow=year["operating_cash_flow"] + year["cash_capex_outflow"],
                     working_capital=year["current_assets"] - year["current_liabilities"])

    def test_sparse_and_peer_cases(self):
        half, nine = sampled("0000091142-26-000098"), sampled("0000091142-26-000104")
        operating, revenue, income = (nine[key] - half[key] for key in ("operating_cash_flow", "revenue", "net_income"))
        capex = half["cash_capex_outflow"] - nine["cash_capex_outflow"]
        self.matches("aos-2026q3-sparse-quarter", operating_cash_flow=operating, cash_capex=capex,
                     free_cash_flow=operating - capex, fcf_margin=(operating - capex, revenue),
                     cash_conversion=(operating, income))
        self.liquidity("aos-2026q3-sparse-quarter", nine)
        self.matches("aos-2026q2-missing-prior-filing",
                     working_capital=half["current_assets"] - half["current_liabilities"])
        with (ROOT / "docs/peer_expansion_statement_coverage.csv").open() as handle:
            row = next(item for item in csv.DictReader(handle) if item["accession"] == "0000030625-26-000026")
        self.assertEqual(row["cash_and_equivalents"], "")
        self.liquidity("fls-2026q3-cash-tag", {key: int(row[key]) for key in ("current_assets", "current_liabilities")},
                       cash=False)

    def test_every_positive_case_cites_a_filing(self):
        for case in CASES.values():
            positive = any("status" not in expected for expected in case["expected"].values())
            self.assertLessEqual(set(case["expected"]), set(audit.METRICS))
            if positive:
                self.assertTrue(case["evidence_urls"], case["id"])


class AuditRules(unittest.TestCase):
    def test_consistent_response_is_counted_by_status(self):
        self.assertEqual(audit.problems(response()), [])
        rows = audit.coverage([response()])
        self.assertEqual(len(rows), 12)
        self.assertEqual({row[8:] for row in rows}, {("available", 1, 1, "2026Q2"), ("mixed_filings", 1, 1, "2026Q2")})

    def test_contract_violations_are_reported(self):
        def change(index, **fields):
            item = copy.deepcopy(response())
            item["metrics"][index].update(fields)
            return item
        for label, item in {
            "zero for missing": change(3, value="0"), "null marked available": change(0, value=None),
            "unknown fact": change(0, fact_ids=[9]), "no filing": change(0, source_accessions=[]),
            "wrong arithmetic": change(2, value="7"), "wrong unit": change(3, unit="x"),
            "wrong ratio": change(3, value="2", status="available", numerator="1", denominator="1"),
        }.items():
            with self.subTest(label):
                self.assertTrue(audit.problems(item))
                self.assertRaises(ValueError, audit.coverage, [item])

    def test_case_mismatches_are_reported(self):
        case = {"flow_scope": "s", "evidence_urls": ["u"], "expected": {
            "free_cash_flow": {"value": "6"}, "fcf_margin": {"status": "mixed_filings"}}}
        self.assertEqual(audit.case_problems(case, response()), [])
        for change in ({"flow_scope": "other"}, {"evidence_urls": ["missing"]},
                       {"expected": {"free_cash_flow": {"value": "5"}}},
                       {"expected": {"free_cash_flow": {"numerator": "5", "denominator": "1"}}},
                       {"expected": {"fcf_margin": {"value": str(Decimal(0))}}}):
            with self.subTest(change):
                self.assertTrue(audit.case_problems(case | change, response()))


if __name__ == "__main__":
    unittest.main()
