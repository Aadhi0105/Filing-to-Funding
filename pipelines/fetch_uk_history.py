"""Capture the reviewed historical UK filing documents using the Companies House APIs.

The public registry inventory independently pins the filing transaction, reporting period,
and London receipt date. Downloads and credentials belong outside the tracked repository.
"""

import argparse
import base64
import hashlib
import json
import os
import time
import zipfile
from datetime import datetime
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from pipelines.publish_dataset import write_json
from pipelines.qualify_uk import LONDON, MAX_SOURCE_BYTES, MAX_TAGGED_BYTES, REGISTRY, REVIEW
from pipelines.verify_japan_pilot import require

PUBLIC_API = "https://api.company-information.service.gov.uk"
DOCUMENT_API = "https://document-api.company-information.service.gov.uk"
YEARS = ("2020", "2021", "2022", "2023")
FORMATS = ("application/zip", "application/pdf")
RETRIABLE = {429, 500, 502, 503, 504}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Authentication is only for the two Companies House API hosts.
        return None


class CompaniesHouse:
    def __init__(self, key):
        encoded = base64.b64encode(f"{key}:".encode()).decode("ascii")
        self.authorization = "Basic " + encoded
        self.open = build_opener(NoRedirect()).open
        self.next_request = 0.0

    def request(self, url, accept, *, authenticated=True, allow_redirect=False):
        parsed = urlsplit(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if authenticated:
            require(origin in {PUBLIC_API, DOCUMENT_API}, "Unexpected Companies House API host")
        else:
            host = parsed.hostname or ""
            require(parsed.scheme == "https" and not parsed.username and not parsed.password
                    and parsed.port in (None, 443)
                    and (host.endswith(".ch.gov.uk") or host.endswith(".amazonaws.com")
                         or host.endswith(".company-information.service.gov.uk")),
                    "Unexpected Companies House download location")
        headers = {"Accept": accept, "User-Agent": "Filing-to-Funding UK evidence review"}
        if authenticated:
            headers["Authorization"] = self.authorization
        request = Request(url, headers=headers)
        for attempt in range(3):
            # One request per second is below the documented 600 requests per five minutes.
            time.sleep(max(0, self.next_request - time.monotonic()))
            self.next_request = time.monotonic() + 1
            try:
                with self.open(request, timeout=30) as response:
                    payload = response.read(MAX_SOURCE_BYTES + 1)
                    require(0 < len(payload) <= MAX_SOURCE_BYTES, "Unexpected Companies House response size")
                    return payload
            except HTTPError as error:
                try:
                    if allow_redirect and error.code == 302 and error.headers.get("Location"):
                        return self.request(error.headers["Location"], accept, authenticated=False)
                    if error.code not in RETRIABLE or attempt == 2:
                        raise ValueError(f"Companies House returned HTTP {error.code}") from None
                    delay = error.headers.get("Retry-After", "")
                finally:
                    error.close()
                if error.code == 429:
                    require(delay.isdigit() and int(delay) <= 60,
                            "Companies House rate limit reached. Retry after the provider's window resets.")
                    time.sleep(int(delay))
                else:
                    time.sleep(2 ** attempt)
            except (URLError, TimeoutError):
                if attempt == 2:
                    raise ValueError("Could not establish a trusted Companies House connection") from None
                time.sleep(2 ** attempt)
        raise AssertionError("request attempts exhausted")

    def get_json(self, url):
        data = json.loads(self.request(url, "application/json"))
        require(isinstance(data, dict), "Unexpected Companies House JSON")
        return data

    def accounts(self, company_number):
        start = 0
        while True:
            parameters = urlencode({"category": "accounts", "items_per_page": 100, "start_index": start})
            page = self.get_json(f"{PUBLIC_API}/company/{company_number}/filing-history?{parameters}")
            items = page.get("items", [])
            yield from items
            start += len(items)
            if start >= page["total_count"]:
                return
            require(items and start <= 1000, "Filing history pagination did not complete as expected")

    def document(self, metadata_url):
        parsed = urlsplit(metadata_url)
        require(f"{parsed.scheme}://{parsed.netloc}" == DOCUMENT_API
                and parsed.path.startswith("/document/") and not parsed.query and not parsed.fragment,
                "Invalid Companies House document reference")
        metadata = self.get_json(metadata_url)
        resources = metadata.get("resources", {})
        for media in FORMATS:
            if media not in resources:
                continue
            body = self.request(metadata_url + "/content", media, allow_redirect=True)
            if media == "application/pdf":
                require(body.startswith(b"%PDF-"), "Companies House returned an invalid PDF")
                return body, "pdf"
            with zipfile.ZipFile(BytesIO(body)) as archive:
                members = [member for member in archive.infolist() if member.filename.endswith(".xhtml")]
                if len(members) == 1 and members[0].file_size <= MAX_TAGGED_BYTES:
                    return body, "zip"
        raise ValueError("No supported consolidated account document is available")


def review_targets(issuers, inventory):
    require(set(inventory) == {issuer["ticker"] for issuer in issuers.values()},
            "Registry inventory does not match the reviewed issuer roster")
    for lei, issuer in issuers.items():
        ticker, number = issuer["ticker"], issuer["company_number"]
        evidence = inventory[ticker]
        require(evidence["lei"] == lei and evidence["company_number"] == number, f"{ticker}: issuer identity differs")
        targets = {}
        for year in YEARS:
            period = f"{year}-12-31"
            reports = [report for report in evidence["records"] if report["period_end"] == period]
            require(len(reports) == 1, f"{ticker} {year}: missing or competing registry account filings")
            report, = reports
            require(report["received_on"] > period and report["url"] ==
                    f"https://{REGISTRY}/company/{number}/filing-history/{report['document_id']}/document",
                    f"{ticker} {year}: registry evidence is inconsistent")
            targets[report["document_id"]] = report
        yield issuer, targets


def capture(client, inventory, source_dir):
    issuers = json.loads(REVIEW.read_bytes())["issuers"]
    captured = []
    for issuer, targets in review_targets(issuers, inventory):
        ticker, number = issuer["ticker"], issuer["company_number"]
        accounts = list(client.accounts(number))
        selected = {item["transaction_id"]: item for item in accounts if item.get("transaction_id") in targets}
        require(selected.keys() == targets.keys(), f"{ticker}: API filing history does not match the public registry")
        for document, report in targets.items():
            item = selected[document]
            period = item.get("description_values", {}).get("made_up_date", "")
            require(item.get("category") == "accounts" and period == report["period_end"]
                    and item.get("date") == report["received_on"],
                    f"{ticker} {report['period_end']}: API report period or registry receipt differs")
            body, extension = client.document(item["links"]["document_metadata"])
            filename = f"{ticker}-{period[:4]}.{extension}"
            path = source_dir / filename
            digest = hashlib.sha256(body).hexdigest()
            if path.exists():
                require(hashlib.sha256(path.read_bytes()).hexdigest() == digest,
                        f"{filename}: source changed. Inspect the new version before replacing local evidence.")
            else:
                with path.open("xb") as target:
                    target.write(body)
            captured.append({"ticker": ticker, "company_number": number, "document_id": document,
                             "period_end": period, "received_on": report["received_on"],
                             "retrieved_on": datetime.now(LONDON).date().isoformat(),
                             "url": report["url"], "sha256": digest, "file": filename,
                             "format": "tagged" if extension == "zip" else "pdf"})
    return captured


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry_inventory", type=Path)
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("--key-file", type=Path)
    args = parser.parse_args()
    key = os.environ.get("COMPANIES_HOUSE_API_KEY", "").strip()
    if not key and args.key_file:
        require(args.key_file.stat().st_mode & 0o077 == 0, "The API key file must have owner-only permissions")
        key = args.key_file.read_text().strip()
    require(key, "Set COMPANIES_HOUSE_API_KEY or point --key-file at an owner-only file")
    args.source_dir.mkdir(parents=True, exist_ok=True)
    records = capture(CompaniesHouse(key), json.loads(args.registry_inventory.read_bytes()), args.source_dir)
    write_json(args.source_dir / "companies-house-capture.json", records)
    print(f"Captured {len(records)} Companies House reports across {len({item['ticker'] for item in records})} issuers")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(str(error)) from None
