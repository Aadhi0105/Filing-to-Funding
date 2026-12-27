"""Release the rehearsed API to the public service. Each stage needs the owner's approval.

python3 infrastructure/release_joint.py prepare|live|rollback

`prepare` adds the new version with no public traffic and compares it with the current one. `live` repeats the comparison, then
moves public traffic. `rollback` returns to the previous version. No stage changes the database, jobs, or schedule.
"""

import json
import shutil
import sys
import time
from urllib.parse import urlencode

import rehearse_joint as joint
from rehearse_joint_research import PUBLIC, requests, settings

REHEARSED = "ftf-api-rehearsal-g14-review"
joint.SERVICE = "ftf-api-production"
CHART = "Operating cash flow by year"
OLD, NEW = (f"{joint.SERVICE}-{name}" for name in (joint.CURRENT, joint.NEW))


def serving(expected):
    found = joint.traffic()
    if found != {expected: 100}:
        joint.stop(f"Public traffic is on {found}, not {expected}. Nothing was changed.")


def check_settings():
    """The new version may differ from the current one only in its image and the coverage setting."""
    rehearsed, _ = settings(REHEARSED)
    _, before = settings(OLD)
    image, after = settings(NEW)
    changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    joint.expect("the image is the rehearsed one", image == rehearsed)
    joint.expect("only the coverage setting differs", changed == ["FILING_COVERAGE_LOG"] and (
        after["FILING_COVERAGE_LOG"] == "1"), changed)
    joint.expect("the rehearsal catalog is not used", "FILING_ROLLBACK_DRILL" not in after)


def compare():
    check_settings()
    auth = joint.token()
    before, after = joint.page(auth, joint.CURRENT), joint.page(auth)
    kept = ("version", "snapshot", "filing_cutoff", "verified_through", "treasury", "last_checked", "check")
    joint.expect("the version and dates stay the same", all(before[key] == after[key] for key in kept), (before, after))
    joint.show("New version", after, "no traffic")
    catalog = json.loads(joint.request(joint.CURRENT, "/api/v1/datasets", auth)[1])
    active = next(item for item in catalog["versions"] if item["version"] == catalog["active_version"])
    query = urlencode({"dataset_version": active["version"], "snapshot_id": active["snapshot_id"]})
    for name, (path, body) in requests().items():
        (old, first, _), (new, second, _) = (joint.request(tag, f"{path}?{query}", auth, body)
                                             for tag in (joint.CURRENT, joint.NEW))
        detail = f"status {old} and {new}" if (old, new) != (200, 200) else joint.compare_text(first, second)
        joint.expect(f"{name} is unchanged", not detail, detail)
    print("  Research requests compared:", len(requests()))
    joint.compare_api()


def move(revision):
    joint.gcloud("run", "services", "update-traffic", joint.SERVICE, *joint.RUN, f"--to-revisions={revision}=100")
    serving(revision)
    print(f"Public traffic is on {revision}")
    time.sleep(5)


def public_site(chart):
    status, text, _ = joint.fetch(f"{PUBLIC}/api/v1/datasets", None)
    active = json.loads(text)["active_version"] if status == 200 else f"status {status}"
    joint.expect("the public site still shows v0006", active == "v0006", active)
    # The page reads the history on the server. The public proxy does not offer that route.
    status, text, _ = joint.fetch(f"{PUBLIC}/international/japan", None)
    shown = status == 200 and CHART in text
    joint.expect(f"the Japan chart is {'on' if chart else 'off'}", status == 200 and shown == chart, f"status {status}")
    print(f"  Public site: {active}, Japan chart {'on' if shown else 'off'}")


def prepare_stage():
    serving(OLD)
    if not joint.exists("run", "revisions", "describe", NEW, *joint.RUN):
        image, _ = settings(REHEARSED)
        print(f"Adding the rehearsed image to {joint.SERVICE} with no public traffic")
        joint.gcloud("run", "deploy", joint.SERVICE, *joint.RUN, "--image", image, "--no-traffic", "--tag", joint.NEW,
                     "--revision-suffix", joint.NEW, "--update-env-vars", "FILING_COVERAGE_LOG=1")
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
    public_site(True)
    if joint.problems:
        print("To undo: python3 infrastructure/release_joint.py rollback")


def rollback_stage():
    move(OLD)
    public_site(False)


STAGES = {"prepare": prepare_stage, "live": live_stage, "rollback": rollback_stage}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in STAGES:
        sys.exit("Usage: python3 infrastructure/release_joint.py " + "|".join(STAGES))
    if not shutil.which("gcloud"):
        sys.exit("STOPPED. The Google Cloud CLI (gcloud) was not found in this window.")
    STAGES[sys.argv[1]]()
    joint.finish()


if __name__ == "__main__":
    main()
