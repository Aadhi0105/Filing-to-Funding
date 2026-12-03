"""Publish a reviewed peer candidate through the local dataset catalog."""

import argparse
import shutil
import subprocess
from pathlib import Path

from pipelines import prepare_peer_candidate as preparation
from pipelines import publish_dataset as publication
from pipelines import refresh_dataset


def release(directory, packet_dir, decision_path, *, prepare=None):
    if prepare is None:
        from apps.api.prepare_local import prepare_record
        prepare = prepare_record

    def publish(active):
        if (directory / refresh_dataset.BACKUP).exists():
            raise ValueError("Use a working catalog to publish a peer candidate")
        packet = preparation.verify_packet(packet_dir)
        decision = preparation.read_json(decision_path)
        if preparation.review(packet, decision) != "approved_for_release_review":
            raise ValueError("Peer review must approve every issuer and accept the documented limits")
        evidence = packet["evidence"]
        archive, source = preparation.inputs(packet_dir, directory)
        if evidence["inputs"] != source or evidence["fresh_restore_verified"] is not True:
            raise ValueError("Peer candidate inputs or restore verification no longer match")
        _, baseline = publication.snapshot_details(directory, source["base_snapshot_id"])
        if (active["snapshot_id"] != source["base_snapshot_id"]
                and "peer_expansion" not in publication.snapshot_details(directory, active["snapshot_id"])[1]["input_hashes"]):
            raise ValueError("Activate the reviewed base dataset before publishing this candidate")

        artifacts = {name: (packet_dir / name).read_bytes().decode("utf-8")
                     for name in evidence["files"] if name != "candidate.dump"}
        bundle = publication.canonical({"candidate": packet, "decision": decision, "artifacts": artifacts})
        captures = {name: (archive / filename).read_bytes()
                    for name, filename in publication.snapshot_manifests(baseline["input_hashes"]).items()}
        captures["peer_expansion"] = bundle

        def stage_snapshot(stage, captures):
            for name, filename in publication.snapshot_manifests(captures).items():
                (stage / filename).write_bytes(captures[name])
            dump = stage / "snapshot.dump"
            shutil.copyfile(packet_dir / "candidate.dump", dump)
            if preparation.describe_file(dump) != evidence["files"]["candidate.dump"]:
                raise ValueError("The candidate dump changed during publication")
            return evidence["database_counts"]

        outcome, record = publication.publish_captures_locked(
            directory, captures, prepare=prepare, build=stage_snapshot,
        )
        return "ok", {"active_version": record["version"], "publication": outcome}

    return refresh_dataset.run_attempt(directory, "publication", publish)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--decision", type=Path, required=True)
    parser.add_argument("--directory", type=Path, default=publication.DATASETS)
    args = parser.parse_args()
    try:
        release(args.directory.resolve(), args.candidate.resolve(), args.decision.resolve())
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Peer publication: {error}\n")


if __name__ == "__main__":
    main()
