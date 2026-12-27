"""Turn on daily filing coverage for the live catalog. Each stage needs the owner's approval.

python3 infrastructure/release_coverage.py check|access|job|run|schedule|alert|pause

The job has its own identity, password, and database login. It can only add coverage records. It cannot change the published
data, the source checks, or the active version. `run` records coverage once, and `schedule` then repeats it every day. `alert`
sends the owner a message when the job fails or finds something to review, and sends one test message.
Secrets are never printed.
"""

import json
import shutil
import sys
import time
from datetime import datetime, timezone

import rehearse_joint as joint
import rehearse_joint_checks as checks
from rehearse_joint_research import PUBLIC

joint.PURPOSE, joint.DRILL = "live", "ftf_release"
joint.COVERAGE_JOB, joint.ACCOUNT = "filing-to-funding-coverage", "ftf-coverage-recorder"
joint.SECRET, joint.LOGIN = "ftf-runtime-coverage-live-db", "ftf_coverage_runner_b"
joint.IDENTITY = f"{joint.ACCOUNT}@{joint.PROJECT}.iam.gserviceaccount.com"
joint.LOGIN_DAYS = 90
JOB, SCHEDULE, DAILY = joint.COVERAGE_JOB, "filing-to-funding-daily-coverage", "filing-to-funding-source-check"
# The source check starts at 19:15 and has finished within 40 seconds. A late check makes coverage wait for the next day.
TIME, ZONE = "30 19 * * *", "America/New_York"
ALERT = "Daily coverage needs attention"
# The job logs a warning when a filing needs review or coverage falls behind, and an error when it fails.
ALERT_FILTER = (f'(resource.type="cloud_run_job" AND resource.labels.job_name="{JOB}" AND severity>=WARNING) OR '
                f'(resource.type="cloud_scheduler_job" AND resource.labels.job_id="{SCHEDULE}" AND severity>=ERROR)')
LOCATION = (*joint.HERE, "--location", joint.REGION)
PAGES = ("companies", "overview", "peers?duration=annual", "funding/curve",
         "companies/0000049826/analysis?fiscal_year=2026&quarter=2", "companies/0000029905/analysis?fiscal_year=2025&duration=annual")


def there(kind):
    return joint.exists(*{"identity": ("iam", "service-accounts", "describe", joint.IDENTITY, *joint.HERE),
                          "password": ("secrets", "describe", joint.SECRET, *joint.HERE),
                          "job": ("run", "jobs", "describe", JOB, *joint.RUN),
                          "schedule": ("scheduler", "jobs", "describe", SCHEDULE, *LOCATION)}[kind])


def daily_check():
    """Read the existing daily schedule and the identity that starts it."""
    found = json.loads(joint.gcloud("scheduler", "jobs", "describe", DAILY, *LOCATION, "--format=json").stdout)
    account = found.get("httpTarget", {}).get("oauthToken", {}).get("serviceAccountEmail")
    if found.get("state") != "ENABLED" or (found.get("schedule"), found.get("timeZone")) != ("15 19 * * *", ZONE) or not account:
        joint.stop(f"{DAILY} is not set up as expected. Nothing was changed.")
    return account


def public_catalog():
    status, text, _ = joint.fetch(f"{PUBLIC}/api/v1/datasets", None)
    if status != 200:
        joint.stop(f"The public site returned {status}.")
    catalog = json.loads(text)
    active = next(item for item in catalog["versions"] if item["version"] == catalog["active_version"])
    refresh = catalog["refresh"]
    if "coverage_outcome" not in refresh:
        joint.stop("The public API does not read coverage yet. Nothing was changed.")
    return {"version": active["version"], "snapshot": active["snapshot_id"], "filing_cutoff": active["filing_cutoff"],
            "treasury": active["treasury_end"], "last_checked": refresh["source_success_at"],
            "check": refresh["source_status"], "verified_through": active.get("verified_through"),
            "coverage": refresh["coverage_outcome"]}


def results():
    """Read what visitors see, without the dates that describe the release."""
    found = {}
    for path in PAGES:
        status, text, _ = joint.fetch(f"{PUBLIC}/api/v1/{path}", None)
        value = json.loads(text)
        if isinstance(value, dict):
            value.pop("context", None)
        found[path] = status, value
    return found


def check_stage():
    joint.source_settings()
    daily_check()
    catalog = public_catalog()
    print("Ready. Nothing was changed.")
    print(f"  Public site: {catalog['version']}, verified through {catalog['verified_through']}, "
          f"last checked {catalog['last_checked']}, check {catalog['check']}")
    for kind in ("identity", "password", "job", "schedule"):
        print(f"  {kind}: {'already there' if there(kind) else 'not created yet'}")


def record():
    passed, event, seconds = joint.execute(JOB)
    if not passed or event["event"] != "coverage_recorded":
        joint.stop(f"Coverage was not recorded ({event.get('error_type', event['event'])}). Tell Claude before continuing.")
    print(f"  {event['outcome']}, record {event['sequence']}, verified through {event['verified_through']}, "
          f"filings needing attention {len(event['findings'])} ({seconds})")
    return event


def run_stage():
    if not there("job"):
        joint.stop("Finish the access and job stages first.")
    before, pages = public_catalog(), results()
    if before["check"] not in ("ok", "review_required"):
        joint.stop(f"The last source check is {before['check']}. Nothing was changed.")
    event, repeat = record(), record()
    joint.expect("a repeat adds no record", repeat["sequence"] == event["sequence"], repeat)
    after = public_catalog()
    joint.expect("the public site shows the recorded date", after["verified_through"] == event["verified_through"], after)
    kept = ("version", "snapshot", "filing_cutoff", "treasury", "last_checked", "check")
    joint.expect("the version and other dates stay the same", all(before[key] == after[key] for key in kept), after)
    later = results()
    changed = [path for path in PAGES if pages[path] != later[path] or later[path][0] != 200]
    joint.expect("no published result changed", not changed, changed)
    print(f"  Public site: {after['version']}, verified through {after['verified_through']}, results compared {len(PAGES)}")


def schedule_stage():
    account = daily_check()
    if not there("job") or not public_catalog()["verified_through"]:
        joint.stop("Finish the run stage first.")
    joint.gcloud("run", "jobs", "add-iam-policy-binding", JOB, *joint.RUN, "--member", f"serviceAccount:{account}",
                 "--role", "roles/run.invoker")
    if not there("schedule"):
        joint.gcloud("scheduler", "jobs", "create", "http", SCHEDULE, *LOCATION, "--schedule", TIME, "--time-zone", ZONE,
                     "--http-method", "POST", "--oauth-service-account-email", account, "--uri",
                     f"https://run.googleapis.com/v2/projects/{joint.PROJECT}/locations/{joint.REGION}/jobs/{JOB}:run")
    found = json.loads(joint.gcloud("scheduler", "jobs", "describe", SCHEDULE, *LOCATION, "--format=json").stdout)
    if found["state"] == "PAUSED":
        joint.gcloud("scheduler", "jobs", "resume", SCHEDULE, *LOCATION)
        found = json.loads(joint.gcloud("scheduler", "jobs", "describe", SCHEDULE, *LOCATION, "--format=json").stdout)
    joint.expect("the daily schedule is on", (found["state"], found["schedule"], found["timeZone"]) == ("ENABLED", TIME, ZONE), found)
    print(f"{SCHEDULE} runs every day at 19:30 New York, 15 minutes after the source check")


def alert_stage():
    if not there("schedule"):
        joint.stop("Finish the schedule stage first.")
    route, subscription = checks.alert_route()
    policies = checks.monitoring("alertPolicies?pageSize=100")["alertPolicies"]
    auth = joint.gcloud("auth", "print-access-token", private=True).stdout.strip()
    if not any(policy["displayName"] == ALERT for policy in policies):
        channels = next(policy["notificationChannels"] for policy in policies if policy["displayName"] == route)
        status, text, _ = joint.fetch(f"https://monitoring.googleapis.com/v3/projects/{joint.PROJECT}/alertPolicies", auth, {
            "displayName": ALERT, "combiner": "OR", "enabled": True, "notificationChannels": channels,
            "documentation": {"mimeType": "text/markdown", "content": (
                "The daily coverage job failed, or a filing needs review. The public site keeps the last verified date.")},
            "conditions": [{"displayName": "Coverage warning or failure", "conditionMatchedLog": {"filter": ALERT_FILTER}}],
            "alertStrategy": {"notificationRateLimit": {"period": "3600s"}, "autoClose": "1800s"}})
        if status != 200:
            joint.stop(f"The alert was not created (status {status}): {text[:200]}")
        print(f"Created the alert '{ALERT}' with {len(channels)} channels, the same as '{route}'. Waiting two minutes")
        time.sleep(120)
    since = datetime.now(timezone.utc).replace(microsecond=0)
    status, text, _ = joint.fetch("https://logging.googleapis.com/v2/entries:write", auth, {"entries": [{
        "logName": f"projects/{joint.PROJECT}/logs/coverage-alert-test", "severity": "WARNING",
        "resource": {"type": "cloud_run_job", "labels": {
            "project_id": joint.PROJECT, "location": joint.REGION, "job_name": JOB}},
        "jsonPayload": {"event": "coverage_alert_test", "message": "Test only. Nothing is wrong."}}]})
    if status != 200:
        joint.stop(f"The test message was not written (status {status}): {text[:200]}")
    print("Sent a test message. Waiting up to five minutes for the alert")
    waited = checks.delivered(ALERT, subscription, since)
    joint.expect("the test alert arrives", waited is not None)
    if waited is not None:
        print(f"Alert received {waited:.0f}s after the test. An email should arrive too")
        return
    # Show where the message stopped. This only reads.
    logs = joint.gcloud("logging", "read", ALERT_FILTER, *joint.HERE, "--freshness=1h", "--limit=20", "--format=json").stdout
    for entry in json.loads(logs or "[]"):
        print(f"  Matching log: {entry['timestamp'][:19]}, {entry.get('severity')}, {entry['resource']['type']}, "
              f"{entry.get('jsonPayload', {}).get('event', 'no event')}")
    policy = next(item for item in checks.monitoring("alertPolicies?pageSize=100")["alertPolicies"] if item["displayName"] == ALERT)
    print(f"  Alert: enabled {policy.get('enabled')}, created {policy.get('creationRecord', {}).get('mutateTime', '')[:19]}, "
          f"channels {len(policy.get('notificationChannels', ()))}, problem {policy.get('validity', 'none')}")
    print(f"  Filter kept as written: {policy['conditions'][0].get('conditionMatchedLog', {}).get('filter') == ALERT_FILTER}")
    for message in checks.messages(subscription):
        print(f"  Alert message: {message[0]:%H:%M:%S} UTC, {message[1].get('policy_name')}, {message[1].get('state')}")


def pause_stage():
    joint.gcloud("scheduler", "jobs", "pause", SCHEDULE, *LOCATION)
    print("Daily coverage is paused. The public site keeps the last verified date and no record is deleted.")


STAGES = {"check": check_stage, "access": joint.access_stage, "job": joint.job_stage, "run": run_stage,
          "schedule": schedule_stage, "alert": alert_stage, "pause": pause_stage}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in STAGES:
        sys.exit("Usage: python3 infrastructure/release_coverage.py " + "|".join(STAGES))
    if not shutil.which("gcloud"):
        sys.exit("STOPPED. The Google Cloud CLI (gcloud) was not found in this window.")
    with joint.LOG.open("a") as log:
        log.write(f"\n=== coverage {sys.argv[1]} {datetime.now(timezone.utc).isoformat()}\n")
    joint.token()
    STAGES[sys.argv[1]]()
    joint.finish()


if __name__ == "__main__":
    main()
