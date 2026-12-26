import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from apps.api import dataset_access
from pipelines import coverage_extension as coverage
from pipelines import refresh_dataset
from pipelines.tests import test_coverage_backlog as fixture

ROOT = Path(__file__).resolve().parents[2]
SQL_FILE = ROOT / "infrastructure/postgres/hosted_coverage.sql"
# Point this at a disposable local PostgreSQL server. The drill creates and drops its own database.
SERVER = os.environ.get("FILING_COVERAGE_DRILL_DSN")
SCHEMA = "ftf_release_drill"
READER = "ftf_phase2_reader"
ENTRY = {"version": "v0006", "snapshot_id": "6" * 64, "sec_filing_cutoff": "2026-11-19",
         "treasury_window": ["2020-01-01", "2026-11-19"], "row_counts": {"issuers": 10}}
OLDER = ENTRY | {"version": "v0004", "snapshot_id": "4" * 64, "row_counts": {"issuers": 6}}


def psql_script(path, **variables):
    # Resolve the few psql variables the file uses, so the drill runs the committed SQL.
    script = path.read_text().replace("\\set ON_ERROR_STOP on\n", "")
    for name, value in variables.items():
        script = script.replace(f':"{name}"', f'"{value}"')
    return script


class Evidence:
    """A source check that starts from the reviewed inventories and can be changed per case."""

    def __init__(self, case):
        self.source = fixture.CoverageBacklogTest()
        self.source.setUp()
        case.addCleanup(self.source.doCleanups)

    def capture(self, started):
        moment = (started + timedelta(seconds=5)).isoformat()
        self.source.retrieved = dict.fromkeys(self.source.rows, moment)
        original = fixture.review.backlog
        try:
            fixture.review.backlog = lambda evidence, *_: evidence
            document = self.source.run_review()
        finally:
            fixture.review.backlog = original
        document["treasury"][0]["retrieved_at"] = moment
        return json.dumps(document).encode()


def new_york(day, hour, minute=15):
    return datetime.fromisoformat(f"{day}T{hour:02}:{minute:02}").replace(tzinfo=refresh_dataset.EASTERN)


class DecisionTest(unittest.TestCase):
    def setUp(self):
        self.evidence = Evidence(self)

    def decide(self, day="2026-12-25", hour=19, history=()):
        document = json.loads(self.evidence.capture(new_york(day, hour).astimezone(timezone.utc)))
        outcome, verified, findings = coverage.decide(document, self.evidence.source.archive, ENTRY, list(history))
        return outcome, verified.isoformat(), [row["finding"] for row in findings]

    def test_weekend_holiday_and_clock_changes_use_completed_new_york_days(self):
        for day, hour, expected in (
            ("2026-12-25", 19, "2026-12-24"), ("2026-12-26", 19, "2026-12-25"), ("2026-12-27", 5, "2026-12-25"),
            ("2026-12-27", 6, "2026-12-26"), ("2027-03-14", 7, "2027-03-13"), ("2027-11-07", 6, "2027-11-06"),
        ):
            with self.subTest(day=day, hour=hour):
                self.assertEqual(self.decide(day, hour), ("extended", expected, []))

    def test_unchanged_day_is_recorded_without_moving(self):
        end = fixture.date(2026, 12, 24)
        self.assertEqual(self.decide(history=[("a" * 32, end, [])]), ("unchanged", "2026-12-24", []))

    def test_pending_filing_that_disappears_stays_held(self):
        pending = [{"finding": "later_filing", "accession": "0000049826-26-000999", "filed_on": "2026-12-10"}]
        history = [("a" * 32, fixture.date(2026, 12, 9), pending), ("b" * 32, fixture.date(2026, 12, 9), [])]
        self.assertEqual(self.decide(history=history), ("held", "2026-12-09", ["pending_filing_missing"]))

    def test_evidence_from_another_run_or_release_is_refused(self):
        started = new_york("2026-12-25", 19)
        document = json.loads(self.evidence.capture(started))
        source = {"started_at": started.isoformat(), "finished_at": (started + timedelta(seconds=9)).isoformat()}
        coverage.require_same_run(document, source)
        with self.assertRaisesRegex(ValueError, "not captured by this check run"):
            coverage.require_same_run(document, source | {"started_at": (started + timedelta(hours=1)).isoformat()})
        with self.assertRaisesRegex(ValueError, "different release"):
            coverage.decide(document, self.evidence.source.archive, ENTRY | {"version": "v0007"}, [])


@unittest.skipUnless(SERVER, "Set FILING_COVERAGE_DRILL_DSN to a disposable PostgreSQL server to run the drill")
class CoverageDrillTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.database = "ftf_coverage_drill_" + uuid4().hex
        with psycopg.connect(SERVER, autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(cls.database)))
            if not admin.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [READER]).fetchone():
                admin.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(READER)))
        with cls.connect() as admin:
            admin.execute(psql_script(ROOT / "infrastructure/postgres/hosted_catalog.sql", reader=READER)
                          .replace("ftf_release", SCHEMA))
            for _ in range(2):  # The migration can run again safely.
                admin.execute(psql_script(SQL_FILE, schema=SCHEMA, reader=READER))

    @classmethod
    def tearDownClass(cls):
        with psycopg.connect(SERVER, autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(cls.database)))

    @classmethod
    def connect(cls, role=None, **options):
        connection = psycopg.connect(SERVER, dbname=cls.database, autocommit=True, **options)
        if role:
            connection.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(role)))
        return connection

    def setUp(self):
        self.evidence = Evidence(self)
        with self.connect() as admin:
            admin.execute(f"ALTER TABLE {SCHEMA}.coverage_log DISABLE TRIGGER USER")
            admin.execute(f"TRUNCATE {SCHEMA}.coverage_log")
            admin.execute(f"ALTER TABLE {SCHEMA}.coverage_log ENABLE TRIGGER USER")
            admin.execute(f"DELETE FROM {SCHEMA}.state")
            admin.execute(f"INSERT INTO {SCHEMA}.state (catalog, snapshots) VALUES (%s, '{{}}')",
                          [Jsonb({"format_version": 1, "active_version": "v0006", "versions": [OLDER, ENTRY]})])

    def check(self, day="2026-12-25", hour=19, result="review_required", **changes):
        started = new_york(day, hour).astimezone(timezone.utc)
        source = {"run_id": uuid4().hex, "started_at": started.isoformat(), "active_version": "v0006",
                  "finished_at": (started + timedelta(seconds=9)).isoformat(), "result": result,
                  "sec_issuers_checked": 10, **changes}
        with self.connect() as admin:
            admin.execute(f"UPDATE {SCHEMA}.state SET refresh_status = %s", [Jsonb({"sources": source})])
        return self.evidence.capture(started)

    def record(self, evidence):
        with self.connect("ftf_coverage_recorder") as connection:
            result = coverage.record(connection, SCHEMA, evidence, self.evidence.source.archive)
        return result["outcome"], result["verified_through"]

    def rows(self):
        with self.connect() as admin:
            return admin.execute(f"SELECT outcome, starts_on::text, verified_through::text FROM {SCHEMA}.coverage_log"
                                 " ORDER BY sequence").fetchall()

    def content(self):
        with self.connect() as admin:
            return admin.execute(f"SELECT catalog, snapshots FROM {SCHEMA}.state").fetchone()

    def set_active(self, version):
        with self.connect() as admin:
            admin.execute(f"UPDATE {SCHEMA}.state SET catalog = jsonb_set(catalog, '{{active_version}}', %s)",
                          [Jsonb(version)])

    def test_quiet_days_advance_without_changing_the_release(self):
        before = self.content()
        self.assertEqual(self.record(self.check()), ("extended", "2026-12-24"))
        self.assertEqual(self.record(self.check("2026-12-26")), ("extended", "2026-12-25"))
        # A second check the same evening updates the check time only.
        self.assertEqual(self.record(self.check("2026-12-26", 20)), ("unchanged", "2026-12-25"))
        self.assertEqual(self.rows(), [("extended", "2026-11-20", "2026-12-24"), ("extended", "2026-12-25", "2026-12-25"),
                                       ("unchanged", None, "2026-12-25")])
        self.assertEqual(self.content(), before)

    def test_public_reader_receives_only_the_latest_record_per_snapshot(self):
        self.record(self.check())
        self.record(self.check("2026-12-26"))
        column = dataset_access.COVERAGE_COLUMN.format(schema=SCHEMA)
        with self.connect(READER) as reader:
            _, found = reader.execute(f"SELECT catalog{column} FROM {SCHEMA}.state WHERE singleton").fetchone()
        self.assertEqual(list(found), ["6" * 64])
        self.assertEqual({key: found["6" * 64][key] for key in ("version", "verified_through", "outcome")},
                         {"version": "v0006", "verified_through": "2026-12-25", "outcome": "extended"})

    def test_duplicate_and_parallel_records_are_idempotent(self):
        evidence = self.check()
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(set(pool.map(self.record, [evidence] * 4)), {("extended", "2026-12-24")})
        self.assertEqual(self.record(evidence), ("extended", "2026-12-24"))
        self.assertEqual(len(self.rows()), 1)

    def test_failed_running_or_replaced_checks_cannot_advance(self):
        for result in ("failed", "running"):
            with self.subTest(result=result), self.assertRaisesRegex(ValueError, "did not finish"):
                self.record(self.check(result=result))
        older = self.check()
        self.check("2026-12-26")
        with self.assertRaisesRegex(ValueError, "not captured by this check run"):
            self.record(older)
        self.assertEqual(self.rows(), [])

    def test_missing_issuer_cannot_advance(self):
        evidence = self.check(sec_issuers_checked=9)
        with self.assertRaisesRegex(psycopg.errors.RaiseException, "roster"):
            self.record(evidence)
        del self.evidence.source.rows["0000030625"]
        with self.assertRaisesRegex(ValueError, "ten reviewed issuers"):
            self.record(self.check())
        self.assertEqual(self.rows(), [])

    def test_rollback_cannot_advance_and_keeps_the_newest_record(self):
        self.record(self.check())
        self.set_active("v0004")
        with self.assertRaisesRegex(ValueError, "older release is active"):
            self.record(self.check("2026-12-26"))
        self.set_active("v0006")
        self.assertEqual(self.record(self.check("2026-12-26")), ("extended", "2026-12-25"))

    def test_pending_filing_stops_coverage_the_day_before(self):
        self.evidence.source.add("10-Q", "2026-12-10")
        self.assertEqual(self.record(self.check()), ("extended", "2026-12-09"))
        self.assertEqual(self.record(self.check("2026-12-26")), ("held", "2026-12-09"))

    def test_late_arrival_corrects_an_earlier_claim(self):
        self.record(self.check())
        self.evidence.source.add("10-K/A", "2026-12-10")
        self.assertEqual(self.record(self.check("2026-12-26")), ("corrected", "2026-12-09"))
        self.assertEqual(self.record(self.check("2026-12-27")), ("held", "2026-12-09"))
        self.assertEqual([row[0] for row in self.rows()], ["extended", "corrected", "held"])

    def test_briefly_missing_filing_holds_then_recovers(self):
        self.record(self.check())
        removed = self.evidence.source.rows["0000049826"].pop(-2)
        self.assertEqual(self.record(self.check("2026-12-26")), ("held", "2026-12-24"))
        self.evidence.source.rows["0000049826"].insert(0, removed)
        self.assertEqual(self.record(self.check("2026-12-27")), ("extended", "2026-12-26"))

    def test_database_refuses_unsupported_claims(self):
        self.check()
        with self.connect() as admin:
            (run_id,) = admin.execute(f"SELECT refresh_status#>>'{{sources,run_id}}' FROM {SCHEMA}.state").fetchone()
        valid = ["v0006", "6" * 64, run_id, "extended", "2026-11-19", "2026-12-24",
                 [f"{n:010}" for n in range(10)], "e" * 64, Jsonb([])]
        cases = {
            "active snapshot changed": {0: "v0004", 1: "4" * 64}, "rolled back": {1: "7" * 64},
            "stale": {2: "f" * 32}, "after this check": {4: "2026-11-20"}, "interval": {5: "2026-12-25"},
            "not supported": {5: "2026-11-19"}, "not supported by": {3: "corrected", 5: "2026-11-18"},
            "is not supported": {3: "held", 5: "2026-11-19"}, "roster": {6: ["1"] * 10},
        }
        call = f"SELECT {SCHEMA}.record_coverage({', '.join(['%s'] * 9)})"
        with self.connect("ftf_coverage_recorder") as recorder:
            for message, changes in cases.items():
                with self.subTest(changes=changes), self.assertRaisesRegex(psycopg.errors.RaiseException, message):
                    recorder.execute(call, [changes.get(index, value) for index, value in enumerate(valid)])
            recorder.execute(call, valid)
            with self.assertRaisesRegex(psycopg.errors.RaiseException, "different coverage record"):
                recorder.execute(call, [*valid[:5], "2026-12-23", *valid[6:]])

    def test_only_the_recorder_can_add_and_no_role_can_change_records(self):
        evidence = self.check()
        self.record(evidence)
        denied = psycopg.errors.InsufficientPrivilege
        writes = (f"INSERT INTO {SCHEMA}.coverage_log (version) VALUES ('v0006')",
                  f"UPDATE {SCHEMA}.coverage_log SET outcome = 'held'", f"DELETE FROM {SCHEMA}.coverage_log",
                  f"UPDATE {SCHEMA}.state SET catalog = '{{}}'", f"UPDATE {SCHEMA}.state SET refresh_status = '{{}}'")
        for role in ("ftf_coverage_recorder", READER):
            with self.connect(role) as connection:
                self.assertEqual(connection.execute(f"SELECT count(*) FROM {SCHEMA}.coverage_log").fetchone(), (1,))
                for statement in writes:
                    with self.subTest(role=role, statement=statement), self.assertRaises(denied):
                        connection.execute(statement)
        with self.connect(READER) as reader, self.assertRaises(denied):
            reader.execute(f"SELECT {SCHEMA}.record_coverage({', '.join(['NULL'] * 9)})")
        with self.connect() as admin, self.assertRaisesRegex(psycopg.errors.RestrictViolation, "append-only"):
            admin.execute(f"DELETE FROM {SCHEMA}.coverage_log")


if __name__ == "__main__":
    unittest.main()
