"""Publish a reviewed update candidate through the local dataset catalog."""

import argparse
import json
import shutil
import subprocess
from pathlib import Path

from pipelines import prepare_peer_candidate as preparation
from pipelines import publish_dataset as publication
from pipelines import refresh_dataset, update_publication
from pipelines.prepare_update_candidate import coverage_packet


def limits(packet):
    """List what the reviewer has to accept, including the points every update shares."""
    evidence = packet["evidence"]
    result = dict(evidence.get("limits", {}))
    result["filing_coverage"] = f"Filings are complete through {evidence['proposed_filing_cutoff']} for the ten reviewed companies only."
    if evidence["treasury_dates_added"]:
        result["treasury_vintage"] = (
            f"{evidence['treasury_dates_added']} Treasury days through {evidence['proposed_treasury_window'][1]} use the values "
            "retrieved for this review. Treasury does not publish release times.")
    return result


def review_template(packet):
    return {"candidate_id": packet["candidate_id"], "reviewer": "", "decision": "pending", "notes": "", "accepted_limits": []}


def review(packet, decision):
    if (not isinstance(decision, dict) or set(decision) != set(review_template(packet))
            or decision["candidate_id"] != packet["candidate_id"]):
        raise ValueError("Review must identify this exact candidate packet")
    accepted, required = decision["accepted_limits"], limits(packet)
    if (decision["decision"] not in ("approve", "hold", "pending") or not isinstance(accepted, list)
            or any(not isinstance(decision[key], str) for key in ("reviewer", "notes"))
            or not set(accepted) <= required.keys()):
        raise ValueError("The review needs an approve, hold or pending decision and known limits")
    if decision["decision"] == "pending":
        return "awaiting_review"
    if not decision["reviewer"].strip() or not decision["notes"].strip():
        raise ValueError("Completed decisions require a reviewer and notes")
    if decision["decision"] == "hold":
        return "held"
    if set(accepted) != required.keys():
        raise ValueError("Accept every documented limit before this candidate can be published")
    return "approved"


def release(directory, packet_dir, decision_path, expected_version, *, prepare=None):
    if prepare is None:
        from apps.api.prepare_local import prepare_record
        prepare = prepare_record

    def publish(active):
        if (directory / refresh_dataset.BACKUP).exists():
            raise ValueError("Use a working catalog to publish an update")
        packet = coverage_packet(packet_dir)
        decision = preparation.read_json(decision_path)
        status = review(packet, decision)
        if status != "approved":
            raise ValueError(f"The update is {status.replace('_', ' ')}")
        evidence = packet["evidence"]
        folder, details = publication.snapshot_details(directory, active["snapshot_id"])
        # A repeated request finds its own candidate already serving, whatever code runs it.
        previous = (preparation.read_json(folder / update_publication.FILENAME)["updates"]
                    if update_publication.KIND in details["input_hashes"] else [])
        if previous and previous[-1]["candidate"]["candidate_id"] == packet["candidate_id"]:
            prepare(directory, active, details)
            return "ok", {"active_version": active["version"], "publication": "already_active"}
        base = evidence["inputs"]
        if (active["version"], active["snapshot_id"]) != (expected_version, base["base_snapshot_id"]):
            raise ValueError("The serving release is not the one this candidate was built and approved for")
        for name, checksum in base["methodology"].items():
            if name.startswith("database/") and publication.file_digest(publication.ROOT / name) != checksum:
                raise ValueError(f"{name} changed after the candidate was checked")
        if any(evidence[key] is not True for key in (
                "published_rows_unchanged", "fresh_restore_verified", "read_only_access_verified")):
            raise ValueError("The candidate did not finish its checks")

        artifacts = {name: (packet_dir / name).read_bytes().decode("utf-8")
                     for name in evidence["files"] if name != "candidate.dump"}
        captures = {name: (folder / filename).read_bytes()
                    for name, filename in publication.snapshot_manifests(details["input_hashes"]).items()}
        captures[update_publication.KIND] = publication.canonical({
            "updates": [*previous, {"candidate": packet, "decision": decision, "artifacts": artifacts}],
        })

        def stage_snapshot(stage, captures):
            for name, filename in publication.snapshot_manifests(captures).items():
                (stage / filename).write_bytes(captures[name])
            dump = stage / "snapshot.dump"
            shutil.copyfile(packet_dir / "candidate.dump", dump)
            if preparation.describe_file(dump) != evidence["files"]["candidate.dump"]:
                raise ValueError("The candidate backup changed during publication")
            return evidence["database_counts"]

        outcome, record = publication.publish_captures_locked(
            directory, captures, prepare=prepare, build=stage_snapshot,
        )
        return "ok", {"active_version": record["version"], "previous_version": active["version"], "publication": outcome}

    return refresh_dataset.run_attempt(directory, "publication", publish)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--decision", type=Path, help="The completed review. Omit it to print a review to complete")
    parser.add_argument("--expected-version", help="The version that must be serving when the update is published")
    parser.add_argument("--publish", action="store_true", help="Publish to the local catalog. Otherwise only check the review")
    parser.add_argument("--directory", type=Path, default=publication.DATASETS)
    args = parser.parse_args()
    try:
        packet = coverage_packet(args.candidate)
        if args.publish:
            if not args.decision or not args.expected_version:
                raise ValueError("Publishing needs --decision and --expected-version")
            result = release(args.directory.resolve(), args.candidate.resolve(), args.decision.resolve(), args.expected_version)
        elif args.decision:
            result = {"candidate_id": packet["candidate_id"], "status": review(packet, preparation.read_json(args.decision))}
        else:
            result = {"review": review_template(packet), "limits": limits(packet)}
    except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Update publication: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
