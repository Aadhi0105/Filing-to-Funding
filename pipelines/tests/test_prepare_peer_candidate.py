import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipelines import prepare_peer_candidate as workflow


class PeerCandidateTest(unittest.TestCase):
    def write_packet(self, folder):
        for filename in workflow.FILES:
            (folder / filename).write_text(f"{filename}\n", encoding="utf-8")
        evidence = {
            "format_version": 1,
            "files": {name: workflow.describe_file(folder / name) for name in workflow.FILES},
            "inputs": {"base_version": "test"},
            "coverage": {"FLS": {}, "HUBB": {}, "IR": {}, "XYL": {}},
            "limits": workflow.LIMITS,
        }
        packet = {"candidate_id": workflow.datasets.digest(evidence), "evidence": evidence}
        workflow.datasets.write_json(folder / "candidate.json", packet)
        return packet

    def test_review_requires_every_issuer_and_all_documented_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            packet = self.write_packet(Path(directory))
            decision = workflow.review_template(packet)
            self.assertEqual(workflow.review(packet, decision), "awaiting_review")
            decision["reviewer"] = "Test reviewer"
            for ticker in decision["issuer_decisions"]:
                decision["issuer_decisions"][ticker] = {"decision": "approve", "notes": "Reviewed source evidence."}
            with self.assertRaisesRegex(ValueError, "documented limits"):
                workflow.review(packet, decision)
            decision["accepted_limits"] = list(workflow.LIMITS)
            self.assertEqual(workflow.review(packet, decision), "approved_for_release_review")
            wrong_id = copy.deepcopy(decision)
            wrong_id["candidate_id"] = "a" * 64
            with self.assertRaisesRegex(ValueError, "exact candidate"):
                workflow.review(packet, wrong_id)
            del decision["issuer_decisions"]["FLS"]
            with self.assertRaisesRegex(ValueError, "every candidate issuer"):
                workflow.review(packet, decision)

    def test_hold_requires_notes_and_prevents_approval(self):
        with tempfile.TemporaryDirectory() as directory:
            packet = self.write_packet(Path(directory))
            decision = workflow.review_template(packet)
            decision["reviewer"] = "Test reviewer"
            decision["issuer_decisions"]["FLS"]["decision"] = "hold"
            with self.assertRaisesRegex(ValueError, "require a reviewer and notes"):
                workflow.review(packet, decision)
            decision["issuer_decisions"]["FLS"]["notes"] = "Revisit the cash presentation."
            self.assertEqual(workflow.review(packet, decision), "held")

    def test_changed_coverage_invalidates_candidate(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            packet = self.write_packet(folder)
            self.assertEqual(workflow.verify_packet(folder), packet)
            (folder / "coverage.csv").write_text("changed coverage\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "checksum mismatch for coverage.csv"):
                workflow.verify_packet(folder)

    def test_retry_reuses_existing_packet_and_rejects_different_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            local = Path(directory)
            folder = local / "candidate"
            folder.mkdir()
            packet = self.write_packet(folder)
            with patch.object(workflow, "LOCAL", local), patch.object(workflow, "build_database") as build:
                with patch.object(workflow, "inputs", return_value=(local, packet["evidence"]["inputs"])):
                    self.assertEqual(workflow.prepare(local / "captures", local / "base", folder), packet)
                with patch.object(workflow, "inputs", return_value=(local, {"base_version": "different"})):
                    with self.assertRaisesRegex(ValueError, "different inputs"):
                        workflow.prepare(local / "captures", local / "base", folder)
                build.assert_not_called()

    def test_failed_database_check_does_not_leave_a_candidate(self):
        with tempfile.TemporaryDirectory() as directory:
            local = Path(directory)
            captures = local / "captures"
            captures.mkdir()
            names = ("sec.json", "statements.jsonl")
            for name in names:
                (captures / name).write_text("{}\n", encoding="utf-8")
            source = {
                "captures": {name: workflow.describe_file(captures / name) for name in names},
                "inventory_sha256": workflow.describe_file(workflow.peers.INVENTORY)["sha256"],
            }
            output = local / "candidate"
            with (
                patch.object(workflow, "LOCAL", local),
                patch.object(workflow, "inputs", return_value=(local, source)),
                patch.object(workflow.peers, "reconcile", return_value=([], [])),
                patch.object(workflow, "build_database", side_effect=ValueError("failed database check")),
            ):
                with self.assertRaisesRegex(ValueError, "failed database check"):
                    workflow.prepare(captures, local / "base", output)
            self.assertFalse(output.exists())
            self.assertEqual(set(local.iterdir()), {captures})


if __name__ == "__main__":
    unittest.main()
