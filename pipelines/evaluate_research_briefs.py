"""Run the G10 local reproducibility and release gate against reviewed snapshots."""

import argparse
import json
import math
from datetime import date, datetime
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx

from apps.api.public_boundary import RESEARCH_BRIEFS_PATH

CASES = Path(__file__).resolve().parents[1] / "testdata/research_briefs/held_out.json"
P95_TARGET_MS = 3000
REPETITIONS = 3


def evidence_is_eligible(facts, cutoff):
    cutoff_date = date.fromisoformat(cutoff)
    new_york = ZoneInfo("America/New_York")
    return all(
        ("fact_id" not in fact or (fact["accepted_at"] is not None and
            datetime.fromisoformat(fact["accepted_at"]).astimezone(new_york).date() <= cutoff_date))
        and fact["filed_on"] <= cutoff
        and urlsplit(fact["filing_url"]).scheme == "https"
        and urlsplit(fact["filing_url"]).netloc in {"www.sec.gov", "sec.gov"}
        and urlsplit(fact["filing_url"]).path.startswith("/Archives/")
        for fact in facts
    )


def evaluate_result(brief, case, snapshot):
    if (brief["contract_version"] != "g10.2" or brief["context"]["dataset_version"] != case["version"]
            or brief["snapshot_id"] != snapshot["snapshot_id"]
            or brief["context"]["filed_by"] != case.get("filed_by")
            or brief["compare_to"] != case["inputs"].get("compare_to")
            or brief["metric"] != case["inputs"]["metric"] or brief["synthesis"] != "local"):
        return "Research scope or synthesis differs from the requested local run"
    rows = {row["cik"]: row for row in brief["rows"]}
    if list(rows) != case["inputs"]["companies"]:
        return "Issuers did not match the request"
    cutoff = case.get("filed_by") or snapshot["filing_cutoff"]
    earlier = case["inputs"].get("compare_to")
    for row in rows.values():
        current, baseline = row["current"], row["baseline"]
        if current and not evidence_is_eligible(current["sources"] + row["recent_filings"], cutoff):
            return "Current evidence is outside the publication or cutoff rules"
        if baseline and (not earlier or not evidence_is_eligible(baseline["sources"], earlier)):
            return "Baseline evidence looks ahead of the earlier cutoff"
        if current and (current["metric"] or {}).get("value") is not None and not current["sources"]:
            return "A displayed value lacks filing evidence"
        if row["delta"] is not None and row["change_status"] not in {"changed", "unchanged"}:
            return "The brief assigned a delta to an unavailable comparison"
    for expected in case["expect"]:
        row = rows[expected["cik"]]
        current, earlier_result = row["current"], row["baseline"]
        if expected.get("outside"):
            if current is not None:
                return f'{expected["cik"]} should be outside the archived cohort'
            continue
        metric = (current["metric"] or {}) if current else {}
        facts = current["sources"] if current else []
        baseline_facts = earlier_result["sources"] if earlier_result else []
        actual = {
            "value": metric.get("value"),
            "period": (current["period"] or {}).get("period_end") if current else None,
            "status": current["status"] if current else None,
            "change": row["change_status"], "delta": row["delta"],
            "before": (earlier_result["metric"] or {}).get("value") if earlier_result else None,
            "source": expected.get("source") if expected.get("source") in {fact["accession"] for fact in facts} else None,
            "earlier_source": expected.get("earlier_source") if expected.get("earlier_source") in
                {fact["accession"] for fact in baseline_facts} else None,
        }
        for key, value in expected.items():
            if key != "cik" and actual.get(key) != value:
                return f'{expected["cik"]} {key} expected {value}, got {actual.get(key)}'
    return None


def evaluate(origin):
    url = urlsplit(origin)
    if (url.scheme != "http" or url.hostname not in {"127.0.0.1", "localhost"}
            or url.username or url.password or url.path not in {"", "/"} or url.query or url.fragment):
        raise ValueError("Use a dedicated loopback API origin for the local evaluation")
    cases = json.loads(CASES.read_text())
    failures, timings = [], []
    with httpx.Client(base_url=origin, timeout=10, trust_env=False, follow_redirects=False) as client:
        response = client.get("/api/v1/datasets")
        response.raise_for_status()
        snapshots = {record["version"]: record for record in response.json()["versions"]}
        for trial in range(REPETITIONS):
            for case in cases:
                snapshot = snapshots[case["version"]]
                params = {"dataset_version": case["version"],
                          "snapshot_id": "0" * 64 if case.get("invalid_snapshot") else snapshot["snapshot_id"]}
                if "filed_by" in case:
                    params["filed_by"] = case["filed_by"]
                started = perf_counter()
                reply = client.post(RESEARCH_BRIEFS_PATH, params=params, json={**case["inputs"], "use_model": False})
                elapsed = (perf_counter() - started) * 1000
                status = case.get("status", 200)
                if status == 200:
                    timings.append(elapsed)
                error = (f"HTTP {reply.status_code}, expected {status}" if reply.status_code != status else
                         evaluate_result(reply.json(), case, snapshot) if status == 200 else None)
                if error:
                    failures.append({"case": case["id"], "trial": trial + 1, "error": error})
    p95 = sorted(timings)[math.ceil(.95 * len(timings)) - 1]
    return {
        "evaluation": "g10.3-local", "cases": len(cases), "repetitions": REPETITIONS,
        "passed_runs": len(cases) * REPETITIONS - len(failures), "total_runs": len(cases) * REPETITIONS,
        "failures": failures, "successful_response_samples": len(timings), "p95_ms": round(p95, 1),
        "target_p95_ms": P95_TARGET_MS, "provider_requests": 0, "provider_cost_usd": 0,
        "local_gate": "pass" if not failures and p95 <= P95_TARGET_MS else "fail",
        "hosted_model_gate": "pending_live_provider_and_pilot_evidence",
        "snapshot_ids": {version: snapshots[version]["snapshot_id"] for version in sorted({case["version"] for case in cases})},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = evaluate(args.origin)
    result = json.dumps(report, indent=2) + "\n"
    if args.report:
        args.report.write_text(result)
    print(result, end="")
    return int(report["local_gate"] != "pass")


if __name__ == "__main__":
    raise SystemExit(main())
