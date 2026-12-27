"""Reconcile archived source-check evidence with the reviewed filings. Reads files only."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from pipelines import backfill_sec as sec
from pipelines import expand_cohort, qualify_peers, refresh_dataset, treasury_history

ROOT = sec.ROOT
ISSUERS = (*sec.ISSUERS, *expand_cohort.ISSUERS, *qualify_peers.ISSUERS)
INVENTORIES = (ROOT / "docs/sec_filing_inventory.csv", expand_cohort.INVENTORY, qualify_peers.INVENTORY)
# A New York day counts once EDGAR has closed and this many hours of the next day have passed.
DAY_BUFFER = timedelta(hours=6)
RELATED_FORMS = re.compile(r"10-[KQ]T(/A)?|NT 10-[KQ](/A)?")
NON_RELIANCE = "4.02"
DISMISSIBLE_FORMS = re.compile(r"8-K(/A)?|NT 10-[KQ](/A)?")
COLUMNS = ("ticker", "cik", "finding", "form_type", "accession", "report_end", "filed_on", "accepted_at_utc",
           "filing_url", "source_sha256", "source_retrieved_at")


def reviewed_filings(added=()):
    filings = defaultdict(dict)
    released = {issuer[0] for issuer in ISSUERS}
    for path in INVENTORIES:
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if row["accession"] and row["cik"] in released:
                    filings[row["cik"]][row["accession"]] = {
                        key: row[key] for key in ("form_type", "report_end", "filed_on", "accepted_at_utc", "filing_url")
                    }
    # Filings published by a later update are listed in its catalog record.
    for row in added:
        filings[row["cik"]][row["accession"]] = {key: value for key, value in row.items() if key not in ("cik", "accession")}
    return filings


def dismissed_notices(exceptions):
    """Keep the latest decision for each notice. A report, amendment, or transition report cannot be dismissed."""
    decisions = {}
    for row in exceptions:
        if row["decision"] not in ("dismissed", "reinstated") or not DISMISSIBLE_FORMS.fullmatch(row["form_type"]):
            raise ValueError("Only a reviewed notice can be dismissed")
        decisions[row["accession"]] = row
    return {accession: row for accession, row in decisions.items() if row["decision"] == "dismissed"}


def payload(source, archive, extension):
    digest = source["sha256"]
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Invalid SHA-256 in the source-check evidence")
    content = (archive / f"{digest}.{extension}").read_bytes()
    if len(content) != source["byte_count"] or hashlib.sha256(content).hexdigest() != digest:
        raise ValueError(f"Archived source does not match its receipt: {digest}")
    return content


def completed_day(retrieved_at):
    observed = datetime.fromisoformat(retrieved_at)
    if observed.utcoffset() is None:
        raise ValueError("Source retrieval time needs a UTC offset")
    return (observed.astimezone(refresh_dataset.EASTERN).replace(tzinfo=None) - DAY_BUFFER).date() - timedelta(days=1)


def submissions(cik, document, cutoff):
    if str(document["cik"]).zfill(10) != cik:
        raise ValueError("SEC response has the wrong issuer")
    recent = document["filings"]["recent"]
    if not recent["accessionNumber"] or any(
        date.fromisoformat(part["filingTo"]) > cutoff for part in document["filings"]["files"]
    ):
        raise ValueError("Recent SEC inventory does not cover the backlog window")
    fields = (*sec.FILING_COLUMNS, "items")
    rows = {}
    for accession, form, end, filed, accepted, primary, items in zip(*(recent[field] for field in fields), strict=True):
        if accession in rows:
            raise ValueError(f"Repeated accession in the SEC response: {accession}")
        rows[accession] = {
            "form_type": form, "report_end": end, "filed_on": filed, "accepted_at_utc": sec.utc_timestamp(accepted),
            "filing_url": f"{sec.SEC_ARCHIVES}/{int(cik)}/{accession.replace('-', '')}/{primary}", "items": items,
        }
    return rows


def issuer_backlog(issuer, source, document, reviewed, cutoff, dismissed):
    cik, ticker = issuer[:2]
    observed = submissions(cik, document, cutoff)
    # Older filings sit in separate SEC history files, which the daily check does not capture.
    first_filed = min(row["filed_on"] for row in observed.values())
    first_period = min(row["report_end"] for row in reviewed.values())
    findings = []

    def add(finding, accession, row):
        findings.append({"ticker": ticker, "cik": cik, "finding": finding, "accession": accession,
                         "source_sha256": source["sha256"], "source_retrieved_at": source["retrieved_at"],
                         **{key: value for key, value in row.items() if key != "items"}})

    matched = 0
    for accession, expected in reviewed.items():
        if expected["filed_on"] <= first_filed:
            continue
        row = observed.get(accession)
        if row is None:
            add("reviewed_filing_missing", accession, expected)
        elif any(row[key] != value for key, value in expected.items()):
            add("reviewed_filing_changed", accession, row)
        else:
            matched += 1

    others = Counter()
    for accession, row in observed.items():
        later = date.fromisoformat(row["filed_on"]) > cutoff
        if row["form_type"] in sec.FORMS:
            if accession in reviewed:
                continue
            if later:
                add("later_filing", accession, row)
            elif row["report_end"] >= first_period:
                add("unreviewed_earlier_filing", accession, row)
        elif later:
            if RELATED_FORMS.fullmatch(row["form_type"]) or NON_RELIANCE in row["items"].split(","):
                decision = dismissed.get(accession)
                matches = decision and (decision["cik"], decision["form_type"], decision["filed_on"]) == (
                    cik, row["form_type"], row["filed_on"])
                add("dismissed_notice" if matches else "related_disclosure", accession, row)
            else:
                others[row["form_type"]] += 1

    verified = max(completed_day(source["retrieved_at"]), cutoff)
    for finding in findings:
        if finding["finding"] == "dismissed_notice":
            continue
        day = date.fromisoformat(finding["filed_on"])
        verified = min(verified, day - timedelta(days=1) if day > cutoff else cutoff)
    return findings, {
        "ticker": ticker, "retrieved_at": source["retrieved_at"], "source_sha256": source["sha256"],
        "verified_through": verified.isoformat(), "reviewed_filings_matched": matched,
        "reviewed_filings_before_feed": sum(row["filed_on"] <= first_filed for row in reviewed.values()),
        "findings": len(findings), "other_later_forms": dict(sorted(others.items())),
    }


def treasury_backlog(sources, archive, cutoff, baseline=None):
    curves = {}
    for source in sources:
        curves.update(refresh_dataset.treasury_csv_curves(payload(source, archive, "csv")))
    latest = max(curves)
    if cutoff not in curves:
        raise ValueError("Treasury evidence does not contain the published coverage date")
    later = sorted(day for day in curves if day > cutoff)
    weekdays = (cutoff + timedelta(days=offset) for offset in range(1, (latest - cutoff).days))
    result = {
        "latest_observation": latest.isoformat(), "new_observations": len(later),
        "weekdays_without_observation": [day.isoformat() for day in weekdays if day.weekday() < 5 and day not in curves],
        "published_observations_compared": None, "published_observations_changed": None,
    }
    if baseline is not None:
        years = {day.year for day in curves}
        published = {day: rates for day, rates in baseline.items() if day.year in years}
        result["published_observations_compared"] = len(published)
        result["published_observations_changed"] = sorted(
            {day.isoformat() for day, rates in published.items() if curves.get(day) != rates}
            | {day.isoformat() for day in curves if day <= cutoff and day not in published}
        )
    return result


def published_curves(manifest, archive, cutoff):
    curves = {}
    for source in json.loads(manifest.read_bytes()):
        if source["year"] >= cutoff.year:
            curves.update(treasury_history.treasury_curves(payload(source, archive, "xml")))
    return {day: rates for day, rates in curves.items() if day <= cutoff}


def filing_backlog(evidence, archive, sec_cutoff, added=(), exceptions=()):
    sources = {source["cik"]: source for source in evidence["sec"]}
    if len(sources) != len(evidence["sec"]) or sources.keys() != {issuer[0] for issuer in ISSUERS}:
        raise ValueError("Source-check evidence must cover each of the ten reviewed issuers once")
    reviewed, dismissed = reviewed_filings(added), dismissed_notices(exceptions)
    findings, issuers = [], []
    for issuer in ISSUERS:
        source = sources[issuer[0]]
        if (source["source_kind"], source["source_url"]) != ("sec_submissions", sec.endpoint(issuer[0], "sec_submissions")):
            raise ValueError("Unexpected SEC source in the evidence")
        found, summary = issuer_backlog(
            issuer, source, json.loads(payload(source, archive, "json")), reviewed[issuer[0]], sec_cutoff, dismissed,
        )
        findings += found
        issuers.append(summary)
    return findings, {
        "reviewed_version": evidence["reviewed_version"], "published_filing_cutoff": sec_cutoff.isoformat(),
        "issuers_checked": len(issuers), "verified_through": min(row["verified_through"] for row in issuers),
        "findings": dict(sorted(Counter(row["finding"] for row in findings).items())), "issuers": issuers,
    }


def backlog(evidence, archive, sec_cutoff, treasury_cutoff, baseline=None):
    findings, summary = filing_backlog(evidence, archive, sec_cutoff)
    return findings, {**summary, "treasury": {
        "published_through": treasury_cutoff.isoformat(),
        **treasury_backlog(evidence["treasury"], archive, treasury_cutoff, baseline),
    }}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path, help="Source-check manifest from the hosted job or latest-source-check.json")
    parser.add_argument("--archive", type=Path, default=ROOT / ".local/source-cache", help="Folder of archived sources")
    parser.add_argument("--filing-cutoff", type=date.fromisoformat, default=sec.CUTOFF)
    parser.add_argument("--treasury-cutoff", type=date.fromisoformat, default=treasury_history.WINDOW_END)
    parser.add_argument("--treasury-manifest", type=Path, help="Published Treasury manifest to compare for revised yields")
    parser.add_argument("--treasury-archive", type=Path, default=ROOT / ".local/source-cache",
                        help="Folder of archived sources for the published Treasury manifest")
    parser.add_argument("--csv", type=Path, help="Write every finding to this file")
    args = parser.parse_args()
    try:
        baseline = (published_curves(args.treasury_manifest, args.treasury_archive, args.treasury_cutoff)
                    if args.treasury_manifest else None)
        findings, summary = backlog(json.loads(args.evidence.read_bytes()), args.archive,
                                    args.filing_cutoff, args.treasury_cutoff, baseline)
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.exit(1, f"Coverage backlog: {error}\n")
    if args.csv:
        with args.csv.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(findings)
    print(json.dumps({**summary, "finding_details": findings}, indent=2))


if __name__ == "__main__":
    main()
