"""Reconcile the Phase 15.3 UK cohort against reviewed statutory reports.

Evidence stays outside Git. Every report needs its Companies House copy. Scanned copies also
need the pinned text transcripts of their statement pages, because the scans have no text.
"""

import argparse
import hashlib
import json
import re
import zipfile
from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from pipelines.publish_dataset import digest, write_json
from pipelines.verify_japan_pilot import normalized_page, require

REVIEW = Path(__file__).with_name("uk_review.json")
CANDIDATE = Path(__file__).with_name("uk_candidate.json")
CANDIDATE_ID = "1b10503b5bcfabb399dcfd67dc5c4febb819a5686b6814bf1980558345184965"
HISTORY_REVIEW = Path(__file__).with_name("uk_historical_review.json")
HISTORY = Path(__file__).with_name("uk_history_candidate.json")
HISTORY_ID = "aa6098c193d2c0537cb03e1eb3a2921e82d79155e3de1c3b8c6b180f2b0ae26b"
CORRECTIONS = Path(__file__).with_name("uk_corrections.json")
CORRECTED = Path(__file__).with_name("uk_corrected_candidate.json")
CORRECTED_ID = "18ede6c6605803f139e5a2928fe13be65cffef807f328ad0a3dad47999358d5f"
FORMAT = 1
MIN_ISSUERS = 10
LONDON = ZoneInfo("Europe/London")
REGISTRY = "find-and-update.company-information.service.gov.uk"
MAX_SOURCE_BYTES = 32 * 1024 * 1024
MAX_TAGGED_BYTES = 128 * 1024 * 1024
FACTS = {
    "cash": "CashAndCashEquivalents",
    "current_assets": "CurrentAssets",
    "current_liabilities": "CurrentLiabilities",
    "operating_cash_flow": "CashFlowsFromUsedInOperatingActivities",
}
BASIS_METRICS = FACTS.keys() | {"working_capital", "current_ratio"}
BASES = {"companies_house_receipt_day", "first_publication_day"}
MONEY = re.compile(r"\(?\{?\d[\d,]*\.\d")
THOUSANDS = re.compile(r"(?<![\d,])\(?\{?\d{1,3}(?:,\d{3})+(?![\d,])")
XBRL = "{http://www.xbrl.org/2003/instance}"
XBRLDI = "{http://xbrl.org/2006/xbrldi}"
IX = "{http://www.xbrl.org/2013/inlineXBRL}"
PRIVATE_KEYS = {"issuer_pdf", "expected_derived"}


def london_day(value):
    moment = datetime.fromisoformat(value) if isinstance(value, str) else value
    require(moment.utcoffset() is not None, "Source timestamp requires a UTC offset")
    return moment.astimezone(LONDON).date()


def valid_lei(value):
    if not re.fullmatch(r"[0-9A-Z]{18}[0-9]{2}", value):
        return False
    return int("".join(str(int(character, 36)) for character in value)) % 97 == 1


def read_evidence(source_dir, name, sha256):
    path = source_dir / name
    with path.open("rb") as source:
        payload = source.read(MAX_SOURCE_BYTES + 1)
    require(0 < len(payload) <= MAX_SOURCE_BYTES, f"{name}: unexpected evidence size")
    require(hashlib.sha256(payload).hexdigest() == sha256, f"{name}: differs from the reviewed evidence")
    return payload


def report_order(report):
    return date.fromisoformat(report["eligible_on"]), report["document_id"]


def validate_review(review):
    require(review["format_version"] == FORMAT and review["cutoff_timezone"] == "Europe/London"
            and review["currency"] == "GBP" and review["amount_unit"] == "GBP millions",
            "Unexpected UK review contract")
    through = date.fromisoformat(review["reviewed_through"])
    issuers = review["issuers"]
    for lei, issuer in issuers.items():
        require(valid_lei(lei), f"{lei}: invalid LEI")
        require(re.fullmatch(r"(?:\d{8}|SC\d{6})", issuer["company_number"]), f"{lei}: invalid company number")
    for key in ("ticker", "company_number"):
        require(len({issuer[key] for issuer in issuers.values()}) == len(issuers), f"Duplicate issuer {key}")

    documents, digests, latest = {}, set(), {}
    for report in sorted(review["reports"], key=report_order):
        document, lei, source = report["document_id"], report["lei"], report["statutory"]
        start, end = (date.fromisoformat(report[key]) for key in ("period_start", "period_end"))
        eligible, received, retrieved = (date.fromisoformat(value) for value in (
            report["eligible_on"], source["received_on"], source["retrieved_on"]))
        require(document not in documents, f"{document}: duplicate report")
        require(source["sha256"] not in digests, f"{document}: evidence reused by another report")
        require(lei in issuers, f"{document}: unreviewed issuer")
        require((end - start).days in (364, 365) and end < eligible <= through and received <= retrieved,
                f"{document}: report dates differ from the reviewed window")
        url = urlsplit(source["url"])
        require(url.scheme == "https" and url.netloc == REGISTRY and url.path ==
                f"/company/{issuers[lei]['company_number']}/filing-history/{document}/document",
                f"{document}: evidence link does not match the issuer")
        require(report["availability_basis"] in BASES, f"{document}: unreviewed availability basis")
        if report["availability_basis"] == "companies_house_receipt_day":
            require(eligible == received, f"{document}: eligibility differs from the receipt day")
        else:
            publication = report["publication"]
            require(publication["checked_by"] == "manual" and publication["source"]
                    and eligible == (london_day(publication["published_at"]) if publication.get("published_at")
                                     else date.fromisoformat(publication["published_on"]))
                    and eligible <= received, f"{document}: publication evidence is incomplete")
        facts, key, parent = set(report["facts"]), (lei, report["period_end"]), report["parent_document_id"]
        if report["kind"] == "original":
            require(parent is None and key not in latest and facts == FACTS.keys(),
                    f"{document}: conflicting or incomplete original report")
        else:
            require(report["kind"] in {"replacement", "withdrawal"} and key in latest and parent == latest[key]
                    and report_order(documents[parent]) < report_order(report) and report.get("scope"),
                    f"{document}: missing or invalid parent report")
            require(facts <= FACTS.keys() and not (report["kind"] == "withdrawal" and facts),
                    f"{document}: unexpected facts")
        changes = report.get("basis_changes", [])
        require(len({item["metric"] for item in changes}) == len(changes)
                and all(item["metric"] in BASIS_METRICS and item["reason"].strip() for item in changes),
                f"{document}: every change of basis needs one metric and a reason")
        latest[key] = document
        documents[document] = report
        digests.add(source["sha256"])
    ends = {report["period_end"] for report in review["reports"]}
    require(all((lei, end) in latest for lei in issuers for end in ends),
            "Every reviewed issuer needs an original report for every period")
    return documents


def first_amount(text, label, amount, following=None, *, money=MONEY):
    """Find a statement row whose first amount is the expected current-year value."""
    if label is None:
        if following is None:
            return None
        # Some statements leave their subtotals unlabelled. Require the reviewed next amount instead.
        return re.search(rf"(?<![\d,.]){re.escape(amount)}(?![\d,.])\D{{1,12}}{re.escape(following)}(?![\d,.])", text)
    for match in re.finditer(re.escape(label), text, re.IGNORECASE):
        found = money.search(text, match.end(), match.end() + 90)
        if found and found[0].strip("({") == amount:
            return found
    return None


def printed(amount):
    return f"{abs(Decimal(amount)):,.1f}"


def reconcile_comparative(document, text, metric, spec, item):
    current = printed(spec["amount"])
    later = printed(item["amount"])
    # The reviewed row contains the original current-year value and the later comparative.
    # Consecutive columns are required to avoid matching a figure in an unrelated row.
    row = first_amount(text, None, current, later)
    require(row is not None, f"{document}: {metric} later comparative differs")
    if metric == "operating_cash_flow":
        # Legacy issuer-PDF checks retain their original contract. The scanned review uses
        # row transcripts with the full reported number, including a possible minus sign.
        amount = re.search(rf"([({{−-]?){re.escape(later)}", row[0][len(current):])
        require(amount and bool(amount.group(1)) == (Decimal(item["amount"]) < 0),
                f"{document}: {metric} later comparative sign differs")


def reconcile_text(document, text, metric, spec, following):
    if spec.get("source_unit") == "GBP thousands":
        def in_thousands(value):
            amount = abs(Decimal(value)) * 1000
            require(amount == amount.to_integral_value(), f"{document}: {metric} uses unsupported precision")
            return f"{amount:,.0f}"

        found = first_amount(text, spec["match"], in_thousands(spec["amount"]),
                             in_thousands(following) if following else None, money=THOUSANDS)
    else:
        found = first_amount(text, spec["match"], printed(spec["amount"]),
                             printed(following) if following else None)
    require(found, f"{document}: {metric} differs from the reviewed statement")
    if metric == "operating_cash_flow":
        negative = found[0].startswith(("(", "{"))
        require(negative == (Decimal(spec["amount"]) < 0), f"{document}: {metric} sign differs")


def tagged_facts(document, payload, lei, start, end):
    with zipfile.ZipFile(BytesIO(payload)) as archive:
        members = [item for item in archive.infolist() if item.filename.endswith(".xhtml")]
        require(len(members) == 1 and members[0].file_size <= MAX_TAGGED_BYTES,
                f"{document}: expected one tagged report")
        root = ElementTree.fromstring(archive.read(members[0]))
    contexts, units = {}, {}
    for unit in root.iter(XBRL + "unit"):
        units[unit.get("id")] = [measure.text.strip() for measure in unit.iter(XBRL + "measure")]
    for context in root.iter(XBRL + "context"):
        if any(item.tag.startswith(XBRLDI) for item in context.iter()):
            continue
        dates = {item.tag.removeprefix(XBRL): item.text.strip() for item in context.find(XBRL + "period")}
        contexts[context.get("id")] = (context.find(f"{XBRL}entity/{XBRL}identifier").text.strip(), dates)
    instant = {"instant": end.isoformat()}
    duration = {"startDate": start.isoformat(), "endDate": end.isoformat()}
    found = {metric: set() for metric in FACTS}
    for item in root.iter(IX + "nonFraction"):
        for metric, concept in FACTS.items():
            expected = duration if metric == "operating_cash_flow" else instant
            if item.get("name") == "ifrs-full:" + concept and contexts.get(item.get("contextRef")) == (lei, expected):
                require(units.get(item.get("unitRef")) == ["iso4217:GBP"] and item.get("scale") == "6",
                        f"{document}: {metric} unit or scale differs")
                value = Decimal(re.sub(r"[\s,]", "", "".join(item.itertext())))
                found[metric].add(-value if item.get("sign") == "-" else value)
    return found


def reconcile_report(report, issuer, source_dir):
    from pypdfium2 import PdfDocument

    document, source = report["document_id"], report["statutory"]
    start, end = (date.fromisoformat(report[key]) for key in ("period_start", "period_end"))
    name = f"{issuer['ticker']}-{end.year}"
    pages = {}
    if source["format"] == "tagged":
        tagged = tagged_facts(document, read_evidence(source_dir, f"{name}.zip", source["sha256"]),
                              report["lei"], start, end)
        for metric, spec in report["facts"].items():
            require(tagged[metric] == {Decimal(spec["amount"])}, f"{document}: {metric} differs from the tagged report")
    else:
        require(read_evidence(source_dir, f"{name}.pdf", source["sha256"]).startswith(b"%PDF-"),
                f"{document}: statutory copy is not a PDF")
        pages = {page: read_evidence(source_dir, f"{name}-p{page}.txt", sha256).decode()
                 for page, sha256 in source["transcripts"].items()}
        require(all(str(end.year) in text for text in pages.values()), f"{document}: statement year differs")
        for metric, spec in report["facts"].items():
            reconcile_text(document, pages[str(spec["page"])], metric, spec, spec.get("next"))
    if issuer_pdf := report.get("issuer_pdf"):
        with PdfDocument(read_evidence(source_dir, f"{name}-issuer.pdf", issuer_pdf["sha256"])) as pdf:
            for metric, spec in report["facts"].items():
                reconcile_text(document, normalized_page(pdf, spec["issuer_page"]), metric, spec,
                               spec.get("issuer_next", spec.get("next")))
            for item in report.get("comparatives", []):
                current = report["facts"][item["metric"]]["amount"]
                require(first_amount(normalized_page(pdf, item["issuer_page"]), None, printed(current),
                                     printed(item["amount"])), f"{document}: later comparative differs")
    else:
        for item in report.get("comparatives", []):
            metric = item["metric"]
            spec = report["facts"][metric]
            require(item["page"] == spec["page"] and str(item["page"]) in pages,
                    f"{document}: the later comparative needs a reviewed statement page")
            reconcile_comparative(document, pages[str(item["page"])], metric, spec, item)
    if report["kind"] == "original":
        require(derived_metrics(report["facts"]) == report["expected_derived"], f"{document}: derived metrics differ")


def derived_metrics(facts):
    assets, liabilities = (facts.get(key, {}).get("amount") for key in ("current_assets", "current_liabilities"))
    if assets is None or liabilities is None:
        return {"working_capital": None, "current_ratio": None, "current_ratio_reason": "missing_input"}
    assets, liabilities = Decimal(assets), Decimal(liabilities)
    ratio = (assets / liabilities).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if liabilities > 0 else None
    return {"working_capital": str(assets - liabilities), "current_ratio": None if ratio is None else str(ratio),
            "current_ratio_reason": None if ratio is not None else "non_positive_denominator"}


def public_report(report):
    kept = {key: value for key, value in report.items() if key not in PRIVATE_KEYS}
    kept["statutory"] = {key: value for key, value in report["statutory"].items() if key != "transcripts"}
    kept["facts"] = {metric: {key: spec[key] for key in ("amount", "label", "page") if key in spec}
                     for metric, spec in report["facts"].items()}
    kept["comparatives"] = [{key: value for key, value in item.items() if key != "issuer_page"}
                            for item in report.get("comparatives", [])]
    return kept


def build_candidate(review, source_dir, min_issuers=MIN_ISSUERS):
    validate_review(review)
    require(len(review["issuers"]) >= min_issuers, f"At least {min_issuers} qualified issuers are required")
    for report in review["reports"]:
        reconcile_report(report, review["issuers"][report["lei"]], source_dir)
    payload = {key: value for key, value in review.items() if key != "reports"}
    payload["reports"] = [public_report(report) for report in sorted(review["reports"], key=report_order)]
    return {"candidate_id": digest(payload), **payload}


def read_candidate(path, expected_id):
    candidate = json.loads(path.read_bytes())
    payload = {key: value for key, value in candidate.items() if key != "candidate_id"}
    require(candidate["candidate_id"] == expected_id == digest(payload), "Unexpected UK candidate identity")
    validate_review(candidate)
    return candidate


def replay(candidate, cutoff):
    """Return each issuer-period as known at the end of the selected London day."""
    require(cutoff <= date.fromisoformat(candidate["reviewed_through"]), "Choose a cutoff within the reviewed window")
    result = {}
    for report in sorted(candidate["reports"], key=report_order):
        if date.fromisoformat(report["eligible_on"]) > cutoff:
            break
        periods = result.setdefault(report["lei"], {})
        period = periods.setdefault(report["period_end"], {"status": "reported", "facts": {}, "reports": [],
                                                           "later_comparatives": []})
        period["reports"].append(report["document_id"])
        if report["kind"] == "withdrawal":
            period.update(status="withdrawn", facts={})
        else:
            period["status"] = "reported"
        for metric, fact in report["facts"].items():
            period["facts"][metric] = {**fact, "document_id": report["document_id"],
                                       "evidence_url": report["statutory"]["url"]}
        for item in report.get("comparatives", []):
            if item["period_end"] in periods:
                periods[item["period_end"]]["later_comparatives"].append(
                    {**item, "document_id": report["document_id"], "eligible_on": report["eligible_on"]})
    for periods in result.values():
        for period in periods.values():
            period.update(derived_metrics(period["facts"]))
    return result


def store_candidate(path, candidate):
    if path.exists():
        require(json.loads(path.read_bytes()) == candidate,
                f"{path.name} already holds a different version. Choose a new file name")
        return
    write_json(path, candidate)


def build_history_candidate(review, source_dir):
    """Add independently reviewed API captures without rebuilding the published archive."""
    baseline = read_candidate(CANDIDATE, CANDIDATE_ID)
    ends = {f"{year}-12-31" for year in range(2020, 2024)}
    coverage = {(report["lei"], report["period_end"]) for report in review["reports"]}
    require(review["issuers"] == baseline["issuers"] and review["accounting_basis"] == baseline["accounting_basis"]
            and review["reviewed_through"] == baseline["reviewed_through"]
            and coverage == {(lei, end) for lei in baseline["issuers"] for end in ends},
            "UK history must extend the same 10-issuer archive and reviewed window")
    captured = json.loads((source_dir / "companies-house-capture.json").read_bytes())
    captures = {item["document_id"]: item for item in captured}
    require(len(captures) == len(captured) == len(coverage),
            "An original authenticated Companies House capture is required for every backfill period")
    for report in review["reports"]:
        original = captures.get(report["document_id"])
        source = report["statutory"]
        issuer = review["issuers"][report["lei"]]
        require(original is not None and
                (original["ticker"], original["company_number"], original["period_end"], original["received_on"],
                 original["sha256"], original["url"], original["format"]) ==
                (issuer["ticker"], issuer["company_number"], report["period_end"], source["received_on"],
                 source["sha256"], source["url"], source["format"])
                and report["availability_basis"] == "companies_house_receipt_day",
                f"{report['document_id']}: backfill review differs from the Companies House capture")
    history = build_candidate(review, source_dir)
    payload = {key: value for key, value in baseline.items() if key not in {"candidate_id", "reports"}}
    payload["reports"] = sorted(baseline["reports"] + history["reports"], key=report_order)
    validate_review(payload)
    return {"candidate_id": digest(payload), **payload}


def corrected_payload(base, corrections):
    """Add later comparatives, reviewed changes of basis and corrected notes. Every original figure and date stays as published."""
    require(corrections["format_version"] == FORMAT and corrections["base_candidate_id"] == base["candidate_id"],
            "UK corrections were reviewed against a different dataset")
    payload = deepcopy({key: value for key, value in base.items() if key != "candidate_id"})
    reports = {report["document_id"]: report for report in payload["reports"]}
    for report in reports.values():
        report["basis_changes"] = []
    for name in ("comparatives", "basis_changes"):
        for item in corrections[name]:
            kept = {key: value for key, value in item.items() if key not in {"document_id", "issuer_page"}}
            report = reports[item["document_id"]]
            require(name == "basis_changes" or all(
                (entry["metric"], entry["period_end"]) != (kept["metric"], kept["period_end"])
                for entry in report["comparatives"]), f"{item['document_id']}: comparative already published")
            report[name].append(kept)
    for item in corrections["notes"]:
        notes = reports[item["document_id"]]["notes"]
        require(notes.count(item["published"]) == 1 and item["corrected"] and item["reason"],
                f"{item['document_id']}: note differs from the published one")
        notes[notes.index(item["published"])] = item["corrected"]
    validate_review(payload)
    return payload


def build_corrected_candidate(corrections, source_dir):
    """Check each added comparative against the same evidence that supports its report."""
    base = read_candidate(HISTORY, HISTORY_ID)
    review = json.loads(REVIEW.read_bytes())
    added = {}
    for item in corrections["comparatives"]:
        added.setdefault(item["document_id"], []).append(item)
    reviewed = {report["document_id"]: report for report in review["reports"]}
    for document, items in added.items():
        require(document in reviewed, f"{document}: the corrected report is not in the reviewed manifest")
        report = {**reviewed[document], "comparatives": items}
        issuer = review["issuers"][report["lei"]]
        reconcile_report(report, issuer, source_dir)
        # The issuer's own PDF is checked above. The registry copy must show the same row.
        for item in items:
            page = str(item["page"])
            text = read_evidence(source_dir, f"{issuer['ticker']}-{report['period_end'][:4]}-p{page}.txt",
                                 report["statutory"]["transcripts"][page]).decode()
            reconcile_comparative(document, text, item["metric"], report["facts"][item["metric"]], item)
    payload = corrected_payload(base, corrections)
    return {"candidate_id": digest(payload), **payload}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--history-review", type=Path, help="Extend the published UK dataset with a reviewed backfill")
    parser.add_argument("--corrections", type=Path, help="Add reviewed corrections to the published UK history")
    args = parser.parse_args()
    if args.corrections is not None:
        candidate = build_corrected_candidate(json.loads(args.corrections.read_bytes()), args.source_dir)
    elif args.history_review is None:
        candidate = build_candidate(json.loads(REVIEW.read_bytes()), args.source_dir)
    else:
        candidate = build_history_candidate(json.loads(args.history_review.read_bytes()), args.source_dir)
    store_candidate(args.output, candidate)
    facts = sum(len(report["facts"]) for report in candidate["reports"])
    print(json.dumps({"candidate_id": candidate["candidate_id"], "issuers": len(candidate["issuers"]),
                      "reports": len(candidate["reports"]), "facts": facts}))


if __name__ == "__main__":
    main()
