"""Build, validate, publish, and restore local Filing-to-Funding datasets."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from uuid import uuid4

from pipelines import debt_note_publication as debt, debt_note_qualification, expand_cohort, update_publication
from pipelines.backfill_sec import CUTOFF, HISTORY_KIND, MANIFEST as SEC_MANIFEST
from pipelines.load_pilot import ROOT, compose_psql
from pipelines.qualify_sec import MANIFEST as STATEMENT_MANIFEST
from pipelines.treasury_history import MANIFEST as TREASURY_MANIFEST, WINDOW_END, WINDOW_START

DATASETS = ROOT / ".local/datasets"
FORMAT_VERSION = 1
CHECKS = (
    "sec_statement_conflicts",
    "pilot_storage", "pilot_ingestion", "pilot_analytics", "sec_backfill",
    "historical_cash_flow", "financial_ratios", "treasury_history",
    "filing_revisions", "fiscal_period_metrics",
)
IMPORTS = {
    "sec": ("pipelines.backfill_sec", "sec.json"),
    "statements": ("pipelines.qualify_sec", "statements.jsonl"),
    "treasury": ("pipelines.treasury_history", "treasury.json"),
}
COHORT_FILENAME = "cohort.json"
PEER_FILENAME = "peer-candidate.json"
PEER_CHECKS = ("sec_statement_conflicts", "peer_expansion", "filing_revisions", debt.CHECK)
COHORT_CHECKS = ("sec_statement_conflicts", "cohort_expansion")
COUNTS_SQL = """
SELECT json_build_object(
    'issuers', (SELECT count(*) FROM core.issuers),
    'filings', (SELECT count(*) FROM core.filings),
    'qualified_statement_observations', (
        SELECT count(*) FROM core.reported_facts WHERE taxonomy = 'filing-statement-v1'
    ),
    'treasury_observation_dates', (
        SELECT count(DISTINCT observation.observation_date)
        FROM core.treasury_yield_observations AS observation
        JOIN raw.source_fetches AS source ON source.fetch_id = observation.source_fetch_id
        WHERE source.source_kind = 'treasury_daily_par_yields'
    ),
    'treasury_yields', (
        SELECT count(*) FROM core.treasury_yield_observations AS observation
        JOIN raw.source_fetches AS source ON source.fetch_id = observation.source_fetch_id
        WHERE source.source_kind = 'treasury_daily_par_yields'
    )
);
"""


class PublicationBusy(ValueError):
    """Another operation owns the local dataset catalog."""


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def file_digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def methodology():
    paths = [
        *ROOT.glob("database/*.sql"),
        *(ROOT / "database/migrations").glob("*.sql"),
        *(ROOT / "database/analytics").rglob("*.sql"),
        *(ROOT / "database/tests").glob("*.sql"),
        *(ROOT / "testdata/reconciled").glob("*.json"),
        *(ROOT / name for name in (
            "docs/sec_filing_inventory.csv", "pipelines/load_pilot.py", "pipelines/backfill_sec.py",
            "pipelines/qualify_sec.py", "pipelines/sec_http.py", "pipelines/treasury_history.py",
            "pipelines/expand_cohort.py", "docs/cohort_expansion_filing_inventory.csv",
            "testdata/cohort_expansion/statement_samples.csv",
        )),
    ]
    return {path.relative_to(ROOT).as_posix(): file_digest(path) for path in sorted(paths)}


def reviewed_bundle(content):
    bundle = json.loads(content)
    packet = bundle["candidate"]
    evidence = packet["evidence"]
    if packet["candidate_id"] != digest(evidence):
        raise ValueError("The candidate identity does not match its review packet")
    artifacts = bundle["artifacts"]
    if set(artifacts) != set(evidence["files"]) - {"candidate.dump"}:
        raise ValueError("The release is missing reviewed artifacts")
    for name, text in artifacts.items():
        data = text.encode("utf-8")
        checksum = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        if evidence["files"][name] != checksum:
            raise ValueError(f"Candidate artifact checksum mismatch for {name}")
    return bundle


def update_bundle(content):
    updates = json.loads(content)["updates"]
    if not updates:
        raise ValueError("The update evidence is empty")
    for update in updates:
        reviewed_bundle(canonical(update))
        update_publication.check_files(update["candidate"]["evidence"]["files"])
    return updates


def capture_identity(captures):
    watermarks = {}
    inputs = {}
    cohort = captures.get("cohort")
    if cohort is not None:
        bundle = json.loads(cohort)
        expanded_hashes, expanded_watermarks = capture_identity({
            "sec": canonical(bundle["sec"]),
            "statements": b"\n".join(canonical(record) for record in bundle["statements"]),
        })
        if not expanded_watermarks:
            raise ValueError("Missing cohort source watermarks")
        inputs["cohort"] = digest({
            **expanded_hashes, "samples_sha256": bundle["samples_sha256"],
            "inventory_sha256": bundle["inventory_sha256"], "base_snapshot_id": bundle.get("base_snapshot_id"),
        })
    peer_watermarks = {}
    if "peer_expansion" in captures:
        bundle = reviewed_bundle(captures["peer_expansion"])
        artifacts = bundle["artifacts"]
        _, peer_watermarks = capture_identity({
            "sec": artifacts["sec.json"].encode(),
            "statements": artifacts["statements.jsonl"].encode(),
        })
        inputs["peer_expansion"] = digest(bundle)
    updates = update_bundle(captures[update_publication.KIND]) if update_publication.KIND in captures else []
    if updates:
        inputs[update_publication.KIND] = digest({"updates": updates})
    for kind, content in captures.items():
        if kind in {"cohort", "peer_expansion", update_publication.KIND}:
            continue
        if kind == "debt_notes":
            bundle = json.loads(content)
            debt.expected_notes(bundle)
            inputs[kind] = digest(bundle)
            continue
        records = (
            [json.loads(line) for line in content.splitlines() if line.strip()]
            if kind == "statements" else json.loads(content)
        )
        for record in records:
            if kind == "sec":
                key = f"sec:{record['cik']}:{record['source_kind']}"
                if record["source_kind"] == HISTORY_KIND:
                    key += f":{record['source_url']}"
            elif kind == "statements":
                key = f"filing:{record['accession']}"
            else:
                key = f"treasury:{record['year']}"
            timestamp = datetime.fromisoformat(record["retrieved_at"])
            if timestamp.utcoffset() is None or key in watermarks:
                raise ValueError(f"Invalid or duplicate capture watermark for {key}")
            watermarks[key] = {
                "retrieved_at": timestamp.astimezone(timezone.utc).isoformat(timespec="microseconds"),
                "sha256": record["sha256"],
            }
        inputs[kind] = digest(sorted(records, key=canonical))
    if cohort is not None:
        if expanded_watermarks.keys() & watermarks.keys():
            raise ValueError("Expanded and original source captures overlap")
        watermarks.update(expanded_watermarks)
    if peer_watermarks.keys() & watermarks.keys():
        raise ValueError("Peer release and baseline captures overlap")
    watermarks.update(peer_watermarks)
    # Each update replaces the watermark of a source it captured again.
    for update in updates:
        newer = {}
        for key, source in update_publication.captures(update):
            timestamp = datetime.fromisoformat(source["retrieved_at"])
            if timestamp.utcoffset() is None or key in newer:
                raise ValueError(f"Invalid or duplicate capture watermark for {key}")
            newer[key] = {"retrieved_at": timestamp.astimezone(timezone.utc).isoformat(timespec="microseconds"),
                          "sha256": source["sha256"]}
        require_current_sources({key: watermarks[key] for key in newer.keys() & watermarks.keys()}, newer)
        watermarks.update(newer)
    return inputs, watermarks


def require_current_sources(previous, candidate):
    for key, old in previous.items():
        new = candidate.get(key)
        if new is None and key.startswith("sec:") and f":{HISTORY_KIND}:" in key:
            root_key = f"sec:{key.split(':', 2)[1]}:sec_submissions"
            old_root, new_root = previous.get(root_key), candidate.get(root_key)
            # EDGAR can move reports between files. The new index must change and the
            # normal backfill checks must validate all of its required files and accessions.
            if (old_root and new_root and new_root["retrieved_at"] > old_root["retrieved_at"]
                    and new_root["sha256"] != old_root["sha256"]):
                continue
        if new is None or new["retrieved_at"] < old["retrieved_at"]:
            raise ValueError(f"Candidate source capture is missing or older for {key}")
        if new["retrieved_at"] == old["retrieved_at"] and new["sha256"] != old["sha256"]:
            raise ValueError(f"Conflicting source captures at the same retrieval time for {key}")


def write_json(path, document):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        staged = Path(handle.name)
        try:
            json.dump(document, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            os.replace(staged, path)
        finally:
            staged.unlink(missing_ok=True)


def read_catalog(directory):
    path = directory / "catalog.json"
    if not path.exists():
        return {"format_version": FORMAT_VERSION, "active_version": None, "versions": []}
    catalog = json.loads(path.read_bytes())
    if catalog["format_version"] != FORMAT_VERSION:
        raise ValueError("Unsupported local dataset catalog format")
    return catalog


def catalog_entry(catalog, version=None):
    selected = version or catalog["active_version"]
    for record in catalog["versions"]:
        if record["version"] == selected:
            return record
    raise ValueError(f"Dataset version {selected} is unavailable" if selected else "No dataset has been published")


def tool_command(tool, *arguments):
    config = compose_psql()
    return [*config[:config.index("psql")], tool, "-U", config[config.index("-U") + 1], *arguments]


def psql_command(database, *arguments):
    return tool_command("psql", "-X", "-v", "ON_ERROR_STOP=1", "-d", database, *arguments)


def run(command, **options):
    return subprocess.run(command, cwd=ROOT, check=True, **options)


def database_counts(database):
    output = run(psql_command(database, "-At", "-c", COUNTS_SQL), stdout=subprocess.PIPE)
    return json.loads(output.stdout)


def remove_database(database):
    subprocess.run(tool_command("dropdb", "--if-exists", database), cwd=ROOT, check=False)


def build_snapshot(stage, captures):
    for name, (_, filename) in IMPORTS.items():
        (stage / filename).write_bytes(captures[name])
    database = "ftf_candidate_" + uuid4().hex
    run(tool_command("createdb", "--template=template0", database))
    try:
        cohort = json.loads(captures["cohort"]) if "cohort" in captures else None
        reviewed = json.loads(captures["debt_notes"]) if "debt_notes" in captures else None
        baseline_id = cohort.get("base_snapshot_id") if cohort else None
        if reviewed is not None:
            archive, baseline = snapshot_details(stage.parent.parent, reviewed["base_snapshot_id"])
            restore_dump(archive, database)
            if database_counts(database) != baseline["row_counts"]:
                raise ValueError("Debt publication base row counts do not match the archive")
        elif baseline_id:
            archive, baseline = snapshot_details(stage.parent.parent, baseline_id)
            base_inputs, _ = capture_identity({name: captures[name] for name in IMPORTS})
            sql_files = {name: checksum for name, checksum in methodology().items()
                         if name.startswith("database/") and not name.startswith("database/tests/")}
            base_sql = {name: checksum for name, checksum in baseline["methodology_files"].items()
                        if name.startswith("database/") and not name.startswith("database/tests/")}
            if (base_inputs != baseline["input_hashes"] or base_sql != sql_files
                    or not set(CHECKS).issubset(baseline["validation_checks"])):
                raise ValueError("The cohort baseline must have identical original inputs and database methodology")
            restore_dump(archive, database)
            if database_counts(database) != baseline["row_counts"]:
                raise ValueError("Cohort baseline row counts do not match the archive")
        else:
            run(psql_command(database, "-f", "/workspace/database/migrate.sql"), stdout=subprocess.DEVNULL)
            pilot = [sys.executable, "-B", "-m", "pipelines.load_pilot", "--",
                     *tool_command("psql", "-d", database)]
            run(pilot, stdout=subprocess.DEVNULL)
            for module, filename in IMPORTS.values():
                run([sys.executable, "-B", "-m", module, "--manifest", str(stage / filename), "--database", database],
                    stdout=subprocess.DEVNULL)
        checks = ("filing_revisions", "treasury_history", "fiscal_period_metrics") if reviewed is not None else CHECKS
        for check in checks:
            run(psql_command(database, "-f", f"/workspace/database/tests/{check}.sql"), stdout=subprocess.DEVNULL)
        if cohort is not None:
            (stage / COHORT_FILENAME).write_bytes(captures["cohort"])
            if reviewed is None:
                expand_cohort.load(cohort, database)
            for check in COHORT_CHECKS:
                run(psql_command(database, "-f", f"/workspace/database/tests/{check}.sql"),
                    stdout=subprocess.DEVNULL)
        if reviewed is not None:
            (stage / debt.FILENAME).write_bytes(captures["debt_notes"])
            run(psql_command(
                database, "-q", "-v", "debt_notes=" + canonical(reviewed["notes"]).decode(),
                "-f", "/workspace/database/publication/debt_notes.sql",
            ))
            check_debt_database(database, reviewed)
        counts = database_counts(database)
        with (stage / "snapshot.dump").open("wb") as archive:
            run(tool_command("pg_dump", "--format=custom", "--no-owner", "--no-privileges", database),
                stdout=archive)
            archive.flush()
            os.fsync(archive.fileno())
        with (stage / "snapshot.dump").open("rb") as archive:
            run(tool_command("pg_restore", "--list"), stdin=archive, stdout=subprocess.DEVNULL)
        return counts
    finally:
        remove_database(database)


def snapshot_manifests(input_hashes):
    files = {kind: name for kind, (_, name) in IMPORTS.items()}
    if "cohort" in input_hashes:
        files["cohort"] = COHORT_FILENAME
    if "debt_notes" in input_hashes:
        files["debt_notes"] = debt.FILENAME
    if "peer_expansion" in input_hashes:
        files["peer_expansion"] = PEER_FILENAME
    if update_publication.KIND in input_hashes:
        files[update_publication.KIND] = update_publication.FILENAME
    return files


def check_debt_database(database, bundle):
    output = run(psql_command(database, "-Atq", "-c", debt.READ_SQL), stdout=subprocess.PIPE).stdout
    debt.verify_database(bundle, output)


def snapshot_details(directory, snapshot_id):
    if not re.fullmatch(r"[a-f0-9]{64}", snapshot_id):
        raise ValueError("Invalid dataset snapshot ID")
    folder = directory / "snapshots" / snapshot_id
    details = json.loads((folder / "snapshot.json").read_bytes())
    captures = {kind: (folder / filename).read_bytes()
                for kind, filename in snapshot_manifests(details["input_hashes"]).items()}
    input_hashes, watermarks = capture_identity(captures)
    identity = {key: details[key] for key in (
        "format_version", "input_hashes", "methodology_sha256", "sec_filing_cutoff", "treasury_window",
    )}
    if (details["snapshot_id"] != snapshot_id or digest(identity) != snapshot_id
            or input_hashes != details["input_hashes"] or watermarks != details["source_watermarks"]
            or digest(details["methodology_files"]) != details["methodology_sha256"]):
        raise ValueError("The archived dataset does not match its recorded inputs")
    dump = folder / "snapshot.dump"
    if file_digest(dump) != details["dump_sha256"]:
        raise ValueError("The archived dataset does not match its recorded checksum")
    if update_publication.KIND in captures or "peer_expansion" in captures:
        evidence = (update_bundle(captures[update_publication.KIND])[-1] if update_publication.KIND in captures
                    else reviewed_bundle(captures["peer_expansion"]))["candidate"]["evidence"]
        if (evidence["files"]["candidate.dump"] != {"sha256": details["dump_sha256"], "bytes": dump.stat().st_size}
                or evidence["database_counts"] != details["row_counts"]):
            raise ValueError("The archived dataset does not match its reviewed backup")
    return folder, details


@contextmanager
def publication_lock(directory):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "publish.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise PublicationBusy("A dataset refresh is already running") from None
        yield


def publish(directory, manifests):
    with publication_lock(directory):
        return publish_locked(directory, manifests)


def publish_locked(directory, manifests, *, prepare=None):
    captures = {name: path.read_bytes() for name, path in manifests.items()}
    return publish_captures_locked(directory, captures, prepare=prepare)


def publish_debt_notes_locked(directory, *, prepare):
    review = debt_note_qualification.load_review()
    reference = review["dataset_reference"]
    base = catalog_entry(read_catalog(directory), reference["version"])
    folder, details = snapshot_details(directory, base["snapshot_id"])
    if details["sec_filing_cutoff"] != reference["filing_cutoff"] or "cohort" not in details["input_hashes"]:
        raise ValueError("Debt review requires the original expanded reference snapshot")
    captures = {kind: (folder / name).read_bytes() for kind, name in snapshot_manifests(details["input_hashes"]).items()}
    captures["debt_notes"] = canonical(debt.prepare_bundle(review, base["snapshot_id"]))
    return publish_captures_locked(directory, captures, prepare=prepare)


def update_base(directory, captures, inputs):
    """Return the exact snapshot that the latest update extends, after checking that nothing else differs."""
    updates = update_bundle(captures[update_publication.KIND])
    evidence = updates[-1]["candidate"]["evidence"]
    _, base = snapshot_details(directory, evidence["inputs"]["base_snapshot_id"])
    expected = {kind: checksum for kind, checksum in inputs.items() if kind != update_publication.KIND}
    if updates[:-1]:
        expected[update_publication.KIND] = digest({"updates": updates[:-1]})
    if base["input_hashes"] != expected:
        raise ValueError("An update must extend the exact reviewed base snapshot")
    cutoff, window = evidence["proposed_filing_cutoff"], evidence["proposed_treasury_window"]
    if (cutoff < base["sec_filing_cutoff"] or window[0] != base["treasury_window"][0]
            or window[1] < base["treasury_window"][1]):
        raise ValueError("An update cannot move published coverage backwards")
    return evidence, base


def coverage_dates(captures):
    if update_publication.KIND in captures:
        evidence = update_bundle(captures[update_publication.KIND])[-1]["candidate"]["evidence"]
        return evidence["proposed_filing_cutoff"], evidence["proposed_treasury_window"]
    return CUTOFF.isoformat(), [WINDOW_START.isoformat(), WINDOW_END.isoformat()]


def snapshot_methodology(directory, captures, inputs, watermarks):
    if update_publication.KIND in captures:
        evidence, base = update_base(directory, captures, inputs)
        return {**base["methodology_files"], **evidence["inputs"]["methodology"],
                **{name: file_digest(ROOT / name) for name in update_publication.METHODOLOGY}}
    if "peer_expansion" in captures:
        bundle = reviewed_bundle(captures["peer_expansion"])
        evidence = bundle["candidate"]["evidence"]
        _, base = snapshot_details(directory, evidence["inputs"]["base_snapshot_id"])
        if (base["input_hashes"] != {kind: checksum for kind, checksum in inputs.items() if kind != "peer_expansion"}
                or base["sec_filing_cutoff"] != CUTOFF.isoformat()
                or base["treasury_window"] != [WINDOW_START.isoformat(), WINDOW_END.isoformat()]):
            raise ValueError("Peer release must extend the exact reviewed base snapshot")
        paths = ("pipelines/publish_dataset.py", "pipelines/release_peer_candidate.py",
                 "pipelines/prepare_peer_candidate.py", "pipelines/qualify_peers.py",
                 "pipelines/backfill_sec.py", "pipelines/qualify_sec.py", "docs/peer_expansion_filing_inventory.csv",
                 "database/tests/peer_expansion.sql", "apps/api/company_data.py", "apps/api/research.py")
        return {**base["methodology_files"], **{name: file_digest(ROOT / name) for name in paths}}
    if "debt_notes" not in captures:
        return methodology()
    bundle = json.loads(captures["debt_notes"])
    _, base = snapshot_details(directory, bundle["base_snapshot_id"])
    if (base["input_hashes"] != {kind: checksum for kind, checksum in inputs.items() if kind != "debt_notes"}
            or base["sec_filing_cutoff"] != CUTOFF.isoformat()
            or base["treasury_window"] != [WINDOW_START.isoformat(), WINDOW_END.isoformat()]):
        raise ValueError("Debt notes must extend the exact original source snapshot")
    if any(watermarks.get(f"filing:{note['accession']}", {}).get("sha256") != note["evidence"]["source_sha256"]
           for note in bundle["notes"]):
        raise ValueError("Debt note capture does not match the reference snapshot")
    return {**base["methodology_files"], **{name: file_digest(ROOT / name) for name in debt.METHODOLOGY}}


def update_checks(directory, captures, inputs):
    evidence, base = update_base(directory, captures, inputs)
    return [*base["validation_checks"], *evidence["validation_checks"]]


def publish_captures_locked(directory, captures, *, prepare=None, build=None):
    catalog = read_catalog(directory)
    active = catalog_entry(catalog) if catalog["active_version"] else None
    inputs, watermarks = capture_identity(captures)
    files = snapshot_methodology(directory, captures, inputs, watermarks)
    filing_cutoff, treasury_window = coverage_dates(captures)
    identity = {
        "format_version": FORMAT_VERSION,
        "input_hashes": inputs,
        "methodology_sha256": digest(files),
        "sec_filing_cutoff": filing_cutoff,
        "treasury_window": treasury_window,
    }
    snapshot_id = digest(identity)
    if active:
        if active["snapshot_id"] == snapshot_id:
            _, details = snapshot_details(directory, snapshot_id)
            if prepare:
                prepare(directory, active, details)
            return "already_active", active
        # A rollback changes what readers see. It must not lower the ingestion watermark.
        _, previous = snapshot_details(directory, catalog["versions"][-1]["snapshot_id"])
        if "peer_expansion" in previous["input_hashes"] and "peer_expansion" not in inputs:
            raise ValueError("Candidate would discard published peer evidence")
        if update_publication.KIND in previous["input_hashes"] and update_publication.KIND not in inputs:
            raise ValueError("Candidate would discard a published update")
        if (filing_cutoff < previous["sec_filing_cutoff"] or treasury_window[1] < previous["treasury_window"][1]):
            raise ValueError("Candidate would move published coverage backwards")
        require_current_sources(previous["source_watermarks"], watermarks)
        if "debt_notes" in previous["input_hashes"] and "debt_notes" not in inputs:
            raise ValueError("Candidate would discard published debt evidence")
    if any(entry["snapshot_id"] == snapshot_id for entry in catalog["versions"]):
        raise ValueError("This dataset version has already been superseded")

    snapshots = directory / "snapshots"
    snapshots.mkdir(exist_ok=True)
    folder = snapshots / snapshot_id
    if folder.exists():
        # The last attempt may have stopped after preserving the dump and before updating the catalog.
        _, details = snapshot_details(directory, snapshot_id)
    else:
        with TemporaryDirectory(prefix=".candidate-", dir=snapshots) as staging:
            stage = Path(staging)
            counts = (build or build_snapshot)(stage, captures)
            if snapshot_methodology(directory, captures, inputs, watermarks) != files:
                raise ValueError("Project methodology changed during the refresh")
            details = {
                **identity, "snapshot_id": snapshot_id, "source_watermarks": watermarks,
                "methodology_files": files, "row_counts": counts,
                "validation_checks": list(dict.fromkeys(
                    update_checks(directory, captures, inputs) if update_publication.KIND in captures else
                    PEER_CHECKS if "peer_expansion" in captures else
                    CHECKS + (COHORT_CHECKS if "cohort" in captures else ()) + ((debt.CHECK,) if "debt_notes" in captures else ())
                )),
                "dump_sha256": file_digest(stage / "snapshot.dump"),
            }
            write_json(stage / "snapshot.json", details)
            stage.rename(folder)

    record = {
        "version": f"v{len(catalog['versions']) + 1:04d}", "snapshot_id": snapshot_id,
        "published_at": datetime.now(timezone.utc).isoformat(), "row_counts": details["row_counts"],
        "sec_filing_cutoff": details["sec_filing_cutoff"], "treasury_window": details["treasury_window"],
    }
    if update_publication.KIND in captures:
        record["added_filings"] = update_publication.added_filings(update_bundle(captures[update_publication.KIND]))
    if prepare:
        prepare(directory, record, details)
    catalog["versions"].append(record)
    catalog["active_version"] = record["version"]
    write_json(directory / "catalog.json", catalog)
    return "published", record


def restore_dump(folder, database):
    with (folder / "snapshot.dump").open("rb") as archive:
        run(tool_command("pg_restore", "--no-owner", "--no-privileges", "--single-transaction",
                         "--exit-on-error", "-d", database), stdin=archive)


def restore(directory, version, database):
    record = catalog_entry(read_catalog(directory), version)
    return restore_record(directory, record, database)


def restore_record(directory, record, database):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", database):
        raise ValueError("Use a new PostgreSQL database name made of lowercase letters, numbers, and underscores")
    folder, details = snapshot_details(directory, record["snapshot_id"])
    run(tool_command("createdb", "--template=template0", database))
    try:
        restore_dump(folder, database)
        if database_counts(database) != details["row_counts"]:
            raise ValueError("The restored dataset row counts do not match the published snapshot")
        if "debt_notes" in details["input_hashes"]:
            check_debt_database(database, json.loads((folder / debt.FILENAME).read_bytes()))
    except BaseException:
        remove_database(database)
        raise
    return {**record, "database": database}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DATASETS, help="Local dataset catalog directory")
    actions = parser.add_subparsers(dest="action", required=True)
    refresh = actions.add_parser("publish", help="Validate and atomically publish an archived candidate")
    refresh.add_argument("--sec-manifest", type=Path, default=SEC_MANIFEST)
    refresh.add_argument("--statement-manifest", type=Path, default=STATEMENT_MANIFEST)
    refresh.add_argument("--treasury-manifest", type=Path, default=TREASURY_MANIFEST)
    refresh.add_argument("--cohort-manifest", type=Path)
    actions.add_parser("status", help="List published dataset versions and the active version")
    replay = actions.add_parser("restore", help="Restore an archived version into a new database")
    replay.add_argument("--version", help="Published version. Defaults to the active version.")
    replay.add_argument("--database", required=True, help="New database for the restored snapshot")
    args = parser.parse_args()
    directory = args.directory.resolve()
    if args.action == "publish":
        manifests = {
            "sec": args.sec_manifest, "statements": args.statement_manifest, "treasury": args.treasury_manifest,
        }
        if args.cohort_manifest:
            manifests["cohort"] = args.cohort_manifest
        status, record = publish(directory, manifests)
        result = {"status": status, **record}
    elif args.action == "restore":
        result = restore(directory, args.version, args.database)
    else:
        result = read_catalog(directory)
    print(json.dumps(result, indent=2))


def interrupt(_signum, _frame):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupt)
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Local dataset operation interrupted") from None
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Local dataset operation failed: {error}") from None
