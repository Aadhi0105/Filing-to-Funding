"""Rehearse publishing, rolling back, and restoring the reviewed candidate on the hosted rehearsal catalog.

.local/phase2-python/bin/python infrastructure/rehearse_joint_update.py access|prepare|run|remove

A temporary database login does the work. It cannot read or change the live catalog, and it expires after seven days.
Apply infrastructure/postgres/update_rehearsal_access.sql first. The review used here is a placeholder. It does not approve
the candidate for publication.
"""

import json
import os
import secrets
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rehearse_joint as joint
from pipelines import hosted_release, prepare_peer_candidate as preparation, publish_dataset as datasets
from pipelines import refresh_dataset, release_update_candidate as release
from pipelines.prepare_update_candidate import coverage_packet
from pipelines.rehearse_update import DATED, differences, responses

FOLDER = datasets.ROOT / ".local/update-rehearsal"
CATALOG, PASSWORDS, CERTIFICATE = FOLDER / "datasets", FOLDER / "pgpass", FOLDER / "ca.pem"
LOGIN, DAYS, IMAGE, DRILL = "ftf_update_rehearsal", 7, "postgres:17.12", joint.DRILL


def private_file(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as handle:
        handle.write(text)


def access_stage():
    if not shutil.which("pbcopy"):
        joint.stop("Run this stage on your Mac. It puts the database command on the clipboard.")
    settings = joint.source_settings()
    user = f"{LOGIN}.{settings['login'].split('.', 1)[1]}"
    password = secrets.token_hex(32)
    certificate = joint.gcloud("secrets", "versions", "access", settings["ca_version"], "--secret", settings["ca_secret"],
                               *joint.HERE, private=True).stdout
    if "BEGIN CERTIFICATE" not in certificate:
        joint.stop("The database certificate could not be read.")
    private_file(CERTIFICATE, certificate)
    private_file(PASSWORDS, f"{settings['host']}:5432:*:{user}:{password}\n")
    expiry = (datetime.now(timezone.utc) + timedelta(days=DAYS)).strftime("%Y-%m-%d %H:%M:%S+00")
    joint.copy(f"ALTER ROLE {LOGIN} LOGIN PASSWORD '{joint.scram(password)}' VALID UNTIL '{expiry}';\n")
    print(f"The database command is on your clipboard. It turns on {LOGIN} until {expiry[:10]}.")
    print("Paste it into the Supabase SQL Editor for filing-to-funding, run it, then delete that query.")
    print("Do not paste it anywhere else.")


def login():
    if not PASSWORDS.exists():
        joint.stop("Run the access stage first.")
    host, _, _, user, password = PASSWORDS.read_text().strip().split(":")
    return host, user, password


def connect():
    host, user, password = login()
    return psycopg.connect(host=host, dbname="postgres", user=user, password=password, sslmode="verify-full",
                           sslrootcert=str(CERTIFICATE), gssencmode="disable", connect_timeout=15, application_name=LOGIN)


def tool(name, *arguments):
    """Run a PostgreSQL 17 program in Docker. The password stays in a private file."""
    host, user, _ = login()
    settings = {"PGHOST": host, "PGPORT": "5432", "PGUSER": user, "PGSSLMODE": "verify-full", "PGGSSENCMODE": "disable",
                "PGSSLROOTCERT": "/private-files/ca.pem", "PGPASSFILE": "/private-files/pgpass"}
    return ["docker", "run", "--rm", "-i", *(part for key, value in settings.items() for part in ("-e", f"{key}={value}")),
            "-v", f"{PASSWORDS}:/private-files/pgpass:ro", "-v", f"{CERTIFICATE}:/private-files/ca.pem:ro",
            IMAGE, name, *arguments]


def find_candidate():
    found = [path for name in ("update", "candidate") for path in datasets.ROOT.glob(f".local/coverage-backlog/*/{name}")
             if (path / "candidate.json").is_file()]
    if not found:
        joint.stop("No candidate was found. Build one first.")
    return max(found, key=lambda path: path.stat().st_mtime)


def private_release(source, candidate):
    """Publish the candidate in a private copy of the local catalog. The copy names the version and the snapshot."""
    os.environ.pop("FILING_ANALYST_BACKGROUND_ORIGIN", None)  # A rehearsal never dispatches alerts.
    if not CATALOG.exists():
        packet = coverage_packet(candidate)
        base = datasets.catalog_entry(datasets.read_catalog(source))
        staged = FOLDER / f"staged-{secrets.token_hex(4)}"
        try:
            refresh_dataset.backup(source, staged)
            (staged / refresh_dataset.BACKUP).unlink()
            decision = FOLDER / "decision.json"
            datasets.write_json(decision, release.review_template(packet) | {
                "reviewer": "Rehearsal", "decision": "approve", "notes": "Rehearsal only. This is not a publication approval.",
                "accepted_limits": list(release.limits(packet))})
            release.release(staged, candidate, decision, base["version"], prepare=lambda *_: None)
            staged.rename(CATALOG)
        finally:
            shutil.rmtree(staged, ignore_errors=True)
    catalog = datasets.read_catalog(CATALOG)
    record, base = catalog["versions"][-1], catalog["versions"][-2]
    if catalog["active_version"] != record["version"]:
        joint.stop("The private copy is incomplete. Tell Claude before continuing.")
    folder, details = datasets.snapshot_details(CATALOG, record["snapshot_id"])
    return base, record, details, folder


def prepare_stage():
    login()
    candidate = find_candidate()
    print(f"Candidate: {candidate.relative_to(datasets.ROOT)}")
    original = (datasets.DATASETS / "catalog.json").read_bytes()
    base, record, details, folder = private_release(datasets.DATASETS, candidate)
    if (datasets.DATASETS / "catalog.json").read_bytes() != original:
        joint.stop("The local catalog changed. Tell Claude before continuing.")
    print(f"Private copy ready: {base['version']} to {record['version']}, snapshot {record['snapshot_id'][:12]}, "
          f"filings through {record['sec_filing_cutoff']}, Treasury through {record['treasury_window'][1]}")
    with connect() as connection:
        (reach,) = connection.execute("SELECT has_schema_privilege('ftf_release', 'USAGE')").fetchone()
        if reach:
            joint.stop("This login can reach the live catalog. Tell Claude before continuing.")
        (catalog,) = connection.execute(f"SELECT catalog FROM {DRILL}.state WHERE singleton").fetchone()
    hosted = catalog["versions"][-1]
    if (catalog["active_version"], hosted["snapshot_id"]) != (base["version"], base["snapshot_id"]):
        joint.stop(f"The rehearsal catalog is not serving {base['version']} with the same snapshot.")
    print("Restoring it beside the hosted releases (about a minute)")
    dataset = hosted_release.prepare(tool, folder, record, details)
    size = int(preparation.query(tool, dataset.database, "SELECT pg_database_size(current_database())"))
    print(f"Prepared {dataset.database}: {size / 1e6:.0f} MB, {sum(record['row_counts'].values())} counted rows match")
    print("Nothing reads it until it is published to the rehearsal catalog.")


class PrivateApi:
    """Give the shared response checks the private API's answers."""

    def __init__(self, auth, tag=joint.NEW):
        self.auth, self.tag = auth, tag

    def get(self, path, params):
        query = "&".join(f"{key}={value}" for key, value in params.items())
        status, text, _ = joint.request(self.tag, f"{path}?{query}" if query else path, self.auth)
        return type("Reply", (), {"status_code": status, "headers": {"Retry-After": "2"}, "json": lambda _: json.loads(text)})()


def change(action, *arguments, **options):
    with connect() as connection:
        return action(connection, DRILL, *arguments, **options)


def refusal(name, reason, action, *arguments, **options):
    try:
        change(action, *arguments, **options)
    except psycopg.Error as error:
        message = str(error).splitlines()[0]
        joint.expect(name, reason in message, message)
        print(f"  Refused as expected, {name}: {message}")
    else:
        joint.stop(f"The rehearsal catalog accepted what it should refuse: {name}. Tell Claude before continuing.")


def run_stage():
    if not CATALOG.exists():
        joint.stop("Run the prepare stage first.")
    joint.source_settings()
    base, record, details, _ = private_release(datasets.DATASETS, None)
    old, new, reason = base["version"], record["version"], "Hosted rehearsal with a placeholder review"
    auth = joint.token()
    client = PrivateApi(auth)
    live, start = joint.page(auth, joint.CURRENT), joint.page(auth)
    if start["version"] != old:
        joint.stop(f"The rehearsal catalog is serving {start['version']}, not {old}. Tell Claude before continuing.")
    joint.show("Before", start, "no job")
    before = responses(client)
    publish = (hosted_release.publish, base, record, details, reason)

    seen = start["verified_through"]
    if seen and seen > record["sec_filing_cutoff"]:
        refusal("an earlier filing date", "Readers already see filings", *publish)
    refusal("a different serving version", "The serving release changed", hosted_release.publish,
            base | {"version": "v0000"}, record, details, reason, allow_earlier_coverage=True)
    joint.expect("refusals change nothing", joint.page(auth) == start)

    result = change(*publish, allow_earlier_coverage=True)
    published = joint.page(auth)
    joint.show(f"1. {new} published", published, "no job")
    joint.expect("the new version serves", result["outcome"] == "published" and (
        published["version"], published["filing_cutoff"], published["treasury"], published["verified_through"]) == (
        new, record["sec_filing_cutoff"], record["treasury_window"][1], None), published)
    repeat = change(*publish, allow_earlier_coverage=True)
    joint.expect("a repeat publishes nothing", repeat["outcome"] == "already_active", repeat)
    print(f"  2. Same request repeated: {repeat['outcome']}")

    passed, event, seconds = joint.execute(joint.COVERAGE_JOB)
    joint.expect("the old check cannot verify the new version", not passed and event["event"] == "coverage_failed", event)
    print(f"  3. Coverage from the old check ({seconds}): refused")
    passed, event, seconds = joint.execute(joint.SOURCE_JOB, f"--args=--catalog-schema,{DRILL}")
    joint.expect("the new check succeeds", passed and event["event"] == "refresh_completed", event)
    joint.show("4. New source check", joint.page(auth), seconds)
    passed, event, seconds = joint.execute(joint.COVERAGE_JOB)
    verified = joint.page(auth)
    joint.show("5. Coverage for the new version", verified, seconds)
    joint.expect("coverage is recorded for the new version", passed and event["event"] == "coverage_recorded" and (
        event["verified_through"] == verified["verified_through"]), event)
    joint.expect("the verified date is not earlier than before", (verified["verified_through"] or "") >= (seen or ""), verified)

    after = responses(client)
    changed = differences(before, after)
    joint.expect("only date-based results changed", all(path.endswith(DATED) for path in changed), changed)
    print(f"  6. Results that changed from {old}: {', '.join(changed) or 'none'}")
    pinned = differences(before, responses(client, mode="platform_snapshot", dataset_version=old))
    joint.expect(f"the {old} archive is unchanged", not pinned, pinned)

    change(hosted_release.activate, new, old, reason)
    returned = joint.page(auth)
    joint.show(f"7. Rolled back to {old}", returned, "no job")
    kept = ("version", "snapshot", "filing_cutoff", "verified_through", "treasury")
    joint.expect("rollback restores the earlier dates", all(returned[key] == start[key] for key in kept), returned)
    joint.expect("rollback restores every result", responses(client) == before)
    refusal("publishing again after a rollback", "already published", *publish, allow_earlier_coverage=True)
    passed, event, seconds = joint.execute(joint.COVERAGE_JOB)
    joint.expect("coverage stops during a rollback", not passed and event["event"] == "coverage_failed", event)
    print(f"  8. Coverage while rolled back ({seconds}): refused")

    change(hosted_release.activate, old, new, reason)
    restored = joint.page(auth)
    joint.show(f"9. {new} restored", restored, "no job")
    joint.expect("restoring returns the same page", restored == verified, restored)
    joint.expect("restoring returns every result", responses(client) == after)

    final = joint.page(auth, joint.CURRENT)
    joint.expect("the live catalog did not change", final == live, (live, final))
    print(f"  Live catalog: {final['version']}, unchanged: {final == live}")
    joint.finish()


def remove_stage():
    """Remove the rehearsal database and the private files. The rehearsal catalog must stop using it first."""
    if CATALOG.exists() and PASSWORDS.exists():
        record = datasets.read_catalog(CATALOG)["versions"][-1]
        with connect() as connection:
            (catalog,) = connection.execute(f"SELECT catalog FROM {DRILL}.state WHERE singleton").fetchone()
        if any(entry["snapshot_id"] == record["snapshot_id"] for entry in catalog["versions"]):
            joint.stop("The rehearsal catalog still lists this version. Ask Claude to refresh it first.")
        database = f"ftf_api_{record['version']}_{record['snapshot_id'][:12]}"
        datasets.run(tool("dropdb", "--if-exists", "--force", database))
        print(f"Removed {database}")
    shutil.rmtree(FOLDER, ignore_errors=True)
    print("Removed the private files. Ask Claude to remove the temporary login.")


STAGES = {"access": access_stage, "prepare": prepare_stage, "run": run_stage, "remove": remove_stage}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in STAGES:
        sys.exit("Usage: rehearse_joint_update.py " + "|".join(STAGES))
    for program in ("gcloud", "docker"):
        if not shutil.which(program):
            sys.exit(f"STOPPED. {program} was not found in this window.")
    if sys.argv[1] in ("prepare", "remove") and joint.run("docker", "info", check=False).returncode:
        joint.stop("Open Docker Desktop, wait until it is running, then try again.")
    STAGES[sys.argv[1]]()


if __name__ == "__main__":
    main()
