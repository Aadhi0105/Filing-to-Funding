"""Prepare and verify a frozen collection of reviewed debt disclosures."""

import json
from datetime import date

from pipelines import debt_note_pilot as pilot, debt_note_qualification as qualification, qualify_sec as sec

FILENAME = "debt-notes.json"
CHECK = "reviewed_debt_notes"
METHODOLOGY = (
    "database/publication/debt_notes.sql",
    "pipelines/debt_note_publication.py",
    "pipelines/debt_note_qualification.py",
    "pipelines/debt_note_pilot.py",
    "testdata/reconciled/debt_note_qualification.json",
    "testdata/reconciled/debt_note_pilot.json",
)

READ_SQL = """
SELECT COALESCE(jsonb_object_agg(accession, evidence), '{}'::jsonb)
FROM core.reviewed_debt_notes
"""


def cite(value, filing_url):
    if isinstance(value, list):
        return [cite(item, filing_url) for item in value]
    if isinstance(value, dict):
        fields = {key: cite(item, filing_url) for key, item in value.items()}
        if "anchor" in fields:
            fields["url"] = f"{filing_url}#{fields['anchor']}"
        return fields
    return value


def entry(filing, review, evidence):
    result = {key: filing[key] for key in qualification.FILING_FIELDS}
    return {**result, "evidence": {
        "review": review, "currency": "USD", "source_sha256": filing["source_sha256"],
        **cite(evidence, filing["filing_url"]),
    }}


def previous_notes(review):
    prior = {
        accession: (filing, values) for accession, (filing, values) in pilot.load_review().items()
        if date.fromisoformat(filing["report_end"]) < date.fromisoformat(review["filings"][filing["ticker"]]["report_end"])
    }
    result = []
    for filing, values, document in pilot.archive_documents(prior, sec.MANIFEST):
        pilot.verify_filing(filing, values, document)
        nodes = {node.get("id"): node for node in document.iter(sec.IX + "nonFraction")}

        def amount(fact):
            node = nodes[fact["anchor"]]
            return {**fact, "tag": node.get("name"), "decimals": node.get("decimals")}

        maturity_rows = [
            {"fiscal_year": row["from_year"], "thereafter": row["thereafter"], **amount(values["maturities"][index])}
            for index, row in enumerate(pilot.maturity_rows(filing, values["maturities"]))
        ]
        facilities = [{
            "name": facility["name"],
            "commitment": amount(facility["commitment"]),
            "expiry": {"value": facility["expires_on"], "precision": "day",
                       "anchor": facility["commitment"]["anchor"], "excerpt": values["expiry_evidence"]},
        } for facility in values["facilities"]]
        evidence = {
            "maturities": {"coverage": "full_schedule", "scope": "long_term_debt_principal",
                           "rows": maturity_rows, "reported_total": amount(values["maturity_total"])},
            "revolver": {"facilities": facilities, "drawn_at_year_end": amount(values["drawn"]),
                         "reported_net_availability": None,
                         "scope_note": "The reviewed revolving credit facilities support commercial paper."},
        }
        result.append(entry({**filing, "source_sha256": values["source_sha256"]}, "g6.1-debt-notes", evidence))
    return result


def prepare_bundle(review, base_snapshot_id):
    qualification.verify_archives(review)
    notes = previous_notes(review)
    for filing in review["filings"].values():
        notes.append(entry(filing, review["qualification"], {key: filing[key] for key in ("maturities", "revolver")}))
    return {"version": 1, "base_snapshot_id": base_snapshot_id,
            "notes": sorted(notes, key=lambda item: item["accession"])}


def expected_notes(bundle):
    notes = {row["accession"]: row["evidence"] for row in bundle["notes"]}
    if bundle["version"] != 1 or not notes or len(notes) != len(bundle["notes"]):
        raise ValueError("Expected distinct reviewed debt notes")
    return notes


def verify_database(bundle, output):
    if json.loads(output) != expected_notes(bundle):
        raise ValueError("Database debt evidence does not match the archived review")
