"""Check the reviewed G7.1 annual debt disclosures for the v0004 cohort."""

import argparse
import csv
import json
import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile
from zoneinfo import ZoneInfo

from pipelines import debt_note_pilot as pilot, qualify_sec as sec

REVIEW = sec.ROOT / "testdata/reconciled/debt_note_qualification.json"
COHORT_INVENTORY = sec.ROOT / "docs/cohort_expansion_filing_inventory.csv"
COHORT_CAPTURES = sec.ROOT / ".local/cohort-qualification/2026-11-19/sample-statements.jsonl"
TICKERS = {"AOS", "DOV", "IEX", "ITW", "LECO", "ROK"}
FILING_FIELDS = ("cik", "accession", "report_end", "filed_on", "accepted_at_utc", "filing_url")


def annual_inventory(cutoff):
    with COHORT_INVENTORY.open(newline="", encoding="utf-8") as source:
        inventory = sec.inventory_rows() + list(csv.DictReader(source))
    deadline = datetime.combine(cutoff + timedelta(days=1), time.min, ZoneInfo(pilot.AS_OF_ZONE))
    rows = [
        row for row in inventory
        if row["ticker"] in TICKERS and row["form_type"] in {"10-K", "10-K/A"}
        and date.fromisoformat(row["filed_on"]) <= cutoff and row["accepted_at_utc"]
        and datetime.fromisoformat(row["accepted_at_utc"]) < deadline
    ]
    return {
        row["ticker"]: row for row in sorted(rows, key=lambda row: (
            row["report_end"], row["filed_on"], datetime.fromisoformat(row["accepted_at_utc"]), row["accession"],
        ))
    }


def amount(fact):
    return fact["amount_usd"] if fact is not None else None


def verify_arithmetic(filing):
    year_end = date.fromisoformat(filing["report_end"])
    maturities, revolver = filing["maturities"], filing["revolver"]
    rows = maturities["rows"]
    years = [row["fiscal_year"] for row in rows]
    coverage = maturities["coverage"]
    start = year_end.year + 1
    if coverage == "selected_instruments":
        tags = ["LongTermDebt"] * len(rows)
        if not years or years != sorted(set(years)) or any(not start <= year < start + 5 for year in years):
            raise ValueError("Selected maturities must name distinct years in the disclosed horizon")
    else:
        count = {"full_schedule": 6, "first_five_years": 5}[coverage]
        if years != list(range(start, start + count)):
            raise ValueError("Annual maturity buckets do not match the disclosed horizon")
        tags = pilot.MATURITY_TAGS[:count]
    for index, (row, tag) in enumerate(zip(rows, tags, strict=True)):
        if row["thereafter"] != (coverage == "full_schedule" and index == 5) or row["tag"] != "us-gaap:" + tag:
            raise ValueError("Maturity bucket type differs from the reviewed financial basis")
    total = amount(maturities["reported_total"])
    bucket_sum = sum(amount(row) for row in rows)
    if total is not None and (coverage != "full_schedule" or bucket_sum != total):
        raise ValueError("A reported schedule total must reconcile to all maturity buckets")
    reconciliation = maturities.get("reconciliation")
    if reconciliation and sum(map(amount, reconciliation["gross_components"])) - bucket_sum != reconciliation["gross_less_schedule_usd"]:
        raise ValueError("Gross debt residual differs from the reviewed reconciliation")

    facilities = revolver["facilities"]
    if not facilities or len({item["commitment"]["anchor"] for item in facilities}) != len(facilities):
        raise ValueError("Expected distinct reviewed facilities")
    commitment = sum(amount(item["commitment"]) for item in facilities)
    drawn, net = (amount(revolver[key]) for key in ("drawn_at_year_end", "reported_net_availability"))
    adjustments = sum(map(amount, revolver.get("adjustments", ())))
    if drawn is not None and (drawn + adjustments > commitment
                              or net is not None and commitment - drawn - adjustments != net):
        raise ValueError("Revolver amounts do not reconcile within the same facility scope")


def load_review():
    document = json.loads(REVIEW.read_text(encoding="utf-8"))
    if (document["qualification"] != "g7.1-annual-debt" or document["currency"] != "USD"
            or document["dataset_reference"] != {"version": "v0004", "filing_cutoff": "2026-11-19"}):
        raise ValueError("Unexpected G7.1 review scope")
    latest = annual_inventory(date.fromisoformat(document["dataset_reference"]["filing_cutoff"]))
    if set(document["filings"]) != TICKERS or set(latest) != TICKERS:
        raise ValueError("Expected the six v0004 issuers")
    for ticker, filing in document["filings"].items():
        if any(filing[field] != latest[ticker][field] for field in FILING_FIELDS):
            raise ValueError(f"{ticker} is not the latest eligible annual filing in scope")
        verify_arithmetic(filing)
    return document


def verify_document(filing, document):
    nodes = {node.get("id"): node for node in document.iter() if node.get("id")}
    parents = {child: parent for parent in document.iter() for child in parent}
    usd = pilot.usd_units(document)
    full_text = sec.text(document)
    maturities, revolver = filing["maturities"], filing["revolver"]

    def excerpt(evidence, *, near_anchor=False):
        node = nodes[evidence["anchor"]]
        expected = evidence["excerpt"]
        if near_anchor:
            while node is not None and len(sec.text(node)) < 5000:
                if expected in sec.text(node):
                    return
                node = parents.get(node)
        elif expected in full_text:
            return
        raise ValueError(f"Missing reviewed text at {evidence['anchor']}")

    def money(fact, *, reporting_date=True):
        if fact is None:
            return
        expected = amount(fact)
        if type(expected) is not int or expected < 0:
            raise ValueError("Reviewed amounts must be nonnegative whole USD")
        if "tag" in fact:
            node = nodes[fact["anchor"]]
            context = nodes[node.get("contextRef")]
            entity = context.findtext(f"{sec.INSTANCE}entity/{sec.INSTANCE}identifier", "").strip().zfill(10)
            instant = context.findtext(f"{sec.INSTANCE}period/{sec.INSTANCE}instant")
            no_borrowings = fact["tag"] == "us-gaap:LineOfCredit" and sec.text(node).casefold() == "no"
            if (node.tag != sec.IX + "nonFraction" or node.get("name") != fact["tag"]
                    or node.get("decimals") != fact["decimals"] or node.get("unitRef") not in usd
                    or entity != filing["cik"] or reporting_date and instant != filing["report_end"]):
                raise ValueError(f"Incorrect USD fact, issuer, precision or period at {fact['anchor']}")
            actual = 0 if no_borrowings else sec.amount(node)
        else:
            excerpt(fact)
            value = re.search(r"\$([\d,.]+)(?: (million|billion))?", fact["excerpt"])
            if value is None:
                if "no borrowings outstanding" not in fact["excerpt"]:
                    raise ValueError("Missing explicit amount or zero-borrowing disclosure")
                actual = 0
            else:
                multiplier = {"million": 10**6, "billion": 10**9}.get(value[2], fact["unit_multiplier"])
                actual = Decimal(value[1].replace(",", "")) * multiplier
        if actual != expected:
            raise ValueError(f"Incorrect USD amount at {fact['anchor']}")

    consolidated = sec.entity_contexts(document, filing["cik"])
    for row in maturities["rows"]:
        money(row)
        context_id = nodes[row["anchor"]].get("contextRef")
        if maturities["coverage"] == "selected_instruments":
            if f"Due{row['fiscal_year']}Member" not in sec.text(nodes[context_id]):
                raise ValueError(f"Named instrument maturity year differs at {row['anchor']}")
        elif context_id not in consolidated:
            raise ValueError(f"Maturity bucket is not consolidated at {row['anchor']}")
    for fact in [maturities["reported_total"], revolver["drawn_at_year_end"],
                 revolver["reported_net_availability"], *revolver.get("adjustments", ())]:
        money(fact)
    reconciliation = maturities.get("reconciliation")
    if reconciliation:
        for fact in [*reconciliation["gross_components"], reconciliation["carrying_amount"]]:
            money(fact)

    for key, group in (("coverage_evidence", maturities), ("excluded_schedule", maturities), ("activity_evidence", revolver)):
        if key in group:
            excerpt(group[key], near_anchor=key != "excluded_schedule")
    for facility in revolver["facilities"]:
        money(facility["commitment"], reporting_date=False)
        expiry = facility["expiry"]
        expiry_date = date.fromisoformat(expiry["value"] + ("-01" if expiry["precision"] == "month" else ""))
        if expiry["precision"] == "month":
            disclosed = f"{expiry_date:%B %Y}"
        elif expiry["precision"] == "day":
            disclosed = f"{expiry_date:%B} {expiry_date.day}, {expiry_date.year}"
        else:
            raise ValueError("Unknown facility expiry precision")
        if expiry_date <= date.fromisoformat(filing["report_end"]) or disclosed not in expiry["excerpt"]:
            raise ValueError(f"Incorrect expiry for {facility['name']}")
        excerpt(expiry, near_anchor=True)


def verify_archives(review):
    captures = {}
    for manifest in (sec.MANIFEST, COHORT_CAPTURES):
        for line in manifest.read_text(encoding="utf-8").splitlines():
            source = json.loads(line)
            captures[source["accession"]] = source
    for ticker, filing in review["filings"].items():
        source = captures[filing["accession"]]
        if source["sha256"] != filing["source_sha256"]:
            raise ValueError(f"Unexpected source capture for {ticker}")
        try:
            verify_document(filing, sec.load_document(filing, source))
        except (KeyError, ValueError) as error:
            raise ValueError(f"{ticker} ({filing['accession']}): {error}") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "verify"))
    action = parser.parse_args().action
    review = load_review()
    if action == "verify":
        verify_archives(review)
    print(json.dumps({
        "qualification": review["qualification"],
        "checked_accessions": {ticker: filing["accession"] for ticker, filing in review["filings"].items()},
        "original_filings_verified": action == "verify",
    }, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, InvalidOperation, ParseError, BadZipFile) as error:
        raise SystemExit(f"Debt note qualification failed: {error}") from None
