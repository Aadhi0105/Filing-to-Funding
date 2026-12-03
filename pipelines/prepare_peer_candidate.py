"""Build and review a local peer candidate from a frozen dataset and SEC archives."""

import argparse
import csv
import io
import json
import os
import subprocess
import sys
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from pipelines import debt_note_publication as debt
from pipelines import publish_dataset as datasets
from pipelines import qualify_peers as peers

ROOT = datasets.ROOT
LOCAL = ROOT / ".local"
BASE_VERSION = "v0005"
BASE_SNAPSHOT_ID = "7322cf4e6fcfabbe67de678587a16d7c06ed5eb366f9df7ecfd540ce76515894"
BASE_COUNTS = {"issuers": 6, "filings": 160, "qualified_statement_observations": 1133,
               "treasury_observation_dates": 1722, "treasury_yields": 5166}
COUNTS = BASE_COUNTS | {"issuers": 10, "filings": 268, "qualified_statement_observations": 2192}
CHECKS = ("sec_statement_conflicts", "peer_expansion", "filing_revisions")
FILES = ("sec.json", "statements.jsonl", "coverage.csv", "qualified-facts.jsonl", "review.md", "candidate.dump")
LIMITS = {
    "flowserve_cash": "Flowserve quarterly cash and cash-dependent ratios are unavailable.",
    "reporting_basis": "Use compatible reporting bases for standalone and trailing figures. "
                       "Review acquisitions, divestitures and later comparatives separately.",
    "debt_scope": "The new peers have reported debt inputs. Borrowing-only ratios, "
                  "maturities and revolver coverage need separate review.",
}


def read_json(path):
    return json.loads(path.read_bytes())


def describe_file(path):
    return {"sha256": datasets.file_digest(path), "bytes": path.stat().st_size}


def inputs(captures, base_catalog):
    record = datasets.catalog_entry(datasets.read_catalog(base_catalog), BASE_VERSION)
    archive, base = datasets.snapshot_details(base_catalog, record["snapshot_id"])
    if (base["snapshot_id"] != BASE_SNAPSHOT_ID
            or base["sec_filing_cutoff"] != peers.backfill.CUTOFF.isoformat()
            or base["row_counts"] != BASE_COUNTS or "debt_notes" not in base["input_hashes"]):
        raise ValueError("Expected the six-company v0005 archive with reviewed debt evidence")
    files = datasets.methodology()
    for path in (Path(__file__), Path(peers.__file__), peers.INVENTORY):
        files[path.relative_to(ROOT).as_posix()] = datasets.file_digest(path)
    source_hashes = {name: describe_file(captures / name) for name in FILES[:2]}
    return archive, {
        "base_version": BASE_VERSION,
        "base_snapshot_id": base["snapshot_id"],
        "filing_cutoff_new_york": base["sec_filing_cutoff"],
        "methodology_sha256": datasets.digest(files),
        "inventory_sha256": files[peers.INVENTORY.relative_to(ROOT).as_posix()],
        "captures": source_hashes,
    }


@contextmanager
def candidate_database(tool):
    database = "ftf_g83_" + uuid4().hex
    datasets.run(tool("createdb", "--template=template0", database))
    try:
        yield database
    finally:
        datasets.run(tool("dropdb", "--if-exists", database))


def psql(tool, database, *arguments):
    return tool("psql", "-X", "-v", "ON_ERROR_STOP=1", "-d", database, *arguments)


def query(tool, database, sql):
    return datasets.run(psql(tool, database, "-Atq", "-c", sql), capture_output=True).stdout


def verify_database(tool, database, notes, expected_counts):
    if json.loads(query(tool, database, datasets.COUNTS_SQL)) != expected_counts:
        raise ValueError("Database counts do not match the frozen peer review")
    debt.verify_database(notes, query(tool, database, debt.READ_SQL))


def restore(tool, archive, database):
    with archive.open("rb") as handle:
        datasets.run(tool("pg_restore", "--no-owner", "--no-privileges", "--single-transaction",
                          "--exit-on-error", "-d", database), stdin=handle)


def run_checks(tool, database, checks):
    for name in checks:
        with (ROOT / f"database/tests/{name}.sql").open("rb") as script:
            datasets.run(psql(tool, database), stdin=script, stdout=subprocess.DEVNULL)


def build_database(tool, archive, stage, batch, records):
    notes = read_json(archive / debt.FILENAME)
    dump = stage / "candidate.dump"
    with candidate_database(tool) as database:
        restore(tool, archive / "snapshot.dump", database)
        verify_database(tool, database, notes, BASE_COUNTS)
        command = psql(tool, database, "-q", "-o", "/dev/null")
        peers.backfill.load_batch(batch, database, psql=command)
        peers.statements.load(records, database, psql=command)
        run_checks(tool, database, CHECKS)
        verify_database(tool, database, notes, COUNTS)
        with dump.open("wb") as handle:
            datasets.run(tool("pg_dump", "--format=custom", "--no-owner", "--no-privileges", database),
                         stdout=handle)
    with candidate_database(tool) as database:
        restore(tool, dump, database)
        verify_database(tool, database, notes, COUNTS)
        run_checks(tool, database, ("peer_expansion", "sec_statement_conflicts"))


def coverage_by_peer(stage, records):
    totals = defaultdict(lambda: {"filings": 0, "qualified_facts": 0, "cash_filings": 0})
    stream = io.StringIO()
    peers.report(records, stream)
    (stage / "coverage.csv").write_text(stream.getvalue(), encoding="utf-8")
    with (stage / "qualified-facts.jsonl").open("wb") as handle:
        for filing, source, facts in records:
            handle.write(datasets.canonical({"filing": filing, "source": source, "facts": facts}) + b"\n")
    stream.seek(0)
    for row in csv.DictReader(stream):
        counts = totals[row["ticker"]]
        counts["filings"] += 1
        counts["cash_filings"] += bool(row["cash_and_equivalents"])
    for row, _, facts in records:
        totals[row["ticker"]]["qualified_facts"] += len(facts)
    return dict(totals)


def write_review_summary(path, summary, source):
    lines = [
        "# Ten-company candidate review", "",
        f"Base dataset `{source['base_version']}`. Filing cutoff {source['filing_cutoff_new_york']} (New York).", "",
        "| Peer | Original filings | Qualified facts | Filings with qualified cash |",
        "| --- | ---: | ---: | ---: |",
    ]
    for ticker, counts in sorted(summary.items()):
        lines.append(f"| {ticker} | {counts['filings']} | {counts['qualified_facts']} | {counts['cash_filings']} |")
    lines += ["", "The build and independent restore passed the database checks.", "", "## Review limits", ""]
    lines += [f"- {description}" for description in LIMITS.values()]
    lines += ["", "Use the coverage report and exact filing evidence in this packet to record a decision.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def verify_packet(path):
    packet = read_json(path / "candidate.json")
    evidence = packet["evidence"]
    if (evidence["format_version"] != 1 or packet["candidate_id"] != datasets.digest(evidence)
            or set(evidence["files"]) != set(FILES)):
        raise ValueError("Invalid peer candidate manifest")
    for name, receipt in evidence["files"].items():
        if describe_file(path / name) != receipt:
            raise ValueError(f"Peer candidate artifact checksum mismatch for {name}")
    return packet


def prepare(captures, base_catalog, output, *, tool=datasets.tool_command):
    output = output.resolve()
    if (not output.is_relative_to(LOCAL.resolve())
            or output == LOCAL.resolve()
            or output.is_relative_to(captures.resolve())
            or output.is_relative_to(datasets.DATASETS.resolve())
            or output.is_relative_to(base_catalog.resolve())):
        raise ValueError("Choose an ignored project data folder outside the capture and dataset catalogs")
    archive, source = inputs(captures, base_catalog)
    if output.exists():
        packet = verify_packet(output)
        if packet["evidence"]["inputs"] != source:
            raise ValueError("This directory already holds a candidate for different inputs")
        return packet

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".peer-build-") as working:
        stage = Path(working) / "packet"
        stage.mkdir(mode=0o700)
        for name, receipt in source["captures"].items():
            (stage / name).write_bytes((captures / name).read_bytes())
            if describe_file(stage / name) != receipt:
                raise ValueError(f"Capture changed while preparing {name}")
        batch, records = peers.reconcile(stage)
        if describe_file(peers.INVENTORY)["sha256"] != source["inventory_sha256"]:
            raise ValueError("Peer filing inventory changed during preparation")
        summary = coverage_by_peer(stage, records)
        build_database(tool, archive, stage, batch, records)
        write_review_summary(stage / "review.md", summary, source)
        evidence = {"format_version": 1, "inputs": source, "coverage": summary,
                    "database_counts": COUNTS, "validation_checks": list(CHECKS),
                    "fresh_restore_verified": True, "limits": LIMITS,
                    "files": {name: describe_file(stage / name) for name in FILES}}
        packet = {"candidate_id": datasets.digest(evidence), "evidence": evidence}
        datasets.write_json(stage / "candidate.json", packet)
        # A competing run may finish first. Keep the packet it placed here.
        try:
            stage.rename(output)
        except OSError:
            if not output.is_dir():
                raise
            concurrent = verify_packet(output)
            if concurrent["evidence"]["inputs"] != source:
                raise ValueError("This directory already holds a candidate for different inputs") from None
            return concurrent
    return packet


def review_template(packet):
    evidence = packet["evidence"]
    return {"candidate_id": packet["candidate_id"], "reviewer": "",
            "issuer_decisions": {ticker: {"decision": "pending", "notes": ""} for ticker in evidence["coverage"]},
            "accepted_limits": []}


def review(packet, decision):
    template = review_template(packet)
    if (not isinstance(decision, dict) or set(decision) != set(template)
            or decision["candidate_id"] != packet["candidate_id"]):
        raise ValueError("Review must identify this exact candidate packet")
    issuers = decision["issuer_decisions"]
    if not isinstance(issuers, dict) or set(issuers) != set(template["issuer_decisions"]):
        raise ValueError("Record a decision for every candidate issuer")
    reviewer = decision["reviewer"]
    limits = decision["accepted_limits"]
    required_limits = set(packet["evidence"]["limits"])
    if (not isinstance(reviewer, str) or not isinstance(limits, list)
            or any(not isinstance(limit, str) for limit in limits) or len(set(limits)) != len(limits)
            or not set(limits) <= required_limits):
        raise ValueError("Invalid reviewer or accepted limits")
    statuses = set()
    for issuer in issuers.values():
        if (not isinstance(issuer, dict) or set(issuer) != {"decision", "notes"}
                or issuer["decision"] not in ("approve", "hold", "pending") or not isinstance(issuer["notes"], str)):
            raise ValueError("Each issuer needs an approve, hold or pending decision and notes")
        if issuer["decision"] != "pending" and (not reviewer.strip() or not issuer["notes"].strip()):
            raise ValueError("Completed decisions require a reviewer and notes")
        statuses.add(issuer["decision"])
    if "hold" in statuses:
        return "held"
    if "pending" in statuses:
        return "awaiting_review"
    if set(limits) != required_limits:
        raise ValueError("Approve the documented limits before this candidate can proceed to G8.4")
    return "approved_for_release_review"


def native_tools(programs):
    socket = os.environ.get("PGHOST", "")
    if (not Path(socket).is_absolute() or not Path(socket).is_dir()
            or {"PGHOSTADDR", "PGSERVICE"} & os.environ.keys()):
        raise ValueError("Use a local PostgreSQL socket directory in PGHOST for native verification")
    return lambda command, *args: [str(programs.resolve() / command), *args]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    build = actions.add_parser("prepare", help="Reconcile and test a local candidate packet")
    build.add_argument("--captures", type=Path, required=True)
    build.add_argument("--output", type=Path, required=True)
    build.add_argument("--base-datasets", type=Path, default=datasets.DATASETS)
    build.add_argument("--pg-bin", type=Path, help="Native PostgreSQL tools with a local socket in PGHOST")
    check = actions.add_parser("review", help="Verify the packet and check a review decision")
    check.add_argument("candidate", type=Path)
    choice = check.add_mutually_exclusive_group()
    choice.add_argument("--template", action="store_true")
    choice.add_argument("--decision", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            tool = native_tools(args.pg_bin) if args.pg_bin else datasets.tool_command
            packet = prepare(args.captures, args.base_datasets, args.output, tool=tool)
            result = {"candidate_id": packet["candidate_id"], "packet": str(args.output.resolve())}
        else:
            packet = verify_packet(args.candidate)
            if args.template:
                result = review_template(packet)
            else:
                decision = read_json(args.decision) if args.decision else review_template(packet)
                result = {"candidate_id": packet["candidate_id"], "status": review(packet, decision)}
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Peer candidate: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
