"""Read immutable debt evidence in its published dataset and disclosure window."""

from calendar import monthrange
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from apps.api.research import ELIGIBLE


class Locator(BaseModel):
    anchor: str
    url: str
    excerpt: str | None = None


class Amount(Locator):
    amount_usd: int
    tag: str | None = None
    decimals: str | None = None


class MaturityRow(Amount):
    fiscal_year: int
    thereafter: bool


class Reconciliation(BaseModel):
    status: str
    gross_components: list[Amount]
    gross_less_schedule_usd: int
    carrying_amount: Amount


class Maturities(BaseModel):
    coverage: Literal["full_schedule", "first_five_years", "selected_instruments"]
    scope: str
    rows: list[MaturityRow]
    reported_total: Amount | None
    coverage_evidence: Locator | None = None
    excluded_schedule: Locator | None = None
    reconciliation: Reconciliation | None = None


class Expiry(Locator):
    value: str
    precision: Literal["day", "month"]


class Facility(BaseModel):
    name: str
    commitment: Amount
    expiry: Expiry


class Adjustment(Amount):
    kind: str


class Revolver(BaseModel):
    facilities: list[Facility]
    drawn_at_year_end: Amount | None
    reported_net_availability: Amount | None
    adjustments: list[Adjustment] = Field(default_factory=list)
    scope_note: str
    activity_evidence: Locator | None = None


class PublishedDebtNote(BaseModel):
    accession: str
    report_end: date
    filed_on: date
    accepted_at: datetime
    filing_url: str
    review: str
    currency: Literal["USD"]
    source_sha256: str
    maturities: Maturities
    revolver: Revolver


def eligible_maturities(note: PublishedDebtNote, cutoff: date):
    """Use positive annual buckets that begin after the cutoff."""
    if note.maturities.coverage == "selected_instruments" or note.maturities.reconciliation is not None:
        return []
    month, day = note.report_end.month, note.report_end.day
    rows = []
    for row in note.maturities.rows:
        if row.thereafter or row.amount_usd <= 0:
            continue
        prior_year = row.fiscal_year - 1
        prior_end = date(prior_year, month, min(day, monthrange(prior_year, month)[1]))
        if cutoff <= prior_end:
            rows.append(row)
    return rows


def read_note(connection, cik, cutoff):
    amendment_cutoff = ELIGIBLE.replace("f.", "amendment.")
    row = connection.execute(f"""
        SELECT f.accession, p.ends_on AS report_end, f.filed_on, f.accepted_at, f.filing_url,
               reviewed.evidence, EXISTS (
                   SELECT 1 FROM core.filings amendment
                   WHERE amendment.cik = f.cik AND amendment.report_period_id = f.report_period_id
                     AND amendment.form_type = '10-K/A'
                     AND (amendment.filed_on, amendment.accepted_at, amendment.accession)
                         > (f.filed_on, f.accepted_at, f.accession)
                     AND {amendment_cutoff}
               ) AS superseded
        FROM core.reviewed_debt_notes reviewed
        JOIN core.filings f ON f.accession = reviewed.accession
        JOIN core.reporting_periods p ON p.period_id = f.report_period_id
        WHERE f.cik = %(cik)s AND {ELIGIBLE}
        ORDER BY p.ends_on DESC, f.filed_on DESC, f.accepted_at DESC, f.accession DESC
        LIMIT 1
    """, {"cik": cik, "cutoff": cutoff}).fetchone()
    if row is None:
        return "no_reviewed_note_by_cutoff", None
    if row.pop("superseded"):
        return "reviewed_note_superseded", None
    return "available", PublishedDebtNote(**row.pop("evidence"), **row)
