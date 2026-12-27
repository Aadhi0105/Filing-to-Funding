"""Build a private candidate that adds reviewed filings and Treasury observations to the active dataset."""

import argparse
import calendar
import io
import json
import subprocess
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, is_zipfile

from pipelines import backfill_sec as sec, coverage_backlog, debt_note_publication as debt
from pipelines import prepare_coverage_candidate as coverage, prepare_peer_candidate as preparation
from pipelines import publish_dataset as datasets, qualify_peers, qualify_sec, refresh_dataset, update_publication
from pipelines.load_pilot import archive_payload
from pipelines.sec_http import EdgarDownloadError, download_edgar, sec_contact

ROOT = datasets.ROOT
LOCAL = ROOT / ".local"
ARCHIVE = LOCAL / "source-cache"
STAGEABLE = {"later_filing", "unreviewed_earlier_filing"}
METHODOLOGY = ("pipelines/prepare_update_candidate.py", "pipelines/prepare_coverage_candidate.py",
               "pipelines/coverage_backlog.py", "pipelines/qualify_sec.py", "pipelines/qualify_peers.py",
               "database/backfill_sec.sql", "database/load_sec_statements.sql", "database/load_treasury_history.sql")
CURVES_SQL = """
SELECT DISTINCT ON (observation_date, maturity_months)
       jsonb_build_array(observation_date, maturity_months, yield_percent::text)
FROM core.treasury_yield_observations AS rate JOIN raw.source_fetches AS source ON source.fetch_id = rate.source_fetch_id
WHERE source.source_kind = 'treasury_daily_par_yields'
ORDER BY observation_date, maturity_months, source.retrieved_at DESC
"""


def fiscal_period(year_end, end):
    """Describe a fiscal period from its last day, for issuers whose year ends in the given month."""
    months = (end.month - year_end - 1) % 12 + 1
    if end.day != calendar.monthrange(end.year, end.month)[1] or months % 3:
        raise ValueError(f"{end} does not end a fiscal quarter")
    first_month = end.month - (months if months == 12 else 3) + 1
    starts_on = date(end.year - (first_month < 1), (first_month - 1) % 12 + 1, 1)
    return {"fiscal_year": end.year + (end.month > year_end), "fiscal_quarter": None if months == 12 else months // 3,
            "starts_on": starts_on.isoformat(), "ends_on": end.isoformat()}


def capture_filings(findings, folder):
    """Download the primary statement and Company Facts for each selected filing."""
    contact = sec_contact()
    statements, company_facts = [], {}
    for row in findings:
        base, member = row["filing_url"].rsplit("/", 1)
        url, suffix = f"{base}/{row['accession']}-xbrl.zip", "zip"
        try:
            content, retrieved_at = download_edgar(url, contact, qualify_sec.MAX_BYTES)
            if not is_zipfile(io.BytesIO(content)):
                raise ValueError(f"Expected an EDGAR ZIP for {row['accession']}")
        except EdgarDownloadError as error:
            if error.status not in {"404", "500", "502", "503", "504"}:
                raise
            url, suffix = row["filing_url"], "html"
            content, retrieved_at = download_edgar(url, contact, qualify_sec.MAX_BYTES)
        statements.append({"accession": row["accession"], "member": member, "source_kind": "sec_filing",
                           "source_url": url, "retrieved_at": retrieved_at, **archive_payload(content, suffix)})
        if row["cik"] not in company_facts:
            url = sec.endpoint(row["cik"], "sec_company_facts")
            content, retrieved_at = download_edgar(url, contact, sec.MAX_BYTES)
            company_facts[row["cik"]] = sec.capture(row["cik"], "sec_company_facts", url, retrieved_at, content)
    datasets.write_json(folder / "filings.json", {"statements": statements, "company_facts": list(company_facts.values())})


def qualify(issuer, row, source, document, supported_ends):
    """Read one filing with the issuer's reviewed statement rules, then compare every value with Company Facts."""
    cik, ticker, _, year_end, _ = issuer
    period = fiscal_period(year_end, date.fromisoformat(row["report_end"]))
    year_start = date(period["fiscal_year"], 1, 1) if year_end == 12 else date(period["fiscal_year"] - 1, year_end + 1, 1)
    if row["form_type"].removesuffix("/A") != ("10-Q" if period["fiscal_quarter"] else "10-K"):
        raise ValueError(f"Unexpected form for the fiscal period of {row['accession']}")
    filing = {**row, "ticker": ticker, "fiscal_year": str(period["fiscal_year"]),
              "fiscal_period": f"Q{period['fiscal_quarter']}" if period["fiscal_quarter"] else "FY",
              "fiscal_ytd_start": year_start.isoformat()}
    if issuer in sec.ISSUERS:
        facts = qualify_sec.qualify(filing, source, supported_ends)
    elif issuer in qualify_peers.ISSUERS:
        facts = qualify_peers.qualify(filing, source)
    else:
        raise ValueError(f"{ticker} has no automatic statement rules. Its filing needs reviewed samples first")
    reported = defaultdict(set)
    taxonomy = document["facts"]["us-gaap"]
    for tag in {fact["source_tag"] for fact in facts} & taxonomy.keys():
        for item in taxonomy[tag]["units"].get("USD", []):
            if item["accn"] == row["accession"]:
                reported[item.get("start"), item["end"], tag].add(Decimal(item["val"]))
    for fact in facts:
        value = Decimal(fact["value"]) * (-1 if fact["concept"] == "cash_capex_outflow" else 1)
        if reported[fact["period_start"], fact["period_end"], fact["source_tag"]] != {value}:
            raise ValueError(f"Company Facts mismatch for {row['accession']} {fact['source_tag']}")
    if qualify_sec.conflicting_concepts(facts):
        raise ValueError(f"Conflicting statement values in {row['accession']}")
    if not facts and not row["form_type"].endswith("/A"):
        raise ValueError(f"No qualified statement values in {row['accession']}")
    return period, facts


def stage_filings(findings, evidence, folder, reviewed):
    """Return the evidence record and the loader input for the filings the operator supplied."""
    supplied = json.loads((folder / "filings.json").read_bytes())
    statements = {source["accession"]: source for source in supplied["statements"]}
    company_facts = {source["cik"]: source for source in supplied["company_facts"]}
    selected = {row["accession"]: row for row in findings if row["finding"] in STAGEABLE}
    if len(statements) != len(supplied["statements"]) or not statements.keys() <= selected.keys():
        raise ValueError("A supplied filing is not waiting for review")
    staged = sorted((selected[accession] for accession in statements), key=lambda row: (row["filed_on"], row["accession"]))
    if company_facts.keys() != {row["cik"] for row in staged} or len(company_facts) != len(supplied["company_facts"]):
        raise ValueError("Supply one Company Facts capture for each issuer with a new filing")
    issuers = {issuer[0]: issuer for issuer in coverage_backlog.ISSUERS}
    submissions = {source["cik"]: source for source in evidence["sec"]}
    documents = {cik: sec.read_archive(source) for cik, source in company_facts.items()}
    batch, records = {}, []
    for row in staged:
        cik, ticker, name, *_ = issuer = issuers[row["cik"]]
        if not row["accepted_at_utc"]:
            raise ValueError(f"The acceptance time of {row['accession']} is unknown")
        ends = {date.fromisoformat(item["report_end"]) for item in (*reviewed[cik].values(), *staged) if item.get("cik", cik) == cik}
        source = statements[row["accession"]]
        period, facts = qualify(issuer, row, source, documents[cik], ends)
        company = batch.setdefault(cik, {"cik": cik, "ticker": ticker, "legal_name": name, "facts": [], "filings": [],
                                         "sources": [submissions[cik], company_facts[cik]]})
        company["filings"].append({
            **period, "accession": row["accession"], "form_type": row["form_type"], "filed_on": row["filed_on"],
            "accepted_at": row["accepted_at_utc"], "filing_url": row["filing_url"],
            "metadata_source_url": submissions[cik]["source_url"],
        })
        records.append((row, source, facts))
    for cik, company in batch.items():
        tags = qualify_peers.COMPANY_FACT_TAGS if issuers[cik] in qualify_peers.ISSUERS else sec.TAGS
        company["facts"] = list(sec.financial_facts(
            documents[cik], {filing["accession"]: filing for filing in company["filings"]},
            min(item["report_end"] for item in reviewed[cik].values()), tags=tags,
        ))
    return {
        "filings": staged, "submissions": [submissions[cik] for cik in batch], "statements": list(statements.values()),
        "company_facts": supplied["company_facts"],
        "facts": [fact for _, _, facts in records for fact in facts],
    }, list(batch.values()), records


def review_treasury(evidence, archive, published, published_end):
    """Decide the Treasury part on its own. A problem holds the published rates and leaves filings unaffected."""
    try:
        summary = coverage_backlog.treasury_backlog(evidence["treasury"], archive, published_end, published)
        if summary["published_observations_changed"]:
            raise ValueError("Published Treasury yields changed at the source and need review")
        added = []
        for source in evidence["treasury"]:
            content = coverage_backlog.payload(source, archive, "csv")
            last_day = coverage_backlog.completed_day(source["retrieved_at"])
            rates = {day: values for day, values in sorted(refresh_dataset.treasury_csv_curves(content).items())
                     if published_end < day <= last_day}
            if rates:
                added.append((source, content, rates))
    except (KeyError, TypeError, ValueError, OSError) as error:
        return [], {"status": "held", "reason": str(error)}
    return added, {**summary, "status": "extended" if added else "unchanged"}


def published_curves(tool, database):
    curves = defaultdict(dict)
    for line in preparation.query(tool, database, CURVES_SQL).decode().splitlines():
        day, maturity, value = json.loads(line)
        curves[date.fromisoformat(day)][maturity] = Decimal(value)
    return dict(curves)


def selected_values(tool, database, day):
    """Return every value the application would select by this date, for every reported context."""
    cutoff = f"DATE '{day}'" if day else "NULL"
    rows = preparation.query(tool, database, f"""
        SELECT jsonb_build_array(context.cik, value.concept, context.period_start, context.period_end,
                                 context.reporting_basis, context.scope_key, value.value::text, value.status,
                                 value.source_accessions)
        FROM (SELECT DISTINCT filing.cik, fact.period_start, fact.period_end, fact.reporting_basis, fact.scope_key
              FROM core.reported_facts AS fact JOIN core.filings AS filing USING (accession)
              WHERE fact.taxonomy IN ('filing-line', 'filing-statement-v1')) AS context
        CROSS JOIN LATERAL analytics.pilot_facts(context.cik, context.period_start, context.period_end,
            context.reporting_basis, context.scope_key, {cutoff}) AS value""").decode().splitlines()
    return {tuple(row[:6]): tuple(map(str, row[6:])) for row in map(json.loads, rows)}


def compare_values(before, after, filings, facts):
    """Allow a change only where a new filing reports that exact context, and only from its filing date."""
    owner = {filing["accession"]: filing for filing in filings}
    changes = {}
    for day in before:
        supported = {
            (owner[fact["accession"]]["cik"], fact["concept"], fact["period_start"], fact["period_end"],
             fact["reporting_basis"], fact["scope_key"])
            for fact in facts if day is None or owner[fact["accession"]]["filed_on"] <= day
        }
        for context in before[day].keys() | after[day].keys():
            old, new = before[day].get(context), after[day].get(context)
            if old == new:
                continue
            if context not in supported:
                raise ValueError(f"The candidate changed an unsupported value for {context[0]} {context[1]} by {day}")
            if old and old[0] != new[0]:
                changes[context] = (old[0], new[0])
    names = ("cik", "concept", "period_start", "period_end", "reporting_basis", "scope_key")
    return [{**dict(zip(names, context)), "before": old, "after": new}
            for context, (old, new) in sorted(changes.items(), key=lambda item: list(map(str, item[0])))]


def verify_additions(before, after, filings, rates, fetches):
    if before - after:
        raise ValueError("The candidate changed or removed published rows")
    added = defaultdict(list)
    for row, count in (after - before).items():
        table, content = row.split("\t", 1)
        added[table] += [json.loads(content)] * count
    accessions = {filing["accession"] for filing in filings}
    limits = {"raw.source_payloads": fetches, "raw.source_fetches": fetches, "core.reporting_periods": len(filings),
              "core.filings": len(filings), "core.reported_facts": None, "core.treasury_yield_observations": 3 * len(rates)}
    if (added.keys() - limits.keys() or any(limit is not None and len(added[table]) > limit for table, limit in limits.items())
            or {row["accession"] for row in added["core.filings"]} != accessions
            or len(added["raw.source_fetches"]) != fetches or len(added["core.treasury_yield_observations"]) != 3 * len(rates)
            or any(row["accession"] not in accessions for row in added["core.reported_facts"])):
        raise ValueError("The candidate added rows outside the reviewed evidence")


def run_checks(tool, database, checks, updates):
    for name in checks:
        datasets.run(preparation.psql(tool, database, "-q"), input=update_publication.check_script(name, updates),
                     text=True, stdout=subprocess.DEVNULL)


def verify_database(tool, database, archive, counts):
    if json.loads(preparation.query(tool, database, datasets.COUNTS_SQL)) != counts:
        raise ValueError("Database counts do not match the reviewed evidence")
    if (archive / debt.FILENAME).exists():
        debt.verify_database(preparation.read_json(archive / debt.FILENAME), preparation.query(tool, database, debt.READ_SQL))


def missing_inputs(row, facts, reviewed_concepts):
    concepts = {fact["concept"] for fact in facts if fact["period_end"] == row["report_end"]}
    return sorted(reviewed_concepts - concepts) if not row["form_type"].endswith("/A") else []


def limits(staged, cutoff, changes, gaps, treasury):
    result = {}
    if treasury["status"] == "held":
        result["treasury_held"] = f"Treasury rates stay at the published date. {treasury['reason']}"
    for row, facts in staged:
        if date.fromisoformat(row["filed_on"]) <= cutoff:
            result[f"late_{row['accession']}"] = (
                f"{row['ticker']} {row['form_type']} filed {row['filed_on']} is on or before the published cutoff of {cutoff}. "
                "Earlier releases do not contain it.")
        if not facts:
            result[f"no_values_{row['accession']}"] = f"{row['ticker']} {row['form_type']} adds no qualified values."
        if row["accession"] in gaps:
            result[f"missing_{row['accession']}"] = (
                f"{row['ticker']} {row['form_type']} has no qualified {', '.join(gaps[row['accession']])}.")
    if changes:
        result["changed_values"] = f"{len(changes)} published values change from the new filing date. Compare them in review.json."
    return result


def prepare(evidence_path, sources, catalog, output, *, filings=None, exceptions=(), tool=datasets.tool_command):
    output = output.resolve()
    if (not output.is_relative_to(LOCAL.resolve()) or output == LOCAL.resolve()
            or output.is_relative_to(catalog.resolve())):
        raise ValueError("Choose an ignored project data folder outside the dataset catalog")
    records = datasets.read_catalog(catalog)
    base = datasets.catalog_entry(records)
    archive, details = datasets.snapshot_details(catalog, base["snapshot_id"])
    evidence = json.loads(evidence_path.read_bytes())
    if evidence["reviewed_version"] != records["versions"][-1]["version"]:
        raise ValueError("The source check was made for a different release")
    cutoff, published_end = (date.fromisoformat(value) for value in (details["sec_filing_cutoff"], details["treasury_window"][1]))
    earlier = base.get("added_filings", [])
    findings, _ = coverage_backlog.filing_backlog(evidence, sources, cutoff, earlier, exceptions)
    staged, batch, qualified = (stage_filings(findings, evidence, filings, coverage_backlog.reviewed_filings(earlier))
                                if filings else ({"filings": []}, [], []))
    added = update_publication.added_filings([{"artifacts": {"filings.json": json.dumps(staged)}}])
    findings, summary = coverage_backlog.filing_backlog(evidence, sources, cutoff, [*earlier, *added], exceptions)
    if any(row["finding"] not in ("later_filing", "related_disclosure", "dismissed_notice") for row in findings):
        raise ValueError("The filing evidence needs review before coverage can be extended")
    verified = date.fromisoformat(summary["verified_through"])
    if any(date.fromisoformat(row["filed_on"]) > verified for row in staged["filings"]):
        raise ValueError("An earlier filing is still waiting for review")
    inputs = {
        "base_version": base["version"], "base_snapshot_id": base["snapshot_id"],
        "check_sha256": datasets.file_digest(evidence_path),
        "filings_sha256": datasets.digest(staged), "exceptions_sha256": datasets.digest(list(exceptions)),
        "methodology": {name: datasets.file_digest(ROOT / name) for name in METHODOLOGY},
    }
    if output.exists():
        packet = coverage_packet(output)
        if packet["evidence"]["inputs"] != inputs:
            raise ValueError("This directory already holds a candidate for different inputs")
        return packet
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".update-build-") as working:
        stage = Path(working) / "packet"
        stage.mkdir(mode=0o700)
        (stage / "check.json").write_bytes(evidence_path.read_bytes())
        if staged["filings"]:
            datasets.write_json(stage / "filings.json", staged)
        packet = build(tool, archive, stage, details, {
            "evidence": evidence, "sources": sources, "staged": staged, "batch": batch, "records": qualified,
            "summary": summary, "findings": findings, "cutoff": cutoff, "verified": verified,
            "published_end": published_end, "inputs": inputs,
        })
        stage.rename(output)
    return packet


def build(tool, archive, stage, details, work):
    staged, verified = work["staged"], work["verified"]
    updates = (json.loads((archive / update_publication.FILENAME).read_bytes())["updates"]
               if update_publication.KIND in details["input_hashes"] else [])
    pinned = [name for name in details["validation_checks"] if name in update_publication.PINNED_CHECKS]
    if "peer_expansion" in details["input_hashes"]:
        # The hosted recovery job repeats these for the ten-company release.
        pinned = list(dict.fromkeys([*pinned, "treasury_history", "fiscal_period_metrics"]))
    facts = staged.get("facts", [])
    days = [None, *sorted({(date.fromisoformat(row["filed_on"]) - timedelta(days=offset)).isoformat()
                           for row in staged["filings"] for offset in (0, 1)})]
    with preparation.candidate_database(tool) as database:
        preparation.restore(tool, archive / "snapshot.dump", database)
        verify_database(tool, database, archive, details["row_counts"])
        additions, treasury = review_treasury(work["evidence"], work["sources"], published_curves(tool, database), work["published_end"])
        rates = {day: values for _, _, found in additions for day, values in found.items()}
        if not staged["filings"] and not rates:
            raise ValueError(f"There is no new data to publish. Treasury is {treasury['status']}")
        for source, content, _ in additions:
            (stage / f"treasury-{source['year']}.csv").write_bytes(content)
        before, structure = coverage.contents(tool, database), coverage.schema(tool, database)
        values = {day: selected_values(tool, database, day) for day in days}
        concepts = defaultdict(set)
        for cik, concept, *_ in values[None]:
            concepts[cik].add(concept)
        command = preparation.psql(tool, database, "-q", "-o", "/dev/null")
        if staged["filings"]:
            sec.load_batch(work["batch"], database, psql=command)
            qualify_sec.load(work["records"], database, psql=command)
        for source, _, found in additions:
            coverage.load_treasury(tool, database, coverage.treasury_document(source, found))
        after = coverage.contents(tool, database)
        fetches = len(additions) + sum(len(staged.get(key, [])) for key in ("submissions", "statements", "company_facts"))
        verify_additions(before, after, staged["filings"], rates, fetches)
        if coverage.schema(tool, database) != structure:
            raise ValueError("The candidate changed the published schema or calculations")
        changes = compare_values(values, {day: selected_values(tool, database, day) for day in days}, staged["filings"], facts)
        counts = details["row_counts"] | {
            "filings": details["row_counts"]["filings"] + len(staged["filings"]),
            "qualified_statement_observations": details["row_counts"]["qualified_statement_observations"] + len(facts),
            "treasury_observation_dates": details["row_counts"]["treasury_observation_dates"] + len(rates),
            "treasury_yields": details["row_counts"]["treasury_yields"] + 3 * len(rates),
        }
        verify_database(tool, database, archive, counts)
        with (stage / "candidate.dump").open("wb") as handle:
            datasets.run(tool("pg_dump", "--format=custom", "--no-owner", "--no-privileges", database), stdout=handle)
    gaps = {row["accession"]: missing for row, _, found in work["records"]
            if (missing := missing_inputs(row, found, concepts[row["cik"]]))}
    datasets.write_json(stage / "review.json", {
        "filings": work["summary"], "still_waiting": work["findings"], "treasury": treasury, "value_changes": changes,
        "dismissed": [row["accession"] for row in work["findings"] if row["finding"] == "dismissed_notice"],
    })
    names = sorted(path.name for path in stage.iterdir())
    update = {"candidate": {"evidence": {"files": names}},
              "artifacts": {name: (stage / name).read_text(encoding="utf-8") for name in names if name != "candidate.dump"}}
    window_end = max(rates, default=work["published_end"])
    with preparation.candidate_database(tool) as database:
        preparation.restore(tool, stage / "candidate.dump", database)
        verify_database(tool, database, archive, counts)
        if coverage.contents(tool, database) != after or coverage.schema(tool, database) != structure:
            raise ValueError("The restored candidate differs from the one that was checked")
        run_checks(tool, database, ["sec_statement_conflicts", *pinned], [*updates, update])
        checked = coverage.verify_curves(tool, database, rates, work["published_end"]) if rates else 0
        if coverage.contents(tool, database) != after:
            raise ValueError("A check left changes in the candidate")
        coverage.verify_reader(tool, database, window_end)
    evidence = {
        "format_version": 1, "inputs": work["inputs"], "database_counts": counts,
        "proposed_filing_cutoff": verified.isoformat(),
        "proposed_treasury_window": [details["treasury_window"][0], window_end.isoformat()],
        "filings_added": len(staged["filings"]), "value_changes": len(changes),
        "treasury_status": treasury["status"], "treasury_dates_added": len(rates), "curve_days_checked": checked,
        "published_rows_unchanged": True, "fresh_restore_verified": True, "read_only_access_verified": True,
        "validation_checks": ["sec_statement_conflicts", *pinned],
        "limits": limits([(row, found) for row, _, found in work["records"]], work["cutoff"], changes, gaps, treasury),
        "files": {name: preparation.describe_file(stage / name) for name in names},
    }
    packet = {"candidate_id": datasets.digest(evidence), "evidence": evidence}
    datasets.write_json(stage / "candidate.json", packet)
    return packet


def coverage_packet(path):
    """Check a candidate folder made here or by the first Treasury builder."""
    packet = preparation.read_json(path / "candidate.json")
    evidence = packet["evidence"]
    if evidence["format_version"] != 1 or packet["candidate_id"] != datasets.digest(evidence):
        raise ValueError("Invalid update candidate manifest")
    update_publication.check_files(evidence["files"])
    for name, receipt in evidence["files"].items():
        if preparation.describe_file(path / name) != receipt:
            raise ValueError(f"Update candidate artifact checksum mismatch for {name}")
    return packet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("capture", "build"))
    parser.add_argument("evidence", type=Path, help="Folder saved by infrastructure/review_backlog.sh")
    parser.add_argument("--accession", action="append", default=[], help="A waiting filing to capture")
    parser.add_argument("--with-filings", action="store_true", help="Add the filings captured in the evidence folder")
    parser.add_argument("--exceptions", type=Path, help="Reviewed notice decisions, as a JSON list")
    parser.add_argument("--datasets", type=Path, default=datasets.DATASETS)
    parser.add_argument("--pg-bin", type=Path, help="Native PostgreSQL tools with a local socket in PGHOST")
    args = parser.parse_args()
    try:
        exceptions = preparation.read_json(args.exceptions) if args.exceptions else []
        if args.action == "capture":
            base = datasets.catalog_entry(datasets.read_catalog(args.datasets))
            found, _ = coverage_backlog.filing_backlog(
                preparation.read_json(args.evidence / "check.json"), args.evidence / "sources",
                date.fromisoformat(base["sec_filing_cutoff"]), base.get("added_filings", []), exceptions)
            selected = [row for row in found if row["accession"] in args.accession and row["finding"] in STAGEABLE]
            if not selected or len(selected) != len(set(args.accession)):
                raise ValueError("Name filings that are waiting for review")
            capture_filings(selected, args.evidence)
            print(json.dumps(selected, indent=2))
            return
        tool = preparation.native_tools(args.pg_bin) if args.pg_bin else datasets.tool_command
        packet = prepare(args.evidence / "check.json", args.evidence / "sources", args.datasets, args.evidence / "update",
                         filings=args.evidence if args.with_filings else None, exceptions=exceptions, tool=tool)
    except (KeyError, TypeError, ValueError, OSError, BadZipFile, ET.ParseError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Update candidate: {error}\n")
    print(json.dumps(packet, indent=2))


if __name__ == "__main__":
    main()
