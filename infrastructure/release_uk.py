"""Preview and release the corrected UK history, uk-v0003. Each stage needs the owner's approval.

python3 infrastructure/release_uk.py preview|prepare|live|rollback

`preview` adds a private version to the rehearsal service. `prepare` adds the previewed image to the public service with
no public traffic. `live` repeats the checks, then moves public traffic. `rollback` steps back one UK release from
whichever version is serving. It never removes the UK market. No stage changes the website, database, or jobs.
"""

import json
import shutil
import sys
import time
from datetime import date, timedelta
from urllib.parse import urlencode

import rehearse_joint as joint
from preview_uk import UNCHANGED
from rehearse_joint_research import PUBLIC, requests, settings

joint.COMMIT = "82bff54ba0b4939bfadceda2aff8cd3e965be3ce"
PUBLIC_SERVICE, PRIVATE_SERVICE = "ftf-api-production", "ftf-api-rehearsal"
CURRENT = f"https://{PUBLIC_SERVICE}-h4ymxtkbeq-uk.a.run.app"
# The private service has its own rehearsal copy of the U.S. data, so it is compared with its previous UK version.
PRIVATE_CURRENT = f"https://g155-uk-history---{PRIVATE_SERVICE}-h4ymxtkbeq-uk.a.run.app"
TAG = "g156-uk"
OLD, NEW = f"{PUBLIC_SERVICE}-g155-uk-history", f"{PUBLIC_SERVICE}-{TAG}"
# The version before each UK release. The older one serves uk-v0001 and its charts.
STEP_BACK = {NEW: OLD, OLD: f"{PUBLIC_SERVICE}-g155-uk-compat"}
VERSION = "uk-v0003"
CANDIDATE = json.loads((joint.ROOT / "pipelines/uk_corrected_candidate.json").read_bytes())
ACTIVE = f"FILING_UK_ACTIVE_VERSION={VERSION}"
COSTAIN = "213800PKIJBZ2EDTKC88"


def serving(expected):
    joint.SERVICE = PUBLIC_SERVICE
    found = joint.traffic()
    if found != {expected: 100}:
        joint.stop(f"Public traffic is on {found}, not {expected}.")


def compare(service):
    """Compare a version with the one before it on the same service."""
    if service == PUBLIC_SERVICE:
        serving(OLD)
    current = CURRENT if service == PUBLIC_SERVICE else PRIVATE_CURRENT
    joint.SERVICE = service
    auth = joint.token()

    def unchanged(name, path, body=None):
        old, first, _ = joint.fetch(current + path, auth, body)
        new, second, _ = joint.request(TAG, path, auth, body)
        if path.startswith("/api/v1/uk/history") and new == 200:
            answer = json.loads(second)
            added = [point.pop("basis_change", "missing") for metric in answer["metrics"] for point in metric["points"]]
            joint.expect(name + " has no new breaks", set(added) == {None})
            first, second = json.loads(first), answer
        joint.expect(name + " is unchanged", (old, first) == (new, second) and old == 200, f"{old} -> {new}")

    uk = [f"/api/v1/uk/liquidity?dataset_version={version}&period_end={year}-12-31"
          for version, years in (("uk-v0001", (2024, 2025)), ("uk-v0002", range(2020, 2026))) for year in years]
    uk += [f"/api/v1/uk/history?dataset_version=uk-v0002&ticker={issuer['ticker']}"
           for issuer in CANDIDATE["issuers"].values()]
    for path in (*UNCHANGED, *uk):
        unchanged(path, path)
    print(f"  Answers compared: {len(UNCHANGED)} U.S. and Japan, {len(uk)} archived UK")
    if service == PUBLIC_SERVICE:
        catalog = json.loads(joint.fetch(current + "/api/v1/datasets", auth)[1])
        active = next(item for item in catalog["versions"] if item["version"] == catalog["active_version"])
        query = urlencode({"dataset_version": active["version"], "snapshot_id": active["snapshot_id"]})
        for name, (path, body) in requests().items():
            unchanged(name, f"{path}?{query}", body)
    check_corrected(auth)


def check_corrected(auth):
    def read(path):
        status, text, seconds = joint.request(TAG, "/api/v1/uk/" + path, auth)
        times.append(seconds)
        return json.loads(text) if status == 200 else {}

    def issuers(period_end, cutoff):
        found = read(f"liquidity?dataset_version={VERSION}&period_end={period_end}&filed_by={cutoff}")
        return {issuer["lei"]: issuer for issuer in found.get("issuers", [])}

    times = []
    catalog = read("datasets")
    joint.expect("the active UK dataset is the corrected one",
                 [(item["version"], item["snapshot_id"]) for item in catalog.get("versions", []) if item["status"] == "active"]
                 == [(VERSION, CANDIDATE["candidate_id"])])
    joint.expect("all three UK versions are listed", len(catalog.get("versions", [])) == 3)
    for report in CANDIDATE["reports"]:
        received = date.fromisoformat(report["eligible_on"])
        label = f"{CANDIDATE['issuers'][report['lei']]['ticker']} {report['period_end'][:4]}"
        early = issuers(report["period_end"], received - timedelta(days=1)).get(report["lei"])
        shown = issuers(report["period_end"], received).get(report["lei"])
        joint.expect(label + " is withheld the day before", early is not None and not early["facts"])
        joint.expect(label + " matches on the receipt day", shown is not None and
                     {key: fact["amount_gbp_millions"] for key, fact in shown["facts"].items()} ==
                     {key: fact["amount"] for key, fact in report["facts"].items()})
    for cutoff, expected in (("2025-05-27", []), ("2025-05-28", ["306.6", "398.1", "69.8"])):
        later = issuers("2023-12-31", cutoff).get(COSTAIN, {}).get("later_comparatives")
        joint.expect(f"Costain's restated 2023 figures on {cutoff}", later is not None and
                     sorted(item["amount_gbp_millions"] for item in later) == expected)
    for lei, issuer in CANDIDATE["issuers"].items():
        reasons = {(report["period_end"], item["metric"]): item["reason"] for report in CANDIDATE["reports"]
                   if report["lei"] == lei for item in report["basis_changes"]}
        history = read(f"history?dataset_version={VERSION}&ticker={issuer['ticker']}")
        shown = {(point["period_end"], metric["metric"]): point["basis_change"] for metric in history.get("metrics", [])
                 for point in metric["points"] if point["basis_change"]}
        joint.expect(f"{issuer['ticker']} breaks only for reviewed reasons", bool(history) and shown == reasons)
    for path in ("datasets", "liquidity", "history?ticker=COST"):
        status = joint.request(TAG, "/api/v1/uk/" + path, None)[0]
        joint.expect("anonymous access is blocked", status in (401, 403), status)
    times.sort()
    print(f"  UK reports checked: {len(CANDIDATE['reports'])}. Median answer {times[len(times) // 2]:.2f}s, slowest {times[-1]:.2f}s")


def preview_stage():
    joint.SERVICE = PRIVATE_SERVICE
    before = joint.traffic()
    if not joint.exists("run", "revisions", "describe", f"{PRIVATE_SERVICE}-{TAG}", *joint.RUN):
        if joint.run("docker", "info", check=False).returncode:
            joint.stop("Open Docker Desktop, wait until it is running, then try again.")
        image = joint.build("api-uk-corrected", "api.Dockerfile")
        print(f"Adding it to {PRIVATE_SERVICE} with no default traffic")
        joint.gcloud("run", "deploy", PRIVATE_SERVICE, *joint.RUN, "--image", image, "--no-traffic", "--tag", TAG,
                     "--revision-suffix", TAG, "--update-env-vars", "FILING_UK_DATASETS=1," + ACTIVE)
    if joint.traffic() != before:
        joint.stop("Default traffic on the private service changed. Tell Claude before continuing.")
    print("Checking it (about three minutes)")
    compare(PRIVATE_SERVICE)


def prepare_stage():
    serving(OLD)
    image, _ = settings(f"{PRIVATE_SERVICE}-{TAG}")
    if not joint.exists("run", "revisions", "describe", NEW, *joint.RUN):
        print(f"Adding the previewed image to {PUBLIC_SERVICE} with no public traffic")
        joint.gcloud("run", "deploy", PUBLIC_SERVICE, *joint.RUN, "--image", image, "--no-traffic", "--tag", TAG,
                     "--revision-suffix", TAG, "--update-env-vars", ACTIVE)
    check_release(image)
    serving(OLD)
    print("Public traffic did not move.")


def check_release(previewed):
    print("Comparing it with the current public version (about three minutes)")
    _, before = settings(OLD)
    image, after = settings(NEW)
    changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    joint.expect("the image is the previewed one", image == previewed)
    joint.expect("only the active UK version differs",
                 changed == ["FILING_UK_ACTIVE_VERSION"] and after[changed[0]] == VERSION, changed)
    compare(PUBLIC_SERVICE)


def move(revision):
    joint.SERVICE = PUBLIC_SERVICE
    joint.gcloud("run", "services", "update-traffic", PUBLIC_SERVICE, *joint.RUN, f"--to-revisions={revision}=100")
    serving(revision)
    print(f"Public traffic is on {revision}")
    time.sleep(5)


def public_site():
    for name, path in (("U.S.", "/api/v1/datasets"), ("Japan", "/api/v1/japan/datasets"), ("UK", "/api/v1/uk/datasets")):
        status, text, _ = joint.fetch(PUBLIC + path, None)
        active = json.loads(text)["active_version"] if status == 200 else None
        joint.expect(f"the public site serves {name} data", active is not None, status)
        print(f"  Public site, {name}: {active}")


def live_stage():
    serving(OLD)
    if not joint.exists("run", "revisions", "describe", NEW, *joint.RUN):
        joint.stop("Run the prepare stage first.")
    check_release(settings(f"{PRIVATE_SERVICE}-{TAG}")[0])
    if joint.problems:
        print("Public traffic did not move.")
        return
    move(NEW)
    public_site()
    if joint.problems:
        print("To undo: python3 infrastructure/release_uk.py rollback")


def rollback_stage():
    joint.SERVICE = PUBLIC_SERVICE
    found = joint.traffic()
    current = next(iter(found)) if len(found) == 1 else None
    if current not in STEP_BACK:
        joint.stop(f"Public traffic is on {found}. There is no reviewed UK version to step back to.")
    move(STEP_BACK[current])
    public_site()


STAGES = {"preview": preview_stage, "prepare": prepare_stage, "live": live_stage, "rollback": rollback_stage}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in STAGES:
        sys.exit(__doc__)
    if not shutil.which("gcloud"):
        sys.exit("STOPPED. The Google Cloud CLI (gcloud) was not found in this window.")
    STAGES[sys.argv[1]]()
    joint.finish()


if __name__ == "__main__":
    main()
