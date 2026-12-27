"""Rehearse a reviewed update from evidence to rollback. The database part needs a disposable PostgreSQL server."""

import copy
import hashlib
import json
import os
import shutil
import unittest
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from apps.api import dataset_access, main as api
from pipelines import backfill_sec as sec, coverage_backlog, coverage_extension, hosted_release, rehearse_update
from pipelines import prepare_coverage_candidate as treasury, prepare_peer_candidate as preparation
from pipelines import prepare_update_candidate as builder, publish_dataset as datasets, qualify_sec, refresh_dataset
from pipelines import release_update_candidate as release, update_publication
from pipelines.tests.test_coverage_extension import READER, ROOT, SCHEMA, SERVER, SQL_FILE, Evidence, psql_script

HUBB = "0000048898"
LATE = "0000048898-26-000999"
PERIODS = ("2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30")
ORIGINAL = {"Assets": 11898300, "AssetsCurrent": 3085500, "LiabilitiesCurrent": 2018600,
            "CashAndCashEquivalentsAtCarryingValue": 334500, "CFO": 659000, "CAPEX": 119800,
            "REVENUE": 5101000, "ProfitLoss": 689800}
CONCEPTS = {"Assets": "total_assets", "AssetsCurrent": "current_assets", "LiabilitiesCurrent": "current_liabilities",
            "CashAndCashEquivalentsAtCarryingValue": "cash_and_equivalents", "CFO": "operating_cash_flow",
            "CAPEX": "cash_capex_outflow", "REVENUE": "revenue", "ProfitLoss": "net_income"}
TAGS = {"CFO": "NetCashProvidedByUsedInOperatingActivities", "CAPEX": "PaymentsToAcquirePropertyPlantAndEquipment",
        "REVENUE": "RevenueFromContractWithCustomerExcludingAssessedTax"}
LABELS = {"Assets": "Total assets", "AssetsCurrent": "Total current assets", "LiabilitiesCurrent": "Total current liabilities",
          "CashAndCashEquivalentsAtCarryingValue": "Cash and cash equivalents",
          "CFO": "Net cash provided by operating activities", "CAPEX": "Capital expenditures",
          "REVENUE": "Net sales", "ProfitLoss": "Net income"}
# The original publication's pinned totals. Later releases must pass this without the rows they added.
PINNED = """\\set ON_ERROR_STOP on
DO $check$ BEGIN
    IF (SELECT count(*) FROM core.filings) <> 268 OR (SELECT count(*) FROM core.treasury_yield_observations) <> 3
        OR (SELECT count(*) FROM raw.source_fetches) <> 12 THEN
        RAISE EXCEPTION 'The original release changed';
    END IF;
END $check$;
"""


def statement(amounts, *, end="2026-09-30", start="2026-01-01"):
    """A small inline XBRL report with the three statements the reviewed rules expect."""
    def row(name, context, tag=None, label=None):
        tag = tag or TAGS.get(name, name)
        value = amounts.get(name, 1)
        return (f'<tr><td>{label or LABELS[name]}</td><td><ix:nonFraction id="f-{name}" name="us-gaap:{tag}" contextRef="{context}" '
                f'unitRef="usd" decimals="-5" scale="3" format="ixt:num-dot-decimal">{value:,}</ix:nonFraction></td></tr>')
    entity = f'<xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">{HUBB}</xbrli:identifier></xbrli:entity>'
    balance = "".join(row(name, "now") for name in ("Assets", "AssetsCurrent", "LiabilitiesCurrent",
                                                    "CashAndCashEquivalentsAtCarryingValue"))
    flows = (row("CFO", "ytd") + row("CAPEX", "ytd")
             + row("INV", "ytd", "NetCashProvidedByUsedInInvestingActivities", "Net cash used in investing activities")
             + row("FIN", "ytd", "NetCashProvidedByUsedInFinancingActivities", "Net cash used in financing activities"))
    income = row("REVENUE", "ytd") + row("OP", "ytd", "OperatingIncomeLoss", "Operating income") + row("ProfitLoss", "ytd")
    return (
        '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" '
        'xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:us-gaap="http://fasb.org/us-gaap/2026" '
        'xmlns:iso4217="http://www.xbrl.org/2003/iso4217" xmlns:ixt="http://www.xbrl.org/inlineXBRL/transformation/2020-02-12"><body>'
        f'<div><xbrli:context id="now">{entity}<xbrli:period><xbrli:instant>{end}</xbrli:instant></xbrli:period></xbrli:context>'
        f'<xbrli:context id="ytd">{entity}<xbrli:period><xbrli:startDate>{start}</xbrli:startDate><xbrli:endDate>{end}</xbrli:endDate>'
        '</xbrli:period></xbrli:context><xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit></div>'
        f"<table>{balance}</table><table>{flows}</table><table>{income}</table></body></html>"
    ).encode()


def company_facts(amounts, accession=LATE, form="10-Q/A", filed="2026-12-10"):
    facts = {}
    for name, concept in CONCEPTS.items():
        item = {"accn": accession, "form": form, "filed": filed, "end": "2026-09-30", "val": amounts[name] * 1000}
        if name in ("CFO", "CAPEX", "REVENUE", "ProfitLoss"):
            item["start"] = "2026-01-01"
        facts[TAGS.get(name, name)] = {"units": {"USD": [item]}}
    return {"cik": int(HUBB), "facts": {"us-gaap": facts}}


class UpdateRulesTest(unittest.TestCase):
    def test_fiscal_periods_match_the_published_calendars(self):
        for year_end, first_year in ((12, 2021), (9, 2022)):
            for end, expected in sec.periods(year_end, first_year).items():
                found = builder.fiscal_period(year_end, date.fromisoformat(end))
                self.assertEqual(found, {key: expected[key] for key in found})
        self.assertEqual(builder.fiscal_period(12, date(2026, 12, 31))["fiscal_quarter"], None)
        self.assertEqual(builder.fiscal_period(9, date(2026, 12, 31))["fiscal_year"], 2027)
        for day in (date(2026, 12, 30), date(2026, 11, 30)):
            with self.assertRaisesRegex(ValueError, "fiscal quarter"):
                builder.fiscal_period(12, day)

    def test_values_change_only_where_and_when_a_filing_reports_them(self):
        filing = {"accession": LATE, "cik": HUBB, "filed_on": "2026-12-10"}
        fact = {"accession": LATE, "concept": "revenue", "period_start": "2026-01-01", "period_end": "2026-09-30",
                "reporting_basis": "consolidated", "scope_key": "hubb_as_reported"}
        key = (HUBB, "revenue", "2026-01-01", "2026-09-30", "consolidated", "hubb_as_reported")
        old, new = ("10", "available", "a"), ("12", "available", "b")
        before = {None: {key: old}, "2026-12-09": {key: old}, "2026-12-10": {key: old}}
        after = {None: {key: new}, "2026-12-09": {key: old}, "2026-12-10": {key: new}}
        self.assertEqual([(row["before"], row["after"]) for row in builder.compare_values(before, after, [filing], [fact])],
                         [("10", "12")])
        for change in ({**after, "2026-12-09": {key: new}}, {**after, None: {key: new, (HUBB, "net_income", *key[2:]): new}}):
            with self.assertRaisesRegex(ValueError, "unsupported value"):
                builder.compare_values(before, change, [filing], [fact])

    def test_treasury_problem_is_reported_without_blocking_filings(self):
        for reason, error in (("changed at the source", None), ("unreadable", ValueError("unreadable"))):
            summary = {"published_observations_changed": ["2026-11-18"]}
            with patch.object(coverage_backlog, "treasury_backlog", return_value=summary, side_effect=error):
                added, status = builder.review_treasury({"treasury": []}, Path(), {}, date(2026, 11, 19))
            self.assertEqual((added, status["status"]), ([], "held"))
            self.assertIn(reason, status["reason"])

    def test_review_needs_a_named_approval_and_every_limit(self):
        packet = {"candidate_id": "c" * 64, "evidence": {
            "proposed_filing_cutoff": "2026-12-24", "proposed_treasury_window": ["2020-01-01", "2026-12-24"],
            "treasury_dates_added": 24, "limits": {"changed_values": "One value changes."}}}
        decision = release.review_template(packet)
        self.assertEqual(release.review(packet, decision), "awaiting_review")
        decision.update(decision="approve")
        with self.assertRaisesRegex(ValueError, "reviewer and notes"):
            release.review(packet, decision)
        decision.update(reviewer="Reviewer", notes="Checked.", accepted_limits=["filing_coverage"])
        with self.assertRaisesRegex(ValueError, "every documented limit"):
            release.review(packet, decision)
        self.assertEqual(release.review(packet, decision | {"decision": "hold"}), "held")
        decision["accepted_limits"] = ["changed_values", "filing_coverage", "treasury_vintage"]
        self.assertEqual(release.review(packet, decision), "approved")
        with self.assertRaisesRegex(ValueError, "exact candidate"):
            release.review(packet, decision | {"candidate_id": "d" * 64})

    def test_only_a_notice_can_be_dismissed(self):
        row = {"accession": LATE, "cik": HUBB, "form_type": "NT 10-Q", "filed_on": "2026-12-10", "decision": "dismissed"}
        self.assertEqual(list(coverage_backlog.dismissed_notices([row])), [LATE])
        self.assertEqual(coverage_backlog.dismissed_notices([row, row | {"decision": "reinstated"}]), {})
        for form in ("10-Q", "10-K/A", "10-KT"):
            with self.subTest(form=form), self.assertRaisesRegex(ValueError, "reviewed notice"):
                coverage_backlog.dismissed_notices([row | {"form_type": form}])


@unittest.skipUnless(SERVER, "Set FILING_COVERAGE_DRILL_DSN to a disposable PostgreSQL server to run the drill")
class UpdateDrillTest(unittest.TestCase):
    """One continuous rehearsal. Its database names start with ftf_api_v000 and it removes the ones it creates."""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.catalog = self.root / "datasets"
        self.output = datasets.ROOT / ".local/coverage-backlog" / f"drill-{uuid4().hex}"
        self.addCleanup(shutil.rmtree, self.output, True)
        self.evidence = Evidence(self)
        self.sources = self.evidence.source.archive
        server = conninfo_to_dict(SERVER)
        programs = os.environ.get("FILING_DRILL_PG_BIN")
        connection = ["-h", server["host"], "-p", server.get("port", "5432"), "-U", server["user"]]
        self.tool = lambda name, *rest: [str(Path(programs) / name) if programs else name, *connection, *rest]
        self.main_database = "ftf_update_drill_" + uuid4().hex
        self.base_database = "ftf_update_base_" + uuid4().hex
        self.addCleanup(self.drop_databases)
        checks = self.root / "checks"
        checks.mkdir()
        (checks / "peer_expansion.sql").write_text(PINNED)
        shutil.copy(ROOT / "database/tests/sec_statement_conflicts.sql", checks)
        for target, name, value in (
            (update_publication, "TESTS", checks), (datasets, "CHECKS", ("sec_statement_conflicts", "peer_expansion")),
            (dataset_access, "hosted_reader", self.hosted_reader), (refresh_dataset, "notify_if_published", self.notify),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        environment = patch.dict(os.environ, {"FILING_RUNTIME": "hosted", "FILING_ROLLBACK_DRILL": "1", "FILING_COVERAGE_LOG": "1"})
        environment.start()
        self.addCleanup(environment.stop)
        self.notified = []
        self.client = TestClient(api.app)
        self.run_sql("postgres", f"CREATE DATABASE {self.main_database}")
        with self.connect(self.main_database) as admin:
            if not admin.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [READER]).fetchone():
                admin.execute(f"CREATE ROLE {READER} NOLOGIN")
            admin.execute(psql_script(ROOT / "infrastructure/postgres/hosted_catalog.sql", reader=READER)
                          .replace("ftf_release", SCHEMA))
            for name in (SQL_FILE, SQL_FILE.with_name("hosted_release.sql"), SQL_FILE.with_name("hosted_release.sql")):
                admin.execute(psql_script(name, schema=SCHEMA, reader=READER))
        self.publish_base()

    # Setup helpers

    def notify(self, attempt):
        self.notified.append(attempt)

    @contextmanager
    def hosted_reader(self, database, **_):
        name = self.main_database if database == "postgres" else database
        with psycopg.connect(SERVER, dbname=name, row_factory=dict_row, options=f"-c role={READER}") as connection:
            connection.execute("SET TRANSACTION READ ONLY")
            connection.execute("SET LOCAL TimeZone = 'UTC'")
            yield connection

    def connect(self, database):
        return psycopg.connect(SERVER, dbname=database, autocommit=True)

    def run_sql(self, database, statement, parameters=None):
        with self.connect(database) as admin:
            cursor = admin.execute(statement, parameters)
            return cursor.fetchall() if cursor.description else None

    def drop_databases(self):
        names = [self.main_database, self.base_database]
        if (self.catalog / "catalog.json").exists():
            names += [f"ftf_api_{row['version']}_{row['snapshot_id'][:12]}" for row in datasets.read_catalog(self.catalog)["versions"]]
        for name in names:
            self.run_sql("postgres", f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")

    def archive_source(self, content, extension):
        """Keep a fixture in the local archive, as a real capture would be."""
        # Unique bytes give every run its own snapshot and database names.
        content += b"" if extension == "json" and content.startswith(b"{") else f"\n<!-- {self.main_database} -->".encode()
        digest = hashlib.sha256(content).hexdigest()
        path = datasets.ROOT / f".local/source-cache/{digest}.{extension}"
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(content)
            self.addCleanup(path.unlink)
        return {"sha256": digest, "storage_key": f".local/source-cache/{digest}.{extension}", "byte_count": len(content)}

    def publish_base(self):
        """A stand-in for the live release: ten issuers, 268 filing records, one company's statements, one rate day."""
        when = "2026-11-20T12:00:00+00:00"
        issuers = {issuer[0]: issuer for issuer in coverage_backlog.ISSUERS}
        submissions, batch = [], []
        for cik, filings in coverage_backlog.reviewed_filings().items():
            source = {"cik": cik, "source_kind": "sec_submissions", "source_url": sec.endpoint(cik, "sec_submissions"),
                      "retrieved_at": when, **self.archive_source(f"base {cik}".encode(), "json")}
            submissions.append(source)
            batch.append({"cik": cik, "ticker": issuers[cik][1], "legal_name": issuers[cik][2], "sources": [source], "facts": [],
                          "filings": [{**builder.fiscal_period(issuers[cik][3], date.fromisoformat(row["report_end"])),
                                       **row, "accession": accession, "accepted_at": row["accepted_at_utc"],
                                       "metadata_source_url": source["source_url"]} for accession, row in filings.items()]})
        statements, records = [], []
        for accession, row in coverage_backlog.reviewed_filings()[HUBB].items():
            if row["report_end"] == PERIODS[-1]:
                source = {"accession": accession, "source_kind": "sec_filing", "source_url": row["filing_url"],
                          "retrieved_at": when, **self.archive_source(b"base statement", "html")}
                facts = []
                for name, concept in CONCEPTS.items():
                    flow = name in ("CFO", "CAPEX", "REVENUE", "ProfitLoss")
                    facts.append({
                        "accession": accession, "concept": concept, "period_start": "2026-01-01" if flow else None,
                        "period_end": row["report_end"], "reporting_basis": "consolidated",
                        "scope_key": "hubb_as_reported" if flow else "historical_balance_sheet", "reported_decimals": "-5",
                        "value": str(ORIGINAL[name] * (-1000 if name == "CAPEX" else 1000)), "source_locator": f"base.htm#{name}"})
                    if flow and name != "CAPEX":  # Second-quarter totals, so the third quarter can be derived.
                        facts.append(facts[-1] | {"period_end": "2026-06-30", "value": str(ORIGINAL[name] * 600)})
                facts.append(facts[-1] | {"concept": "cash_capex_outflow", "value": "-70000000", "period_end": "2026-06-30",
                                          "period_start": "2026-01-01", "scope_key": "hubb_as_reported"})
                statements.append(source)
                records.append((row, source, facts))
        rates = {date(2026, 11, 19): {24: "4.76", 60: "4.86", 120: "5.04"}}
        curve = {"year": 2026, "source_url": "https://home.treasury.gov/base?field_tdr_date_value=2026", "retrieved_at": when,
                 **self.archive_source(b"base rates", "xml")}
        self.run_sql("postgres", f"CREATE DATABASE {self.base_database}")
        migrate = [*self.tool("psql"), "-X", "-q", "-v", "ON_ERROR_STOP=1", "-d", self.base_database]
        datasets.run([*migrate, "-f", str(ROOT / "database/migrate.sql")])
        quiet = preparation.psql(self.tool, self.base_database, "-q", "-o", "/dev/null")
        sec.load_batch(batch, self.base_database, psql=quiet)
        qualify_sec.load(records, self.base_database, psql=quiet)
        treasury.load_treasury(self.tool, self.base_database, treasury.treasury_document(curve, rates))

        def stage(folder, captures):
            for kind, (_, filename) in datasets.IMPORTS.items():
                (folder / filename).write_bytes(captures[kind])
            datasets.run([*self.tool("pg_dump"), "-Fc", "--no-owner", "--no-privileges", "-f", str(folder / "snapshot.dump"),
                          self.base_database])
            return json.loads(preparation.query(self.tool, self.base_database, datasets.COUNTS_SQL))

        captures = {"sec": json.dumps(submissions).encode(), "statements": b"\n".join(map(datasets.canonical, statements)),
                    "treasury": json.dumps([curve]).encode()}
        with datasets.publication_lock(self.catalog):
            _, record = datasets.publish_captures_locked(self.catalog, captures, prepare=self.prepare_api, build=stage)
        _, details = datasets.snapshot_details(self.catalog, record["snapshot_id"])
        self.run_sql(self.main_database, f"INSERT INTO {SCHEMA}.state (catalog, snapshots) VALUES (%s, %s)",
                     [Jsonb(datasets.read_catalog(self.catalog)), Jsonb({record["snapshot_id"]: details})])

    def prepare_api(self, directory, record, details):
        hosted_release.prepare(self.tool, directory / "snapshots" / record["snapshot_id"], record, details)

    # Rehearsal helpers

    def check(self, day):
        """Run a source check at 19:15 in New York and return the evidence file."""
        started = datetime.fromisoformat(f"{day}T19:15").replace(tzinfo=refresh_dataset.EASTERN).astimezone(timezone.utc)
        document = json.loads(self.evidence.capture(started))
        document["reviewed_version"] = datasets.read_catalog(self.catalog)["versions"][-1]["version"]
        document["treasury"][0]["source_url"] = "https://home.treasury.gov/par-yield-curve-rates-2026.csv"
        path = self.root / f"check-{day}.json"
        path.write_text(json.dumps(document))
        source = {"run_id": uuid4().hex, "started_at": started.isoformat(), "result": "review_required",
                  "finished_at": (started + timedelta(seconds=9)).isoformat(), "sec_issuers_checked": 10,
                  "active_version": document["reviewed_version"]}
        self.run_sql(self.main_database, f"UPDATE {SCHEMA}.state SET refresh_status = %s", [Jsonb({"sources": source})])
        return path

    def record_coverage(self, day):
        path = self.check(day)
        with self.connect(self.main_database) as connection:
            connection.execute("SET ROLE ftf_coverage_recorder")
            result = coverage_extension.record(connection, SCHEMA, path.read_bytes(), self.sources)
        return result["outcome"], result["verified_through"]

    def build(self, name, evidence, **options):
        return builder.prepare(evidence, self.sources, self.catalog, self.output / name, tool=self.tool, **options)

    def approve(self, name):
        packet = builder.coverage_packet(self.output / name)
        path = self.root / f"{name}-decision.json"
        path.write_text(json.dumps(release.review_template(packet) | {
            "reviewer": "Drill reviewer", "decision": "approve", "notes": "Controlled fixture.",
            "accepted_limits": list(release.limits(packet))}))
        return path

    def publish(self, name, expected):
        return release.release(self.catalog, self.output / name, self.approve(name), expected, prepare=self.prepare_api)

    def version(self, version):
        record = datasets.catalog_entry(datasets.read_catalog(self.catalog), version)
        return record, datasets.snapshot_details(self.catalog, record["snapshot_id"])[1]

    def publish_hosted(self, version, expected, **options):
        with self.connect(self.main_database) as connection:
            return hosted_release.publish(connection, SCHEMA, self.version(expected)[0], *self.version(version), "Drill", **options)

    def activate(self, expected, version):
        with self.connect(self.main_database) as connection:
            return hosted_release.activate(connection, SCHEMA, expected, version, "Drill")

    def state(self):
        return self.run_sql(self.main_database, f"SELECT catalog, snapshots FROM {SCHEMA}.state")[0]

    def get(self, path, status=200, **parameters):
        response = self.client.get(f"/api/v1/{path}", params=parameters)
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def public(self, **selection):
        """What a reader sees: the serving version, both dates, cash flow with its source, and the rates."""
        analysis = self.get(f"companies/{HUBB}/analysis", fiscal_year=2026, quarter=3, **selection)
        values = {row["metric"]: row for row in analysis["metrics"]}
        curve = self.get("funding/curve", **selection)["curve"]
        context = analysis["context"]
        return {"version": context["dataset_version"], "cutoff": context["filing_cutoff"],
                "verified": context.get("verified_through"), "free_cash_flow": values["free_cash_flow"]["value"],
                "sources": values["free_cash_flow"]["source_accessions"], "working_capital": values["working_capital"]["value"],
                "revisions": len(analysis["revisions"]), "rates": curve["observation_date"], "ten_year": curve["ten_year_percent"]}

    def amendment(self, amounts):
        """Supply a filed 10-Q/A with changed values, as the capture step would save it."""
        folder = self.root / f"filings-{uuid4().hex}"
        folder.mkdir()
        when = "2026-12-28T15:00:00+00:00"
        url = f"https://www.sec.gov/Archives/edgar/data/48898/{LATE.replace('-', '')}/new.htm"
        (folder / "filings.json").write_text(json.dumps({
            "statements": [{"accession": LATE, "member": "new.htm", "source_kind": "sec_filing", "source_url": url,
                            "retrieved_at": when, **self.archive_source(statement(amounts), "html")}],
            "company_facts": [{"cik": HUBB, "source_kind": "sec_company_facts", "source_url": sec.endpoint(HUBB, "sec_company_facts"),
                               "retrieved_at": when, **self.archive_source(json.dumps({
                                   **company_facts(ORIGINAL | {"CFO": 640000}), "run": self.main_database}).encode(), "json")}],
        }))
        return folder

    def test_update_amendment_failure_repeat_and_rollback(self):
        original = self.public()
        self.assertEqual((original["version"], original["cutoff"], original["rates"], original["revisions"]),
                         ("v0001", "2026-11-19", "2026-11-19", 0))
        first_catalog, first_snapshots = self.state()

        with self.subTest("a reviewed positive update"):
            evidence = self.check("2026-12-25")
            packet = self.build("rates", evidence)["evidence"]
            self.assertEqual((packet["proposed_filing_cutoff"], packet["proposed_treasury_window"][1], packet["value_changes"]),
                             ("2026-12-24", "2026-11-24", 0))
            self.assertEqual(self.build("rates", evidence)["evidence"], packet)
            with self.assertRaisesRegex(ValueError, "not the one this candidate"):
                self.publish("rates", "v0009")
            self.assertEqual(self.publish("rates", "v0001")["publication"], "published")
            self.assertEqual(self.public(), original)  # The hosted pointer has not moved.
            with self.assertRaisesRegex(psycopg.errors.RaiseException, "serving release changed"):
                self.publish_with_wrong_snapshot()
            self.assertEqual(self.publish_hosted("v0002", "v0001")["outcome"], "published")
            updated = self.public()
            self.assertEqual(updated, original | {"version": "v0002", "cutoff": "2026-12-24", "rates": "2026-11-24", "ten_year": updated["ten_year"]})
            self.assertEqual(float(updated["ten_year"]), 5.01)
            archived = self.public(mode="platform_snapshot", dataset_version="v0001")
            self.assertEqual(archived, original)
            self.assertEqual(self.get("change-events", from_version="v0001", to_version="v0002")["events"], [])

        with self.subTest("a repeated activation"):
            before = self.state()
            self.assertEqual(self.publish("rates", "v0001")["publication"], "already_active")
            self.assertEqual(self.publish_hosted("v0002", "v0001")["outcome"], "already_active")
            self.assertEqual(self.activate("v0001", "v0002")["outcome"], "already_active")
            self.assertEqual(self.state(), before)
            self.assertEqual(self.run_sql(self.main_database, f"SELECT count(*) FROM {SCHEMA}.release_log"), [(1,)])

        with self.subTest("a filing that arrives inside a verified interval"):
            self.assertEqual(self.record_coverage("2026-12-26"), ("extended", "2026-12-25"))
            self.assertEqual(self.public()["verified"], "2026-12-25")
            self.evidence.source.rows[HUBB].append(
                [LATE, "10-Q/A", "2026-09-30", "2026-12-10", "2026-12-10T21:00:00+00:00", "new.htm", ""])
            self.assertEqual(self.record_coverage("2026-12-27"), ("held", "2026-12-25"))
            evidence = self.check("2026-12-28")
            with self.assertRaisesRegex(ValueError, "filing evidence needs review"):
                self.build("unreviewed", evidence)

        with self.subTest("a failed candidate"):
            serving, before = self.public(), self.state()
            with self.assertRaisesRegex(ValueError, "Company Facts mismatch"):
                self.build("failed", evidence, filings=self.amendment(ORIGINAL | {"CFO": 641000}))
            self.assertFalse((self.output / "failed").exists())
            packet = self.build("amended", evidence, filings=self.amendment(ORIGINAL | {"CFO": 640000}))["evidence"]
            damaged = self.output / "damaged"
            shutil.copytree(self.output / "amended", damaged)
            (damaged / "candidate.dump").write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                release.release(self.catalog, damaged, self.approve("amended"), "v0002", prepare=self.prepare_api)
            with patch.object(self, "prepare_api", side_effect=OSError("restore failed")), self.assertRaises(OSError):
                self.publish("amended", "v0002")
            self.assertEqual(datasets.read_catalog(self.catalog)["active_version"], "v0002")
            self.assertEqual((self.public(), self.state()), (serving, before))

        with self.subTest("a late, value-changing amendment"):
            self.assertEqual((packet["filings_added"], packet["value_changes"], packet["treasury_status"]), (1, 1, "unchanged"))
            self.assertIn(f"late_{LATE}", packet["limits"])
            self.assertEqual(self.publish("amended", "v0002")["publication"], "published")
            self.assertEqual(self.publish_hosted("v0003", "v0002")["outcome"], "published")
            amended = self.public()
            self.assertEqual(float(original["free_cash_flow"]) - float(amended["free_cash_flow"]), 19_000_000)
            self.assertIn(LATE, amended["sources"])
            self.assertGreater(amended["revisions"], 0)
            self.assertEqual((amended["version"], amended["cutoff"], amended["verified"]), ("v0003", "2026-12-27", None))
            self.assertEqual(amended["working_capital"], original["working_capital"])
            # The amendment counts from its own filing date, and the archived release still omits it.
            for day, expected in (("2026-12-09", original), ("2026-12-10", amended)):
                self.assertEqual(self.public(mode="filed_by", filed_by=day)["free_cash_flow"], expected["free_cash_flow"])
            self.assertEqual(self.public(mode="platform_snapshot", dataset_version="v0002")["free_cash_flow"], original["free_cash_flow"])
            events = self.get("change-events", from_version="v0002", to_version="v0003")["events"]
            self.assertIn(("filing", "10-Q/A"), [(row["kind"], row.get("form_type")) for row in events])
            self.assertEqual(self.record_coverage("2026-12-29"), ("extended", "2026-12-28"))

        with self.subTest("a rollback"):
            catalog, snapshots = self.state()
            with self.assertRaisesRegex(psycopg.errors.RaiseException, "serving release changed"):
                self.activate("v0001", "v0002")
            self.assertEqual(self.activate("v0003", "v0002")["verified_through"], "2026-12-25")
            self.assertEqual(self.public(), serving)
            rolled_back = self.state()
            self.assertEqual((rolled_back[0]["versions"], rolled_back[1]), (catalog["versions"], snapshots))
            self.assertEqual(self.public(mode="platform_snapshot", dataset_version="v0003")["free_cash_flow"], amended["free_cash_flow"])
            with self.assertRaisesRegex(psycopg.errors.RaiseException, "already published"):
                self.publish_hosted("v0003", "v0002")
            self.assertEqual(self.activate("v0002", "v0003")["verified_through"], "2026-12-28")
            self.assertEqual(self.public(), amended | {"verified": "2026-12-28"})

        with self.subTest("the history and archives are intact"):
            catalog, snapshots = self.state()
            self.assertEqual(catalog["versions"][:1], first_catalog["versions"])
            self.assertEqual({key: snapshots[key] for key in first_snapshots}, first_snapshots)
            refresh_dataset.backup(self.catalog, self.root / "backup")
            self.assertEqual(refresh_dataset.verify_backup(self.root / "backup")["active_version"], "v0003")
            self.assertEqual([row[:3] for row in self.run_sql(self.main_database, f"""
                SELECT action, previous_version, version, previous_verified_through::text FROM {SCHEMA}.release_log ORDER BY sequence""")],
                [("published", "v0001", "v0002"), ("published", "v0002", "v0003"), ("activated", "v0003", "v0002"),
                 ("activated", "v0002", "v0003")])
            self.assertEqual({attempt["publication"] for attempt in self.notified}, {"published", "already_active"})

    def publish_with_wrong_snapshot(self):
        expected = self.version("v0001")[0] | {"snapshot_id": "0" * 64}
        with self.connect(self.main_database) as connection:
            return hosted_release.publish(connection, SCHEMA, expected, *self.version("v0002"), "Drill")

    def first_format(self, name):
        """Rewrite a rates-only packet as the 14B.1 builder stored it."""
        folder = self.output / f"{name}-first"
        shutil.copytree(self.output / name, folder)
        (folder / "treasury-2026.csv").rename(folder / "treasury.csv")
        evidence = json.loads((folder / "candidate.json").read_text())["evidence"]
        for key in ("filings_added", "value_changes", "treasury_status", "limits"):
            del evidence[key]
        evidence["files"] = {item: preparation.describe_file(folder / item) for item in treasury.FILES}
        evidence["validation_checks"].append("peer_expansion_extended")
        datasets.write_json(folder / "candidate.json", {"candidate_id": datasets.digest(evidence), "evidence": evidence})
        return folder

    def test_rehearsal_of_the_first_candidate_leaves_the_real_catalog_alone(self):
        self.build("rates", self.check("2026-12-25"))
        folder = self.first_format("rates")
        catalog, databases = self.catalog.joinpath("catalog.json").read_bytes(), "SELECT datname FROM pg_database ORDER BY 1"
        existing, steps = self.run_sql("postgres", databases), []

        @contextmanager
        def local_reader(database):
            with self.hosted_reader(database) as connection:
                yield connection

        with patch.dict(os.environ, {"FILING_RUNTIME": "local"}), patch.object(dataset_access, "local_reader", local_reader):
            rehearse_update.rehearse(self.catalog, folder, self.prepare_api, tool=self.tool,
                                     checks=["sec_statement_conflicts", "peer_expansion"],
                                     report=lambda step, values: steps.append((step, values)))
        self.assertEqual([step for step, _ in steps], ["before", "failed_candidate", "published", "recovered", "repeated",
                                                       "rolled_back", "restored", "archive_intact"])
        found = dict(steps)
        self.assertEqual(found["published"], {"version": "v0002", "filing_cutoff": "2026-12-24", "treasury_date": "2026-11-24",
                                              "ten_year_percent": found["published"]["ten_year_percent"],
                                              "changed_responses": ["funding/curve"]})
        self.assertEqual((found["rolled_back"], found["restored"]["version"]), (found["before"], "v0002"))
        self.assertEqual((self.catalog.joinpath("catalog.json").read_bytes(), self.run_sql("postgres", databases)), (catalog, existing))

    def test_database_guards_and_reviewed_notices(self):
        self.build("rates", self.check("2026-12-25"))
        self.publish("rates", "v0001")
        record, details = self.version("v0002")
        expected = self.version("v0001")[0]
        before = self.state()

        def attempt(changes=None, detail_changes=None, reason="Drill"):
            with self.connect(self.main_database) as connection:
                hosted_release.publish(connection, SCHEMA, expected, record | (changes or {}), details | (detail_changes or {}), reason)

        for message, arguments in {
            "published history": [{"version": "v0000"}], "disagree on row_counts": [{"row_counts": {}}],
            "backwards": [{"sec_filing_cutoff": "2026-11-18"}, {"sec_filing_cutoff": "2026-11-18"}],
            "different entry": [{"version": "v0001"}],
            "missing or closed": [{"snapshot_id": "9" * 64}, {"snapshot_id": "9" * 64}],
        }.items():
            with self.subTest(message=message), self.assertRaisesRegex(psycopg.errors.RaiseException, message):
                attempt(*arguments)
        with self.assertRaises(psycopg.errors.CheckViolation):
            attempt(reason=" ")
        # The hosted catalog skips local versions that were never hosted, as it does for v0005.
        skipped = f"ftf_api_v0007_{record['snapshot_id'][:12]}"
        self.addCleanup(self.run_sql, "postgres", f"DROP DATABASE IF EXISTS {skipped}")
        self.run_sql("postgres", f"CREATE DATABASE {skipped}")
        with psycopg.connect(SERVER, dbname=self.main_database) as connection:
            result = hosted_release.publish(connection, SCHEMA, expected, record | {"version": "v0007"}, details, "Drill")
            self.assertEqual((result["outcome"], result["version"]), ("published", "v0007"))
            connection.rollback()
        # Readers must not lose verified days without a separate decision.
        self.run_sql(self.main_database, f"UPDATE {SCHEMA}.state SET catalog = %s", [Jsonb(before[0])])
        document = copy.deepcopy(self.evidence.source.rows)
        with patch.object(datasets, "read_catalog", return_value=before[0]):
            self.assertEqual(self.record_coverage("2026-12-27"), ("extended", "2026-12-26"))
        with self.assertRaisesRegex(psycopg.errors.RaiseException, "already see filings verified through 2026-12-26"):
            attempt()
        self.assertEqual(self.state(), before)
        with self.connect(self.main_database) as connection:
            for role in (READER, "ftf_coverage_recorder"):
                connection.execute(f"SET ROLE {role}")
                for statement in (f"SELECT {SCHEMA}.activate_release('v0001', 'v0001', 'x')", f"SELECT * FROM {SCHEMA}.release_log"):
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                        connection.execute(statement)
                connection.execute("RESET ROLE")
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                connection.execute(f"SET ROLE {READER}")
                connection.execute(f"SELECT reason FROM {SCHEMA}.coverage_exceptions")
            connection.execute("RESET ROLE")
        self.assertEqual(self.publish_hosted("v0002", "v0001", allow_earlier_coverage=True)["outcome"], "published")
        with self.connect(self.main_database) as connection, self.assertRaisesRegex(psycopg.errors.RestrictViolation, "append-only"):
            connection.execute(f"DELETE FROM {SCHEMA}.release_log")

        # A notice holds coverage until a reviewed decision dismisses it, and again if the decision is reversed.
        self.evidence.source.rows = document
        self.evidence.source.rows[HUBB].append(
            [LATE, "NT 10-Q", "2026-09-30", "2026-12-26", "2026-12-26T21:00:00+00:00", "new.htm", ""])
        self.assertEqual(self.record_coverage("2026-12-28"), ("extended", "2026-12-25"))
        self.assertEqual(self.record_coverage("2026-12-29"), ("held", "2026-12-25"))
        decide = f"""INSERT INTO {SCHEMA}.coverage_exceptions (accession, cik, form_type, filed_on, decision, reviewer, reason)
                     VALUES (%s, %s, %s, '2026-12-26', %s, 'Drill reviewer', 'No reviewed value is affected')"""
        self.run_sql(self.main_database, decide, [LATE, HUBB, "NT 10-Q", "dismissed"])
        self.assertEqual(self.record_coverage("2026-12-30"), ("extended", "2026-12-29"))
        self.run_sql(self.main_database, decide, [LATE, HUBB, "NT 10-Q", "reinstated"])
        self.assertEqual(self.record_coverage("2026-12-31"), ("corrected", "2026-12-25"))
        with self.assertRaises(psycopg.errors.CheckViolation):
            self.run_sql(self.main_database, decide, [LATE, HUBB, "10-Q/A", "dismissed"])


if __name__ == "__main__":
    unittest.main()
