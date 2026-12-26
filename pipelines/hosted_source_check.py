"""Check and archive new SEC and Treasury inputs without publishing a dataset."""

import argparse
import hashlib
import json
import os
import re
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from pipelines import backfill_sec, expand_cohort, qualify_peers, refresh_dataset
from pipelines.sec_http import ACCESS_BLOCKS, BLOCK_COOLDOWN, EdgarDownloadError


CATALOG_SCHEMAS = ("ftf_release", "ftf_release_drill")


def select_issuers(record):
    original = backfill_sec.ISSUERS
    six = (*original, *expand_cohort.ISSUERS)
    ten = (*six, *qualify_peers.ISSUERS)
    cohorts = {len(group): group for group in (original, six, ten)}
    count = record["row_counts"]["issuers"]
    if count not in cohorts:
        raise ValueError("Unsupported reviewed SEC issuer cohort")
    return cohorts[count]


def connect(settings="FILING_SOURCE_DB", login=r"(?:ftf_source_checker|ftf_source_runner_[ab])"):
    host = os.environ["FILING_DB_HOST"]
    user = os.environ[f"{settings}_USER"]
    password = Path(os.environ[f"{settings}_PASSWORD_FILE"]).read_text(encoding="ascii").rstrip("\n")
    if (not re.fullmatch(r"[A-Za-z0-9.-]+", host) or not re.fullmatch(rf"{login}(?:\.[a-z0-9]+)?", user)
            or not re.fullmatch(r"[a-f0-9]{64}", password)):
        raise ValueError("Invalid hosted source-check database settings")
    return psycopg.connect(
        host=host, dbname="postgres", user=user, password=password,
        sslmode="verify-full", sslrootcert=os.environ["FILING_DB_CA_FILE"],
        gssencmode="disable", connect_timeout=5,
    )


def acquire(simulate_failure, catalog_schema):
    table = sql.Identifier(catalog_schema, 'state')
    with connect() as connection:
        connection.execute("SET LOCAL statement_timeout = '8s'")
        row = connection.execute(
            sql.SQL("SELECT catalog, refresh_status->'sources' FROM {} WHERE singleton FOR UPDATE").format(table)
        ).fetchone()
        if row is None:
            raise ValueError("No reviewed release is available")
        catalog, previous = row
        previous = previous or {}
        started = refresh_dataset.now()
        if previous.get("result") == "running":
            opened = datetime.fromisoformat(previous["started_at"])
            if started - opened <= refresh_dataset.RUN_LIMIT:
                refresh_dataset.emit("refresh_skipped", channel="sources", reason="lease_busy")
                return None
        if not simulate_failure and previous.get("sec_http_status") in ACCESS_BLOCKS:
            blocked_at = datetime.fromisoformat(previous["finished_at"])
            if (started - blocked_at).total_seconds() < BLOCK_COOLDOWN:
                refresh_dataset.emit("refresh_skipped", channel="sources", reason="sec_cooldown")
                return None
        attempt = {
            "run_id": uuid4().hex, "started_at": started.isoformat(),
            "last_success_at": previous.get("last_success_at"), "result": "running",
        }
        connection.execute(
            sql.SQL("UPDATE {} SET refresh_status = jsonb_set(refresh_status, '{{sources}}', %s) WHERE singleton")
            .format(table),
            [Jsonb(attempt)],
        )
        return catalog, attempt


def finish(attempt, result, catalog_schema, **evidence):
    table = sql.Identifier(catalog_schema, 'state')
    completed = refresh_dataset.now().isoformat()
    status = dict(attempt, result=result, finished_at=completed, **evidence)
    if result != "failed":
        status["last_success_at"] = completed
    with connect() as connection:
        connection.execute("SET LOCAL statement_timeout = '8s'")
        changed = connection.execute(
            sql.SQL("""UPDATE {} SET refresh_status = jsonb_set(refresh_status, '{{sources}}', %s)
                       WHERE singleton AND refresh_status #>> '{{sources,run_id}}' = %s""").format(table),
            (Jsonb(status), attempt["run_id"]),
        ).rowcount
        if changed != 1:
            raise ValueError("The hosted source-check lease changed")


class CloudArchive:
    def __init__(self):
        bucket = os.environ["FILING_ARCHIVE_BUCKET"]
        if not re.fullmatch(r"[a-z0-9-]{3,63}", bucket):
            raise ValueError("Invalid hosted archive bucket")
        self.bucket = bucket
        with urlopen(Request(
            "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
            headers={"Metadata-Flavor": "Google"},
        ), timeout=5) as response:
            self.token = json.load(response)["access_token"]

    def upload(self, key, body, content_type):
        parameters = urlencode({"uploadType": "media", "name": key, "ifGenerationMatch": 0})
        address = f"https://storage.googleapis.com/upload/storage/v1/b/{quote(self.bucket, safe='')}/o?{parameters}"
        try:
            with urlopen(Request(address, data=body, headers={
                "Authorization": f"Bearer {self.token}", "Content-Type": content_type,
            }), timeout=25) as response:
                response.read()
        except HTTPError as error:
            if error.code != 412:
                raise
            error.close()

    def download(self, key):
        address = f"https://storage.googleapis.com/storage/v1/b/{quote(self.bucket, safe='')}/o/{quote(key, safe='')}?alt=media"
        with urlopen(Request(address, headers={"Authorization": f"Bearer {self.token}"}), timeout=25) as response:
            return response.read()

    def payload(self, content, extension):
        digest = hashlib.sha256(content).hexdigest()
        key = f"sources/{digest}.{extension}"
        self.upload(key, content, "application/octet-stream")
        return {"sha256": digest, "storage_key": key, "byte_count": len(content)}


def check(simulate_failure=False, *, catalog_schema=CATALOG_SCHEMAS[0]):
    if catalog_schema not in CATALOG_SCHEMAS:
        raise ValueError("Unknown hosted catalog")
    claim = acquire(simulate_failure, catalog_schema)
    if claim is None:
        return
    catalog, attempt = claim
    run_id = attempt["run_id"]
    active = catalog["active_version"]
    refresh_dataset.emit("refresh_started", channel="sources", run_id=run_id, active_version=active)
    step = "prepare"
    try:
        if simulate_failure:
            raise ValueError("Source-check failure drill")
        newest = catalog["versions"][-1]
        archive = CloudArchive()
        step = "sec"
        issuers = select_issuers(newest)
        sec, count = refresh_dataset.check_sec(date.fromisoformat(newest["sec_filing_cutoff"]),
                                               issuers=issuers, archive=archive.payload)
        step = "treasury"
        cutoff = date.fromisoformat(newest["treasury_window"][1])
        with TemporaryDirectory(prefix="ftf-treasury-") as temp:
            treasury, latest = refresh_dataset.check_treasury(Path(temp), cutoff, archive=archive.payload)
        step = "archive"
        archive.upload(
            f"sources/checks/{run_id}.json",
            json.dumps({"reviewed_version": newest["version"], "sec": sec, "treasury": treasury}).encode(),
            "application/json",
        )
        result = "review_required" if count or latest > cutoff else "ok"
        fields = {"active_version": active, "new_sec_filings": count, "treasury_latest": latest.isoformat(),
                  "sec_issuers_checked": len(sec)}
        step = "record"
        finish(attempt, result, catalog_schema, **fields)
    except Exception as error:
        fields = {"failed_step": step, "sec_http_status": (
            error.status if isinstance(error, EdgarDownloadError) else None
        )}
        if isinstance(error, refresh_dataset.TreasuryDownloadError):
            fields.update(treasury_http_status=error.status, treasury_curl_exit=error.exit_code)
        try:
            finish(attempt, "failed", catalog_schema, active_version=active, **fields)
        finally:
            refresh_dataset.emit(
                "refresh_failed", "ERROR", channel="sources", run_id=run_id, active_version=active,
                error_type=type(error).__name__, drill=simulate_failure, **fields,
            )
        raise RuntimeError("Hosted source check failed") from None
    refresh_dataset.emit(
        "refresh_completed", "WARNING" if result == "review_required" else "INFO",
        channel="sources", run_id=run_id, result=result, **fields,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulate-failure", action="store_true", help="Exercise monitoring without contacting a source")
    parser.add_argument("--catalog-schema", choices=CATALOG_SCHEMAS, default=CATALOG_SCHEMAS[0],
                        help="Select the live catalog or the isolated rehearsal catalog")
    args = parser.parse_args()
    contact_file = os.environ.get("FILING_SEC_CONTACT_FILE")
    if contact_file:
        os.environ["SEC_CONTACT_EMAIL"] = Path(contact_file).read_text(encoding="ascii").strip()
    check(args.simulate_failure, catalog_schema=args.catalog_schema)


if __name__ == "__main__":
    main()
