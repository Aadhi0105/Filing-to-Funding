"""Stage the UK preview API on the private rehearsal service with no default traffic.

python3 infrastructure/preview_uk.py check|api|remove

Production is never changed. "remove" takes away only the preview address.
"""

import json
import sys
from datetime import date, timedelta

import rehearse_joint as joint

joint.COMMIT = "d9fa6e9ffc377929f7a15394815c21ac4a1796b4"
BEFORE, NEW = "g151-preview", "g154-uk"
CANDIDATE = json.loads((joint.ROOT / "pipelines/uk_candidate.json").read_bytes())
ITW = "/api/v1/companies/0000049826"
JAPAN = "/api/v1/japan/liquidity?dataset_version="
UNCHANGED = [
    "/api/v1/datasets", "/api/v1/companies", "/api/v1/overview", f"{ITW}/periods",
    f"{ITW}/analysis?fiscal_year=2026&quarter=2", f"{ITW}/export.csv?fiscal_year=2026&quarter=2",
    *(f"/api/v1/overview?mode=platform_snapshot&dataset_version={version}" for version in ("v0004", "v0006", "v0007")),
    "/api/v1/japan/datasets", "/api/v1/japan/history", JAPAN + "jp-v0001",
    JAPAN + "jp-v0002&period_end=2025-03-31&filed_by=2025-07-30", JAPAN + "jp-v0002",
    JAPAN + "jp-v0003&period_end=2025-03-31&filed_by=2025-07-31", JAPAN + "jp-v0003",
]


def compare_existing(auth):
    for path in UNCHANGED:
        old, new = (joint.request(tag, path, auth)[:2] for tag in (BEFORE, NEW))
        joint.expect("unchanged " + path, old == new and old[0] == 200, f"{old[0]} -> {new[0]}")
    status = joint.request(BEFORE, "/api/v1/uk/datasets", auth)[0]
    joint.expect("the previous version has no UK data", status == 404, status)
    print("  U.S. and Japan answers compared:", len(UNCHANGED))


def check_uk(auth):
    def read(period_end, cutoff):
        status, text, seconds = joint.request(NEW, f"/api/v1/uk/liquidity?period_end={period_end}&filed_by={cutoff}", auth)
        times.append(seconds)
        return {issuer["lei"]: issuer for issuer in json.loads(text)["issuers"]} if status == 200 else {}

    times = []
    status, text, _ = joint.request(NEW, "/api/v1/uk/datasets", auth)
    pinned = status == 200 and json.loads(text)["versions"][0]["snapshot_id"] == CANDIDATE["candidate_id"]
    joint.expect("the UK catalog is the reviewed dataset", pinned, status)
    for report in CANDIDATE["reports"]:
        received, name = date.fromisoformat(report["eligible_on"]), CANDIDATE["issuers"][report["lei"]]["name"]
        early = read(report["period_end"], received - timedelta(days=1)).get(report["lei"])
        shown = read(report["period_end"], received).get(report["lei"])
        label = f"{name} {report['period_end'][:4]}"
        joint.expect(label + " is withheld the day before", early is not None and not early["facts"])
        joint.expect(label + " matches on the receipt day", shown is not None and
                     {key: fact["amount_gbp_millions"] for key, fact in shown["facts"].items()} ==
                     {key: fact["amount"] for key, fact in report["facts"].items()})
    for query, wanted in (("filed_by=2026-06-31", 422), ("filed_by=2026-12-29", 422), ("period_end=2023-12-31", 422),
                          ("dataset_version=uk-v0002", 404), ("expected_snapshot_id=" + "a" * 64, 409)):
        status = joint.request(NEW, "/api/v1/uk/liquidity?" + query, auth)[0]
        joint.expect("UK request " + query[:32], status == wanted, status)
    for path in ("/api/v1/uk/datasets", "/api/v1/uk/liquidity"):
        status = joint.request(NEW, path, None)[0]
        joint.expect("anonymous access is blocked", status in (401, 403), status)
    times.sort()
    print(f"  UK reports checked: {len(CANDIDATE['reports'])}. Median answer {times[len(times) // 2]:.2f}s, slowest {times[-1]:.2f}s")


def ready():
    if not joint.exists("run", "revisions", "describe", f"{joint.SERVICE}-{BEFORE}", *joint.RUN):
        joint.stop(f"{BEFORE} was not found, so there is nothing to compare with.")
    serving = joint.traffic()
    print("Private API serving now:", ", ".join(serving))
    return serving


def main():
    stage = sys.argv[1] if len(sys.argv) == 2 else ""
    if stage == "check":
        ready()
        if joint.run("docker", "info", check=False).returncode:
            joint.stop("Open Docker Desktop, wait until it is running, then try again.")
        print("Ready. Nothing was changed.")
    elif stage == "api":
        serving = ready()
        if not joint.exists("run", "revisions", "describe", f"{joint.SERVICE}-{NEW}", *joint.RUN):
            digest = joint.build("api-uk-preview", "api.Dockerfile")
            print(f"Adding it to {joint.SERVICE} with no default traffic")
            joint.gcloud("run", "deploy", joint.SERVICE, *joint.RUN, "--image", digest, "--no-traffic", "--tag", NEW,
                         "--revision-suffix", NEW, "--update-env-vars", "FILING_UK_DATASETS=1")
        if joint.traffic() != serving:
            joint.stop("Default traffic on the private service changed. Tell Claude before continuing.")
        print("Checking it (about two minutes)")
        auth = joint.token()
        compare_existing(auth)
        check_uk(auth)
        joint.finish()
    elif stage == "remove":
        joint.gcloud("run", "services", "update-traffic", joint.SERVICE, *joint.RUN, "--remove-tags", NEW)
        print("The UK preview address was removed. Default traffic is unchanged:", ", ".join(joint.traffic()))
        print("The service template keeps FILING_UK_DATASETS=1. The next deployment must add --remove-env-vars FILING_UK_DATASETS.")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
