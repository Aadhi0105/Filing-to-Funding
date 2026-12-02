BEGIN;

CREATE TABLE core.reviewed_debt_notes (
    accession text PRIMARY KEY REFERENCES core.filings (accession),
    evidence jsonb NOT NULL CHECK (jsonb_typeof(evidence) = 'object')
);

REVOKE ALL ON core.reviewed_debt_notes FROM PUBLIC;

INSERT INTO core.reviewed_debt_notes (accession, evidence)
SELECT f.accession, note.evidence
FROM jsonb_to_recordset(:'debt_notes'::jsonb) AS note (
    accession text, cik text, report_end date, filed_on date,
    accepted_at_utc timestamptz, filing_url text, evidence jsonb
)
JOIN core.filings f ON f.accession = note.accession
    AND f.cik = note.cik
    AND f.filed_on = note.filed_on
    AND f.accepted_at = note.accepted_at_utc
    AND f.filing_url = note.filing_url
JOIN core.reporting_periods p ON p.period_id = f.report_period_id
    AND p.ends_on = note.report_end
WHERE f.form_type = '10-K';

COMMIT;
