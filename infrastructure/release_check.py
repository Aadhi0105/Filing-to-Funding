"""Compare a candidate API revision with the serving one before it takes traffic. Read-only and sequential.

TOKEN="$(gcloud auth print-identity-token)" python3 infrastructure/release_check.py SERVING_URL CANDIDATE_URL
"""

import csv, io, json, os, sys, time, urllib.error, urllib.request
OLD, NEW = sys.argv[1:3]
TOKEN = os.environ.get("TOKEN", "")
METRICS = """operating_cash_flow cash_capex free_cash_flow fcf_margin cash_conversion working_capital
current_ratio cash_ratio borrowing_debt net_borrowing_debt debt_to_assets cash_to_debt""".split()
bad = []

def call(origin, path, body=None, auth=True):
    time.sleep(0.5)
    headers = {"Authorization": "Bearer " + TOKEN} if auth and TOKEN else {}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(origin + path, headers=headers, data=body and json.dumps(body).encode())
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            result = reply.status, reply.read().decode()
    except urllib.error.HTTPError as error:
        result = error.code, error.read().decode()
    return *result, time.perf_counter() - start

def check(name, passed, detail=""):
    if not passed:
        bad.append(name)
        print("FAIL", name, detail)

if TOKEN:
    status = call(NEW, "/api/v1/datasets", auth=False)[0]
    check("anonymous access is blocked", status in (401, 403), status)
for path in ("/docs", "/openapi.json"):
    check(path + " is hidden", call(NEW, path)[0] == 404)

for label, origin in (("current", OLD), ("new", NEW)):
    status = call(origin, "/api/v1/datasets")[0]
    if status != 200:
        sys.exit(f"RESULT: NOT RUN. The {label} API returned {status}.")

catalog = json.loads(call(OLD, "/api/v1/datasets")[1])
live = catalog["active_version"]
versions = [item["version"] for item in catalog["versions"]]
print("active", live, "| available", " ".join(versions))
ITW, DOV, XYL = (f"/api/v1/companies/{cik}" for cik in ("0000049826", "0000029905", "0001524472"))
q2 = "fiscal_year=2026&quarter=2"
paths = ["/api/v1/datasets", "/api/v1/companies", "/api/v1/overview", "/api/v1/peers?duration=annual",
         ITW + "/periods", ITW + "/filings?page=1", ITW + "/debt-notes", "/api/v1/funding/curve?curve_date=2026-11-15",
         f"{ITW}/analysis?{q2}", f"{ITW}/export.csv?{q2}", f"{XYL}/analysis?{q2}",
         f"{DOV}/analysis?fiscal_year=2025&duration=annual", f"{DOV}/export.csv?fiscal_year=2025&duration=annual",
         f"{ITW}/analysis?fiscal_year=2026&quarter=1&mode=filed_by&filed_by=2026-07-01",
         f"{ITW}/analysis?{q2}&mode=filed_by&filed_by=2026-08-05",
         f"{ITW}/analysis?{q2}&expected_dataset_version=v0000",
         "/api/v1/japan/datasets", "/api/v1/japan/liquidity?dataset_version=jp-v0001",
         "/api/v1/japan/liquidity?dataset_version=jp-v0002"]
paths += [f"{ITW}/analysis?{q2}&mode=platform_snapshot&dataset_version={v}" for v in versions]
scenario = {"principal_usd": "2000000000", "repricing_share": "0.25", "shock_bps": "100",
            "horizon_years": "1", "spread_bps": "125", "curve_date": "2026-11-15"}
seen = {}
for path, body in [(p, None) for p in paths] + [("/api/v1/funding/scenario", scenario)]:
    old, new = call(OLD, path, body), call(NEW, path, body)
    seen[new[0]] = seen.get(new[0], 0) + 1
    check("unchanged " + path, old[:2] == new[:2], f"{old[0]} -> {new[0]}")
print("existing requests compared", sum(seen.values()), "| statuses", seen)

for company, period in ((ITW, q2), (DOV, "fiscal_year=2025&duration=annual")):
    before = json.loads(call(OLD, f"{company}/analysis?{period}")[1])
    for metric in METRICS:
        name = f"history {company[-10:]} {metric}"
        status, text, _ = call(NEW, f"{company}/analysis?{period}&history_metric={metric}")
        data = json.loads(text)
        history = data.pop("history", None)
        if status != 200 or not history or not history["points"]:
            check(name, False, status)
            continue
        check(name + " keeps the original fields", data == before)
        shown = [m["value"] for m in data["metrics"] if m["metric"] == metric]
        if shown:
            check(name + " matches the selected period", shown[0] == history["points"][-1]["value"])
        rows = csv.DictReader(io.StringIO(call(NEW, f"{company}/export.csv?{period}&history_metric={metric}")[1]))
        exported = [r["value"] for r in rows if r["section"] == "metric_history"]
        check(name + " matches the CSV", exported == [p["value"] or "" for p in history["points"]])
print("history checked for", len(METRICS), "metrics and 2 companies")

for label, origin, extra in (("current API", OLD, ""), ("new API with history", NEW, "&history_metric=fcf_margin")):
    times = []
    for i in range(23):
        status, _, seconds = call(origin, f"{ITW}/analysis?{q2}{extra}")
        check(label + " timing request", status == 200, status)
        times.append(seconds)
    times = sorted(times[3:])
    print(f"{label}: median {times[9]:.2f}s, p95 {times[18]:.2f}s")
check("p95 under 2 seconds", times[18] < 2)
print("RESULT:", "ALL PASSED" if not bad else f"{len(bad)} FAILED")
sys.exit(bool(bad))
