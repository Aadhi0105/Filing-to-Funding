"""Publish the data update that the owner reviewed. Each stage needs the owner's approval.

.local/phase2-python/bin/python infrastructure/release_update.py access|prepare|recovery|publish|rollback

Apply hosted_release.sql and update_release_access.sql to the live catalog first. `prepare` and `recovery` do not change what
readers see. `publish` does, then runs a source check and records coverage. `rollback` returns to the previous version.
"""

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import release_coverage as coverage  # Points the shared helpers at the live catalog and the daily coverage job.
import rehearse_joint as joint
import rehearse_joint_update as update
import review_update
from pipelines import hosted_release, prepare_peer_candidate as preparation, publish_dataset as datasets
from pipelines import refresh_dataset, release_update_candidate as release, update_publication
from pipelines.prepare_update_candidate import coverage_packet
from pipelines.rehearse_update import DATED, differences, responses

FOLDER = datasets.ROOT / ".local/update-release"
update.FOLDER, update.PASSWORDS, update.CERTIFICATE = FOLDER, FOLDER / "pgpass", FOLDER / "ca.pem"
update.LOGIN, update.DRILL, update.DAYS = "ftf_update_release", joint.DRILL, 3
RECOVERY_JOBS, BASE, NEW = "filing-to-funding-recovery", "v0006", "v0007"
BACKUP, RECOVERED = FOLDER / "backup", FOLDER / "recovered.json"


class PublicApi:
    """Give the shared response checks the answers visitors get."""

    def get(self, path, params):
        query = "&".join(f"{key}={value}" for key, value in params.items())
        status, text, _ = joint.fetch(f"{coverage.PUBLIC}{path}" + (f"?{query}" if query else ""), None)
        return type("Reply", (), {"status_code": status, "headers": {"Retry-After": "2"}, "json": lambda _: json.loads(text)})()


def approved():
    """Return the candidate and the owner's approval of it."""
    folder = review_update.find_candidate()
    packet, target = coverage_packet(folder), folder.parent / "owner-decision.json"
    if not target.exists() or release.review(packet, preparation.read_json(target)) != "approved":
        joint.stop("The owner has not approved this candidate. Run infrastructure/review_update.py first.")
    return folder, packet, target


def local_release():
    """Return the published base and the reviewed release from the local catalog."""
    _, packet, _ = approved()
    catalog = datasets.read_catalog(datasets.DATASETS)
    base, record = (datasets.catalog_entry(catalog, version) for version in (BASE, NEW))
    folder, details = datasets.snapshot_details(datasets.DATASETS, record["snapshot_id"])
    updates = preparation.read_json(folder / update_publication.FILENAME)["updates"]
    if updates[-1]["candidate"]["candidate_id"] != packet["candidate_id"]:
        joint.stop(f"The local {NEW} is not the approved candidate. Tell Claude before continuing.")
    return base, record, details, folder


def live_catalog():
    with update.connect() as connection:
        (catalog,) = connection.execute(f"SELECT catalog FROM {update.DRILL}.state WHERE singleton").fetchone()
    return catalog


def require_base(catalog, base):
    if (catalog["active_version"], catalog["versions"][-1]["snapshot_id"]) != (BASE, base["snapshot_id"]):
        joint.stop(f"The live catalog is not serving {BASE} as its newest version. Nothing was changed.")


def prepare_stage():
    candidate, _, decision = approved()
    update.login()
    os.environ.pop("FILING_ANALYST_BACKGROUND_ORIGIN", None)  # Alert dispatch stays off.
    local = datasets.read_catalog(datasets.DATASETS)
    require_base(live_catalog(), datasets.catalog_entry(local, BASE))
    if local["active_version"] not in (BASE, NEW):
        joint.stop(f"The local catalog is on {local['active_version']}. Nothing was changed.")
    saved = datasets.ROOT / f".local/backups/before-{NEW}"
    if local["active_version"] == BASE and not saved.exists():
        refresh_dataset.backup(datasets.DATASETS, saved)
        print(f"Local catalog backed up to {saved.relative_to(datasets.ROOT)}")
    print(f"Publishing the approved candidate to the local catalog as {NEW}")
    with contextlib.redirect_stdout(io.StringIO()):
        release.release(datasets.DATASETS, candidate, decision, BASE)
    base, record, details, folder = local_release()
    print("Restoring it beside the live databases (about a minute)")
    dataset = hosted_release.prepare(update.tool, folder, record, details)
    print(f"Prepared {dataset.database}: filings through {record['sec_filing_cutoff']}, "
          f"Treasury through {record['treasury_window'][1]}, {sum(record['row_counts'].values())} counted rows match")
    require_base(live_catalog(), base)
    print("Nothing reads it yet. The public site has not changed.")
    joint.finish()


def save_backup(record):
    """Copy the live catalog, with the new version active, and every archive it lists."""
    shutil.rmtree(BACKUP, ignore_errors=True)
    catalog = live_catalog()
    catalog = catalog | {"active_version": record["version"], "versions": [*catalog["versions"], record]}
    (BACKUP / "snapshots").mkdir(parents=True)
    for entry in catalog["versions"]:
        folder, _ = datasets.snapshot_details(datasets.DATASETS, entry["snapshot_id"])
        shutil.copytree(folder, BACKUP / "snapshots" / folder.name)
    datasets.write_json(BACKUP / "catalog.json", catalog)
    checksum = datasets.file_digest(BACKUP / "catalog.json")
    datasets.write_json(BACKUP / refresh_dataset.BACKUP, {"format_version": 1, "catalog_sha256": checksum})
    refresh_dataset.verify_backup(BACKUP)
    return f"backups/{record['version']}-{checksum[:16]}", len(catalog["versions"])


def recovery_job(bucket):
    """Find the one job that restores the serving version, or the new one after an earlier attempt. Older drills are left alone."""
    found = {}
    for job in json.loads(joint.gcloud("run", "jobs", "list", *joint.RUN, "--format=json").stdout or "[]"):
        name, task = job["metadata"]["name"], job["spec"]["template"]["spec"]["template"]["spec"]
        env = {item["name"]: item.get("value") for item in task["containers"][0].get("env", ())}
        if name.startswith(RECOVERY_JOBS):
            print(f"  Found {name}: {env.get('FILING_BACKUP_PREFIX')}, identity {task.get('serviceAccountName', 'default').split('@')[0]}")
            current = (env.get("FILING_BACKUP_PREFIX") or "").startswith((f"backups/{BASE}-", f"backups/{NEW}-"))
            if env.get("FILING_ARCHIVE_BUCKET") == bucket and current:
                found[name] = task["containers"][0]["image"], env["FILING_BACKUP_PREFIX"], task.get("serviceAccountName")
    if len(found) != 1:
        joint.stop(f"Expected one recovery job for {BASE} and found {len(found)}. Nothing was changed.")
    return next((name, *values) for name, values in found.items())


def require_archive_access(bucket, identity, prefix):
    """Stop before any change if the recovery identity cannot read the new backup folder."""
    policy = json.loads(joint.gcloud("storage", "buckets", "get-iam-policy", f"gs://{bucket}", *joint.HERE, "--format=json").stdout)
    rules = [(binding["role"], binding.get("condition", {}).get("expression", "")) for binding in policy.get("bindings", ())
             if f"serviceAccount:{identity}" in binding["members"]]
    target = f"projects/_/buckets/{bucket}/objects/{prefix}/"
    for role, expression in rules:
        scope = re.fullmatch(r"""resource\.name\.startsWith\(['"]([^'"]+)['"]\)""", expression.strip())
        if role.startswith("roles/storage.object") and (not expression or (scope and target.startswith(scope[1]))):
            return
    for role, expression in rules:
        print(f"  Access: {role} {expression.replace(bucket, '(archive)') or 'without a condition'}")
    joint.stop(f"The recovery identity cannot read {prefix}. Nothing was changed.")


def recovery_stage():
    base, record, _, _ = local_release()
    require_base(live_catalog(), base)
    bucket = joint.source_settings()["bucket"]
    name, image, old_prefix, identity = recovery_job(bucket)
    prefix, count = save_backup(record)
    require_archive_access(bucket, identity, prefix)
    print(f"Saving {count} versions to the private archive under {prefix}")
    joint.gcloud("storage", "cp", "--recursive", "--no-clobber", *map(str, sorted(BACKUP.iterdir())), f"gs://{bucket}/{prefix}/")
    digest = joint.build("recovery-joint", "recovery.Dockerfile")
    if (image, old_prefix) != (digest, prefix):
        print(f"  The recovery job used {old_prefix} and {image}")
        joint.gcloud("run", "jobs", "update", name, *joint.RUN, "--image", digest,
                     "--update-env-vars", f"FILING_BACKUP_PREFIX={prefix}")
    print("Restoring it from the archive in a separate temporary database")
    passed, event, seconds = joint.execute(name)
    joint.expect("the backup restores", passed and event["event"] == "hosted_recovery_completed", event)
    if not joint.problems:
        datasets.write_json(RECOVERED, {"snapshot_id": record["snapshot_id"], "prefix": prefix})
        print(f"  Restored and checked {BASE} and {NEW} ({seconds}). The public site has not changed.")
    joint.finish()


def near_daily_run(now=None):
    """The source check starts at 19:15 New York and coverage at 19:30. Keep clear of both."""
    now = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo("America/New_York"))
    return 18 * 60 + 50 <= now.hour * 60 + now.minute < 19 * 60 + 45


def publish_stage():
    base, record, details, folder = local_release()
    if near_daily_run():
        joint.stop("The daily checks run between 19:15 and 19:45 New York. Try again after that. Nothing was changed.")
    if not RECOVERED.exists() or preparation.read_json(RECOVERED)["snapshot_id"] != record["snapshot_id"]:
        joint.stop("Run the recovery stage first.")
    require_base(live_catalog(), base)
    hosted_release.prepare(update.tool, folder, record, details)  # Checks the prepared database again.
    joint.gcloud("run", "jobs", "describe", joint.SOURCE_JOB, *joint.RUN, "--format=value(name)")
    before = coverage.public_catalog()
    print(f"Before: {before['version']}, verified through {before['verified_through']}, Treasury {before['treasury']}")
    if before["version"] != BASE:
        joint.stop(f"The public site is not serving {BASE}. Nothing was changed.")
    print("Reading every company from the public site (about a minute)")
    client = PublicApi()
    old = responses(client)
    reason = (f"Owner approved candidate {review_update.CANDIDATE[:12]} and publication. "
              "The filing date may step back until the next check.")
    with update.connect() as connection:
        result = hosted_release.publish(connection, update.DRILL, base, record, details, reason, allow_earlier_coverage=True)
    print(f"Published {result['version']} at {datetime.now(timezone.utc):%H:%M:%S} UTC. Undo it with the rollback stage.")

    passed, event, seconds = joint.execute(joint.SOURCE_JOB)
    joint.expect("the new source check succeeds", passed and event["event"] == "refresh_completed", event)
    print(f"  Source check {event.get('result', event['event'])} ({seconds})")
    passed, event, seconds = joint.execute(joint.COVERAGE_JOB)
    joint.expect("coverage is recorded", passed and event["event"] == "coverage_recorded", event)
    print(f"  Coverage {event.get('outcome', event['event'])} ({seconds}), {datetime.now(timezone.utc):%H:%M:%S} UTC")
    after = coverage.public_catalog()
    print(f"After: {after['version']}, verified through {after['verified_through']}, Treasury {after['treasury']}, "
          f"check {after['check']}")
    joint.expect("the public site serves the release", (after["version"], after["snapshot"], after["treasury"]) == (
        NEW, record["snapshot_id"], record["treasury_window"][1]), after)
    joint.expect("the verified date is not earlier than before",
                 (after["verified_through"] or "") >= (before["verified_through"] or before["filing_cutoff"]), after)

    print("Comparing every company with the earlier version (about two minutes)")
    changed = differences(old, responses(client))
    joint.expect("only date-based results changed", all(path.endswith(DATED) for path in changed), changed)
    print(f"  Results that changed: {', '.join(changed) or 'none'}")
    pinned = differences(old, responses(client, mode="platform_snapshot", dataset_version=BASE))
    joint.expect(f"the {BASE} archive is unchanged", not pinned, pinned)
    if joint.problems:
        print("The new version is still public. Tell Claude, or undo it with the rollback stage.")
    joint.finish()


def rollback_stage():
    with update.connect() as connection:
        hosted_release.activate(connection, update.DRILL, NEW, BASE, f"Owner approved returning to {BASE}")
    after = coverage.public_catalog()
    joint.expect(f"the public site serves {BASE}", after["version"] == BASE, after)
    print(f"Public site: {after['version']}, verified through {after['verified_through']}, Treasury {after['treasury']}")
    print("Coverage starts again after the next daily source check.")
    joint.finish()


STAGES = {"access": update.access_stage, "prepare": prepare_stage, "recovery": recovery_stage, "publish": publish_stage,
          "rollback": rollback_stage}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in STAGES:
        sys.exit("Usage: release_update.py " + "|".join(STAGES))
    for program in ("gcloud", "docker"):
        if not shutil.which(program):
            sys.exit(f"STOPPED. {program} was not found in this window.")
    if sys.argv[1] in ("prepare", "recovery", "publish") and joint.run("docker", "info", check=False).returncode:
        joint.stop("Open Docker Desktop, wait until it is running, then try again.")
    try:
        STAGES[sys.argv[1]]()
    except (KeyError, TypeError, ValueError, OSError, psycopg.Error, subprocess.CalledProcessError) as error:
        joint.stop(f"{str(error).splitlines()[0]}. Tell Claude before continuing.")


if __name__ == "__main__":
    main()
