"""Rehearse publishing, repeating, and rolling back a candidate in a private copy of the local catalog."""

import argparse
import json
import os
import shutil
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep

from fastapi.testclient import TestClient

from apps.api import dataset_access, main as api
from pipelines import prepare_peer_candidate as preparation, publish_dataset as datasets, refresh_dataset
from pipelines import release_update_candidate as release, update_publication
from pipelines.prepare_update_candidate import coverage_packet, run_checks

LOCAL = datasets.ROOT / ".local"
# These pages answer for a date, so a later coverage date can change them without a data change.
DATED = ("funding/curve", "debt-notes")


def responses(client, **selection):
    """Collect what readers see for every company: periods, latest quarter, filings, debt notes, overview, and rates."""
    found = {}

    def get(path, **parameters):
        response = client.get(f"/api/v1/{path}", params={**parameters, **selection})
        while response.status_code == 429:  # The API's own request limit applies here too.
            sleep(int(response.headers["Retry-After"]))
            response = client.get(f"/api/v1/{path}", params={**parameters, **selection})
        if response.status_code != 200:
            raise ValueError(f"{path} returned {response.status_code}")
        found[path] = response.json()
        return found[path]

    for company in get("companies")["companies"]:
        period = get(f"companies/{company['cik']}/periods")["periods"][0]
        get(f"companies/{company['cik']}/analysis", fiscal_year=period["fiscal_year"], quarter=period["quarter"])
        get(f"companies/{company['cik']}/filings")
        get(f"companies/{company['cik']}/debt-notes")
    get("overview")
    get("funding/curve")
    return found


def differences(before, after):
    """Name the responses whose content changed, ignoring the dates and version that describe the release."""
    def content(value):
        return {key: item for key, item in value.items() if key != "context"} if value else None
    return sorted(path for path in before.keys() | after.keys() if content(before.get(path)) != content(after.get(path)))


def summary(found):
    context, curve = found["overview"]["context"], found["funding/curve"]["curve"]
    return {"version": context["dataset_version"], "filing_cutoff": context["filing_cutoff"],
            "treasury_date": curve["observation_date"], "ten_year_percent": curve["ten_year_percent"]}


@contextmanager
def serving(directory):
    original = dataset_access.DATASETS
    dataset_access.DATASETS = directory
    try:
        yield TestClient(api.app)
    finally:
        dataset_access.DATASETS = original


def refused(action, reason):
    try:
        action()
    except ValueError as error:
        if reason in str(error):
            return
        raise
    raise ValueError(f"The rehearsal expected a refusal: {reason}")


def rehearse(catalog, packet_dir, prepare, *, tool=datasets.tool_command, checks=None, report=print):
    packet = coverage_packet(packet_dir)
    base = datasets.catalog_entry(datasets.read_catalog(catalog))
    original_catalog = (catalog / "catalog.json").read_bytes()
    os.environ.pop("FILING_ANALYST_BACKGROUND_ORIGIN", None)  # A rehearsal never dispatches alerts.
    with TemporaryDirectory(prefix=".update-rehearsal-", dir=LOCAL) as folder:
        root = Path(folder)
        directory = root / "datasets"
        refresh_dataset.backup(catalog, directory)
        (directory / refresh_dataset.BACKUP).unlink()
        decision = root / "decision.json"
        datasets.write_json(decision, release.review_template(packet) | {
            "reviewer": "Rehearsal", "decision": "approve", "notes": "Rehearsal only. This is not a publication approval.",
            "accepted_limits": list(release.limits(packet)),
        })
        created = None
        with serving(directory) as client:
            try:
                before = responses(client)
                report("before", summary(before))
                refused(lambda: release.release(directory, packet_dir, decision, "v0000", prepare=prepare), "serving release")
                damaged = root / "damaged"
                shutil.copytree(packet_dir, damaged)
                (damaged / "candidate.dump").write_bytes(b"damaged")
                refused(lambda: release.release(directory, damaged, decision, base["version"], prepare=prepare), "checksum mismatch")
                if differences(before, responses(client)):
                    raise ValueError("A refused candidate changed the public responses")
                report("failed_candidate", {"refused": 2, "serving": base["version"]})

                def prepare_tracked(directory, record, details):
                    nonlocal created
                    if record["version"] != base["version"]:
                        created = dataset_access.dataset_from_record(record, details).database
                    prepare(directory, record, details)

                attempt = release.release(directory, packet_dir, decision, base["version"], prepare=prepare_tracked)
                version = attempt["active_version"]
                after = responses(client)
                changed = differences(before, after)
                if not packet["evidence"].get("filings_added") and [path for path in changed if not path.endswith(DATED)]:
                    raise ValueError("Company results changed without a new filing")
                report("published", summary(after) | {"changed_responses": changed})
                record = datasets.catalog_entry(datasets.read_catalog(directory))
                archive, details = datasets.snapshot_details(directory, record["snapshot_id"])
                names = checks or update_publication.recovery_checks(details["input_hashes"])
                with preparation.candidate_database(tool) as database:
                    preparation.restore(tool, archive / "snapshot.dump", database)
                    run_checks(tool, database, names, preparation.read_json(archive / update_publication.FILENAME)["updates"])
                report("recovered", {"version": version, "checks": names, "row_counts": record["row_counts"]})

                history = datasets.read_catalog(directory)
                repeat = release.release(directory, packet_dir, decision, base["version"], prepare=prepare)
                if repeat["publication"] != "already_active" or datasets.read_catalog(directory) != history:
                    raise ValueError("A repeated request changed the catalog")
                report("repeated", {"publication": repeat["publication"], "versions": len(history["versions"])})

                archived = responses(client, mode="platform_snapshot", dataset_version=base["version"])
                pinned = differences(before, archived)
                for expected, target, reference in ((version, base["version"], before), (base["version"], version, after)):
                    with datasets.publication_lock(directory):
                        moved = datasets.read_catalog(directory)
                        if moved["active_version"] != expected:
                            raise ValueError("The rehearsal catalog changed unexpectedly")
                        moved["active_version"] = target
                        datasets.write_json(directory / "catalog.json", moved)
                    current = responses(client)
                    if current != reference:
                        raise ValueError(f"Moving to {target} did not restore its responses")
                    report("rolled_back" if target == base["version"] else "restored", summary(current))
                if pinned or datasets.read_catalog(directory) != history:
                    raise ValueError("The archived release or the version history changed")
                report("archive_intact", {"version": base["version"], "versions": len(history["versions"])})
            finally:
                if created:
                    exists = [f"ftf_api_{row['version']}_{row['snapshot_id'][:12]}" for row in datasets.read_catalog(catalog)["versions"]]
                    if created not in exists:
                        datasets.run(tool("dropdb", "--if-exists", created))
    if (catalog / "catalog.json").read_bytes() != original_catalog:
        raise ValueError("The real catalog changed during the rehearsal")


def main():
    from apps.api.prepare_local import prepare_record

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--directory", type=Path, default=datasets.DATASETS)
    args = parser.parse_args()
    steps = []

    def report(step, values):
        steps.append({"step": step, **values})
        print(json.dumps(steps[-1]), flush=True)

    try:
        rehearse(args.directory.resolve(), args.candidate.resolve(), prepare_record, report=report)
    except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Update rehearsal: {error}\n")


if __name__ == "__main__":
    main()
