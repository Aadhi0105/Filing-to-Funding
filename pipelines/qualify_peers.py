"""Reconcile the four G8.2 peers against archived original SEC statements."""

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from pipelines import backfill_sec as backfill
from pipelines import qualify_sec as statements

ROOT = backfill.ROOT
INVENTORY = ROOT / "docs/peer_expansion_filing_inventory.csv"
ISSUERS = (
    ("0000048898", "HUBB", "Hubbell Incorporated", 12, 2021),
    ("0001699150", "IR", "Ingersoll Rand Inc.", 12, 2021),
    ("0001524472", "XYL", "Xylem Inc.", 12, 2021),
    ("0000030625", "FLS", "Flowserve Corporation", 12, 2021),
)
REVENUE_TAGS = statements.REVENUE_TAGS | {"Revenues", "SalesRevenueNet"}
CONTINUING_INCOME = "IncomeLossFromContinuingOperationsIncludingPortionAttributableToNoncontrollingInterest"
LEASE_DEBT_CURRENT = "LongTermDebtAndCapitalLeaseObligationsCurrent"
TAGS = statements.STATEMENT_TAGS | REVENUE_TAGS | {CONTINUING_INCOME, LEASE_DEBT_CURRENT}
COMPANY_FACT_TAGS = backfill.TAGS | {"Assets", CONTINUING_INCOME, LEASE_DEBT_CURRENT}
BALANCE_ROWS = {
    "total_assets": ({"Assets"}, r"total assets"),
    "current_assets": ({"AssetsCurrent"}, r"total current assets"),
    "current_liabilities": ({"LiabilitiesCurrent"}, r"total current liabilities"),
    "cash_and_equivalents": ({"CashAndCashEquivalentsAtCarryingValue"}, r"cash and cash equivalents"),
    "short_term_debt": (
        {"DebtCurrent", "LongTermDebtCurrent", LEASE_DEBT_CURRENT},
        r"(?:short-term (?:debt|borrowings)(?: and current (?:portion|maturities) of long-term debt)?"
        r"|debt due within one year|current maturities of long-term debt)",
    ),
    "noncurrent_debt": (
        statements.NONCURRENT_DEBT,
        r"long-term debt(?:, (?:net|less current maturities)| due after one year)?",
    ),
}
FLOW_ROWS = {
    "operating_cash_flow": (
        {statements.TOTAL_CFO},
        r"net cash(?: flows)? (?:(?:provided(?: \(used\))?|\(used\)|used) (?:by|in)|[–—-]) operating activities",
    ),
    "cash_capex_outflow": (
        statements.CAPEX,
        r"capital expenditures|(?:purchases of|additions to) property,? plant and equipment",
    ),
}
INCOME_ROWS = {
    "revenue": (REVENUE_TAGS, r"(?:net )?sales|revenues?"),
    "net_income": (
        {"ProfitLoss"},
        r"(?:net (?:income|earnings)(?: \(loss\))?|net \(loss\) income|\(loss\) net income|net loss)"
        r"(?:,? including noncontrolling interests)?",
    ),
}


def matching_tables(tables, period, anchors):
    candidates = []
    for table in tables:
        tags = {tag for _, tag, context, _ in table if context == period}
        if all(tags & choices for choices in anchors):
            candidates.append(table)
    return candidates


def single_table(tables, period, anchors, description, accession):
    candidates = matching_tables(tables, period, anchors)
    if len(candidates) > 1:
        raise ValueError(f"Ambiguous {description} in {accession}")
    return candidates[0] if candidates else ()


def select_facts(filing, source, table, period, scope, specs, basis="consolidated"):
    for concept, (tags, label) in specs.items():
        matching = [entry for entry in table if entry[2] == period and entry[1] in tags
                    and re.fullmatch(label, entry[0])]
        is_capex = concept == "cash_capex_outflow"
        nonnegative = is_capex or period[0] is None or concept == "revenue"
        evidence = list(statements.fact_evidence(matching, nonnegative=nonnegative))
        if len({key[0] for key, _ in evidence}) > 1:
            raise ValueError(f"Conflicting {concept} in {filing['accession']}")
        if evidence:
            yield statements.make_fact(filing, source, concept, period, basis, scope, evidence[0],
                                       sign=-1 if is_capex else 1)


def xylem_current_debt(filing, source, tables, period, balance_facts):
    # Xylem often embeds the current amount in other current liabilities on the
    # face. Use the combined debt-note line only when its noncurrent total ties.
    noncurrent = next((fact["value"] for fact in balance_facts if fact["concept"] == "noncurrent_debt"), None)
    if noncurrent is None:
        return []
    label = "less: short-term borrowings and current maturities of long-term debt"
    notes = [table for table in tables if any(
        row[0] == "total long-term debt" and row[1] == "LongTermDebtNoncurrent" and row[2] == period
        and statements.amount(row[3]) == Decimal(noncurrent) for row in table
    ) and any(row[0] == label and row[2] == period for row in table)]
    if len(notes) > 1:
        raise ValueError(f"Ambiguous Xylem debt note in {filing['accession']}")
    if not notes:
        return []
    specs = {"short_term_debt": ({"ShortTermBorrowings", "DebtCurrent"}, label)}
    return list(select_facts(filing, source, notes[0], period, "historical_balance_sheet", specs))


def qualify(filing, source):
    document = statements.load_document(filing, source)
    contexts = statements.entity_contexts(document, filing["cik"])
    tables = list(statements.statement_rows(document, contexts, tags=TAGS))
    end = date.fromisoformat(filing["report_end"])
    period = date.fromisoformat(filing["fiscal_ytd_start"]), end
    instant = None, end
    acc = filing["accession"]
    balances = single_table(tables, instant, ({"Assets"}, {"AssetsCurrent"}, {"LiabilitiesCurrent"}, statements.CASH),
                            "balance sheet", acc)
    flows = single_table(tables, period, ({statements.TOTAL_CFO, statements.CONTINUING_CFO},
                                        statements.INVESTING_TOTALS, statements.FINANCING_TOTALS),
                         "cash-flow statement", acc)
    earnings = matching_tables(tables, period, (REVENUE_TAGS, statements.INCOME_TAGS | {CONTINUING_INCOME},
                                                {"OperatingIncomeLoss"}))
    facts = list(select_facts(filing, source, balances, instant, "historical_balance_sheet", BALANCE_ROWS))
    if filing["ticker"] == "XYL" and not any(fact["concept"] == "short_term_debt" for fact in facts):
        facts.extend(xylem_current_debt(filing, source, tables, instant, facts))
    cfo_tags = {tag for _, tag, context, _ in flows if context == period
                and tag in {statements.TOTAL_CFO, statements.CONTINUING_CFO}}
    if len(cfo_tags) != 1:
        return facts
    ticker = filing["ticker"].lower()
    basis, scope = "consolidated", f"{ticker}_as_reported"
    flow_rows, income_rows = FLOW_ROWS, INCOME_ROWS
    if statements.CONTINUING_CFO in cfo_tags:
        basis, scope = "continuing_operations", f"{ticker}_continuing"
        flow_rows = FLOW_ROWS | {
            "operating_cash_flow": ({statements.CONTINUING_CFO},
                                    r"net cash (?:\(used\) provided by|provided by(?: \(used in\))?) operating activities "
                                    r"from continuing operations"),
        }
        income_rows = INCOME_ROWS | {
            "net_income": ({CONTINUING_INCOME}, r"(?:net )?income(?: \(loss\))? from continuing operations"),
        }
    flow_facts = list(select_facts(filing, source, flows, period, scope, flow_rows, basis))
    facts.extend(flow_facts)
    if earnings and any(fact["concept"] == "operating_cash_flow" for fact in flow_facts):
        results = [list(select_facts(filing, source, table, period, scope, income_rows, basis))
                   for table in earnings]
        # Supplementary tables sometimes repeat the entire statement. Retain
        # the first presentation only when the candidate facts agree exactly.
        canonical = [{fact["concept"]: (fact["value"], fact["source_tag"]) for fact in result}
                     for result in results]
        if any(candidate != canonical[0] for candidate in canonical[1:]):
            raise ValueError(f"Conflicting income statements in {acc}")
        facts.extend(results[0])
    return facts


def reconcile(capture_dir, inventory_path=INVENTORY):
    tickers = {issuer[1] for issuer in ISSUERS}
    with inventory_path.open(newline="", encoding="utf-8") as handle:
        rows = [row for row in csv.DictReader(handle) if row["ticker"] in tickers]
    inventory = {row["accession"]: row for row in rows}
    if len(inventory) != len(rows):
        raise ValueError("Duplicate accession in the G8.1 inventory")
    sec_sources = json.loads((capture_dir / "sec.json").read_text())
    batch = backfill.build_batch(sec_sources, ISSUERS, tags=COMPANY_FACT_TAGS)
    observed = {filing["accession"]: (issuer, filing) for issuer in batch for filing in issuer["filings"]}
    calendar = backfill.periods(12, 2021)
    required = {issuer[1]: set(calendar) for issuer in ISSUERS}
    if observed.keys() != inventory.keys():
        raise ValueError("The captured SEC filing list disagrees with the G8.1 inventory")
    for accession, row in inventory.items():
        issuer, filing = observed[accession]
        expected = (
            row["cik"], row["ticker"], row["report_end"], row["form_type"], row["filed_on"],
            row["accepted_at_utc"], row["filing_url"], row["metadata_source_sha256"],
            row["companyfacts_source_sha256"],
        )
        actual = (
            issuer["cik"], issuer["ticker"], filing["ends_on"], filing["form_type"], filing["filed_on"],
            filing["accepted_at"], filing["filing_url"], issuer["sources"][0]["sha256"],
            issuer["sources"][1]["sha256"],
        )
        if expected != actual or not filing["accepted_at"] or filing["form_type"] not in {"10-K", "10-Q"}:
            raise ValueError(f"Inventory mismatch or unresolved amended filing {accession}")
        period = calendar[filing["ends_on"]]
        if (row["fiscal_year"], row["fiscal_period"], row["fiscal_ytd_start"]) != (
            str(period["fiscal_year"]), f"Q{period['fiscal_quarter']}" if period["fiscal_quarter"] else "FY",
            f"{period['fiscal_year']}-01-01",
        ):
            raise ValueError(f"Fiscal calendar mismatch for {accession}")
        required[row["ticker"]].remove(filing["ends_on"])
    if any(required.values()):
        raise ValueError("Missing original filing periods")
    with (capture_dir / "statements.jsonl").open(encoding="utf-8") as handle:
        sources = statements.capture_sources(handle, list(inventory.values()))
    if sources.keys() != inventory.keys():
        raise ValueError("An archived primary statement is required for every filing")
    company_facts = defaultdict(set)
    for issuer in batch:
        for candidate in issuer["facts"]:
            company_facts[fact_key(candidate, candidate["concept"])].add(Decimal(candidate["value"]))

    records = []
    for row in sorted(inventory.values(), key=lambda row: (row["ticker"], row["report_end"])):
        source = sources[row["accession"]]
        facts = qualify(row, source)
        for fact in facts:
            key = fact_key(fact, fact["source_tag"])
            value = Decimal(fact["value"])
            if fact["concept"] == "cash_capex_outflow":
                value = -value
            if company_facts[key] != {value}:
                raise ValueError(f"Company Facts mismatch for {fact['accession']} {fact['source_tag']}")
        records.append((row, source, facts))
    return batch, records


def fact_key(fact, tag):
    return fact["accession"], fact["period_start"], fact["period_end"], tag


def report(records, output):
    concepts = [*BALANCE_ROWS, *FLOW_ROWS, *INCOME_ROWS]
    columns = ["ticker", "report_end", "accession", "filed_on", "filing_url"]
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow([*columns, "archive_sha256", "cash_flow_basis", "cash_flow_scope", *concepts])
    for row, source, facts in records:
        values = {fact["concept"]: format(Decimal(fact["value"]), "f") for fact in facts}
        cfo = next((fact for fact in facts if fact["concept"] == "operating_cash_flow"), {})
        writer.writerow([*(row[field] for field in columns), source["sha256"], cfo.get("reporting_basis"),
                         cfo.get("scope_key"), *(values.get(key) for key in concepts)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture_directory", type=Path)
    parser.add_argument("--database", help="Load into an isolated candidate database explicitly named here")
    args = parser.parse_args()
    batch, records = reconcile(args.capture_directory)
    if args.database:
        if not re.fullmatch(r"ftf_g82_[a-z0-9_]+", args.database):
            parser.error("--database must name an isolated ftf_g82_ candidate database")
        backfill.load_batch(batch, args.database)
        statements.load(records, args.database)
    report(records, sys.stdout)


if __name__ == "__main__":
    main()
