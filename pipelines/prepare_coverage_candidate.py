"""Build a private candidate that adds reviewed Treasury observations to the v0006 archive."""

import argparse
import csv
import io
import json
import subprocess
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from pipelines import coverage_backlog, debt_note_publication as debt, prepare_peer_candidate as preparation
from pipelines import publish_dataset as datasets, refresh_dataset

ROOT = datasets.ROOT
LOCAL = ROOT / ".local"
BASE_VERSION = "v0006"
BASE_SNAPSHOT_ID = "23f49f719df28a0c11c6570aed12bc060c28d8fd637734623325fa5f8cf9aef1"
READER = "ftf_phase2_reader"
BASE_CHECKS = ("treasury_history", "peer_expansion")
CHECKS = ("sec_statement_conflicts", "filing_revisions")
# The reviewed peer check pins the v0006 Treasury row total, including its 15 reviewed sample rows.
PEER_CHECK = ROOT / "database/tests/peer_expansion.sql"
PEER_TREASURY_ROWS = 5181
FILES = ("check.json", "treasury.csv", "review.json", "candidate.dump")
TABLES_SQL = """
SELECT string_agg(format('SELECT %L || to_jsonb(t)::text FROM %I.%I AS t',
                         schemaname || '.' || tablename || E'\\t', schemaname, tablename), ' UNION ALL ')
FROM pg_catalog.pg_tables WHERE schemaname IN ('raw', 'core', 'analytics', 'public')
"""


def review_evidence(evidence_path, sources, manifest, treasury_archive, details):
    evidence = json.loads(evidence_path.read_bytes())
    sec_cutoff = date.fromisoformat(details["sec_filing_cutoff"])
    published_end = date.fromisoformat(details["treasury_window"][1])
    published = coverage_backlog.published_curves(manifest, treasury_archive, published_end)
    findings, summary = coverage_backlog.backlog(evidence, sources, sec_cutoff, published_end, published)
    if evidence["reviewed_version"] != BASE_VERSION or findings:
        raise ValueError("The filing evidence needs review before coverage can be extended")
    if summary["treasury"]["published_observations_changed"]:
        raise ValueError("Published Treasury yields changed at the source and need review")
    captures = [source for source in evidence["treasury"] if source["year"] == published_end.year]
    if len(evidence["treasury"]) != 1 or len(captures) != 1:
        raise ValueError("Expected one Treasury capture for the published year")
    source = captures[0]
    content = coverage_backlog.payload(source, sources, "csv")
    last_day = min(coverage_backlog.completed_day(source["retrieved_at"]),
                   date.fromisoformat(summary["verified_through"]))
    rates = {day: values for day, values in sorted(refresh_dataset.treasury_csv_curves(content).items())
             if published_end < day <= last_day}
    if not rates:
        raise ValueError("The evidence has no Treasury observations to add")
    return source, content, rates, summary


def treasury_document(source, rates):
    return {
        "year": source["year"], "source_url": source["source_url"], "retrieved_at": source["retrieved_at"],
        "sha256": source["sha256"], "storage_key": source["storage_key"], "byte_count": source["byte_count"],
        "rates": [{"observation_date": day.isoformat(), "maturity_months": maturity,
                   "yield_percent": str(value)}
                  for day, values in rates.items() for maturity, value in values.items()],
    }


def load_treasury(tool, database, document):
    script = io.StringIO()
    script.write("BEGIN;\nCREATE TEMP TABLE treasury_input (document jsonb NOT NULL);\n")
    script.write("COPY treasury_input FROM STDIN WITH (FORMAT csv);\n")
    csv.writer(script, lineterminator="\n").writerow([json.dumps(document)])
    script.write("\\.\n")
    script.write((ROOT / "database/load_treasury_history.sql").read_text(encoding="utf-8"))
    datasets.run(preparation.psql(tool, database, "-q", "-o", "/dev/null"), input=script.getvalue(), text=True)


def contents(tool, database):
    tables = preparation.query(tool, database, TABLES_SQL).decode().strip()
    return Counter(preparation.query(tool, database, tables).decode().splitlines())


def schema(tool, database):
    dump = datasets.run(tool("pg_dump", "--schema-only", "--no-owner", "--no-privileges", database), capture_output=True)
    # Recent pg_dump releases print a random restriction token in each dump.
    return [line for line in dump.stdout.splitlines() if not line.startswith((b"\\restrict", b"\\unrestrict"))]


def verify_additions(before, after, rates):
    if before - after:
        raise ValueError("The candidate changed or removed published rows")
    added = Counter()
    for row, count in (after - before).items():
        added[row.split("\t", 1)[0]] += count
    if added != {"raw.source_payloads": 1, "raw.source_fetches": 1, "core.treasury_yield_observations": 3 * len(rates)}:
        raise ValueError("The candidate added rows outside the reviewed Treasury observations")


def verify_curves(tool, database, rates, published_end):
    # Check every day from the published end to the day after the new end, weekends and holidays included.
    first = json.loads(preparation.query(
        tool, database, f"SELECT to_jsonb(c) FROM analytics.treasury_curve(DATE '{published_end}') AS c"))
    known = {published_end: (first["two_year_percent"], first["five_year_percent"], first["ten_year_percent"])}
    known.update({day: tuple(map(float, (values[24], values[60], values[120]))) for day, values in rates.items()})
    last = max(rates) + timedelta(days=1)
    rows = preparation.query(tool, database, f"""
        SELECT to_jsonb(c) FROM generate_series(DATE '{published_end}', DATE '{last}', interval '1 day') AS day
        CROSS JOIN LATERAL analytics.treasury_curve(day::date) AS c ORDER BY day""").decode().splitlines()
    for row in map(json.loads, rows):
        day = date.fromisoformat(row["cutoff_date"])
        observed = max(item for item in known if item <= day)
        expected = (observed.isoformat(), "observed_on_cutoff" if day == observed else "carried_forward", *known[observed])
        if (row["observation_date"], row["status"], row["two_year_percent"], row["five_year_percent"],
                row["ten_year_percent"]) != expected:
            raise ValueError(f"The candidate returned an unexpected Treasury curve for {day}")
    return len(rows)


def extended_peer_check(added_rows):
    pinned = f"(SELECT count(*) FROM core.treasury_yield_observations) <> {PEER_TREASURY_ROWS}\n"
    script = PEER_CHECK.read_text(encoding="utf-8")
    if script.count(pinned) != 1:
        raise ValueError("The peer check no longer pins the published Treasury row total")
    return script.replace(pinned, pinned.replace(str(PEER_TREASURY_ROWS), str(PEER_TREASURY_ROWS + added_rows)))


def run_candidate_checks(tool, database, rates):
    preparation.run_checks(tool, database, CHECKS)
    datasets.run(preparation.psql(tool, database), input=extended_peer_check(3 * len(rates)), text=True,
                 stdout=subprocess.DEVNULL)


def verify_reader(tool, database, last_day):
    if preparation.query(tool, database, f"SELECT 1 FROM pg_roles WHERE rolname = '{READER}'").strip() != b"1":
        raise ValueError("Prepare the local API reader before building a candidate")
    datasets.run(preparation.psql(tool, database, "-q", "-c",
                                  "CREATE SCHEMA app_snapshot; CREATE TABLE app_snapshot.identity (snapshot_id text)"))
    datasets.run(preparation.psql(tool, database, "-q", "-o", "/dev/null", "-v", f"snapshot_database={database}",
                                  "-v", f"reader={READER}"),
                 input=(ROOT / "apps/api/reader_permissions.sql").read_text(encoding="utf-8"), text=True)
    writable = preparation.query(tool, database, f"""
        SELECT count(*) FROM pg_tables CROSS JOIN LATERAL (SELECT format('%I.%I', schemaname, tablename) AS name) AS t
        WHERE schemaname IN ('raw', 'core', 'analytics', 'public', 'app_snapshot')
          AND (has_any_column_privilege('{READER}', name, 'INSERT, UPDATE')
               OR has_table_privilege('{READER}', name, 'DELETE, TRUNCATE'))""")
    latest = preparation.query(tool, database, f"""
        SET ROLE {READER};
        SELECT observation_date FROM analytics.treasury_curve(DATE '{last_day}')""")
    if writable.strip() != b"0" or latest.strip().decode() != last_day.isoformat():
        raise ValueError("The API reader does not have read-only access to the candidate")


def build_database(tool, archive, stage, document, rates, base_counts, published_end):
    notes = json.loads((archive / debt.FILENAME).read_bytes())
    counts = base_counts | {
        "treasury_observation_dates": base_counts["treasury_observation_dates"] + len(rates),
        "treasury_yields": base_counts["treasury_yields"] + 3 * len(rates),
    }
    with preparation.candidate_database(tool) as database:
        preparation.restore(tool, archive / "snapshot.dump", database)
        preparation.verify_database(tool, database, notes, base_counts)
        preparation.run_checks(tool, database, BASE_CHECKS)
        before, structure = contents(tool, database), schema(tool, database)
        load_treasury(tool, database, document)
        after = contents(tool, database)
        verify_additions(before, after, rates)
        if schema(tool, database) != structure:
            raise ValueError("The candidate changed the published schema or calculations")
        verify_curves(tool, database, rates, published_end)
        run_candidate_checks(tool, database, rates)
        preparation.verify_database(tool, database, notes, counts)
        with (stage / "candidate.dump").open("wb") as handle:
            datasets.run(tool("pg_dump", "--format=custom", "--no-owner", "--no-privileges", database), stdout=handle)
    with preparation.candidate_database(tool) as database:
        preparation.restore(tool, stage / "candidate.dump", database)
        preparation.verify_database(tool, database, notes, counts)
        if contents(tool, database) != after or schema(tool, database) != structure:
            raise ValueError("The restored candidate differs from the one that was checked")
        run_candidate_checks(tool, database, rates)
        days = verify_curves(tool, database, rates, published_end)
        verify_reader(tool, database, max(rates))
    return counts, days


def verify_packet(path):
    packet = preparation.read_json(path / "candidate.json")
    evidence = packet["evidence"]
    if (evidence["format_version"] != 1 or packet["candidate_id"] != datasets.digest(evidence)
            or set(evidence["files"]) != set(FILES)):
        raise ValueError("Invalid coverage candidate manifest")
    for name, receipt in evidence["files"].items():
        if preparation.describe_file(path / name) != receipt:
            raise ValueError(f"Coverage candidate artifact checksum mismatch for {name}")
    return packet


def prepare(evidence_path, sources, catalog, output, *, treasury_archive=None, tool=datasets.tool_command):
    output = output.resolve()
    if (not output.is_relative_to(LOCAL.resolve()) or output == LOCAL.resolve()
            or output.is_relative_to(catalog.resolve())):
        raise ValueError("Choose an ignored project data folder outside the dataset catalog")
    archive, details = datasets.snapshot_details(catalog, BASE_SNAPSHOT_ID)
    source, content, rates, summary = review_evidence(
        evidence_path, sources, archive / "treasury.json", treasury_archive or LOCAL / "source-cache", details)
    window_start, published_end = map(date.fromisoformat, details["treasury_window"])
    inputs = {
        "base_version": BASE_VERSION, "base_snapshot_id": BASE_SNAPSHOT_ID,
        "check_sha256": datasets.file_digest(evidence_path), "treasury_source_sha256": source["sha256"],
        "methodology": {path.relative_to(ROOT).as_posix(): datasets.file_digest(path) for path in (
            Path(__file__), Path(coverage_backlog.__file__), ROOT / "database/load_treasury_history.sql",
            PEER_CHECK)},
    }
    if output.exists():
        packet = verify_packet(output)
        if packet["evidence"]["inputs"] != inputs:
            raise ValueError("This directory already holds a candidate for different inputs")
        return packet
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".coverage-build-") as working:
        stage = Path(working) / "packet"
        stage.mkdir(mode=0o700)
        (stage / "check.json").write_bytes(evidence_path.read_bytes())
        (stage / "treasury.csv").write_bytes(content)
        datasets.write_json(stage / "review.json", summary)
        counts, days = build_database(tool, archive, stage, treasury_document(source, rates), rates,
                                      details["row_counts"], published_end)
        evidence = {
            "format_version": 1, "inputs": inputs, "database_counts": counts,
            "proposed_filing_cutoff": summary["verified_through"],
            "proposed_treasury_window": [window_start.isoformat(), max(rates).isoformat()],
            "treasury_dates_added": len(rates), "curve_days_checked": days,
            "published_rows_unchanged": True, "fresh_restore_verified": True, "read_only_access_verified": True,
            "validation_checks": [*BASE_CHECKS, *CHECKS, "peer_expansion_extended"],
            "files": {name: preparation.describe_file(stage / name) for name in FILES},
        }
        packet = {"candidate_id": datasets.digest(evidence), "evidence": evidence}
        datasets.write_json(stage / "candidate.json", packet)
        stage.rename(output)
    return packet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path, help="Folder saved by infrastructure/review_backlog.sh")
    parser.add_argument("--datasets", type=Path, default=datasets.DATASETS)
    parser.add_argument("--pg-bin", type=Path, help="Native PostgreSQL tools with a local socket in PGHOST")
    args = parser.parse_args()
    try:
        tool = preparation.native_tools(args.pg_bin) if args.pg_bin else datasets.tool_command
        packet = prepare(args.evidence / "check.json", args.evidence / "sources", args.datasets,
                         args.evidence / "candidate", tool=tool)
    except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Coverage candidate: {error}\n")
    print(json.dumps(packet, indent=2))


if __name__ == "__main__":
    main()
