"""Release the previewed UK API to the public service. Each stage needs the owner's approval.

python3 infrastructure/release_uk.py prepare|live|rollback

`prepare` adds the new version with no public traffic and compares it with the current one. `live` repeats the comparison,
then moves public traffic. `rollback` returns to the previous version. No stage changes the website, database, or jobs.
Before a rollback, turn off FILING_UK_MARKET on the website and redeploy it.
"""

import json
import shutil
import sys
import time
from urllib.parse import urlencode

import preview_uk
import rehearse_joint as joint
from rehearse_joint_research import PUBLIC, requests, settings

PREVIEWED = f"ftf-api-rehearsal-{preview_uk.NEW}"
joint.SERVICE = "ftf-api-production"
OLD, NEW = f"{joint.SERVICE}-g151-live", f"{joint.SERVICE}-{preview_uk.NEW}"
CURRENT = f"https://{joint.SERVICE}-h4ymxtkbeq-uk.a.run.app"


def serving(expected):
    found = joint.traffic()
    if found != {expected: 100}:
        joint.stop(f"Public traffic is on {found}, not {expected}.")


def compare():
    """The current version is read at its public-service address, so it must be serving."""
    serving(OLD)
    previewed, _ = settings(PREVIEWED)
    _, before = settings(OLD)
    image, after = settings(NEW)
    changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    joint.expect("the image is the previewed one", image == previewed)
    joint.expect("only the UK setting differs", changed == ["FILING_UK_DATASETS"] and after.get("FILING_UK_DATASETS") == "1", changed)

    auth = joint.token()

    def unchanged(name, path, body=None):
        old, first, _ = joint.fetch(CURRENT + path, auth, body)
        new, second, _ = joint.request(preview_uk.NEW, path, auth, body)
        joint.expect(name + " is unchanged", (old, first) == (new, second) and old == 200, f"{old} -> {new}")

    for path in preview_uk.UNCHANGED:
        unchanged(path, path)
    catalog = json.loads(joint.fetch(CURRENT + "/api/v1/datasets", auth)[1])
    active = next(item for item in catalog["versions"] if item["version"] == catalog["active_version"])
    query = urlencode({"dataset_version": active["version"], "snapshot_id": active["snapshot_id"]})
    for name, (path, body) in requests().items():
        unchanged(name, f"{path}?{query}", body)
    print(f"  Answers compared: {len(preview_uk.UNCHANGED)} U.S. and Japan, {len(requests())} research")
    preview_uk.check_uk(auth)


def move(revision):
    joint.gcloud("run", "services", "update-traffic", joint.SERVICE, *joint.RUN, f"--to-revisions={revision}=100")
    serving(revision)
    print(f"Public traffic is on {revision}")
    time.sleep(5)


def public_site():
    for name, path in (("U.S.", "/api/v1/datasets"), ("Japan", "/api/v1/japan/datasets")):
        status, text, _ = joint.fetch(PUBLIC + path, None)
        active = json.loads(text)["active_version"] if status == 200 else None
        joint.expect(f"the public site serves {name} data", active is not None, status)
        print(f"  Public site, {name}: {active}")


def prepare_stage():
    serving(OLD)
    if not joint.exists("run", "revisions", "describe", NEW, *joint.RUN):
        image, _ = settings(PREVIEWED)
        print(f"Adding the previewed image to {joint.SERVICE} with no public traffic")
        joint.gcloud("run", "deploy", joint.SERVICE, *joint.RUN, "--image", image, "--no-traffic", "--tag", preview_uk.NEW,
                     "--revision-suffix", preview_uk.NEW, "--update-env-vars", "FILING_UK_DATASETS=1")
    print("Comparing it with the current public version (about two minutes)")
    compare()
    serving(OLD)
    print("Public traffic did not move.")


def live_stage():
    serving(OLD)
    if not joint.exists("run", "revisions", "describe", NEW, *joint.RUN):
        joint.stop("Run the prepare stage first.")
    print("Repeating the comparison before moving traffic (about two minutes)")
    compare()
    if joint.problems:
        print("Public traffic did not move.")
        return
    move(NEW)
    public_site()
    if joint.problems:
        print("To undo: python3 infrastructure/release_uk.py rollback")


def rollback_stage():
    move(OLD)
    public_site()


STAGES = {"prepare": prepare_stage, "live": live_stage, "rollback": rollback_stage}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in STAGES:
        sys.exit(__doc__)
    if not shutil.which("gcloud"):
        sys.exit("STOPPED. The Google Cloud CLI (gcloud) was not found in this window.")
    STAGES[sys.argv[1]]()
    joint.finish()


if __name__ == "__main__":
    main()
