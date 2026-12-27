"""Finish the hosted rehearsal: private access, a day-to-day advance, a safe pause, and the watchdog alert.

.local/phase2-python/bin/python infrastructure/rehearse_joint_checks.py alerts|check|run

`alerts` shows where each alert is delivered. `check` only reads settings and confirms that private addresses refuse anonymous
visitors. `run` writes one source check and
one coverage record to the rehearsal catalog, adds a private API version with no traffic, and sends one watchdog test alert.
"""

import base64
import json
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rehearse_joint as joint

PAUSED = "g14-paused"
DAILY = "filing-to-funding-source-check"
OVERDUE = "source_heartbeat_overdue"
ALERT_WAIT = 300


def listed(*command, **options):
    return json.loads(joint.gcloud(*command, "--format=json", **options).stdout or "[]")


def monitoring(path):
    auth = joint.gcloud("auth", "print-access-token", private=True).stdout.strip()
    status, text, _ = joint.fetch(f"https://monitoring.googleapis.com/v3/projects/{joint.PROJECT}/{path}", auth)
    if status != 200:
        joint.stop(f"The alert settings could not be read (status {status}). Nothing was changed.")
    return json.loads(text)


def watchdog():
    """Find the hourly watchdog job and return its name and its own arguments."""
    found = []
    for job in listed("run", "jobs", "list", *joint.RUN):
        container = job["spec"]["template"]["spec"]["template"]["spec"]["containers"][0]
        arguments = container.get("args") or []
        if "pipelines.hosted_heartbeat" in [*(container.get("command") or []), *arguments]:
            found.append((job["metadata"]["name"], arguments))
    if len(found) != 1 or "--drill" in found[0][1]:
        joint.stop(f"Expected one watchdog job and found {[name for name, _ in found]}. Nothing was changed.")
    return found[0]


def alert_route():
    """Find the overdue alert and the private subscription that receives it."""
    policies = [policy for policy in monitoring("alertPolicies?pageSize=100").get("alertPolicies", ())
                if OVERDUE in json.dumps(policy.get("conditions", ()))]
    if len(policies) != 1 or policies[0].get("enabled", True) is not True:
        joint.stop(f"Expected one enabled overdue alert and found {len(policies)}. Nothing was changed.")
    channels = {channel["name"]: channel for channel in
                monitoring("notificationChannels?pageSize=100").get("notificationChannels", ())}
    topics = {channels[name]["labels"].get("topic") for name in policies[0].get("notificationChannels", ())
              if name in channels and channels[name]["type"] == "pubsub"}
    subscriptions = [item["name"] for item in listed("pubsub", "subscriptions", "list", *joint.HERE)
                     if item["topic"] in topics and not item.get("pushConfig")]
    if not subscriptions:
        joint.stop("The overdue alert has no subscription that can be read. Nothing was changed.")
    return policies[0]["displayName"], subscriptions[0]


def alerts_stage():
    """Show each alert, its channels, and who can receive them. Email addresses are not printed."""
    def short(name):
        return (name or "none").rsplit("/", 1)[-1]

    channels = {channel["name"]: channel for channel in
                monitoring("notificationChannels?pageSize=100").get("notificationChannels", ())}
    for policy in monitoring("alertPolicies?pageSize=100").get("alertPolicies", ()):
        print(f"  Alert {policy['displayName']}: {'on' if policy.get('enabled', True) else 'OFF'}, "
              f"overdue check: {OVERDUE in json.dumps(policy.get('conditions', ()))}")
        for name in policy.get("notificationChannels", ()):
            channel = channels.get(name)
            print("    Channel: " + (f"{channel['type']}, {'on' if channel.get('enabled', True) else 'OFF'}, "
                                     f"topic {short(channel['labels'].get('topic'))}" if channel else "missing"))
        if not policy.get("notificationChannels"):
            print("    Channel: none")
    for topic in listed("pubsub", "topics", "list", *joint.HERE):
        print(f"  Topic {short(topic['name'])}")
    subscriptions = listed("pubsub", "subscriptions", "list", *joint.HERE)
    for item in subscriptions:
        print(f"  Subscription {short(item['name'])}: topic {short(item['topic'])}, state {item.get('state')}, "
              f"push {bool(item.get('pushConfig'))}, expires after {item.get('expirationPolicy', {}).get('ttl', 'never')} unused")
    if not subscriptions:
        print("  Subscriptions: none")


def check_access():
    services = listed("run", "services", "list", *joint.RUN)
    if not services:
        joint.stop("No Cloud Run services were found.")
    for service in services:
        name = service["metadata"]["name"]
        policy = listed("run", "services", "get-iam-policy", name, *joint.RUN) or {}
        members = {member for binding in policy.get("bindings", ()) if "run.invoker" in binding["role"]
                   for member in binding["members"]}
        joint.expect(f"{name} has no public invoker", not members & {"allUsers", "allAuthenticatedUsers"})
        addresses = {service["status"]["url"], *(item["url"] for item in service["status"]["traffic"] if item.get("url"))}
        answers = [joint.fetch(address + "/", None)[0] for address in sorted(addresses)]
        joint.expect(f"{name} refuses anonymous visitors", set(answers) <= {401, 403}, answers)
        print(f"  {name}: {len(addresses)} addresses, anonymous answers {sorted(set(answers))}, {len(members)} allowed callers")


def check_schedules():
    entries = listed("scheduler", "jobs", "list", *joint.HERE, "--location", joint.REGION)
    for entry in entries:
        name = entry["name"].rsplit("/", 1)[-1]
        print(f"  Schedule {name}: {entry['schedule']} {entry.get('timeZone', '')}, {entry['state']}")
        joint.expect("no schedule runs the coverage rehearsal", joint.COVERAGE_JOB not in json.dumps(entry.get("httpTarget", {})))
    daily = next((entry for entry in entries if entry["name"].endswith(f"/{DAILY}")), {})
    settings = tuple(daily.get(key) for key in ("schedule", "timeZone", "state"))
    joint.expect("the daily check is on at 19:15 New York", settings == ("15 19 * * *", "America/New_York", "ENABLED"), settings)


def check_stage():
    check_access()
    check_schedules()
    name, _ = watchdog()
    policy, subscription = alert_route()
    print(f"  Watchdog job: {name}")
    print(f"  Overdue alert: {policy}, delivered to {subscription.rsplit('/', 1)[-1]}")
    joint.finish()


def completed_day(now=None):
    """The last day that counts as complete. A day is complete at 06:00 New York on the next day."""
    now = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo("America/New_York"))
    return (now - timedelta(hours=6)).date() - timedelta(days=1)


def advance(auth):
    start, target = joint.page(auth), completed_day().isoformat()
    joint.show("Before", start, "no job")
    if not start["verified_through"] or start["verified_through"] >= target:
        joint.stop(f"Nothing can advance yet. The last complete day is {target}. Run this after 06:00 New York.")
    passed, event, seconds = joint.execute(joint.SOURCE_JOB, f"--args=--catalog-schema,{joint.DRILL}")
    joint.expect("the new check succeeds", passed and event["event"] == "refresh_completed", event)
    checked = joint.page(auth)
    joint.show("1. New source check", checked, seconds)
    joint.expect("a check alone does not move the date", checked["verified_through"] == start["verified_through"], checked)
    passed, event, seconds = joint.execute(joint.COVERAGE_JOB)
    view = joint.page(auth)
    joint.show("2. Coverage for the next day", view, seconds)
    joint.expect("the verified date moves to the last complete day", passed and event.get("outcome") == "extended" and (
        view["verified_through"] == target), event)
    kept = ("version", "snapshot", "treasury")
    joint.expect("the version and Treasury date stay", all(view[key] == start[key] for key in kept), view)


def pause(auth):
    # These need the project's Python environment. The alert helpers below do not.
    from pipelines.rehearse_update import DATED, differences, responses
    from rehearse_joint_update import PrivateApi

    serving, active = joint.traffic(), joint.page(auth)
    revision = f"{joint.SERVICE}-{PAUSED}"
    if not joint.exists("run", "revisions", "describe", revision, *joint.RUN):
        image = joint.gcloud("run", "revisions", "describe", f"{joint.SERVICE}-{joint.NEW}", *joint.RUN,
                             "--format=value(spec.containers[0].image)").stdout.strip()
        joint.gcloud("run", "deploy", joint.SERVICE, *joint.RUN, "--image", image, "--no-traffic", "--tag", PAUSED,
                     "--revision-suffix", PAUSED, "--update-env-vars", "FILING_ROLLBACK_DRILL=1,FILING_COVERAGE_LOG=0")
    paused = joint.page(auth, PAUSED)
    joint.show("3. Coverage paused", paused, "no job")
    joint.expect("a pause returns to the published date", paused["verified_through"] is None, paused)
    kept = ("version", "snapshot", "filing_cutoff", "treasury", "last_checked", "check")
    joint.expect("a pause changes nothing else", all(paused[key] == active[key] for key in kept), paused)
    changed = differences(responses(PrivateApi(auth)), responses(PrivateApi(auth, PAUSED)))
    joint.expect("a pause changes only date-based results", all(path.endswith(DATED) for path in changed), changed)
    print(f"     Results that changed while paused: {', '.join(changed) or 'none'}")
    resumed = joint.page(auth)
    joint.show("4. Coverage on again", resumed, "no job")
    joint.expect("no record is lost", resumed == active, resumed)
    joint.expect("traffic did not move", joint.traffic() == serving)
    joint.gcloud("run", "services", "update-traffic", joint.SERVICE, *joint.RUN, "--remove-tags", PAUSED)


def messages(subscription):
    """Read the waiting alert messages without acknowledging them."""
    found = []
    for item in listed("pubsub", "subscriptions", "pull", subscription, *joint.HERE, "--limit=50"):
        message = item["message"]
        published = datetime.fromisoformat(message["publishTime"][:19] + "+00:00")
        found.append((published, json.loads(base64.b64decode(message.get("data", "")) or "{}").get("incident", {})))
    return sorted(found, key=lambda item: item[0])


def delivered(policy, subscription, since):
    deadline = time.monotonic() + ALERT_WAIT
    while time.monotonic() < deadline:
        for published, incident in messages(subscription):
            if published >= since and incident.get("policy_name") == policy:
                return (published - since).total_seconds()
        time.sleep(10)
    return None


def test_watchdog(job, policy, subscription):
    name, arguments = job
    passed, event, seconds = joint.execute(name)
    joint.expect("the watchdog reads the live check", passed and event["event"] == "source_heartbeat_current", event)
    print(f"  5. Normal watchdog run ({seconds}): {event['event']}, last check {event['age_seconds'] or 0:.0f}s ago")
    since = datetime.now(timezone.utc).replace(microsecond=0)
    passed, event, seconds = joint.execute(name, "--args=" + ",".join([*arguments, "--drill"]))
    joint.expect("the test reports an overdue check", passed and event["event"] == OVERDUE and event["drill"] is True, event)
    print(f"  6. Overdue test ({seconds}): {event['event']}. Waiting up to five minutes for the alert")
    waited = delivered(policy, subscription, since)
    joint.expect("the overdue alert arrives", waited is not None)
    print("     Alert " + ("not received" if waited is None else f"received {waited:.0f}s after the test started"))


def run_stage():
    job, (policy, subscription) = watchdog(), alert_route()
    joint.source_settings()
    auth = joint.token()
    live = joint.page(auth, joint.CURRENT)
    advance(auth)
    pause(auth)
    test_watchdog(job, policy, subscription)
    final = joint.page(auth, joint.CURRENT)
    joint.expect("the live catalog did not change", final == live, (live, final))
    print(f"  Live catalog: {final['version']}, unchanged: {final == live}")
    joint.finish()


STAGES = {"alerts": alerts_stage, "check": check_stage, "run": run_stage}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in STAGES:
        sys.exit("Usage: rehearse_joint_checks.py " + "|".join(STAGES))
    if not shutil.which("gcloud"):
        sys.exit("STOPPED. The Google Cloud CLI (gcloud) was not found in this window.")
    STAGES[sys.argv[1]]()


if __name__ == "__main__":
    main()
