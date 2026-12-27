"""Rehearse the Japan history API and daily coverage on private Google Cloud resources, one approved stage at a time.

python3 infrastructure/rehearse_joint.py check|api|access|job|run|remove

Only the rehearsal catalog is written. The public API, the live catalog, the daily schedule, and traffic stay as they are.
Secrets are never printed.
"""

import base64
import csv
import hashlib
import hmac
import io
import json
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

COMMIT = "a1476bc287edf046c6c01350b0c8f18383d0f936"
PROJECT, REGION = "filing-to-funding", "us-east4"
SERVICE, CURRENT, NEW = "ftf-api-rehearsal", "g14a-history", "g14-joint"
SOURCE_JOB, COVERAGE_JOB = "filing-to-funding-refresh", "ftf-coverage-rehearsal"
SECRET, ACCOUNT, LOGIN = "ftf-runtime-coverage-db", "ftf-coverage-rehearsal", "ftf_coverage_runner_a"
IDENTITY = f"{ACCOUNT}@{PROJECT}.iam.gserviceaccount.com"
REGISTRY = f"{REGION}-docker.pkg.dev/{PROJECT}/ftf-private"
DRILL = "ftf_release_drill"
PURPOSE = "rehearsal"
LOGIN_DAYS = 14
ROOT = Path(__file__).resolve().parents[1]
LOG = Path.home() / "g14-joint-rehearsal.log"
HERE = ("--project", PROJECT)
RUN = (*HERE, "--region", REGION)
NEW_FIELDS = {"verified_through", "filings_awaiting_review", "treasury_available_through", "coverage_outcome",
              "coverage_checked_at"}
problems = []


def stop(message):
    sys.exit(f"STOPPED. {message}\nDetails: {LOG}")


def run(*command, data=None, check=True, private=False):
    """Run a command. Keep its output in the log unless it is private."""
    done = subprocess.run(command, input=data, capture_output=True, text=True)
    with LOG.open("a") as log:
        log.write(f"$ {' '.join(command)}\n{'(private)' if private else done.stdout[-4000:]}\n{done.stderr[-4000:]}\n")
    if check and done.returncode:
        lines = done.stderr.strip().splitlines() or ["No message"]
        stop(f"{' '.join(command[:4])} failed: {lines[-1][:300]}")
    return done


def gcloud(*arguments, **options):
    return run("gcloud", *arguments, "--quiet", **options)


def exists(*describe):
    done = gcloud(*describe, "--format=value(name)", check=False)
    if done.returncode and not re.search(r"NOT_FOUND|not found|Cannot find|does not exist|Unknown service account", done.stderr):
        stop(f"{' '.join(describe[:3])} could not be read. Check the account with: gcloud auth list")
    return done.returncode == 0


def source_settings():
    """Read the connection settings of the daily source check. Secret values are not read."""
    job = json.loads(gcloud("run", "jobs", "describe", SOURCE_JOB, *RUN, "--format=json").stdout)
    try:
        task = job["spec"]["template"]["spec"]["template"]["spec"]
        container = task["containers"][0]
        env = {item["name"]: item.get("value") for item in container["env"]}
        files = {}
        volumes = {volume["name"]: volume["secret"] for volume in task["volumes"] if "secret" in volume}
        for mount in container["volumeMounts"]:
            secret = volumes.get(mount["name"])
            for item in (secret or {}).get("items", ()):
                files[f"{mount['mountPath'].rstrip('/')}/{item['path']}"] = (secret["secretName"], item["key"])
        authority = env["FILING_DB_CA_FILE"]
        settings = {"host": env["FILING_DB_HOST"], "bucket": env["FILING_ARCHIVE_BUCKET"], "ca_file": authority,
                    "ca_secret": files[authority][0], "ca_version": files[authority][1],
                    "login": LOGIN + "." + env["FILING_SOURCE_DB_USER"].split(".", 1)[1]}
    except (KeyError, IndexError, TypeError) as error:
        stop(f"The {SOURCE_JOB} job is not set up as expected ({type(error).__name__}: {error}). Nothing was changed.")
    if container.get("command") or container.get("args"):
        stop(f"The {SOURCE_JOB} job has its own command, so its rehearsal options cannot be set safely.")
    return settings


def traffic():
    service = json.loads(gcloud("run", "services", "describe", SERVICE, *RUN, "--format=json").stdout)
    return {item["revisionName"]: item["percent"] for item in service["status"]["traffic"] if item.get("percent")}


def token():
    return gcloud("auth", "print-identity-token", private=True).stdout.strip()


def request(tag, path, auth, body=None):
    return fetch(f"https://{tag}---{SERVICE}-h4ymxtkbeq-uk.a.run.app{path}", auth, body)


def fetch(url, auth, body=None):
    time.sleep(0.5)
    # The token goes through standard input, so it does not appear in the process list.
    config = [f'url = "{url}"', "silent", "show-error", "max-time = 60"]
    if auth:
        config.append(f'header = "Authorization: Bearer {auth}"')
    if body is not None:
        config += ['header = "Content-Type: application/json"', "data = " + json.dumps(json.dumps(body))]
    with tempfile.NamedTemporaryFile() as reply:
        done = subprocess.run(["curl", "-K", "-", "-o", reply.name, "-w", "%{http_code} %{time_total}"],
                              input="\n".join(config), capture_output=True, text=True)
        if done.returncode:
            stop(f"{url.split('?')[0]} did not answer: {done.stderr.strip()[:200]}")
        status, seconds = done.stdout.split()
        return int(status), Path(reply.name).read_text(encoding="utf-8"), float(seconds)


def expect(name, passed, detail=""):
    if not passed:
        problems.append(name)
        print("FAIL", name, detail)


def finish():
    print("RESULT:", f"{len(problems)} FAILED" if problems else "ALL PASSED")
    sys.exit(bool(problems))


def difference(old, new, path=""):
    """Describe the first old value that changed. New coverage fields are allowed."""
    if isinstance(old, dict) and isinstance(new, dict):
        extra = new.keys() - old.keys() - NEW_FIELDS
        if extra:
            return f"{path} added {sorted(extra)}"
        return next((found for key in old if (found := difference(old[key], new.get(key, "(missing)"), f"{path}.{key}"))), None)
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        return next((found for i, pair in enumerate(zip(old, new)) if (found := difference(*pair, f"{path}[{i}]"))), None)
    return None if old == new else f"{path or 'response'} changed"


def compare_text(old, new):
    try:
        return difference(json.loads(old), json.loads(new))
    except ValueError:
        rows = [list(csv.DictReader(io.StringIO(text))) for text in (old, new)]
        return difference(*rows)


def build(name, dockerfile):
    """Build one image from the merged commit and return its exact address."""
    image = f"{REGISTRY}/{name}:{COMMIT[:7]}"
    found = gcloud("artifacts", "docker", "images", "describe", image, *HERE,
                   "--format=value(image_summary.fully_qualified_digest)", check=False)
    if found.returncode:
        print(f"Building {name} (a few minutes)")
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "source.tar"
            run("git", "-C", str(ROOT), "archive", "-o", str(archive), COMMIT)
            run("tar", "-x", "-f", str(archive), "-C", folder)
            run("docker", "build", "--platform", "linux/amd64", "-f", f"{folder}/infrastructure/docker/{dockerfile}",
                "-t", image, folder)
        gcloud("auth", "configure-docker", f"{REGION}-docker.pkg.dev")
        for attempt in range(1, 6):
            if run("docker", "push", image, check=attempt == 5).returncode == 0:
                break
            print(f"    Upload attempt {attempt} failed. Retrying.")
            time.sleep(10)
        found = gcloud("artifacts", "docker", "images", "describe", image, *HERE,
                       "--format=value(image_summary.fully_qualified_digest)")
    digest = found.stdout.strip()
    if "@sha256:" not in digest:
        stop(f"The {name} image has no digest.")
    return digest


def check_stage():
    settings = source_settings()
    serving = traffic()
    if set(serving) != {f"{SERVICE}-{CURRENT}"}:
        stop(f"{SERVICE} is serving {sorted(serving)}, not {CURRENT}.")
    if run("docker", "info", check=False).returncode:
        stop("Open Docker Desktop, wait until it is running, then try again.")
    print("Ready. Nothing was changed.")
    print(f"  Private API serving now: {SERVICE}-{CURRENT}")
    print(f"  Settings found in {SOURCE_JOB}: host, archive, certificate, and login suffix")
    for label, found in (
        (f"private API version {NEW}", exists("run", "revisions", "describe", f"{SERVICE}-{NEW}", *RUN)),
        (f"identity {ACCOUNT}", exists("iam", "service-accounts", "describe", IDENTITY, *HERE)),
        (f"secret {SECRET}", exists("secrets", "describe", SECRET, *HERE)),
        (f"job {COVERAGE_JOB}", exists("run", "jobs", "describe", COVERAGE_JOB, *RUN)),
    ):
        print(f"  {label}: {'already there' if found else 'not created yet'}")
    return settings


def api_stage():
    before = traffic()
    if not exists("run", "revisions", "describe", f"{SERVICE}-{NEW}", *RUN):
        digest = build("api-joint", "api.Dockerfile")
        print(f"Adding it to {SERVICE} with no traffic")
        gcloud("run", "deploy", SERVICE, *RUN, "--image", digest, "--no-traffic", "--tag", NEW, "--revision-suffix", NEW,
               "--update-env-vars", "FILING_ROLLBACK_DRILL=1,FILING_COVERAGE_LOG=1")
    if traffic() != before:
        stop("Traffic on the private service changed. Tell Claude before continuing.")
    print("Comparing it with the current private API (about two minutes)")
    compare_api()
    finish()


def compare_api():
    auth = token()
    expect("anonymous access is blocked", request(NEW, "/api/v1/datasets", None)[0] in (401, 403))
    for path in ("/docs", "/openapi.json"):
        expect(f"{path} is hidden", request(NEW, path, auth)[0] == 404)
    catalogs = [json.loads(request(tag, "/api/v1/datasets", auth)[1]) for tag in (CURRENT, NEW)]
    # Checks recorded in the two catalogs can differ, so only the published versions must match.
    changed = difference(*({key: catalog[key] for key in ("active_version", "versions")} for catalog in catalogs))
    expect("published versions match", not changed, changed)
    itw, dov, xyl = (f"/api/v1/companies/{cik}" for cik in ("0000049826", "0000029905", "0001524472"))
    quarter, curve = "fiscal_year=2026&quarter=2", "2026-11-15"
    paths = ["/api/v1/companies", "/api/v1/overview", "/api/v1/peers?duration=annual", f"{itw}/periods",
             f"{itw}/filings?page=1", f"{itw}/debt-notes", f"/api/v1/funding/curve?curve_date={curve}", "/api/v1/funding/curve",
             f"{itw}/analysis?{quarter}", f"{itw}/analysis?{quarter}&history_metric=fcf_margin", f"{itw}/export.csv?{quarter}",
             f"{itw}/export.csv?{quarter}&history_metric=fcf_margin", f"{xyl}/analysis?{quarter}",
             f"{dov}/analysis?fiscal_year=2025&duration=annual", f"{dov}/export.csv?fiscal_year=2025&duration=annual",
             f"{itw}/analysis?fiscal_year=2026&quarter=1&mode=filed_by&filed_by=2026-07-01",
             f"{itw}/analysis?{quarter}&expected_dataset_version=v0000", "/api/v1/japan/datasets",
             "/api/v1/japan/liquidity?dataset_version=jp-v0001", "/api/v1/japan/liquidity?dataset_version=jp-v0002"]
    paths += [f"{itw}/analysis?{quarter}&mode=platform_snapshot&dataset_version={item['version']}"
              for item in catalogs[0]["versions"]]
    scenario = {"principal_usd": "2000000000", "repricing_share": "0.25", "shock_bps": "100", "horizon_years": "1",
                "spread_bps": "125", "curve_date": curve}
    for path, body in [*((path, None) for path in paths), ("/api/v1/funding/scenario", scenario)]:
        (old, before, _), (new, after, _) = (request(tag, path, auth, body) for tag in (CURRENT, NEW))
        detail = f"status {old} became {new}" if old != new else compare_text(before, after)
        expect(f"unchanged {path}", not detail, detail)
    print(f"  Existing requests compared: {len(paths) + 1}")
    status, text, _ = request(NEW, "/api/v1/japan/history", auth)
    expect("Japan history is available", status == 200, status)
    if status == 200:
        print("  Japan history companies:", len(json.loads(text)["issuers"]))
    for label, tag, path in (("current API", CURRENT, f"{itw}/analysis?{quarter}"), ("new API", NEW, f"{itw}/analysis?{quarter}"),
                             ("new Japan history", NEW, "/api/v1/japan/history")):
        times = sorted([request(tag, path, auth)[2] for _ in range(23)][3:])
        print(f"  {label}: median {times[9]:.2f}s, p95 {times[18]:.2f}s")
        expect(f"{label} p95 is under 2 seconds", times[18] < 2)


def scram(password):
    salt, rounds = secrets.token_bytes(16), 4096
    salted = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, rounds)
    client = hashlib.sha256(hmac.digest(salted, b"Client Key", "sha256")).digest()
    server = hmac.digest(salted, b"Server Key", "sha256")
    salt, client, server = (base64.b64encode(value).decode() for value in (salt, client, server))
    return f"SCRAM-SHA-256${rounds}:{salt}${client}:{server}"


def copy(statement):
    if not shutil.which("pbcopy"):
        stop("Run this stage on your Mac. It puts the database command on the clipboard.")
    subprocess.run(["pbcopy"], input=statement, text=True, check=True)


def access_stage():
    if not shutil.which("pbcopy"):
        stop("Run this stage on your Mac. It puts the database command on the clipboard.")
    settings = source_settings()
    if not exists("iam", "service-accounts", "describe", IDENTITY, *HERE):
        gcloud("iam", "service-accounts", "create", ACCOUNT, *HERE, "--display-name", f"Coverage {PURPOSE} job")
        print(f"Created the identity {ACCOUNT}")
        time.sleep(10)
    if not exists("secrets", "describe", SECRET, *HERE):
        gcloud("secrets", "create", SECRET, *HERE, "--replication-policy", "automatic")
    enabled = gcloud("secrets", "versions", "list", SECRET, *HERE, "--filter=state=ENABLED", "--format=value(name)").stdout
    if enabled.strip():
        password = gcloud("secrets", "versions", "access", "latest", "--secret", SECRET, *HERE, private=True).stdout.strip()
    else:
        password = secrets.token_hex(32)
        gcloud("secrets", "versions", "add", SECRET, *HERE, "--data-file=-", data=password)
        print(f"Stored a new password in {SECRET}. It is not shown.")
    member = f"serviceAccount:{IDENTITY}"
    for secret in (SECRET, settings["ca_secret"]):
        gcloud("secrets", "add-iam-policy-binding", secret, *HERE, "--member", member,
               "--role", "roles/secretmanager.secretAccessor", "--condition=None")
    scope = f"projects/_/buckets/{settings['bucket']}/objects/sources/"
    gcloud("storage", "buckets", "add-iam-policy-binding", f"gs://{settings['bucket']}", *HERE, "--member", member,
           "--role", "roles/storage.objectViewer",
           f"--condition=^:^title=coverage-{PURPOSE}-sources:expression=resource.name.startsWith('{scope}')")
    print("The identity can read its password, the database certificate, and archived source checks only")
    expiry = (datetime.now(timezone.utc) + timedelta(days=LOGIN_DAYS)).strftime("%Y-%m-%d %H:%M:%S+00")
    copy(f"ALTER ROLE {LOGIN} LOGIN PASSWORD '{scram(password)}' VALID UNTIL '{expiry}';\n")
    print(f"\nThe database command is on your clipboard. It turns on {LOGIN} until {expiry[:10]}.")
    print("Paste it into the Supabase SQL Editor for filing-to-funding, run it, then delete that query.")
    print("Do not paste it anywhere else.")


def job_stage():
    settings = source_settings()
    if not exists("secrets", "describe", SECRET, *HERE):
        stop("Run the access stage first.")
    if exists("run", "jobs", "describe", COVERAGE_JOB, *RUN):
        print(f"{COVERAGE_JOB} is already there")
        return
    versions = gcloud("secrets", "versions", "list", SECRET, *HERE, "--filter=state=ENABLED", "--format=value(name)")
    version = versions.stdout.split()[0].rsplit("/", 1)[-1]
    digest = build("coverage-joint", "source-check.Dockerfile")
    gcloud("run", "jobs", "create", COVERAGE_JOB, *RUN, "--image", digest, "--service-account", IDENTITY,
           "--command=python", f"--args=-m,pipelines.hosted_coverage,--catalog-schema,{DRILL}",
           "--tasks=1", "--max-retries=0", "--task-timeout=300", "--cpu=1", "--memory=512Mi",
           "--set-env-vars=" + ",".join((
               f"FILING_DB_HOST={settings['host']}", f"FILING_COVERAGE_DB_USER={settings['login']}",
               "FILING_COVERAGE_DB_PASSWORD_FILE=/secrets/coverage/password", f"FILING_DB_CA_FILE={settings['ca_file']}",
               f"FILING_ARCHIVE_BUCKET={settings['bucket']}")),
           f"--set-secrets=/secrets/coverage/password={SECRET}:{version},"
           f"{settings['ca_file']}={settings['ca_secret']}:{settings['ca_version']}")
    print(f"Created {COVERAGE_JOB}. It has no schedule and can only write coverage records to {DRILL}.")


def execute(job, *options):
    """Run a job once and return whether it succeeded, its last log event, and its run time."""
    started = datetime.now(timezone.utc) - timedelta(seconds=5)
    done = gcloud("run", "jobs", "execute", job, *RUN, *options, "--wait", "--format=value(metadata.name)", check=False)
    latest = json.loads(gcloud("run", "jobs", "executions", "list", "--job", job, *RUN, "--limit=1", "--format=json").stdout)
    if not latest or datetime.fromisoformat(latest[0]["metadata"]["creationTimestamp"].replace("Z", "+00:00")) < started:
        stop(f"{job} did not start.")
    name, status = latest[0]["metadata"]["name"], latest[0]["status"]
    seconds = "unknown"
    if status.get("startTime") and status.get("completionTime"):
        times = [datetime.fromisoformat(status[key][:19] + "+00:00") for key in ("startTime", "completionTime")]
        seconds = f"{(times[1] - times[0]).total_seconds():.0f}s"
    for _ in range(12):
        entries = json.loads(gcloud(
            "logging", "read", f'resource.type="cloud_run_job" AND labels."run.googleapis.com/execution_name"="{name}"'
            ' AND jsonPayload.event:*', *HERE, "--freshness=1h", "--order=desc", "--format=json").stdout or "[]")
        events = [entry["jsonPayload"] for entry in entries]
        final = [event for event in events if event["event"] in (
            "coverage_recorded", "coverage_failed", "refresh_completed", "refresh_failed", "refresh_skipped",
            "source_heartbeat_current", "source_heartbeat_overdue", "source_heartbeat_unavailable",
            "hosted_recovery_completed")]
        if final:
            return done.returncode == 0, final[0], seconds
        time.sleep(5)
    stop(f"{job} finished, but its log did not arrive. Execution: {name}")


def page(auth, tag=NEW):
    catalog = json.loads(request(tag, "/api/v1/datasets", auth)[1])
    active = next(item for item in catalog["versions"] if item["version"] == catalog["active_version"])
    refresh = catalog["refresh"]
    return {"version": active["version"], "snapshot": active["snapshot_id"][:8], "filing_cutoff": active["filing_cutoff"],
            "verified_through": active.get("verified_through"), "treasury": active["treasury_end"],
            "last_checked": refresh["source_success_at"], "check": refresh["source_status"],
            "coverage": refresh.get("coverage_outcome"), "attempt": refresh["source_attempt_at"]}


def show(label, view, seconds):
    print(f"  {label} ({seconds}): {view['version']}, verified through {view['verified_through']}, "
          f"Treasury {view['treasury']}, last checked {view['last_checked']}, check {view['check']}, coverage {view['coverage']}")


def run_stage():
    for kind, name in (("revisions", f"{SERVICE}-{NEW}"), ("jobs", COVERAGE_JOB)):
        if not exists("run", kind, "describe", name, *RUN):
            stop("Finish the api, access, and job stages first.")
    source_settings()
    auth = token()
    live, start = page(auth, CURRENT), page(auth)
    show("Before", start, "no job")

    def check_source(*options):
        # The rehearsal catalog is always named here, because the job writes to the live catalog without it.
        return execute(SOURCE_JOB, f"--args=--catalog-schema,{DRILL}" + "".join(f",{option}" for option in options))

    if start["check"] == "failed":
        passed, event, seconds = check_source()
        expect("recovery check succeeds", passed and event["event"] == "refresh_completed", event)

    passed, event, seconds = execute(COVERAGE_JOB)
    if not passed or event["event"] != "coverage_recorded":
        stop(f"Coverage was not recorded ({event.get('error_type', event['event'])}). Tell Claude before continuing.")
    first, view = event, page(auth)
    show("1. Coverage recorded", view, seconds)
    expect("the page shows the recorded date", view["verified_through"] == event["verified_through"], view)
    print(f"     Outcome {event['outcome']}, record {event['sequence']}, filings needing attention {len(event['findings'])}")

    passed, event, seconds = execute(COVERAGE_JOB)
    show("2. Same check repeated", page(auth), seconds)
    expect("a repeat adds no record", passed and event.get("sequence") == first["sequence"], event)

    passed, event, seconds = check_source("--simulate-failure")
    failed = page(auth)
    show("3. Simulated failed check", failed, seconds)
    expect("the failed check is reported", not passed and event["event"] == "refresh_failed" and failed["check"] == "failed", failed)
    kept = ("version", "snapshot", "verified_through", "treasury", "last_checked")
    expect("a failed check changes no published date", all(failed[key] == view[key] for key in kept), failed)

    passed, event, seconds = execute(COVERAGE_JOB)
    show("4. Coverage after a failed check", page(auth), seconds)
    expect("coverage is refused after a failed check", not passed and event["event"] == "coverage_failed", event)

    passed, event, seconds = check_source()
    show("5. New source check", page(auth), seconds)
    expect("the new check succeeds", passed and event["event"] == "refresh_completed", event)
    passed, event, seconds = execute(COVERAGE_JOB)
    final = page(auth)
    show("6. Coverage from the new check", final, seconds)
    expect("coverage recovers", passed and event.get("verified_through") == final["verified_through"], event)

    after = page(auth, CURRENT)
    expect("the live catalog did not change", after == live, (live, after))
    print(f"  Live catalog: {after['version']}, last check {after['attempt']}, unchanged: {after == live}")
    finish()


def remove_stage():
    """Remove what this script added, except the shared images and the log."""
    settings = source_settings()
    if exists("run", "jobs", "describe", COVERAGE_JOB, *RUN):
        gcloud("run", "jobs", "delete", COVERAGE_JOB, *RUN)
        print(f"Removed {COVERAGE_JOB}")
    if exists("iam", "service-accounts", "describe", IDENTITY, *HERE):
        member = f"serviceAccount:{IDENTITY}"
        gcloud("storage", "buckets", "remove-iam-policy-binding", f"gs://{settings['bucket']}", *HERE, "--member", member,
               "--role", "roles/storage.objectViewer", "--all", check=False)
        gcloud("secrets", "remove-iam-policy-binding", settings["ca_secret"], *HERE, "--member", member,
               "--role", "roles/secretmanager.secretAccessor", "--condition=None", check=False)
        gcloud("iam", "service-accounts", "delete", IDENTITY, *HERE)
        print(f"Removed the identity {ACCOUNT}")
    if exists("secrets", "describe", SECRET, *HERE):
        gcloud("secrets", "delete", SECRET, *HERE)
        print(f"Removed {SECRET}")
    if exists("run", "revisions", "describe", f"{SERVICE}-{NEW}", *RUN):
        if f"{SERVICE}-{NEW}" in traffic():
            stop(f"{NEW} is receiving traffic. Move traffic back first.")
        gcloud("run", "services", "update-traffic", SERVICE, *RUN, "--remove-tags", NEW, check=False)
        print(f"Removed the private address of {NEW}")
    copy(f"ALTER ROLE {LOGIN} NOLOGIN PASSWORD NULL;\n")
    print("Paste the command on your clipboard into the Supabase SQL Editor to turn the login off.")
    print("The rehearsal settings stay in the service template. The next deployment must remove them:")
    print("  --remove-env-vars FILING_ROLLBACK_DRILL,FILING_COVERAGE_LOG")


STAGES = {"check": check_stage, "api": api_stage, "access": access_stage, "job": job_stage, "run": run_stage,
          "remove": remove_stage}


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in STAGES:
        sys.exit("Usage: python3 infrastructure/rehearse_joint.py " + "|".join(STAGES))
    if not shutil.which("gcloud"):
        sys.exit("STOPPED. The Google Cloud CLI (gcloud) was not found in this window.")
    with LOG.open("a") as log:
        log.write(f"\n=== {sys.argv[1]} {datetime.now(timezone.utc).isoformat()}\n")
    token()
    STAGES[sys.argv[1]]()


if __name__ == "__main__":
    main()
