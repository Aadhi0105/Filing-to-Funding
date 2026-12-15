"""Verify the reviewed Japan snapshot against its original issuer PDFs and MOF CSV."""
import argparse
import csv
import hashlib
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

SNAPSHOT = (Path(__file__).resolve().parents[1] /
            "apps/web/app/international/japan/japan-v0001.json")
FACTS = {"cash", "currentAssets", "currentLiabilities", "operatingCashFlow"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def normalized_page(pdf, page_number):
    page = pdf[page_number - 1]
    try:
        text = page.get_textpage()
        try:
            return unicodedata.normalize("NFKC", text.get_text_bounded())
        finally:
            text.close()
    finally:
        page.close()


def verify_filing(pilot, issuer, path):
    # PDF extraction is used only for local reconciliation, outside the web build.
    import pypdfium2

    filing = issuer["filing"]
    name = issuer["name"]
    require(hashlib.sha256(path.read_bytes()).hexdigest() == filing["sha256"], f"{name}: filing hash changed")
    filed_on = date.fromisoformat(filing["filedOn"])
    require(date.fromisoformat(pilot["periodEnd"]) < filed_on <= date.fromisoformat(pilot["coverageEnd"]),
            f"{name}: filing outside the snapshot window")
    require(set(issuer["facts"]) == FACTS, f"{name}: unexpected statement facts")

    with pypdfium2.PdfDocument(path) as pdf:
        cover = re.sub(r"\s+", "", normalized_page(pdf, filing["coverPage"]))
        filing_date = f"{filed_on.year}年{filed_on.month}月{filed_on.day}日"
        require("提出日】" + filing_date in cover, f"{name}: filing cover date differs")

        basis = normalized_page(pdf, filing["basisPage"])
        require("IFRS" in basis and "日本円" in basis and "連結財務諸表" in basis,
                f"{name}: accounting basis, currency or consolidation not confirmed")
        year_end = date.fromisoformat(pilot["periodEnd"])
        period_marker = f"{year_end.year}年{year_end.month}月{year_end.day}日"
        for key, fact in issuer["facts"].items():
            page = normalized_page(pdf, fact["page"])
            compact = re.sub(r"\s+", "", page)
            require("百万円" in compact and period_marker in compact, f"{name}: {key} period or scale differs")
            lines = [line.strip() for line in page.splitlines()
                     if line.strip().startswith(fact["row"]) and re.search(r"\d$", line.strip())]
            require(len(lines) == 1, f"{name}: {key} did not resolve to one row")
            value = re.search(r"(△|-)?([\d,]+)$", lines[0])
            signed_amount = int(value[2].replace(",", "")) * (-1 if value[1] else 1)
            require(signed_amount == fact["amount"], f"{name}: {key} latest reporting column differs")
            print(f"{issuer['ticker']} {key} {signed_amount:,} JPY million, PDF page {fact['page']}")


def verify_benchmark(benchmark, path, period_end):
    observed = date.fromisoformat(benchmark["observedOn"])
    available = date.fromisoformat(benchmark["availableOn"])
    require(benchmark["observedOn"] == period_end and observed < available,
            "JGB observation must be for year-end and become available after it")
    require(set(benchmark["yieldsPct"]) == {"2Y", "5Y", "10Y"}, "Unexpected JGB tenor")
    with path.open(encoding="utf-8-sig", newline="") as source:
        require(next(csv.reader(source), [""])[-1] == "(Unit : %)", "MOF CSV is not expressed in percent")
        selected = [row for row in csv.DictReader(source)
                    if row["Date"] == f"{observed.year}/{observed.month}/{observed.day}"]
    require(len(selected) == 1, "Expected exactly one official yield observation")
    for tenor, percent in benchmark["yieldsPct"].items():
        require(selected[0][tenor] == percent, f"JGB {tenor} differs from the published row")
        print(f"JGB {tenor} {percent}% on {observed}, available {available} JST")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir", type=Path, help="Local directory containing hitachi.pdf, mhi.pdf and jgb.csv")
    args = parser.parse_args()
    pilot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    require({issuer["ticker"] for issuer in pilot["issuers"]} == {"6501", "7011"} and len(pilot["issuers"]) == 2,
            "Japan pilot requires the two reviewed issuers")
    require((pilot["jurisdiction"], pilot["timeZone"], pilot["currency"], pilot["amountScale"],
             pilot["accountingBasis"], pilot["scope"], pilot["filingDatePrecision"])
            == ("JP", "Asia/Tokyo", "JPY", 1_000_000, "IFRS", "consolidated", "day"),
            "Unexpected jurisdiction, timing, units or statement scope")
    for issuer in pilot["issuers"]:
        verify_filing(pilot, issuer, args.source_dir / issuer["sourceFile"])
    verify_benchmark(pilot["benchmark"], args.source_dir / "jgb.csv", pilot["periodEnd"])


if __name__ == "__main__":
    main()
