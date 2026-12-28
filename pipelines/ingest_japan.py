"""Reconcile local EDINET and MOF evidence into a replayable Japan candidate."""

import argparse
import csv
import hashlib
import io
import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from zoneinfo import ZoneInfo

from pipelines.publish_dataset import digest, write_json
from pipelines.verify_japan_pilot import normalized_page, require

REVIEW = Path(__file__).with_name("japan_2025_review.json")
FORMAT_VERSION = 1
TOKYO = ZoneInfo("Asia/Tokyo")
FACTS = {"cash", "current_assets", "current_liabilities", "operating_cash_flow"}
TENORS = ("2Y", "5Y", "10Y")
EDINET = "https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf"
MOF_RATES = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate"
MAX_SOURCE_BYTES = 12 * 1024 * 1024


def timestamp(value):
    parsed = datetime.fromisoformat(value)
    require(parsed.utcoffset() is not None, "Source timestamp requires a UTC offset")
    return parsed


def source_bytes(path):
    with path.open("rb") as source:
        payload = source.read(MAX_SOURCE_BYTES + 1)
    require(0 < len(payload) <= MAX_SOURCE_BYTES, f"Unexpected evidence size for {path.name}")
    return payload, hashlib.sha256(payload).hexdigest()


def filing_order(filing):
    return date.fromisoformat(filing["eligible_on"]), timestamp(filing["filed_at"]), filing["document_id"]


def validate_history(issuers, filings, period_end, reviewed_through):
    documents = set()
    originals = {}
    seen_times = set()
    for filing in sorted(filings, key=filing_order):
        eligible, filed_at, document = filing_order(filing)
        issuer = filing["issuer_id"]
        facts = set(filing["facts"])
        require(re.fullmatch(r"S[0-9A-Z]{7}", document) and document not in documents,
                f"Invalid or duplicate EDINET document ID {document}")
        require(issuer in issuers and facts <= FACTS, f"{document}: unreviewed issuer or metric")
        require(filing["disclosure_status"] == "public", f"{document}: disclosure status requires review")
        require(period_end < filed_at.astimezone(TOKYO).date() <= eligible <= reviewed_through,
                f"{document}: filing dates differ from the reviewed window")
        require((issuer, eligible, filed_at) not in seen_times, f"{document}: ambiguous filing order")
        parent = filing["parent_document_id"]
        if filing["document_type"] == "120":
            require(parent is None and issuer not in originals and facts == FACTS,
                    f"{document}: conflicting or incomplete original annual report")
            originals[issuer] = (document, filed_at)
        else:
            require(filing["document_type"] == "130" and issuer in originals
                    and parent == originals[issuer][0] and filed_at > originals[issuer][1],
                    f"{document}: missing or invalid amendment parent")
            require(filing.get("amendment_scope"), f"{document}: amendment scope requires review")
        documents.add(document)
        seen_times.add((issuer, eligible, filed_at))
    require(originals.keys() == issuers.keys(), "Every reviewed issuer needs one original annual report")


def japanese_date(day):
    return f"{day.year}年{day.month}月{day.day}日"


def compact_text(text):
    return re.sub(r"\s+", "", text)


def reconcile_statement(pdf, spec, period_start, period_end, metric):
    page = normalized_page(pdf, spec["page"])
    heading = compact_text(page)
    require("百万円" in heading and japanese_date(period_end) in heading and "当連結会計年度" in heading,
            f"{metric}: source page lacks the current period or JPY-million scale")
    if metric == "operating_cash_flow":
        require(japanese_date(period_start) in heading and "連結キャッシュ・フロー計算書" in heading,
                "Operating cash flow requires the original full-year consolidated statement")
    rows = [line.strip() for line in page.splitlines()
            if re.match(re.escape(spec["row"]) + r"\s+\S", line.strip())]
    require(len(rows) == 1, f"{metric}: expected a single qualified statement row")
    value = rows[0].split()[-1].replace(",", "").replace("△", "-").replace("−", "-")
    require(re.fullmatch(r"-?\d+", value) and int(value) == spec["amount"],
            f"{metric}: current-year amount differs from the qualification")
    return {"amount_jpy_millions": int(value), "pdf_page": spec["page"]}


def reconcile_filing(filing, issuer, source_dir, period_start, period_end, originals):
    from pypdfium2 import PdfDocument

    document = filing["document_id"]
    payload, sha256 = source_bytes(source_dir / f"{document}.pdf")
    require(sha256 == filing["sha256"] and payload.startswith(b"%PDF-"),
            f"{document}: filing PDF differs from the reviewed source")
    retrieved_at = timestamp(filing["retrieved_at"])
    submitted_at = timestamp(filing["filed_at"])
    require(retrieved_at >= submitted_at, f"{document}: retrieval precedes submission")
    cover_date = japanese_date(submitted_at.astimezone(TOKYO).date())
    amendment = filing["document_type"] == "130"
    description = "有価証券報告書の訂正報告書" if amendment else "有価証券報告書"
    with PdfDocument(payload) as pdf:
        cover = compact_text(normalized_page(pdf, 1))
        require(all(marker in cover for marker in (
            "提出書類】" + description + "【", "提出日】" + cover_date,
            japanese_date(period_start) + "至" + japanese_date(period_end),
            issuer["fiscal_label"], filing["issuer_id"],
        )), f"{document}: filing type, issuer, period or submission day differs")

        if amendment:
            parent = originals[filing["parent_document_id"]]
            parent_date = japanese_date(timestamp(parent["filed_at"]).astimezone(TOKYO).date())
            changes = compact_text(normalized_page(pdf, 2))
            require(filing["amendment_scope"] == "executive_remuneration" and not filing["facts"]
                    and parent_date in changes and "訂正事項】" in changes and "報酬等の額" in changes,
                    f"{document}: amendment scope or parent differs from the qualification")
            facts = {}
        else:
            basis = "".join(normalized_page(pdf, page) for page in filing["basis_pages"])
            require(all(marker in basis for marker in ("IFRS", "日本円", "連結財務諸表")),
                    f"{document}: consolidated IFRS or JPY basis differs")
            facts = {metric: reconcile_statement(pdf, spec, period_start, period_end, metric)
                     for metric, spec in filing["facts"].items()}

    result = {key: filing[key] for key in (
        "document_id", "issuer_id", "document_type", "parent_document_id",
        "filed_at", "eligible_on", "disclosure_status",
    )}
    if amendment:
        result["amendment_scope"] = filing["amendment_scope"]
    return {
        **result,
        "submission_precision": "minute",
        "availability_basis": "edinet_public_record_day",
        "source": {"url": f"{EDINET}/{document}.pdf", "sha256": sha256,
                   "retrieved_at": retrieved_at.astimezone(timezone.utc).isoformat()},
        "facts": facts,
    }


def reconcile_benchmark(review, payload, sha256, retrieved_at=None):
    observed = date.fromisoformat(review["observed_on"])
    eligible = date.fromisoformat(review["eligible_on"])
    if sha256 == review["sha256"]:
        retrieved_at = review["retrieved_at"]
    require(retrieved_at is not None, "A new MOF CSV needs its actual retrieval timestamp")
    retrieved = timestamp(retrieved_at).astimezone(timezone.utc)
    require(observed < eligible <= retrieved.astimezone(TOKYO).date(),
            "Invalid benchmark observation, eligibility or retrieval date")
    stream = io.StringIO(payload.decode("utf-8-sig"), newline="")
    require(next(csv.reader(stream), [""])[-1] == "(Unit : %)", "MOF yields must be expressed in percent")
    rows = csv.DictReader(stream)
    require({"Date", *TENORS} <= set(rows.fieldnames or ()), "MOF CSV is missing its date or tenor columns")
    observed_rows = []
    next_session = date.max
    for row in rows:
        day = date(*(int(part) for part in row["Date"].split("/")))
        if day == observed:
            observed_rows.append(row)
        elif observed < day < next_session:
            next_session = day
    require(len(observed_rows) == 1, "Expected exactly one MOF observation on the period end")
    require(next_session == eligible, "The next MOF observation day differs from the reviewed business day")
    values = {tenor: observed_rows[0][tenor] for tenor in TENORS}
    require(values == review["yields_percent"], "MOF period-end yields differ from the qualification")
    return {
        "observed_on": observed.isoformat(), "eligible_on": eligible.isoformat(),
        "availability_basis": "mof_next_business_day_schedule", "publication_time_jst": "09:30",
        "historical_vintage_verified": False, "yields_percent": values,
        "source": {"url": f"{MOF_RATES}/historical/jgbcme_all.csv", "sha256": sha256,
                   "retrieved_at": retrieved.isoformat(), "publisher": "Japan Ministry of Finance"},
    }


def liquidity_metrics(facts):
    current_assets = facts.get("current_assets", {}).get("amount_jpy_millions")
    current_liabilities = facts.get("current_liabilities", {}).get("amount_jpy_millions")
    if current_assets is None or current_liabilities is None:
        return {"working_capital": None, "current_ratio": None}
    ratio = (Decimal(current_assets) / current_liabilities if current_liabilities > 0 else None)
    return {
        "working_capital": current_assets - current_liabilities,
        "current_ratio": str(ratio.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) if ratio is not None else None,
    }


def replay_filings(reviewed_issuers, ordered_filings, cutoff):
    issuers = {issuer_id: {**issuer, "filings": [], "facts": {}}
               for issuer_id, issuer in reviewed_issuers.items()}
    for filing in ordered_filings:
        if date.fromisoformat(filing["eligible_on"]) > cutoff:
            break
        issuer = issuers[filing["issuer_id"]]
        issuer["filings"].append({key: value for key, value in filing.items() if key != "facts"})
        for metric, fact in filing["facts"].items():
            issuer["facts"][metric] = {
                **fact, "document_id": filing["document_id"],
                "citation": f"{filing['source']['url']}#page={fact['pdf_page']}",
            }
    for issuer in issuers.values():
        issuer.update(liquidity_metrics(issuer["facts"]))
    return issuers


def replay(candidate, cutoff):
    require(date.fromisoformat(candidate["period_end"]) <= cutoff <= date.fromisoformat(candidate["reviewed_through"]),
            "Choose a Tokyo cutoff within the reviewed period")
    issuers = replay_filings(candidate["issuers"], sorted(candidate["filings"], key=filing_order), cutoff)
    benchmark = candidate["benchmark"]
    return {
        "candidate_id": candidate["candidate_id"], "filed_by": cutoff.isoformat(),
        "cutoff_timezone": candidate["cutoff_timezone"],
        "period_start": candidate["period_start"], "period_end": candidate["period_end"],
        "currency": candidate["currency"], "amount_scale": candidate["amount_scale"],
        "accounting_basis": candidate["accounting_basis"], "scope": candidate["scope"],
        "issuers": issuers,
        "benchmark": benchmark if date.fromisoformat(benchmark["eligible_on"]) <= cutoff else None,
    }


def build_candidate(review, source_dir, benchmark_retrieved_at=None):
    period_start = date.fromisoformat(review["period_start"])
    period_end = date.fromisoformat(review["period_end"])
    reviewed_through = date.fromisoformat(review["reviewed_through"])
    checked = date.fromisoformat(review["registry_checked_on"])
    require(period_start < period_end < reviewed_through <= checked, "Invalid reviewed Japan period")
    validate_history(review["issuers"], review["filings"], period_end, reviewed_through)

    originals = {filing["document_id"]: filing for filing in review["filings"] if filing["document_type"] == "120"}
    filings = [
        reconcile_filing(filing, review["issuers"][filing["issuer_id"]], source_dir, period_start, period_end, originals)
        for filing in sorted(review["filings"], key=filing_order)
    ]
    benchmark = reconcile_benchmark(review["benchmark"], *source_bytes(source_dir / "jgb.csv"), benchmark_retrieved_at)
    require(benchmark["observed_on"] == period_end.isoformat(), "The benchmark must match the period end")
    content = {
        "format_version": FORMAT_VERSION, "market": "JP", "cutoff_timezone": TOKYO.key,
        "currency": "JPY", "amount_scale": 1_000_000, "accounting_basis": "IFRS", "scope": "consolidated",
        "period_start": period_start.isoformat(), "period_end": period_end.isoformat(),
        "reviewed_through": reviewed_through.isoformat(), "registry_checked_on": checked.isoformat(),
        "issuers": review["issuers"], "filings": filings, "benchmark": benchmark,
    }
    candidate = {"candidate_id": digest(content), **content}
    for document in originals.values():
        original_view = replay(candidate, date.fromisoformat(document["eligible_on"]))
        metrics = liquidity_metrics(original_view["issuers"][document["issuer_id"]]["facts"])
        require(metrics == document["expected_derived"], f"{document['document_id']}: derived metrics differ")
    return candidate


def read_candidate(path):
    candidate = json.loads(path.read_bytes())
    require(candidate.get("format_version") == FORMAT_VERSION, "Unsupported Japan candidate format")
    require(candidate.get("candidate_id") == digest({key: value for key, value in candidate.items()
                                                      if key != "candidate_id"}),
            "Japan candidate identity does not match its evidence")
    validate_history(candidate["issuers"], candidate["filings"],
                     date.fromisoformat(candidate["period_end"]), date.fromisoformat(candidate["reviewed_through"]))
    return candidate


def store_candidate(candidate, source_dir):
    directory = source_dir / "candidates"
    directory.mkdir(exist_ok=True)
    path = directory / (candidate["candidate_id"] + ".json")
    if path.exists():
        require(read_candidate(path) == candidate, "Conflicting Japan candidate at the same identity")
    else:
        write_json(path, candidate)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="Validate the original source files and store a local candidate")
    ingest.add_argument("source_dir", type=Path)
    ingest.add_argument("--benchmark-retrieved-at", help="ISO timestamp with offset for a fresh MOF CSV")
    show = commands.add_parser("replay", help="Read a local candidate at a Tokyo end-of-day cutoff")
    show.add_argument("candidate", type=Path)
    show.add_argument("--filed-by", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    try:
        if args.command == "ingest":
            review = json.loads(REVIEW.read_bytes())
            candidate = build_candidate(review, args.source_dir, args.benchmark_retrieved_at)
            print(store_candidate(candidate, args.source_dir))
        else:
            print(json.dumps(replay(read_candidate(args.candidate), args.filed_by), indent=2, ensure_ascii=False))
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
