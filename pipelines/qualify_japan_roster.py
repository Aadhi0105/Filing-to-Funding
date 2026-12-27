"""Reconcile the Phase 15.1 issuer supplement from reviewed statutory PDFs."""

import argparse
import json
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from pipelines.ingest_japan import (
    EDINET, TOKYO, compact_text, japanese_date, liquidity_metrics, reconcile_statement, source_bytes,
    timestamp, validate_history,
)
from pipelines.publish_dataset import digest, write_json
from pipelines.verify_japan_pilot import normalized_page, require

REVIEW = Path(__file__).with_name("japan_roster_review.json")
FORMAT = 1
REGISTRY = "https://disclosure2.edinet-fsa.go.jp/WEEK0010.aspx"
ISSUER_HOSTS = {
    "E01607": ("6479", "www.minebeamitsumi.com"),
    "E01739": ("6503", "www.mitsubishielectric.co.jp"),
}


def validate_period(period):
    start, end, through = (date.fromisoformat(period[key]) for key in
                           ("period_start", "period_end", "reviewed_through"))
    checked_on = date.fromisoformat(period["registry_checked_on"])
    require(start < end < through <= checked_on, "Invalid roster period")
    validate_history(ISSUER_HOSTS, period["filings"], end, through)
    for filing in period["filings"]:
        document = filing["document_id"]
        ticker, host = ISSUER_HOSTS[filing["issuer_id"]]
        source = filing["source"]
        url = urlsplit(source["url"])
        require(url.scheme == "https" and url.netloc == host and url.path.endswith(".pdf")
                and not (url.query or url.fragment) and source["registry_url"] == REGISTRY
                and source["edinet_pdf_url"] == f"{EDINET}/{document}.pdf",
                f"{document}: issuer evidence does not match the reviewed document")
        require(filing["ticker"] == ticker and filing["submission_precision"] == "minute"
                and filing["availability_basis"] == "edinet_public_record_day",
                f"{document}: issuer identity or eligibility basis differs")
    return start, end, through


def reconcile_original(filing, source_dir, start, end):
    from pypdfium2 import PdfDocument

    document = filing["document_id"]
    payload, sha256 = source_bytes(source_dir / (document + ".pdf"))
    source = filing["source"]
    filed_on = timestamp(filing["filed_at"]).astimezone(TOKYO).date()
    require(payload.startswith(b"%PDF-") and sha256 == source["sha256"],
            f"{document}: differs from reviewed PDF")
    require(date.fromisoformat(source["retrieved_on"]) >= date.fromisoformat(filing["eligible_on"]),
            f"{document}: retrieval date precedes public eligibility")
    # These four inputs are originals. A future amendment needs its own review of its parent,
    # disclosed scope and changed facts before it can enter a reviewed pack.
    require(filing["document_type"] == "120", f"{document}: amendment evidence requires separate review")
    with PdfDocument(payload) as pdf:
        identity = compact_text(normalized_page(pdf, filing["identity_page"]))
        cover = compact_text(normalized_page(pdf, filing["cover_page"]))
        require(filing["issuer_id"] in identity and all(marker in cover for marker in (
            "提出書類】有価証券報告書【", "提出日】" + japanese_date(filed_on) + "【",
            japanese_date(start) + "至" + japanese_date(end), filing["fiscal_label"],
            compact_text(filing["name"]),
        )), f"{document}: cover or issuer identity differs")
        basis = normalized_page(pdf, filing["basis_page"])
        require(all(marker in basis for marker in ("IFRS", "日本円", "連結財務諸表")),
                f"{document}: consolidated IFRS or JPY basis differs")
        require("連結財政状態計算書" in normalized_page(pdf, filing["facts"]["cash"]["page"]),
                f"{document}: missing consolidated balance sheet")
        facts = {metric: reconcile_statement(pdf, spec, start, end, metric)
                 for metric, spec in filing["facts"].items()}
    regulator, regulator_hash = source_bytes(source_dir / f"edinet-{document}.pdf")
    require(regulator_hash == source["edinet_sha256"] and regulator.startswith(b"%PDF-"),
            f"{document}: EDINET PDF differs from the reviewed source")
    offset = filing["edinet_page_offset"]
    with PdfDocument(regulator) as pdf:
        require(compact_text(normalized_page(pdf, filing["cover_page"] + offset)).startswith("【表紙】")
                and japanese_date(filed_on) in compact_text(normalized_page(pdf, 1)),
                f"{document}: EDINET filing date or cover differs")
        for metric, spec in filing["facts"].items():
            reconcile_statement(pdf, {**spec, "page": spec["page"] + offset}, start, end, metric)
    require(liquidity_metrics(facts) == filing["expected_derived"], f"{document}: derived metrics differ")
    return {key: value for key, value in filing.items() if key not in
            {"facts", "expected_derived", "basis_page", "identity_page", "fiscal_label", "edinet_page_offset"}} | {"facts": facts}


def build_roster(review, source_dir):
    records = {}
    for period in review["periods"]:
        start, end, _ = validate_period(period)
        key = end.isoformat()
        require(key not in records, "Duplicate roster period")
        filings = [reconcile_original(item, source_dir, start, end) for item in period["filings"]]
        payload = {**period, "filings": filings}
        records[key] = {"period_id": digest(payload), **payload}
    return {"format_version": FORMAT, "periods": records}


def read_roster(path, expected_id):
    roster = json.loads(path.read_bytes())
    require(roster["format_version"] == FORMAT and digest(roster) == expected_id,
            "Unexpected Japan roster identity")
    periods = roster["periods"]
    documents = set()
    for year, period in periods.items():
        validate_period(period)
        require(year == period["period_end"] and period["period_id"] ==
                digest({key: value for key, value in period.items() if key != "period_id"}),
                "Japan roster period identity differs")
        for filing in period["filings"]:
            require(filing["document_id"] not in documents, "Document reused across Japan periods")
            documents.add(filing["document_id"])
    return periods


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    roster = build_roster(json.loads(REVIEW.read_bytes()), args.source_dir)
    write_json(args.output, roster)
    print(digest(roster))


if __name__ == "__main__":
    main()
