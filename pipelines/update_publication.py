"""Identity, evidence, and replay rules for a reviewed update that extends a published dataset."""

import json
import re
from pathlib import Path

KIND = "updates"
FILENAME = "updates.json"
METHODOLOGY = ("pipelines/publish_dataset.py", "pipelines/update_publication.py", "pipelines/release_update_candidate.py")
REQUIRED = {"check.json", "review.json", "candidate.dump"}
OPTIONAL = re.compile(r"filings\.json|treasury(-[0-9]{4})?\.csv")
# These checks pin the totals of the release they were written for.
PINNED_CHECKS = {"treasury_history", "fiscal_period_metrics", "filing_revisions", "peer_expansion", "cohort_expansion"}
TESTS = Path(__file__).resolve().parents[1] / "database/tests"


def check_files(names):
    names = set(names)
    if not REQUIRED <= names or any(not OPTIONAL.fullmatch(name) for name in names - REQUIRED):
        raise ValueError("Unexpected files in the update candidate")


def treasury_captures(update):
    """Return the Treasury captures whose observations this update added."""
    names = update["candidate"]["evidence"]["files"]
    check = json.loads(update["artifacts"]["check.json"])
    return [source for source in check["treasury"]
            if f"treasury-{source['year']}.csv" in names or "treasury.csv" in names]


def filing_evidence(update):
    content = update["artifacts"].get("filings.json")
    return json.loads(content) if content else {"filings": [], "submissions": [], "statements": [], "company_facts": []}


def captures(update):
    """List each source this update relied on, with the watermark key the publisher uses."""
    check = json.loads(update["artifacts"]["check.json"])
    filings = filing_evidence(update)
    for source in check["sec"]:
        yield f"sec:{source['cik']}:sec_submissions", source
    for source in filings["company_facts"]:
        yield f"sec:{source['cik']}:sec_company_facts", source
    for source in filings["statements"]:
        yield f"filing:{source['accession']}", source
    for source in treasury_captures(update):
        yield f"treasury:{source['year']}", source


def added_filings(updates):
    """Describe every filing the updates added, in the form the coverage check compares."""
    fields = ("cik", "accession", "form_type", "report_end", "filed_on", "accepted_at_utc", "filing_url")
    return [{key: filing[key] for key in fields} for update in updates for filing in filing_evidence(update)["filings"]]


def remove_sql(updates):
    """Return SQL that takes the updates' rows back out, so the earlier release can be checked unchanged."""
    fetches, payloads, accessions = [], [], [row["accession"] for row in added_filings(updates)]
    for update in updates:
        filings = filing_evidence(update)
        for kind, sources in (("treasury_daily_par_yields", treasury_captures(update)),
                              ("sec_filing", filings["statements"]), ("sec_submissions", filings["submissions"]),
                              ("sec_company_facts", filings["company_facts"])):
            for source in sources:
                fetches.append({"source_kind": kind, **{key: source[key] for key in ("source_url", "retrieved_at", "sha256")}})
                payloads.append(source["sha256"])
    if any(not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession) for accession in accessions):
        raise ValueError("Invalid accession in the update evidence")

    def literal(value):
        return "'" + json.dumps(value).replace("'", "''") + "'::jsonb"

    return f"""
SET LOCAL client_min_messages = error;
CREATE TEMP TABLE update_fetches ON COMMIT DROP AS
SELECT saved.fetch_id FROM raw.source_fetches AS saved
JOIN jsonb_to_recordset({literal(fetches)}) AS source(source_kind text, source_url text, retrieved_at timestamptz, sha256 text)
  ON (saved.source_kind, saved.source_url, saved.retrieved_at, saved.payload_sha256)
   = (source.source_kind, source.source_url, source.retrieved_at, source.sha256);
CREATE TEMP TABLE update_periods ON COMMIT DROP AS
SELECT DISTINCT report_period_id FROM core.filings
WHERE accession IN (SELECT jsonb_array_elements_text({literal(accessions)}));
DELETE FROM core.treasury_yield_observations WHERE source_fetch_id IN (TABLE update_fetches);
DELETE FROM core.reported_facts WHERE accession IN (SELECT jsonb_array_elements_text({literal(accessions)}));
DELETE FROM core.filings WHERE accession IN (SELECT jsonb_array_elements_text({literal(accessions)}));
DELETE FROM core.reporting_periods AS period WHERE period_id IN (TABLE update_periods)
  AND NOT EXISTS (SELECT FROM core.filings WHERE report_period_id = period.period_id);
DELETE FROM raw.source_fetches WHERE fetch_id IN (TABLE update_fetches);
DELETE FROM raw.source_payloads AS payload
WHERE sha256 IN (SELECT jsonb_array_elements_text({literal(sorted(set(payloads)))}))
  AND NOT EXISTS (SELECT FROM raw.source_fetches WHERE payload_sha256 = payload.sha256);
"""


def recovery_checks(input_hashes):
    """List the checks a restored release has to pass."""
    checks = ["filing_revisions", "treasury_history", "fiscal_period_metrics"]
    if "peer_expansion" in input_hashes:
        checks += ["peer_expansion", "sec_statement_conflicts"]
    elif "cohort" in input_hashes:
        checks += ["cohort_expansion", "sec_statement_conflicts"]
    return checks


def check_script(name, updates=()):
    """Return a check's SQL. A check that pins an earlier release runs without the updates, then rolls back."""
    script = (TESTS / f"{name}.sql").read_text(encoding="utf-8")
    if not updates or name not in PINNED_CHECKS:
        return script
    return f"\\set ON_ERROR_STOP on\nBEGIN;\n{remove_sql(updates)}\n{script}\nROLLBACK;\n"
