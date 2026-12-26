"""Read published metrics one request at a time, then report coverage and replay evidence cases.

python -m pipelines.audit_metric_history collect DIR --version v0006
python -m pipelines.audit_metric_history report DIR docs/metric_history_coverage.csv
python -m pipelines.audit_metric_history cases
"""
import argparse
import csv
import json
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

ORIGIN = "https://filing-to-funding.vercel.app"
CASES = Path(__file__).resolve().parents[1] / "testdata/metric_history/cases.json"
DURATIONS = ("quarter", "ttm", "annual")
METRICS = {
    "operating_cash_flow": "USD", "cash_capex": "USD", "free_cash_flow": "USD",
    "fcf_margin": "fraction", "cash_conversion": "x",
    "working_capital": "USD", "current_ratio": "x", "cash_ratio": "x",
    "borrowing_debt": "USD", "net_borrowing_debt": "USD", "debt_to_assets": "x", "cash_to_debt": "x",
}
FIELDS = ("version", "ticker", "duration", "metric", "unit", "reporting_basis", "scope_key", "debt_basis",
          "status", "periods", "source_filings", "fiscal_periods")
TOLERANCE = Decimal("1e-12")


class Api:
    """Sequential and paced. Eight parallel readers coincided with 503s for v0006 on 26 December 2026."""

    def __init__(self, origin, interval=0.5):
        self.origin, self.interval, self.last = origin, interval, 0.0

    def get(self, path, **query):
        time.sleep(max(0.0, self.last + self.interval - time.monotonic()))
        self.last = time.monotonic()
        # An HTTP error propagates and stops the run. Retrying could prolong an outage.
        with urllib.request.urlopen(f"{self.origin}/api/v1{path}?{urllib.parse.urlencode(query)}", timeout=60) as reply:
            return json.load(reply)


def period_label(year, quarter):
    return f"{year}Q{quarter}" if quarter else str(year)


def collect(api, target, version, durations):
    pin = {"mode": "platform_snapshot", "dataset_version": version, "expected_dataset_version": version}
    target.mkdir(parents=True, exist_ok=True)
    for company in api.get("/companies", **pin)["companies"]:
        for duration in durations:
            path = f"/companies/{company['cik']}"
            for period in api.get(f"{path}/periods", duration=duration, **pin)["periods"]:
                year, quarter = period["fiscal_year"], period["quarter"]
                saved = target / f"{version}_{company['ticker']}_{duration}_{year}_{quarter}.json"
                if not saved.exists():
                    selected = {"fiscal_year": year, **({"quarter": quarter} if quarter else {})}
                    saved.write_text(json.dumps(api.get(f"{path}/analysis", duration=duration, **selected, **pin)))


def problems(analysis):
    """Return contract violations in one analysis response."""
    found = []
    metrics = {item["metric"]: item for item in analysis["metrics"]}
    if len(analysis["metrics"]) != len(METRICS) or {key: item["unit"] for key, item in metrics.items()} != METRICS:
        return ["metric keys or units differ"]
    facts = {item["fact_id"] for item in analysis["sources"]}
    filings = {item["accession"] for item in analysis["sources"]}
    for key, item in metrics.items():
        if (item["status"] == "available") != (item["value"] is not None):
            found.append(f"{key}: value and status disagree")
        if item["value"] is None:
            continue
        if not item["fact_ids"] or not set(item["fact_ids"]) <= facts:
            found.append(f"{key}: facts missing from sources")
        if not item["source_accessions"] or not set(item["source_accessions"]) <= filings:
            found.append(f"{key}: filings missing from sources")
        if item["numerator"] is not None and item["denominator"] is not None and abs(
                Decimal(item["numerator"]) / Decimal(item["denominator"]) - Decimal(item["value"])) > TOLERANCE:
            found.append(f"{key}: ratio differs from its operands")
    operating, capex, free = (metrics[key]["value"] for key in ("operating_cash_flow", "cash_capex", "free_cash_flow"))
    if None in (operating, capex, free):
        if (operating, capex, free) != (None, None, None):
            found.append("cash flow values are only partly present")
    elif Decimal(operating) - Decimal(capex) != Decimal(free):
        found.append("free_cash_flow: differs from operating cash flow less capex")
    return found


def coverage(responses):
    groups = defaultdict(lambda: ([], set()))
    for item in responses:
        failures = problems(item)
        version, ticker = item["context"]["dataset_version"], item["company"]["ticker"]
        label = period_label(item["period"]["fiscal_year"], item["period"]["quarter"])
        if failures:
            raise ValueError(f"{version} {ticker} {item['duration']} {label}: {failures}")
        for metric in item["metrics"]:
            key = (version, ticker, item["duration"], metric["metric"], metric["unit"], metric["reporting_basis"],
                   metric["scope_key"], metric["debt_basis"] or "", metric["status"])
            groups[key][0].append(label)
            groups[key][1].update(metric["source_accessions"])
    return [(*key, len(labels), len(filings), " ".join(sorted(labels)))
            for key, (labels, filings) in sorted(groups.items())]


def case_problems(case, analysis):
    found = problems(analysis)
    metrics = {item["metric"]: item for item in analysis["metrics"]}
    if metrics["free_cash_flow"]["scope_key"] != case["flow_scope"]:
        found.append("flow scope differs")
    if not set(case["evidence_urls"]) <= {item["filing_url"] for item in analysis["sources"]}:
        found.append("expected filing missing from sources")
    for key, expected in case["expected"].items():
        actual = metrics[key]
        if actual["status"] != expected.get("status", "available"):
            found.append(f"{key}: status is {actual['status']}")
        elif "value" in expected and Decimal(actual["value"]) != Decimal(expected["value"]):
            found.append(f"{key}: value is {actual['value']}")
        elif "numerator" in expected and abs(
                Decimal(expected["numerator"]) / Decimal(expected["denominator"]) - Decimal(actual["value"])) > TOLERANCE:
            found.append(f"{key}: ratio is {actual['value']}")
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--origin", default=ORIGIN)
    commands = parser.add_subparsers(dest="command", required=True)
    collector = commands.add_parser("collect")
    collector.add_argument("directory", type=Path)
    collector.add_argument("--version", required=True)
    collector.add_argument("--duration", choices=DURATIONS, action="append")
    reporter = commands.add_parser("report")
    reporter.add_argument("directory", type=Path)
    reporter.add_argument("output", type=Path)
    commands.add_parser("cases")
    args = parser.parse_args()
    if args.command == "collect":
        collect(Api(args.origin), args.directory, args.version, args.duration or DURATIONS)
    elif args.command == "report":
        rows = coverage(json.loads(path.read_text()) for path in sorted(args.directory.glob("v*.json")))
        with args.output.open("w", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(FIELDS)
            writer.writerows(rows)
    else:
        api, failed = Api(args.origin), False
        for case in json.loads(CASES.read_text())["cases"]:
            found = case_problems(case, api.get(f"/companies/{case['cik']}/analysis", **case["selection"]))
            failed |= bool(found)
            print("FAIL" if found else "ok", case["id"], *found)
        raise SystemExit(failed)


if __name__ == "__main__":
    main()
