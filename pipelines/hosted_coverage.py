"""Record how far the latest hosted source check extends filing coverage. Never publishes a dataset."""

import argparse
import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from pipelines import coverage_extension, refresh_dataset
from pipelines.hosted_source_check import CloudArchive, connect


def run(schema):
    run_id = None
    try:
        with connect("FILING_COVERAGE_DB", r"ftf_coverage_runner_[ab]") as connection:
            connection.execute("SET LOCAL statement_timeout = '8s'")
            _, source, _ = coverage_extension.read_state(connection, schema)
        run_id = source["run_id"]
        archive = CloudArchive()
        evidence = archive.download(f"sources/checks/{run_id}.json")
        with TemporaryDirectory(prefix="ftf-coverage-") as folder:
            document = json.loads(evidence)
            for kind, extension in (("sec", "json"), ("treasury", "csv")):
                for capture in document[kind]:
                    content = archive.download(f"sources/{capture['sha256']}.{extension}")
                    (Path(folder) / f"{capture['sha256']}.{extension}").write_bytes(content)
            # Reread the state in the writing transaction. A newer check makes this evidence stale.
            with connect("FILING_COVERAGE_DB", r"ftf_coverage_runner_[ab]") as connection:
                connection.execute("SET LOCAL statement_timeout = '8s'")
                _, latest, _ = coverage_extension.read_state(connection, schema)
                if latest.get("run_id") != run_id:
                    raise ValueError("A newer source check started")
                result = coverage_extension.record(connection, schema, evidence, Path(folder))
    except Exception as error:
        refresh_dataset.emit("coverage_failed", "ERROR", run_id=run_id, error_type=type(error).__name__)
        raise RuntimeError("Filing coverage was not recorded") from None
    needs_review = result["outcome"] in ("held", "corrected") or bool(result["findings"])
    refresh_dataset.emit("coverage_recorded", "WARNING" if needs_review else "INFO", **result)
    # The heartbeat only proves that checks run. This alerts when they run but coverage stays behind.
    today = refresh_dataset.now().astimezone(refresh_dataset.EASTERN).date()
    age = (today - date.fromisoformat(result["verified_through"])).days
    if age >= refresh_dataset.COVERAGE_LIMIT_DAYS:
        refresh_dataset.emit("coverage_backlog_overdue", "WARNING", run_id=run_id, age_days=age,
                             verified_through=result["verified_through"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog-schema", choices=coverage_extension.SCHEMAS, default="ftf_release_drill",
                        help="The rehearsal catalog unless the live catalog is named")
    run(parser.parse_args().catalog_schema)


if __name__ == "__main__":
    main()
