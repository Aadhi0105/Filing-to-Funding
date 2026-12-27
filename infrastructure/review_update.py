"""Show the owner what a data update would publish and record their decision. Nothing is published.

.local/phase2-python/bin/python infrastructure/review_update.py

The decision is saved beside the candidate, in the .local folder that Git ignores.
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rehearse_joint as joint
from pipelines import prepare_peer_candidate as preparation, publish_dataset as datasets, refresh_dataset
from pipelines import release_update_candidate as release
from pipelines.prepare_update_candidate import coverage_packet

CANDIDATE = "c174271d78683ba202da6fef0a2013c1abc261daa89cec232ee161d1361a4181"
TREASURY = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{0}/all"
            "?type=daily_treasury_yield_curve&field_tdr_date_value={0}&page&_format=csv")


def find_candidate():
    for name in ("update", "candidate"):
        for path in datasets.ROOT.glob(f".local/coverage-backlog/*/{name}/candidate.json"):
            if preparation.read_json(path)["candidate_id"] == CANDIDATE:
                return path.parent
    joint.stop("The rehearsed candidate was not found in .local/coverage-backlog.")


def show(folder, packet):
    evidence = packet["evidence"]
    start, end = date(2026, 11, 20), date.fromisoformat(evidence["proposed_treasury_window"][1])

    def curves(content):
        return {day: values for day, values in sorted(refresh_dataset.treasury_csv_curves(content).items()) if start <= day <= end}

    staged = curves((folder / "treasury.csv").read_bytes())
    status, text, _ = joint.fetch(TREASURY.format(end.year), None)
    if status != 200:
        joint.stop(f"Treasury answered {status}. Try again later. Nothing was recorded.")
    today = curves(text.encode())
    missing = [day for day in (start + timedelta(days=count) for count in range((end - start).days + 1))
               if day.weekday() < 5 and day not in staged]
    print(f"Candidate {packet['candidate_id'][:12]}, built on {evidence['inputs'].get('base_version', 'v0006')}. Files are intact.\n")
    print(f"New Treasury days: {len(staged)}. Weekdays without rates: {', '.join(map(str, missing)) or 'none'}")
    maturities = sorted(next(iter(staged.values())))
    print("  Date        " + "".join(f"{months // 12:>4}-year" for months in maturities) + "   Treasury today")
    for day, values in staged.items():
        print(f"  {day}  " + "".join(f"{values[months]:>9}" for months in maturities)
              + ("   same" if today.get(day) == values else "   DIFFERENT"))
    if staged != today or len(staged) != evidence["treasury_dates_added"]:
        joint.stop("The candidate no longer matches Treasury. Nothing was recorded. Tell Claude before continuing.")
    print(f"\nSEC filings: complete through {evidence['proposed_filing_cutoff']}, {evidence['database_counts']['filings']} filings, none added")
    for key, text in (("published_rows_unchanged", "Published rows unchanged"), ("fresh_restore_verified", "Restored copy matches"),
                      ("read_only_access_verified", "API reader cannot write")):
        print(f"{text}: {'yes' if evidence.get(key) is True else 'NO'}")
        if evidence.get(key) is not True:
            joint.stop("The candidate did not finish its checks. Nothing was recorded.")


def decide(packet):
    print("\nThis records your review. It does not publish anything. Press Ctrl+C to leave without recording.")
    limits, accepted = release.limits(packet), []
    for key, text in limits.items():
        if input(f"\n  {text}\n  Do you accept this limit? (yes/no) ").strip().lower() == "yes":
            accepted.append(key)
    decision = ""
    while decision not in ("approve", "hold"):
        decision = input("\nYour decision (approve/hold): ").strip().lower()
    if decision == "approve" and len(accepted) != len(limits):
        joint.stop("Approval needs every limit accepted. Nothing was recorded.")
    return release.review_template(packet) | {
        "decision": decision, "accepted_limits": accepted, "reviewer": input("Your name: ").strip(),
        "notes": input("In your own words, what you checked and why: ").strip()}


def main():
    folder = find_candidate()
    packet = coverage_packet(folder)
    target = folder.parent / "owner-decision.json"
    show(folder, packet)
    if target.exists():
        print(f"\nA decision is already recorded: {release.review(packet, preparation.read_json(target))}. Nothing was changed.")
        return
    try:
        decision = decide(packet)
    except (KeyboardInterrupt, EOFError):
        joint.stop("Nothing was recorded.")
    status = release.review(packet, decision)
    datasets.write_json(target, decision)
    print(f"\nRESULT: DECISION RECORDED, {status}. Nothing was published.")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError) as error:
        joint.stop(f"{error}. Nothing was recorded.")
