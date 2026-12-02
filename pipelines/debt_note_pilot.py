"""Review debt maturities and revolving credit disclosures from four annual filings."""

import argparse
import json
import re
from datetime import date
from pathlib import Path
from decimal import InvalidOperation
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from pipelines import qualify_sec as sec

REVIEW = sec.ROOT / "testdata/reconciled/debt_note_pilot.json"
TICKERS = ("DOV", "ITW")
AS_OF_ZONE = "America/New_York"
MATURITY_TAGS = tuple(
    "LongTermDebtMaturitiesRepaymentsOfPrincipal" + suffix
    for suffix in ("InNextTwelveMonths", "InYearTwo", "InYearThree", "InYearFour", "InYearFive", "AfterYearFive")
)
TOTAL_TAGS = {"LongTermDebt", "DebtLongtermAndShorttermCombinedAmount"}
COMMITMENT_TAG = "LineOfCreditFacilityMaximumBorrowingCapacity"


def load_review():
    reviewed = json.loads(REVIEW.read_text(encoding="utf-8"))
    inventory = {item["accession"]: item for item in sec.inventory_rows()}
    for accession, values in reviewed.items():
        validate(inventory[accession], values)
    return {accession: (inventory[accession], values) for accession, values in reviewed.items()}


def validate(filing, values):
    period = date.fromisoformat(filing["report_end"])
    filed = date.fromisoformat(filing["filed_on"])
    if (filing["ticker"] not in TICKERS or filing["form_type"] != "10-K"
            or (period.month, period.day) != (12, 31) or period >= filed
            or not re.fullmatch(r"[a-f0-9]{64}", values["source_sha256"])):
        raise ValueError("Invalid annual filing metadata for the pilot")
    maturity = values["maturities"]
    facilities = values["facilities"]
    commitments = [facility["commitment"] for facility in facilities]
    for item in [*maturity, values["maturity_total"], values["drawn"], *commitments]:
        if (type(item["amount_usd"]) is not int or item["amount_usd"] < 0
                or not re.fullmatch(r"f-[0-9]+", item["anchor"])):
            raise ValueError("A pilot amount requires nonnegative USD and a filing anchor")
    if (len(maturity) != len(MATURITY_TAGS) or len({row["anchor"] for row in maturity}) != len(maturity)
            or sum(row["amount_usd"] for row in maturity) != values["maturity_total"]["amount_usd"]):
        raise ValueError("Debt maturity buckets do not reconcile to the disclosed total")
    if (not facilities or len({item["anchor"] for item in commitments}) != len(facilities)
            or any(date.fromisoformat(row["expires_on"]) <= period for row in facilities)
            or values["drawn"]["amount_usd"] != 0):
        raise ValueError("Expected distinct unexpired facilities and an explicitly undrawn balance at period end")


def cited(filing, amount):
    return {**amount, "citation": filing["filing_url"] + "#" + amount["anchor"]}


def maturity_rows(filing, amounts):
    year = date.fromisoformat(filing["report_end"]).year
    return [
        {"from_year": year + index, "thereafter": index == len(MATURITY_TAGS), **amount}
        for index, amount in enumerate(amounts, 1)
    ]


def score_proposal(filing, reviewed, proposed):
    expected = {
        "accession": filing["accession"],
        "currency": "USD",
        "maturity_rows": maturity_rows(filing, reviewed["maturities"]),
        "maturity_total": reviewed["maturity_total"],
        "facilities": reviewed["facilities"],
        "drawn": reviewed["drawn"],
        "net_availability_usd": None,
    }
    if not isinstance(proposed, dict):
        raise ValueError("Expected a JSON proposal object")
    mismatches = [
        key for key in expected
        if key not in proposed or json.dumps(expected[key], sort_keys=True) != json.dumps(proposed[key], sort_keys=True)
    ]
    unexpected = bool(proposed.keys() - expected.keys())
    return {"passed": not mismatches and not unexpected, "mismatched_fields": mismatches,
            "unexpected_fields": unexpected}


def report(review, cutoff, tickers=TICKERS):
    results = []
    for ticker in tickers:
        eligible = [
            (filing, review_values) for filing, review_values in review.values()
            if filing["ticker"] == ticker and date.fromisoformat(filing["filed_on"]) <= cutoff
        ]
        if not eligible:
            results.append({"ticker": ticker, "status": "no_reviewed_filing_by_cutoff"})
            continue
        filing, values = max(eligible, key=lambda row: (row[0]["report_end"], row[0]["filed_on"]))
        buckets = [cited(filing, row) for row in maturity_rows(filing, values["maturities"])]
        facilities = [
            {
                "name": facility["name"],
                "reported_expiry": facility["expires_on"],
                "reported_expiry_reached_by_cutoff": date.fromisoformat(facility["expires_on"]) <= cutoff,
                "commitment": cited(filing, facility["commitment"]),
            }
            for facility in values["facilities"]
        ]
        results.append({
            "ticker": ticker,
            "status": "reviewed",
            "report_end": filing["report_end"],
            "filed_on": filing["filed_on"],
            "accession": filing["accession"],
            "note": values["note"],
            "source_sha256": values["source_sha256"],
            "filing_url": filing["filing_url"],
            "maturities": {
                "basis": "long_term_debt_maturity_schedule_as_reported",
                "buckets": buckets,
                "reported_total": cited(filing, values["maturity_total"]),
                "first_two_annual_buckets_usd": sum(item["amount_usd"] for item in buckets[:2]),
            },
            "revolver": {
                "facilities": facilities,
                "drawn_at_report_end": cited(filing, values["drawn"]),
                "nominal_undrawn_at_report_end_usd": (
                    sum(facility["commitment"]["amount_usd"] for facility in facilities)
                    - values["drawn"]["amount_usd"]
                ),
                "net_availability_usd": None,
                "availability_status": "not_quantified_for_these_facilities_in_reviewed_note",
                "supports_commercial_paper": True,
            },
        })
    return {"pilot": "g6.1-debt-notes", "mode": "filed_by", "cutoff_timezone": AS_OF_ZONE,
            "filed_by": cutoff.isoformat(), "currency": "USD", "issuers": results}


def usd_units(document):
    return {
        node.get("id") for node in document.iter(sec.INSTANCE + "unit")
        if [child.text for child in node] == ["iso4217:USD"]
    }


def tagged_maturities(filing, document):
    """Choose the consolidated, USD maturity table for this reporting date."""
    contexts = sec.entity_contexts(document, filing["cik"])
    instant = (None, date.fromisoformat(filing["report_end"]))
    units = usd_units(document)
    tables = []
    for table in document.iter(sec.XHTML + "table"):
        tagged = [
            node for node in table.iter(sec.IX + "nonFraction")
            if contexts.get(node.get("contextRef")) == instant and node.get("unitRef") in units
        ]
        if not {sec.local_name(node) for node in tagged}.intersection(MATURITY_TAGS):
            continue
        rows = []
        for tags in [{tag} for tag in MATURITY_TAGS] + [TOTAL_TAGS]:
            nodes = [node for node in tagged if sec.local_name(node) in tags]
            if len(nodes) != 1:
                raise ValueError("Missing or ambiguous USD maturity facts for the reporting date")
            node = nodes[0]
            amount = sec.amount(node)
            if amount != amount.to_integral_value() or amount < 0:
                raise ValueError("Expected a nonnegative whole-dollar maturity amount")
            rows.append({"amount_usd": int(amount), "anchor": node.attrib["id"]})
        tables.append((rows[:-1], rows[-1]))
    if len(tables) != 1:
        raise ValueError("Expected one consolidated USD maturity table")
    return tables[0]


def credit_excerpts(document):
    """Find short filing paragraphs with tagged revolving credit commitments."""
    excerpts = {}
    for block in document.iter():
        if block.tag not in {sec.XHTML + "div", sec.XHTML + "p"}:
            continue
        anchors = tuple(
            node.get("id") for node in block.iter(sec.IX + "nonFraction")
            if sec.local_name(node) in {COMMITMENT_TAG, "LineOfCredit"} and node.get("id")
        )
        if not anchors:
            continue
        body = sec.text(block)
        if "revolving credit facilit" in body.lower() and len(body) <= 2500:
            excerpts[anchors] = body
    return [{"anchors": list(anchors), "excerpt": body} for anchors, body in excerpts.items()]


def verify_filing(filing, values, document):
    buckets, total = tagged_maturities(filing, document)
    if (buckets, total) != (values["maturities"], values["maturity_total"]):
        raise ValueError("Reviewed maturity values or citations differ from the filing")

    nodes = {node.get("id"): node for node in document.iter(sec.IX + "nonFraction")}
    units = usd_units(document)
    drawn = nodes[values["drawn"]["anchor"]]
    context = next(
        node for node in document.iter(sec.INSTANCE + "context")
        if node.get("id") == drawn.get("contextRef")
    )
    entity_id = context.findtext(f"{sec.INSTANCE}entity/{sec.INSTANCE}identifier", "").strip().zfill(10)
    if (sec.local_name(drawn) != "LineOfCredit" or sec.text(drawn).lower() != "no"
            or entity_id != filing["cik"]
            or context.findtext(f"{sec.INSTANCE}period/{sec.INSTANCE}instant") != filing["report_end"]):
        raise ValueError("Zero draws require an explicit no-borrowings disclosure for the reporting date")
    anchors = {values["drawn"]["anchor"]}
    dates = []
    for facility in values["facilities"]:
        commitment = facility["commitment"]
        node = nodes[commitment["anchor"]]
        if (sec.local_name(node) != COMMITMENT_TAG or node.get("unitRef") not in units
                or sec.amount(node) != commitment["amount_usd"]):
            raise ValueError("Reviewed revolving commitment differs from the filing")
        anchors.add(commitment["anchor"])
        expiry = date.fromisoformat(facility["expires_on"])
        dates.append(f"{expiry:%B} {expiry.day}, {expiry.year}")
    evidence = values["expiry_evidence"]
    positions = [evidence.find(expiry) for expiry in dates]
    if any(position < 0 for position in positions) or positions != sorted(set(positions)):
        raise ValueError("Reported expiry dates must appear in facility order")
    if not any(
        anchors <= set(row["anchors"]) and evidence in row["excerpt"] and "commercial paper" in row["excerpt"].lower()
        for row in credit_excerpts(document)
    ):
        raise ValueError("Expected one credit paragraph supporting reported draws, facility terms and the backstop")


def archive_documents(review, manifest):
    with manifest.open(encoding="utf-8") as records:
        captures = sec.capture_sources(records, sec.inventory_rows())
    for accession, (filing, values) in review.items():
        source = captures[accession]
        if source["sha256"] != values["source_sha256"]:
            raise ValueError(f"Archive does not match the reviewed source for {accession}")
        yield filing, values, sec.load_document(filing, source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    view = sub.add_parser("report", help="Read the reviewed pilot at a filing cutoff")
    view.add_argument("--filed-by", type=date.fromisoformat, required=True)
    view.add_argument("--ticker", choices=TICKERS)
    sub.add_parser("verify", help="Reconcile reviewed fields with the cached original filings")
    candidates = sub.add_parser("candidates", help="Extract unreviewed evidence for analyst or model review")
    candidates.add_argument("accession")
    score = sub.add_parser("score-proposal", help="Compare a draft JSON proposal with the reviewed disclosures")
    score.add_argument("accession")
    score.add_argument("proposal", type=Path)
    args = parser.parse_args()
    review = load_review()
    if args.action == "report":
        payload = report(review, args.filed_by, (args.ticker,) if args.ticker else TICKERS)
    elif args.action == "verify":
        verified = []
        for filing, values, document in archive_documents(review, sec.MANIFEST):
            verify_filing(filing, values, document)
            verified.append(filing["accession"])
        payload = {"verified_accessions": verified}
    elif args.action == "score-proposal":
        filing, values = review[args.accession]
        with args.proposal.open(encoding="utf-8") as source:
            proposal = source.read(65_537)
        if len(proposal) > 65_536:
            raise ValueError("Proposal exceeds 65,536 characters")
        payload = score_proposal(filing, values, json.loads(proposal))
    else:
        filing, values, document = next(archive_documents({args.accession: review[args.accession]}, sec.MANIFEST))
        buckets, total = tagged_maturities(filing, document)
        payload = {
            "status": "unreviewed_candidates", "accession": filing["accession"],
            "filing_url": filing["filing_url"], "report_end": filing["report_end"],
            "currency": "USD", "source_sha256": values["source_sha256"],
            "maturity_rows": [cited(filing, row) for row in maturity_rows(filing, buckets)],
            "maturity_total": cited(filing, total),
            "revolver_excerpts": credit_excerpts(document),
        }
    print(json.dumps(payload, indent=2))
    return 1 if args.action == "score-proposal" and not payload["passed"] else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, StopIteration, InvalidOperation, ParseError, BadZipFile) as error:
        raise SystemExit(f"Debt note pilot failed: {error}") from None
