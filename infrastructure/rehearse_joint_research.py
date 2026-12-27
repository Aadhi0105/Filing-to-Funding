"""Turn on Research Tools and Research Briefs for the protected preview.

python3 infrastructure/rehearse_joint_research.py

It adds a private API version with no traffic and tests it. If every check passes, the preview moves to it.
The public API, the live catalog, and all stored data stay as they are.
"""

import json
import shutil
import sys
from urllib.parse import urlencode

import rehearse_joint as joint

REVIEW = "g14-review"
REVISION = f"{joint.SERVICE}-{REVIEW}"
PUBLIC = "https://filing-to-funding.vercel.app"
DOV, HUBB, ITW = "0000029905", "0000048898", "0000049826"
# The last private version was the paused one, so the coverage setting is turned back on here.
SETTINGS = {"FILING_PUBLIC_RESEARCH_ENABLED": "1", "FILING_COVERAGE_LOG": "1", "FILING_ROLLBACK_DRILL": "1"}
SCENARIO = {"principal_usd": "100000000", "repricing_share": "0.25", "shock_bps": "100", "horizon_years": "1",
            "spread_bps": None, "maturity": "five_year", "curve_date": None}


def requests():
    """List the calls made by the two pages, including the inputs from the owner's review."""
    def tool(name, **arguments):
        return "/api/v1/research-tools", {"tool": name, "arguments": arguments}

    def brief(**period):
        return "/api/v1/research-briefs", {
            "companies": [DOV, HUBB, ITW], "metric": "operating_cash_flow", "duration": "quarter", "fiscal_year": None,
            "quarter": None, "compare_to": None, "use_model": False} | period

    return {
        "Search filings": tool("search_filings", cik=DOV, topic="periodic", query=None, form="10-K"),
        "Get a metric": tool("get_metric", cik=DOV, metric="operating_cash_flow", duration="quarter",
                             fiscal_year=None, quarter=None),
        "Calculate funding": tool("calculate_funding_scenario", **SCENARIO),
        "Research brief, latest quarter": brief(),
        "Research brief, 2026 quarter 3": brief(fiscal_year=2026, quarter=3),
    }


def answered(data):
    """Return whether a response holds results, not only a valid but empty answer."""
    if "rows" in data:
        return len(data["rows"]) == 3 and bool(data["highlights"])
    result = data["result"]
    if data["tool"] == "search_filings":
        return result["status"] == "available" and bool(result["filings"])
    if data["tool"] == "get_metric":
        return result["status"] == "available" and bool(result["sources"])
    return bool(result.get("incremental_interest_usd"))


def settings(revision):
    found = json.loads(joint.gcloud("run", "revisions", "describe", revision, *joint.RUN, "--format=json").stdout)
    container = found["spec"]["containers"][0]
    return container["image"], {item["name"]: item.get("value", item.get("valueFrom")) for item in container.get("env", ())}


def add_version():
    current = f"{joint.SERVICE}-{joint.NEW}"
    image, before = settings(current)
    if not joint.exists("run", "revisions", "describe", REVISION, *joint.RUN):
        print("Adding a private API version with no traffic")
        joint.gcloud("run", "deploy", joint.SERVICE, *joint.RUN, "--image", image, "--no-traffic", "--tag", REVIEW,
                     "--revision-suffix", REVIEW, "--update-env-vars",
                     ",".join(f"{name}={value}" for name, value in SETTINGS.items()))
    after_image, after = settings(REVISION)
    changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    joint.expect("only the research setting differs", image == after_image and changed == ["FILING_PUBLIC_RESEARCH_ENABLED"]
                 and all(after.get(name) == value for name, value in SETTINGS.items()), changed)


def test_research(auth):
    catalog = json.loads(joint.request(REVIEW, "/api/v1/datasets", auth)[1])
    snapshots = {item["version"]: item["snapshot_id"] for item in catalog["versions"]}
    active = catalog["active_version"]
    for name, (path, body) in requests().items():
        def call(version, **scope):
            query = urlencode({"dataset_version": version, "snapshot_id": snapshots[version], **scope})
            return f"{path}?{query}"

        status, text, seconds = joint.request(REVIEW, call(active), auth, body)
        passed = status == 200 and answered(json.loads(text))
        joint.expect(f"{name} on {active}", passed, f"status {status}: {text[:200]}")
        status, text, _ = joint.request(REVIEW, call(active, filed_by="2026-12-24"), auth, body)
        dated = status == 200 and answered(json.loads(text))
        joint.expect(f"{name} filed by 24 December", dated, f"status {status}: {text[:200]}")
        # The public site already serves v0006, so both must give the same answer.
        (old, before, _), (new, after, _) = (joint.fetch(PUBLIC + call("v0006"), None, body),
                                             joint.request(REVIEW, call("v0006"), auth, body))
        detail = f"status {old} and {new}" if (old, new) != (200, 200) else joint.compare_text(before, after)
        joint.expect(f"{name} on v0006 matches the public site", not detail, detail)
        print(f"  {name}: {'works' if passed and dated else 'FAILED'} ({seconds:.2f}s)")


def main():
    if not shutil.which("gcloud"):
        sys.exit("STOPPED. The Google Cloud CLI (gcloud) was not found in this window.")
    auth, serving = joint.token(), joint.traffic()
    if set(serving) == {REVISION}:
        print("The preview already uses this version. Testing it again.")
    elif set(serving) != {f"{joint.SERVICE}-{joint.NEW}"}:
        joint.stop(f"{joint.SERVICE} is serving {sorted(serving)}, not {joint.NEW}. Nothing was changed.")
    add_version()
    joint.expect("anonymous access is blocked", joint.request(REVIEW, "/api/v1/datasets", None)[0] in (401, 403))
    before, after = joint.page(auth), joint.page(auth, REVIEW)
    joint.expect("the version and dates stay the same", before == after and after["verified_through"], (before, after))
    test_research(auth)
    joint.expect("traffic did not move during the tests", joint.traffic() == serving)
    if joint.problems:
        print("The preview was not changed.")
    elif set(serving) != {REVISION}:
        joint.gcloud("run", "services", "update-traffic", joint.SERVICE, *joint.RUN, f"--to-revisions={REVISION}=100")
        joint.expect("the preview uses the new version", set(joint.traffic()) == {REVISION}, joint.traffic())
        print(f"The preview now uses {REVIEW}. The public site did not change.")
    joint.finish()


if __name__ == "__main__":
    main()
