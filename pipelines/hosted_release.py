"""Prepare, publish, or roll back a release on a hosted PostgreSQL catalog. An administrator runs each step after approval.

Connection details come from the standard PostgreSQL environment variables, such as PGHOST, PGUSER, and PGPASSFILE.
"""

import argparse
import json
import subprocess
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from apps.api.dataset_access import READER, dataset_from_record
from pipelines import prepare_peer_candidate as preparation, publish_dataset as publication, refresh_dataset
from pipelines.coverage_extension import SCHEMAS

ROOT = publication.ROOT
PERMISSIONS = ROOT / "apps/api/reader_permissions.sql"


def verify_prepared(tool, dataset):
    """Check the identity, row counts, and read-only grants of a prepared database."""
    stamp = preparation.query(tool, dataset.database, "SELECT snapshot_id || ' ' || methodology_version FROM app_snapshot.identity")
    counts = json.loads(preparation.query(tool, dataset.database, publication.COUNTS_SQL))
    if stamp.decode().split() != [dataset.snapshot_id, dataset.methodology_version] or counts != dataset.row_counts:
        raise ValueError("The prepared database does not match the reviewed snapshot")
    problems = preparation.query(tool, dataset.database, f"""
        SELECT count(*) FROM pg_tables CROSS JOIN LATERAL (SELECT format('%I.%I', schemaname, tablename) AS name) AS item
        WHERE schemaname IN ('raw', 'core', 'analytics', 'public', 'app_snapshot')
          AND (has_any_column_privilege('{READER}', name, 'INSERT, UPDATE')
               OR has_table_privilege('{READER}', name, 'DELETE, TRUNCATE')
               OR (name IN ('core.filings', 'core.reported_facts', 'core.treasury_yield_observations', 'app_snapshot.identity')
                   AND NOT has_table_privilege('{READER}', name, 'SELECT')))""")
    if problems.strip() != b"0":
        raise ValueError("The API reader needs read-only access to the prepared database")


def prepare(tool, folder, record, details):
    """Restore a verified snapshot beside the serving ones. Readers cannot see it until it is published."""
    dataset = dataset_from_record(record, details)
    exists = preparation.query(tool, "postgres", f"SELECT 1 FROM pg_database WHERE datname = '{dataset.database}'").strip()
    if not exists:
        publication.run(tool("createdb", "--template=template0", dataset.database))
        try:
            preparation.restore(tool, folder / "snapshot.dump", dataset.database)
            publication.run(preparation.psql(tool, dataset.database, "-q"), text=True, input=f"""
                BEGIN; CREATE SCHEMA app_snapshot;
                CREATE TABLE app_snapshot.identity AS
                SELECT '{dataset.snapshot_id}'::text AS snapshot_id, '{dataset.methodology_version}'::text AS methodology_version;
                COMMIT;""")
            publication.run(preparation.psql(
                tool, dataset.database, "-q", "-o", "/dev/null", "-v", f"snapshot_database={dataset.database}",
                "-v", f"reader={READER}",
            ), input=PERMISSIONS.read_text(), text=True)
            verify_prepared(tool, dataset)
        except BaseException:
            publication.run(tool("dropdb", "--if-exists", dataset.database))
            raise
    verify_prepared(tool, dataset)
    return dataset


def publish(connection, schema, expected, record, details, reason, *, allow_earlier_coverage=False):
    (result,) = connection.execute(
        sql.SQL("SELECT {}(%s, %s, %s, %s, %s, %s)").format(sql.Identifier(schema, "publish_release")),
        [expected["version"], expected["snapshot_id"], Jsonb(record), Jsonb(details), reason, allow_earlier_coverage],
    ).fetchone()
    return result


def activate(connection, schema, expected_version, version, reason):
    (result,) = connection.execute(
        sql.SQL("SELECT {}(%s, %s, %s)").format(sql.Identifier(schema, "activate_release")),
        [expected_version, version, reason],
    ).fetchone()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("prepare", "publish", "activate"))
    parser.add_argument("--catalog-schema", choices=SCHEMAS, default="ftf_release_drill",
                        help="The rehearsal catalog unless the live catalog is named")
    parser.add_argument("--version", required=True)
    parser.add_argument("--expected-version", help="The version that must be serving")
    parser.add_argument("--reason", help="Who approved this change and why")
    parser.add_argument("--allow-earlier-coverage", action="store_true")
    parser.add_argument("--backup", type=Path, help="A verified backup folder that contains the version")
    parser.add_argument("--pg-bin", type=Path, help="Folder with the PostgreSQL programs")
    args = parser.parse_args()
    try:
        if args.action != "prepare" and not (args.expected_version and args.reason):
            raise ValueError("Name the serving version and the approval")
        if args.action == "activate":
            with psycopg.connect("dbname=postgres") as connection:
                result = activate(connection, args.catalog_schema, args.expected_version, args.version, args.reason)
        else:
            if not args.backup:
                raise ValueError("Use a verified backup that contains the version")
            catalog = refresh_dataset.verify_backup(args.backup)
            record = publication.catalog_entry(catalog, args.version)
            folder, details = publication.snapshot_details(args.backup, record["snapshot_id"])
            tool = (lambda name, *rest: [str(args.pg_bin / name) if args.pg_bin else name, *rest])
            dataset = prepare(tool, folder, record, details)
            result = {"outcome": "prepared", "database": dataset.database}
            if args.action == "publish":
                expected = publication.catalog_entry(catalog, args.expected_version)
                with psycopg.connect("dbname=postgres") as connection:
                    result = publish(connection, args.catalog_schema, expected, record, details, args.reason,
                                     allow_earlier_coverage=args.allow_earlier_coverage)
    except (KeyError, ValueError, OSError, psycopg.Error, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Hosted release: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
