"""Decide how far a completed source check extends filing coverage, and record the outcome."""

import hashlib
import json
from datetime import date, datetime, timedelta

from psycopg import sql
from psycopg.types.json import Jsonb

from pipelines import coverage_backlog

SCHEMAS = ("ftf_release", "ftf_release_drill")
# These findings say when a filing arrived. Any other finding questions the published record itself.
DATED_FINDINGS = {"later_filing", "related_disclosure"}
FINDING_FIELDS = ("ticker", "cik", "finding", "form_type", "accession", "filed_on", "source_sha256")


def read_state(connection, schema):
    if schema not in SCHEMAS:
        raise ValueError("Unknown hosted catalog")
    state, log = sql.Identifier(schema, "state"), sql.Identifier(schema, "coverage_log")
    catalog, source = connection.execute(
        sql.SQL("SELECT catalog, refresh_status->'sources' FROM {} WHERE singleton").format(state)
    ).fetchone()
    entry = catalog["versions"][-1]
    history = connection.execute(
        sql.SQL("""SELECT run_id, verified_through, findings FROM {}
                   WHERE snapshot_id = %s ORDER BY sequence""").format(log), [entry["snapshot_id"]],
    ).fetchall()
    return catalog, source or {}, history


def read_exceptions(connection, schema):
    rows = connection.execute(sql.SQL(
        "SELECT accession, cik, form_type, filed_on, decision FROM {} ORDER BY sequence"
    ).format(sql.Identifier(schema, "coverage_exceptions"))).fetchall()
    names = ("accession", "cik", "form_type", "filed_on", "decision")
    return [dict(zip(names, (value.isoformat() if isinstance(value, date) else value for value in row))) for row in rows]


def require_same_run(evidence, source):
    opened, closed = (datetime.fromisoformat(source[key]) for key in ("started_at", "finished_at"))
    captures = [*evidence["sec"], *evidence["treasury"]]
    if any(not opened <= datetime.fromisoformat(capture["retrieved_at"]) <= closed for capture in captures):
        raise ValueError("The archived evidence was not captured by this check run")


def decide(evidence, archive, entry, history, exceptions=()):
    """Return the outcome, the verified day, and the findings that explain it."""
    cutoff = date.fromisoformat(entry["sec_filing_cutoff"])
    current = history[-1][1] if history else cutoff
    issuers = coverage_backlog.ISSUERS
    if evidence["reviewed_version"] != entry["version"] or entry["row_counts"]["issuers"] != len(issuers):
        raise ValueError("The source check was made for a different release or roster")
    # Always compare from the original cutoff, so a late arrival inside an earlier interval is found.
    # Treasury is reviewed separately, so a Treasury problem cannot hold or advance filing coverage.
    found, summary = coverage_backlog.filing_backlog(
        evidence, archive, cutoff, entry.get("added_filings", ()), exceptions,
    )
    findings = [{key: row[key] for key in FINDING_FIELDS} for row in found]
    seen = {row["accession"] for row in findings} | coverage_backlog.dismissed_notices(exceptions).keys()
    for _, _, earlier in history:
        for row in earlier:
            if row["finding"] in DATED_FINDINGS and row["accession"] not in seen:
                seen.add(row["accession"])
                findings.append({**row, "finding": "pending_filing_missing"})
    dated = [date.fromisoformat(row["filed_on"]) - timedelta(days=1)
             for row in findings if row["finding"] in DATED_FINDINGS]
    if dated and min(dated) < current:
        return "corrected", max(min(dated), cutoff), findings
    waiting = [row for row in findings if row["finding"] != "dismissed_notice"]
    if any(row["finding"] not in DATED_FINDINGS for row in waiting):
        return "held", current, findings
    verified = date.fromisoformat(summary["verified_through"])
    if verified > current:
        return "extended", verified, findings
    return ("held" if waiting else "unchanged"), current, findings


def record(connection, schema, evidence_bytes, archive):
    catalog, source, history = read_state(connection, schema)
    entry = catalog["versions"][-1]
    if catalog["active_version"] != entry["version"]:
        raise ValueError("Coverage cannot advance while an older release is active")
    if source.get("result") not in ("ok", "review_required"):
        raise ValueError("The latest source check did not finish successfully")
    run_id = source["run_id"]
    # Evaluate a repeated run against the coverage it saw the first time.
    runs = [row[0] for row in history]
    if run_id in runs:
        history = history[:runs.index(run_id)]
    previous = history[-1][1] if history else date.fromisoformat(entry["sec_filing_cutoff"])
    evidence = json.loads(evidence_bytes)
    require_same_run(evidence, source)
    outcome, verified, findings = decide(evidence, archive, entry, history, read_exceptions(connection, schema))
    (sequence,) = connection.execute(
        sql.SQL("SELECT {}(%s, %s, %s, %s, %s, %s, %s, %s, %s)").format(sql.Identifier(schema, "record_coverage")),
        [entry["version"], entry["snapshot_id"], run_id, outcome, previous, verified,
         sorted(issuer[0] for issuer in coverage_backlog.ISSUERS),
         hashlib.sha256(evidence_bytes).hexdigest(), Jsonb(findings)],
    ).fetchone()
    return {"sequence": sequence, "outcome": outcome, "verified_through": verified.isoformat(),
            "run_id": run_id, "findings": findings}
