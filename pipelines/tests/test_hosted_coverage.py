import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from pipelines import coverage_extension, hosted_coverage, refresh_dataset

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = json.dumps({"sec": [{"sha256": "a" * 64}], "treasury": [{"sha256": "b" * 64}]}).encode()


class HostedCoverageTest(unittest.TestCase):
    def run_job(self, result=None, runs=("run", "run"), today=26):
        states = [(None, {"run_id": run}, []) for run in runs]
        with (
            patch.object(hosted_coverage, "connect", side_effect=lambda *_: nullcontext(MagicMock())),
            patch.object(hosted_coverage, "CloudArchive") as archive,
            patch.object(coverage_extension, "read_state", side_effect=states),
            patch.object(coverage_extension, "record", return_value=result) as record,
            patch.object(refresh_dataset, "now", return_value=datetime(2026, 12, today, 12, tzinfo=timezone.utc)),
            patch.object(refresh_dataset, "emit") as emit,
        ):
            archive.return_value.download.return_value = EVIDENCE
            try:
                hosted_coverage.run("ftf_release_drill")
            finally:
                self.recorded = record.called
                self.events = [call.args[:2] for call in emit.call_args_list]

    def test_reports_quiet_days_reviews_and_a_lasting_backlog(self):
        quiet = {"outcome": "extended", "verified_through": "2026-12-24", "findings": []}
        self.run_job(quiet)
        self.assertEqual(self.events, [("coverage_recorded", "INFO")])
        self.run_job(quiet | {"outcome": "held", "findings": [{}]}, today=30)
        self.assertEqual(self.events, [("coverage_recorded", "WARNING"), ("coverage_backlog_overdue", "WARNING")])

    def test_newer_check_makes_the_evidence_stale(self):
        with self.assertRaisesRegex(RuntimeError, "not recorded"):
            self.run_job(runs=("run", "newer"))
        self.assertFalse(self.recorded)
        self.assertEqual(self.events, [("coverage_failed", "ERROR")])

    def test_job_image_contains_everything_it_imports_and_reads(self):
        with tempfile.TemporaryDirectory() as folder:
            image = Path(folder)
            lines = (ROOT / "infrastructure/docker/source-check.Dockerfile").read_text().splitlines()
            for line in lines:
                if line.startswith("COPY ") and "/tmp/" not in line:
                    *sources, target = line.split()[1:]
                    (image / target).mkdir()
                    for source in (path for pattern in sources for path in ROOT.glob(pattern)):
                        (image / target / source.name).write_bytes(source.read_bytes())
            script = ("from pipelines import coverage_backlog as review, hosted_coverage\n"
                      "print(sum(map(len, review.reviewed_filings().values())))")
            result = subprocess.run([sys.executable, "-B", "-c", script], cwd=image, capture_output=True, text=True,
                                    env={"PATH": os.environ["PATH"]}, timeout=30)
            self.assertEqual((result.returncode, result.stdout.strip()), (0, "268"), result.stderr)


if __name__ == "__main__":
    unittest.main()
