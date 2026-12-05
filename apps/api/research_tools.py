"""Bounded research operations over a caller-selected published snapshot."""

from datetime import date
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from apps.api import company_data, debt_notes, research
from apps.api.dataset_access import reader

CIK = Annotated[str, StringConstraints(pattern=r"^[0-9]{10}$")]
FilingTopic = Literal["periodic", "debt_maturities", "revolving_credit"]
MetricName = Literal[
    "free_cash_flow", "operating_cash_flow", "cash_capex", "working_capital",
    "current_ratio", "cash_ratio", "fcf_margin", "cash_conversion",
]


class FilingSearchArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    cik: CIK
    topic: FilingTopic = "periodic"
    form: Literal["10-K", "10-K/A", "10-Q", "10-Q/A"] | None = None
    query: str | None = Field(default=None, min_length=1, max_length=80,
                              description="Literal search of form, accession, filing date or period end.")
    limit: int = Field(default=5, ge=1, le=8, strict=True)

    @model_validator(mode="after")
    def metadata_filters(self):
        if self.topic != "periodic" and (self.form is not None or self.query is not None):
            raise ValueError("Form and text filters apply to periodic filings only")
        return self


class MetricArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cik: CIK
    metric: MetricName
    duration: Literal["quarter", "annual", "ttm"] = "quarter"
    fiscal_year: int | None = Field(default=None, ge=1900, le=9999, strict=True)
    quarter: int | None = Field(default=None, ge=1, le=4, strict=True)

    @model_validator(mode="after")
    def period_fields(self):
        if self.quarter is not None and (self.duration == "annual" or self.fiscal_year is None):
            raise ValueError("Quarter requires a fiscal year and a quarterly or trailing view")
        if self.fiscal_year is not None and self.duration != "annual" and self.quarter is None:
            raise ValueError("Specify both fiscal year and quarter for an explicit quarterly or trailing period")
        return self


class PublishedFiling(BaseModel):
    accession: str
    form_type: str
    filed_on: date
    period_end: date
    filing_url: str


class ReviewedCitation(BaseModel):
    label: str
    url: str
    amount_usd: int


def sec_url(value):
    try:
        url = urlsplit(value)
    except ValueError:
        return False
    return url.scheme == "https" and url.netloc in {"www.sec.gov", "sec.gov"} and url.path.startswith("/Archives/")


def reviewed_citations(note, topic, limit):
    if topic == "debt_maturities":
        amounts = [(str(row.fiscal_year) if not row.thereafter else "Thereafter", row)
                   for row in note.maturities.rows]
        if note.maturities.reported_total:
            amounts.insert(0, ("Reported total", note.maturities.reported_total))
    else:
        revolver = note.revolver
        amounts = [
            ("Disclosed net availability", revolver.reported_net_availability),
            ("Drawn at fiscal year-end", revolver.drawn_at_year_end),
            *((facility.name + " commitment", facility.commitment) for facility in revolver.facilities),
        ]
    citations = [ReviewedCitation(label=label, url=item.url, amount_usd=item.amount_usd)
                 for label, item in amounts if item and sec_url(item.url)]
    return citations[:limit], len(citations) > limit


def search_filings(dataset, cutoff, args):
    with reader(dataset) as connection:
        issuer = company_data.require_company(connection, args.cik, None)
        result = {"company": issuer, "topic": args.topic, "filings": [], "citations": [],
                  "review": None, "coverage": None, "truncated": False}
        if args.topic != "periodic":
            status, note = (debt_notes.read_note(connection, args.cik, cutoff)
                            if dataset.reviewed_debt_notes else ("not_in_snapshot", None))
            if not note or not sec_url(note.filing_url):
                return result | {"status": status if not note else "no_results"}
            filing = connection.execute(
                "SELECT form_type FROM core.filings WHERE accession = %s", [note.accession]
            ).fetchone()
            citations, truncated = reviewed_citations(note, args.topic, args.limit)
            return result | {
                "status": "available" if citations else "no_results",
                "filings": [PublishedFiling(accession=note.accession, filed_on=note.filed_on,
                                            period_end=note.report_end, filing_url=note.filing_url, form_type=filing["form_type"])],
                "citations": citations, "truncated": truncated, "review": note.review,
                "coverage": note.maturities.coverage if args.topic == "debt_maturities" else note.revolver.scope_note,
            }

        filings = connection.execute(f"""
            SELECT f.accession, f.form_type, f.filed_on, p.ends_on AS period_end, f.filing_url
            FROM core.filings AS f
            JOIN core.reporting_periods AS p ON p.period_id = f.report_period_id
            WHERE f.cik = %(cik)s AND f.form_type IN ('10-K', '10-K/A', '10-Q', '10-Q/A')
              AND (%(form)s::text IS NULL OR f.form_type = %(form)s)
              AND (%(query)s::text IS NULL OR strpos(lower(concat_ws(' ', f.form_type,
                    f.accession, f.filed_on, p.ends_on)), lower(%(query)s)) > 0)
              AND {research.ELIGIBLE}
            ORDER BY f.accepted_at DESC, f.accession DESC
            LIMIT %(limit)s
        """, {"cik": args.cik, "cutoff": cutoff, "form": args.form, "query": args.query,
              "limit": args.limit + 1}).fetchall()
    approved = [filing for filing in filings if sec_url(filing["filing_url"])]
    return result | {"status": "available" if approved else "no_results",
                     "filings": approved[:args.limit], "truncated": len(approved) > args.limit}


def read_metric(dataset, cutoff, args):
    with reader(dataset) as connection:
        issuer = company_data.require_company(connection, args.cik, None)
        periods = research.reported_periods(connection, args.cik, args.duration, cutoff)
        period = next((row for row in periods if args.fiscal_year is None or (
            row["fiscal_year"], row["quarter"]
        ) == (args.fiscal_year, args.quarter)), None)
        result = {"company": issuer, "requested_metric": args.metric, "duration": args.duration,
                  "period": period, "metric": None, "sources": [], "sources_truncated": False}
        if period is None:
            return result | {"status": "no_eligible_period"}
        metric = research.metrics_for(connection, dataset, issuer, period, args.duration, cutoff)[args.metric]
        sources = [fact for fact in company_data.sources_for(connection, [metric], [])
                   if sec_url(fact["filing_url"])]
    return result | {"status": "available" if metric["value"] is not None else "unavailable",
                     "metric": metric, "sources": sources[:24], "sources_truncated": len(sources) > 24}
