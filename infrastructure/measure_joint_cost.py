"""Measure API speed, job run times, and Google Cloud usage before the joint release decision.

python3 infrastructure/measure_joint_cost.py

It only reads. It does not open stored files, secrets, or database records. Costs use list prices before included usage
and credits, so the bill is normally lower. Compare them with the billing report.
"""

import json
import shutil
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import rehearse_joint as joint

HOSTS = {"public API": "https://ftf-api-production-h4ymxtkbeq-uk.a.run.app",
         "new API": "https://g14-review---ftf-api-rehearsal-h4ymxtkbeq-uk.a.run.app"}
PINNED = "mode=platform_snapshot&dataset_version=v0006"
PATHS = {"Company page": f"/api/v1/companies/0000049826/analysis?fiscal_year=2026&quarter=2&{PINNED}",
         "Overview": f"/api/v1/overview?{PINNED}", "Yield curve": f"/api/v1/funding/curve?{PINNED}"}
WARMUPS, SAMPLES, DAYS, MONTH = 3, 20, 30, 31
# List prices in US dollars for us-east4, read on 27 December 2026 from the pages linked in the joint release record.
REQUEST_CPU, REQUEST_MEMORY, PER_MILLION_REQUESTS = 0.000024, 0.0000025, 0.40
JOB_CPU, JOB_MEMORY, JOB_MINIMUM = 0.000018, 0.000002, 60
IMAGES_GIB, SECRET_VERSION, SCHEDULED_JOB, STORAGE_GIB = 0.10, 0.06, 0.10, 0.023
LIMIT, GIB = 5.0, 1024 ** 3
WATCHDOG = "pipelines.hosted_heartbeat"
notes = []


def listed(*command):
    return json.loads(joint.gcloud(*command, "--format=json").stdout or "[]")


def speed(host, auth):
    results = {}
    for name, path in PATHS.items():
        seconds = []
        for turn in range(WARMUPS + SAMPLES):
            status, _, taken = joint.fetch(HOSTS[host] + path, auth)
            joint.expect(f"{host} {name}", status == 200, f"status {status}")
            if turn >= WARMUPS:
                seconds.append(taken)
        seconds.sort()
        results[name] = statistics.median(seconds), seconds[int(SAMPLES * 0.95) - 1]
    return results


def metric(auth, name, group=None):
    """Add up one usage metric over the last 30 days. Return None when Google has no data for it."""
    now = datetime.now(timezone.utc).replace(microsecond=0)
    query = [("filter", f'metric.type="{name}"'), ("interval.endTime", now.strftime("%Y-%m-%dT%H:%M:%SZ")),
             ("interval.startTime", (now - timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")),
             ("aggregation.alignmentPeriod", "86400s"), ("aggregation.perSeriesAligner", "ALIGN_SUM"),
             ("aggregation.crossSeriesReducer", "REDUCE_SUM"), ("pageSize", "1000")]
    if group:
        query.append(("aggregation.groupByFields", f"resource.label.{group}"))
    status, text, _ = joint.fetch(
        f"https://monitoring.googleapis.com/v3/projects/{joint.PROJECT}/timeSeries?{urlencode(query)}", auth)
    series = json.loads(text).get("timeSeries") if status == 200 else None
    if not series:
        notes.append(f"No usage data for {name} (status {status})")
        return None
    totals = {}
    for item in series:
        key = item.get("resource", {}).get("labels", {}).get(group, "all")
        values = (point["value"] for point in item["points"])
        totals[key] = totals.get(key, 0) + sum(float(value.get("doubleValue", value.get("int64Value", 0))) for value in values)
    return totals


def size(container):
    """Return the processors and memory (GiB) that one container may use."""
    limits = container["resources"]["limits"]
    cpu, memory = limits["cpu"], limits["memory"]
    units = {"Gi": 1, "Mi": 1 / 1024, "G": 1e9 / GIB, "M": 1e6 / GIB}
    unit = next(unit for unit in units if memory.endswith(unit))
    return float(cpu[:-1]) / 1000 if cpu.endswith("m") else float(cpu), float(memory[:-len(unit)]) * units[unit]


def job_runs(job):
    name = job["metadata"]["name"]
    task = job["spec"]["template"]["spec"]["template"]["spec"]
    since, taken = datetime.now(timezone.utc) - timedelta(days=DAYS), []
    for run in listed("run", "jobs", "executions", "list", "--job", name, *joint.RUN, "--limit=1000"):
        status = run.get("status", {})
        if status.get("startTime") and status.get("completionTime"):
            start, end = (datetime.fromisoformat(status[key][:19] + "+00:00") for key in ("startTime", "completionTime"))
            if start >= since:
                taken.append((end - start).total_seconds())
    cpu, memory = size(task["containers"][0])
    rate = cpu * JOB_CPU + memory * JOB_MEMORY
    command = [*(task["containers"][0].get("command") or []), *(task["containers"][0].get("args") or [])]
    return {"name": name, "watchdog": WATCHDOG in command, "runs": len(taken), "median": statistics.median(taken) if taken else 0,
            "longest": max(taken, default=0), "cost": sum(max(JOB_MINIMUM, seconds) for seconds in taken) * rate,
            "each": max(JOB_MINIMUM, statistics.median(taken) if taken else 0) * rate}


def active_versions(secret):
    found = joint.gcloud("secrets", "versions", "list", secret, *joint.HERE, "--filter=state!=DESTROYED",
                         "--format=value(name)").stdout
    return len(found.split())


def bucket_bytes(name):
    found = joint.gcloud("storage", "du", f"gs://{name}", "--summarize", "--all-versions", *joint.HERE, check=False)
    if found.returncode or not found.stdout.split():
        notes.append(f"The size of bucket {name} could not be read")
        return 0
    return int(found.stdout.split()[0])


def usage():
    access = joint.gcloud("auth", "print-access-token", private=True).stdout.strip()
    rows, monthly = [], {}
    with ThreadPoolExecutor(4) as pool:
        services = pool.submit(listed, "run", "services", "list", *joint.RUN)
        jobs = pool.submit(listed, "run", "jobs", "list", *joint.RUN)
        secrets = pool.submit(joint.gcloud, "secrets", "list", *joint.HERE, "--format=value(name)")
        buckets = pool.submit(listed, "storage", "buckets", "list", *joint.HERE)
        images = pool.submit(listed, "artifacts", "repositories", "list", *joint.HERE)
        schedules = pool.submit(listed, "scheduler", "jobs", "list", *joint.HERE, "--location", joint.REGION)
        runs = list(pool.map(job_runs, jobs.result()))
        versions = sum(pool.map(active_versions, secrets.result().stdout.split()))
        stored = {bucket["name"]: size for bucket, size in zip(
            buckets.result(), pool.map(bucket_bytes, [bucket["name"] for bucket in buckets.result()]))}
    requests = metric(access, "run.googleapis.com/request_count", "service_name") or {}
    billable = metric(access, "run.googleapis.com/container/billable_instance_time", "service_name") or {}
    sent = metric(access, "run.googleapis.com/container/network/sent_bytes_count")
    logs = metric(access, "logging.googleapis.com/billing/bytes_ingested")

    print(f"\nUsage in the last {DAYS} days, at list price")
    total = 0
    for service in services.result():
        name, template = service["metadata"]["name"], service["spec"]["template"]
        cpu, memory = size(template["spec"]["containers"][0])
        options = template["metadata"].get("annotations", {})
        cost = billable.get(name, 0) * (cpu * REQUEST_CPU + memory * REQUEST_MEMORY)
        cost += requests.get(name, 0) / 1e6 * PER_MILLION_REQUESTS
        total += cost
        lowest = options.get("autoscaling.knative.dev/minScale", "0")
        always = lowest != "0" or options.get("run.googleapis.com/cpu-throttling") == "false"
        joint.expect(f"{name} runs only when used", not always, f"minimum {lowest}")
        rows.append((f"Service {name}", f"{requests.get(name, 0):,.0f} requests, {billable.get(name, 0):,.0f} s billed", cost))
    monthly["API services"] = total
    for run in runs:
        rows.append((f"Job {run['name']}", f"{run['runs']} runs, median {run['median']:.0f} s, longest {run['longest']:.0f} s",
                     run["cost"]))
        if run["name"] == joint.COVERAGE_JOB:
            monthly["Daily coverage job (new)"] = run["each"] * MONTH
        elif run["name"] == joint.SOURCE_JOB:
            monthly["Daily source check"] = run["each"] * MONTH
        elif run["watchdog"]:
            monthly["Hourly watchdog"] = run["each"] * 24 * MONTH
        else:
            notes.append(f"Job {run['name']} is not in the monthly estimate")
    images = sum(int(item.get("sizeBytes", 0)) for item in images.result()) / GIB
    scheduled = len(schedules.result())
    for label, amount, detail in (
        ("Container images", images * IMAGES_GIB, f"{images:.2f} GiB"),
        ("Stored files and backups", sum(stored.values()) / GIB * STORAGE_GIB,
         ", ".join(f"{name} {value / 1024 ** 2:.0f} MB" for name, value in stored.items())),
        ("Secret versions", versions * SECRET_VERSION, f"{versions} versions"),
        ("Schedules", scheduled * SCHEDULED_JOB, f"{scheduled} existing"),
        ("New coverage schedule", SCHEDULED_JOB, "1 to add"),
    ):
        monthly[label] = amount
        if label != "New coverage schedule":
            rows.append((label, detail, amount))
    for label, detail, cost in rows:
        print(f"  {label}: {detail}, ${cost:.2f}")
    for label, found in (("Data sent by the API and jobs", sent), ("Logs", logs)):
        print(f"  {label}: " + (f"{sum(found.values()) / 1024 ** 2:.0f} MB" if found else "no data"))

    print("\nMonthly estimate after release, at list price")
    for label, cost in monthly.items():
        print(f"  {label}: ${cost:.2f}")
    print(f"  Total: ${sum(monthly.values()):.2f} of ${LIMIT:.0f}")
    joint.expect("the monthly estimate is within the limit", sum(monthly.values()) <= LIMIT)
    missing = [label for label in ("Daily coverage job (new)", "Daily source check", "Hourly watchdog") if label not in monthly]
    joint.expect("every daily job is in the estimate", not missing, missing)
    joint.expect("API usage was measured", bool(requests) and bool(billable))


def main():
    if not shutil.which("gcloud"):
        sys.exit("STOPPED. The Google Cloud CLI (gcloud) was not found in this window.")
    auth = joint.token()
    print("Measuring speed (about a minute). Both APIs read v0006.")
    # One request at a time to each API.
    with ThreadPoolExecutor(2) as pool:
        old, new = pool.map(speed, HOSTS, [auth] * 2)
    for name in PATHS:
        print(f"  {name}: public API median {old[name][0]:.2f} s, p95 {old[name][1]:.2f} s | "
              f"new API median {new[name][0]:.2f} s, p95 {new[name][1]:.2f} s")
        joint.expect(f"{name} p95 is under 2 seconds", new[name][1] < 2)
    usage()
    for note in notes:
        print("NOTE", note)
    joint.finish()


if __name__ == "__main__":
    main()
