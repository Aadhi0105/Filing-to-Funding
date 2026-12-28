"""Versioned read-only company explorer API."""

import csv
import io
import os
from datetime import date, datetime
from decimal import Context as DecimalContext, Decimal, localcontext
from typing import Annotated, Literal

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from apps.api import change_events, company_data as company, debt_notes, filing_assistant as assistant, research, research_tools
from apps.api import japan, metric_history, research_briefs, research_brief_model, uk
from apps.api.dataset_access import DATASETS, Duration, Mode, catalog_state, hosted_runtime, reader
from apps.api.funding_scenario import CALCULATION_PRECISION, calculate_funding_scenario, decimal_string
from apps.api.public_boundary import (
    FUNDING_SCENARIO_PATH, PUBLIC_RESEARCH_BRIEFS_PATH, PUBLIC_RESEARCH_TOOLS_PATH,
    RESEARCH_BRIEFS_PATH, RESEARCH_TOOLS_PATH, PublicBoundary, csv_cell,
)
from pipelines import refresh_dataset

public = os.environ.get("FILING_API_PUBLIC") == "1"
app = FastAPI(
    title="Filing-to-Funding API", version="1.0.0",
    docs_url=None if public else "/docs", redoc_url=None if public else "/redoc",
    openapi_url=None if public else "/openapi.json",
)
app.add_middleware(PublicBoundary)
app.include_router(japan.router)
app.include_router(uk.router)
API = "/api/v1"
CIK_PATTERN = r"^[0-9]{10}$"
CIK = Annotated[str, Path(pattern=CIK_PATTERN)]
PeerCIK = Annotated[str, StringConstraints(pattern=CIK_PATTERN)]


class DatasetRecord(BaseModel):
    version: str
    snapshot_id: str
    methodology_version: str
    filing_cutoff: date
    verified_through: date | None = None
    treasury_start: date
    treasury_end: date
    published_at: datetime
    annual_and_revisions: bool
    reviewed_debt_notes: bool
    validation_checks: tuple[str, ...]
    row_counts: dict[str, int]


class RefreshStatus(BaseModel):
    source_status: Literal["unknown", "running", "ok", "review_required", "failed", "overdue"]
    source_attempt_at: datetime | None
    source_success_at: datetime | None
    source_check_overdue: bool
    publication_status: Literal["unknown", "running", "ok", "failed"]
    publication_attempt_at: datetime | None
    publication_success_at: datetime | None
    filing_coverage_stale: bool
    treasury_coverage_stale: bool
    filings_awaiting_review: int | None = None
    treasury_available_through: date | None = None
    coverage_outcome: Literal["extended", "unchanged", "held", "corrected"] | None = None
    coverage_checked_at: datetime | None = None


class DatasetList(BaseModel):
    active_version: str
    versions: list[DatasetRecord]
    refresh: RefreshStatus


class Context(BaseModel):
    dataset_version: str
    methodology_version: str
    mode: Mode
    filed_by: date | None
    filing_cutoff: date
    verified_through: date | None = None
    cutoff_timezone: str = "America/New_York"

    @property
    def as_of(self):
        return self.filed_by or self.verified_through or self.filing_cutoff


class Company(BaseModel):
    cik: str
    ticker: str
    name: str


class Period(BaseModel):
    fiscal_year: int
    quarter: int | None
    period_start: date | None
    period_end: date


class CompanyList(BaseModel):
    context: Context
    companies: list[Company]


class PeriodList(BaseModel):
    context: Context
    company: Company
    periods: list[Period]


class Metric(BaseModel):
    metric: str
    unit: str
    value: Decimal | None
    status: str
    period_start: date | None
    period_end: date | None
    reporting_basis: str
    scope_key: str
    fact_ids: list[int]
    source_accessions: list[str]
    numerator: Decimal | None = None
    denominator: Decimal | None = None
    debt_basis: str | None = None


class Point(Period):
    value: Decimal | None
    status: str
    reporting_basis: str
    scope_key: str
    source_accessions: list[str]


class FilingFact(BaseModel):
    fact_id: int
    accession: str
    concept: str
    unit: str
    value: Decimal
    reported_decimals: str | None
    period_start: date | None
    period_end: date
    filed_on: date
    accepted_at: datetime | None
    filing_url: str
    source_locator: str
    payload_sha256: str


class Revision(BaseModel):
    concept: str
    period_start: date | None
    period_end: date
    unit: str
    relationship: str
    relationship_reason: str
    prior_accession: str
    later_accession: str
    prior_url: str
    later_url: str
    prior_filed_on: date
    later_filed_on: date
    prior_value: Decimal
    later_value: Decimal
    prior_basis: str
    later_basis: str
    prior_scope: str
    later_scope: str
    prior_fact_ids: list[int]
    later_fact_ids: list[int]


class Analysis(BaseModel):
    context: Context
    company: Company
    period: Period
    duration: Duration
    metrics: list[Metric]
    series: list[Point]
    revisions: list[Revision]
    sources: list[FilingFact]


class HistoryPoint(Metric):
    fiscal_year: int
    quarter: int | None


class MetricHistory(BaseModel):
    metric: metric_history.HistoryMetric
    unit: str
    points: list[HistoryPoint]
    sources: list[FilingFact]


class AnalysisWithHistory(Analysis):
    history: MetricHistory


def current_catalog():
    try:
        active, versions, refresh_status = catalog_state()
    except (OSError, ValueError, KeyError, TypeError, psycopg.Error) as error:
        raise HTTPException(503, "The dataset catalog could not be read") from error
    if not any(record.version == active for record in versions):
        raise HTTPException(503, "No dataset is published")
    return active, versions, refresh_status


def selection(
    mode: Mode = "latest",
    filed_by: date | None = None,
    dataset_version: Annotated[str | None, Query(pattern=r"^v[0-9]{4,8}$")] = None,
    expected_dataset_version: Annotated[str | None, Query(pattern=r"^v[0-9]{4,8}$")] = None,
):
    active, versions, _ = current_catalog()
    if mode == "platform_snapshot":
        if dataset_version is None or filed_by is not None:
            raise HTTPException(422, "Platform snapshot mode requires a version and uses its own methodology")
    elif dataset_version is not None or (mode == "filed_by") != (filed_by is not None):
        raise HTTPException(422, "Supply a date only for Filed by date, or a version only for Platform snapshot")
    selected = next((record for record in versions if record.version == (dataset_version or active)), None)
    if selected is None:
        raise HTTPException(404, "Dataset version unavailable")
    if expected_dataset_version is not None and expected_dataset_version != selected.version:
        raise HTTPException(409, "The selected dataset changed. Reload this view to refresh its values.")
    if filed_by is not None and filed_by > selected.coverage_end:
        raise HTTPException(422, "The selected date is after the dataset's filing coverage")
    return selected, Context(
        dataset_version=selected.version, methodology_version=selected.methodology_version,
        mode=mode, filed_by=filed_by, filing_cutoff=selected.filing_cutoff,
        # An archive keeps its published dates.
        verified_through=None if mode == "platform_snapshot" else selected.verified_through,
    )


@app.exception_handler(psycopg.Error)
@app.exception_handler(OSError)
@app.exception_handler(ValueError)
async def unavailable(_: Request, error: Exception):
    return JSONResponse(status_code=503, content={"detail": "The selected dataset is unavailable"})


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, error: RequestValidationError):
    details = [
        {"loc": item["loc"][:1] if item["type"] == "extra_forbidden" else item["loc"],
         "msg": item["msg"], "type": item["type"]}
        for item in error.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": details})


@app.get(f"{API}/datasets", response_model=DatasetList)
def datasets():
    active, versions, refresh_status = current_catalog()
    current = next(record for record in versions if record.version == active)
    if refresh_status is None:
        refresh_status = refresh_dataset.read_status(DATASETS)
    return {
        "active_version": active, "versions": versions,
        "refresh": {
            **refresh_dataset.health_from_status(refresh_status, current.coverage_end, current.treasury_end),
            "coverage_outcome": current.coverage_outcome, "coverage_checked_at": current.coverage_checked_at,
        },
    }


class AssistantResponse(assistant.Answer):
    context: Context


@app.post(assistant.ASSISTANT_PATH, response_model=AssistantResponse)
def filing_assistant(inputs: assistant.AssistantQuestion, selected=Depends(selection)):
    if not assistant.available():
        raise HTTPException(404, "Filing assistant is unavailable")
    dataset, context = selected
    if context.mode == "platform_snapshot" and not dataset.reviewed_debt_notes:
        answer = assistant.Answer(status="unavailable", message=(
            "The reviewed debt notes were added separately from the published snapshots. "
            "Use Filed by date to check which reviewed notes were eligible at a historical cutoff."
        ))
    else:
        cutoff = context.as_of
        topic = assistant.match_question(inputs.question, inputs.ticker)
        if topic is None:
            suggestion = assistant.suggest_topic(inputs.question) if inputs.use_model else None
            if suggestion is None:
                answer = assistant.Answer(status="unsupported", message=(
                    "Use an example question about annual debt maturities, undrawn credit, or net revolver availability."
                ))
            else:
                answer = assistant.Answer(status="confirm_topic", topic=suggestion,
                                          suggested_question=assistant.QUESTIONS[suggestion],
                                          message="Confirm this interpretation to see the reviewed filing evidence.")
        else:
            with reader(dataset) as connection:
                if dataset.reviewed_debt_notes:
                    cik = assistant.ISSUER_CIKS[inputs.ticker]
                    _, published = debt_notes.read_note(connection, cik, cutoff)
                    note = assistant.published_report(published, cutoff) if published else None
                else:
                    reviewed = assistant.eligible_notes(connection, inputs.ticker, cutoff)
                    pilot_note = assistant.pilot.report(reviewed, cutoff, (inputs.ticker,))["issuers"][0]
                    note = pilot_note if pilot_note["status"] == "reviewed" else None
            if note is not None:
                answer = assistant.render_answer(topic, note)
            else:
                answer = assistant.Answer(status="unavailable", topic=topic, message=(
                    "No reviewed annual debt note is eligible in this dataset at the selected cutoff."
                ))
    return AssistantResponse(**answer.model_dump(), context=context)


@app.get(f"{API}/companies", response_model=CompanyList)
def companies(selected=Depends(selection)):
    dataset, context = selected
    with reader(dataset) as connection:
        return {"context": context, "companies": company.company_rows(connection, context.filed_by)}


class DebtNotesResponse(BaseModel):
    context: Context
    company: Company
    status: Literal["available", "not_in_snapshot", "no_reviewed_note_by_cutoff", "reviewed_note_superseded"]
    note: debt_notes.PublishedDebtNote | None
    scenario_eligible_years: list[int]


@app.get(f"{API}/companies/{{cik}}/debt-notes", response_model=DebtNotesResponse)
def company_debt_notes(cik: CIK, selected=Depends(selection)):
    dataset, context = selected
    cutoff = context.as_of
    with reader(dataset) as connection:
        # The CIK identifies a member of the selected snapshot, even before its tracked alias history.
        issuer = company.require_company(connection, cik, None)
        status, note = (
            debt_notes.read_note(connection, cik, cutoff) if dataset.reviewed_debt_notes
            else ("not_in_snapshot", None)
        )
    years = [row.fiscal_year for row in debt_notes.eligible_maturities(note, cutoff)] if note else []
    return DebtNotesResponse(context=context, company=issuer, status=status, note=note, scenario_eligible_years=years)


@app.get(f"{API}/companies/{{cik}}/periods", response_model=PeriodList)
def periods(cik: CIK, duration: Duration = "quarter", selected=Depends(selection)):
    dataset, context = selected
    with reader(dataset) as connection:
        issuer = company.require_company(connection, cik, context.filed_by)
        return {"context": context, "company": issuer,
                "periods": company.period_rows(connection, cik, duration, context.filed_by)}


def analysis_request(
    cik: CIK,
    fiscal_year: Annotated[int, Query(ge=1900, le=9999)],
    quarter: Annotated[int | None, Query(ge=1, le=4)] = None,
    duration: Duration = "quarter",
    history_metric: Annotated[metric_history.HistoryMetric | None, Query(
        description="Add up to nine periods of this metric, ending at the selected period.")] = None,
    selected=Depends(selection),
):
    if (duration == "annual") != (quarter is None):
        raise HTTPException(422, "Quarter is required for quarterly and trailing periods only")
    dataset, context = selected
    period = (dataset, cik, duration, context.filed_by, fiscal_year, quarter)
    result = company.analysis(*period)
    if history_metric is None:
        return Analysis(context=context, **result)
    return AnalysisWithHistory(context=context, **result, history=metric_history.metric_history(*period, history_metric))


@app.get(f"{API}/companies/{{cik}}/analysis", response_model=AnalysisWithHistory | Analysis)
def company_analysis(result: Annotated[Analysis, Depends(analysis_request)]):
    return result


@app.get(
    f"{API}/companies/{{cik}}/export.csv", response_class=Response,
    responses={200: {"content": {"text/csv": {"schema": {"type": "string"}}}}},
)
def export(result: Annotated[Analysis, Depends(analysis_request)]):
    output = io.StringIO()
    writer = csv.writer(output)
    context = result.context
    sections = [("selected_period", result.metrics), ("free_cash_flow_history", result.series)]
    # Files requested without a history metric keep their original columns.
    extra = ()
    if isinstance(result, AnalysisWithHistory):
        sections.append(("metric_history", result.history.points))
        extra = ("fiscal_year", "quarter", "debt_basis")
    verified = () if context.verified_through is None else (context.verified_through,)
    writer.writerow((
        "section", "cik", "ticker", "duration", "metric", "unit", "value", "status",
        "period_start", "period_end", "reporting_basis", "scope_key", "accessions",
        "dataset_version", "methodology_version", "mode", "filed_by", "filing_cutoff", *extra,
        *("verified_through" for _ in verified),
    ))
    for section, rows in sections:
        for row in rows:
            values = row.model_dump()
            number = values["value"]
            writer.writerow(map(csv_cell, (
                section, result.company.cik, result.company.ticker, result.duration,
                values.get("metric", "free_cash_flow"), values.get("unit", "USD"),
                format(number, "f") if number is not None else None, values["status"],
                values["period_start"], values["period_end"], values["reporting_basis"],
                values["scope_key"], "|".join(values["source_accessions"]),
                context.dataset_version, context.methodology_version, context.mode,
                context.filed_by, context.filing_cutoff, *(values.get(key) for key in extra), *verified,
            )))
    return Response(
        output.getvalue(), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{result.company.cik}-{context.dataset_version}.csv"'},
    )


class OverviewRow(BaseModel):
    company: Company
    period: Period | None
    note: str | None
    metrics: list[Metric]


class Overview(BaseModel):
    context: Context
    rows: list[OverviewRow]


class PeerRow(BaseModel):
    company: Company
    period: Period | None
    window_start: date | None
    reporting_basis: str | None
    metric: Metric | None
    status: str


class PeerComparison(BaseModel):
    context: Context
    period_end: date
    duration: Duration
    metric: str
    rows: list[PeerRow]


class FilingRow(BaseModel):
    accession: str
    form_type: str
    period_end: date
    filed_on: date
    accepted_at: datetime | None
    filing_url: str
    qualified_facts: int


class FilingHistory(BaseModel):
    context: Context
    company: Company
    total: int
    with_qualified_facts: int
    unverified_acceptance: int
    page: int
    page_size: int
    filings: list[FilingRow]


class Curve(BaseModel):
    cutoff_date: date
    observation_date: date | None
    observation_age_days: int | None
    status: str
    vintage_status: str | None
    two_year_percent: Decimal | None
    five_year_percent: Decimal | None
    ten_year_percent: Decimal | None
    ten_minus_two_bps: Decimal | None
    source_url: str | None
    source_retrieved_at: datetime | None
    source_published_at: datetime | None


class MarketRates(BaseModel):
    context: Context
    curve: Curve


Maturity = Literal["two_year", "five_year", "ten_year"]
ScenarioDecimal = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class MaturityReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cik: Annotated[str, StringConstraints(pattern=r"^[0-9]{10}$")]
    accession: Annotated[str, StringConstraints(pattern=r"^[0-9]{10}-[0-9]{2}-[0-9]{6}$")]
    fiscal_year: int = Field(ge=1900, le=9999, strict=True)
    dataset_version: Annotated[str, StringConstraints(pattern=r"^v[0-9]{4,8}$")]


class ScenarioDebtSource(MaturityReference):
    ticker: str
    report_end: date
    filed_on: date
    scope: str
    amount_usd: int
    url: str


class ScenarioInputs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    principal_usd: ScenarioDecimal | None = None
    maturity_source: MaturityReference | None = None
    repricing_share: ScenarioDecimal
    shock_bps: ScenarioDecimal
    horizon_years: ScenarioDecimal
    spread_bps: ScenarioDecimal | None = None
    maturity: Maturity = "five_year"
    curve_date: date | None = None


class Coupon(BaseModel):
    reference_yield_percent: str
    spread_bps: str
    baseline_coupon_percent: str
    shocked_coupon_percent: str
    baseline_interest_usd: str
    shocked_interest_usd: str


class SensitivityPoint(BaseModel):
    shock_bps: str
    incremental_interest_usd: str


class Scenario(BaseModel):
    context: Context
    curve: Curve | None
    reference_maturity: Maturity | None
    maturity_source: ScenarioDebtSource | None = None
    methodology_version: str
    currency: str
    inputs: dict[str, str]
    repricing_principal_usd: str
    annual_shock_decimal: str
    incremental_interest_usd: str
    illustrative_coupon: Coupon | None
    formula: str
    assumptions: list[str]
    sensitivity: list[SensitivityPoint]


@app.get(f"{API}/overview", response_model=Overview)
def portfolio_overview(selected=Depends(selection)):
    dataset, context = selected
    with reader(dataset) as connection:
        return {"context": context, "rows": research.overview(connection, dataset, context.filed_by)}


@app.get(f"{API}/peers", response_model=PeerComparison)
def peer_comparison(
    duration: Duration = "quarter",
    metric: Literal["free_cash_flow", "working_capital", "current_ratio"] = "free_cash_flow",
    period_end: date | None = None,
    company: Annotated[list[PeerCIK] | None, Query(min_length=2, max_length=12)] = None,
    selected=Depends(selection),
):
    dataset, context = selected
    limit = context.as_of
    if period_end and period_end > limit:
        raise HTTPException(422, "The comparison period ends after the selected cutoff")
    if company is not None and len(set(company)) != len(company):
        raise HTTPException(422, "Select distinct issuers for comparison")
    with reader(dataset) as connection:
        try:
            comparison = research.peers(connection, dataset, context.filed_by, duration, period_end, metric, company)
        except research.UnavailablePeer as error:
            raise HTTPException(422, "A selected issuer is unavailable at this cutoff") from error
        return {"context": context, "duration": duration, "metric": metric, **comparison}


class PublishedFilingEvent(BaseModel):
    kind: Literal["filing"]
    key: str
    cik: str
    ticker: str
    accession: str
    form_type: str
    filed_on: date
    filing_url: str


class VerifiedMetricEvent(BaseModel):
    kind: Literal["metric"]
    key: str
    cik: str
    ticker: str
    metric: Literal["free_cash_flow", "working_capital", "current_ratio"]
    unit: str
    before: Decimal
    after: Decimal
    period_end: date
    fiscal_year: int
    quarter: int
    source_accessions: list[str]


class PublishedChanges(BaseModel):
    from_snapshot_id: str
    to_snapshot_id: str
    events: list[PublishedFilingEvent | VerifiedMetricEvent]


@app.get(f"{API}/change-events", response_model=PublishedChanges)
def published_changes(
    from_version: Annotated[str, Query(pattern=r"^v[0-9]{4,8}$")],
    to_version: Annotated[str, Query(pattern=r"^v[0-9]{4,8}$")],
):
    _, datasets, _ = current_catalog()
    versions = {dataset.version: dataset for dataset in datasets}
    previous, current = versions.get(from_version), versions.get(to_version)
    if not previous or not current:
        raise HTTPException(404, "A published dataset is unavailable")
    if int(from_version[1:]) >= int(to_version[1:]):
        raise HTTPException(422, "Choose a newer published dataset")
    events = change_events.published_changes(previous, current, reader)
    return PublishedChanges(from_snapshot_id=previous.snapshot_id, to_snapshot_id=current.snapshot_id, events=events)


@app.get(f"{API}/companies/{{cik}}/filings", response_model=FilingHistory)
def filings(cik: CIK, page: Annotated[int, Query(ge=1, le=10000)] = 1, selected=Depends(selection)):
    dataset, context = selected
    with reader(dataset) as connection:
        issuer = company.require_company(connection, cik, context.filed_by)
        return {"context": context, "company": issuer,
                **research.filing_history(connection, cik, context.filed_by, page)}


def treasury_cutoff(dataset, context, curve_date):
    # Verified filing coverage never extends the rates past the published Treasury window.
    limit = min(context.as_of, dataset.treasury_end)
    return research.treasury_cutoff(context.model_copy(update={"filed_by": limit}), curve_date)


@app.get(f"{API}/funding/curve", response_model=MarketRates)
def market_rates(curve_date: date | None = None, selected=Depends(selection)):
    dataset, context = selected
    try:
        cutoff = treasury_cutoff(dataset, context, curve_date)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    with reader(dataset) as connection:
        return {"context": context, "curve": research.treasury_curve(connection, cutoff)}


def scenario_debt_source(connection, reference: MaturityReference, cutoff: date):
    _, note = debt_notes.read_note(connection, reference.cik, cutoff)
    if note is None or reference.accession != note.accession:
        raise HTTPException(409, "The selected filing is unavailable at this cutoff. Choose a maturity from Company Explorer.")
    row = next((item for item in debt_notes.eligible_maturities(note, cutoff)
                if item.fiscal_year == reference.fiscal_year), None)
    if row is None:
        raise HTTPException(422, "This maturity bucket is unavailable for a filing-linked scenario.")
    issuer = company.require_company(connection, reference.cik, None)
    return ScenarioDebtSource(**reference.model_dump(), ticker=issuer["ticker"], report_end=note.report_end,
                              filed_on=note.filed_on, scope=note.maturities.scope, amount_usd=row.amount_usd, url=row.url)


@app.post(FUNDING_SCENARIO_PATH, response_model=Scenario)
def funding_scenario(inputs: ScenarioInputs, selected=Depends(selection)):
    dataset, context = selected
    curve = source = None
    reference = inputs.maturity_source
    if (inputs.principal_usd is None) == (reference is None):
        raise HTTPException(422, "Supply a manual principal or one published maturity bucket.")
    if reference and (not dataset.reviewed_debt_notes or reference.dataset_version != dataset.version):
        raise HTTPException(409, "The selected dataset does not match the maturity source. Open it from Company Explorer.")
    try:
        cutoff = treasury_cutoff(dataset, context, inputs.curve_date)
        yield_percent = None
        if reference or inputs.spread_bps is not None:
            with reader(dataset) as connection:
                if reference:
                    source = scenario_debt_source(connection, reference, context.as_of)
                if inputs.spread_bps is not None:
                    curve = research.treasury_curve(connection, cutoff)
                    yield_percent = curve[f"{inputs.maturity}_percent"]
                    if yield_percent is None:
                        raise ValueError("No complete Treasury curve was available on the selected date.")
        result = calculate_funding_scenario(
            principal_usd=str(source.amount_usd) if source else inputs.principal_usd, repricing_share=inputs.repricing_share,
            shock_bps=inputs.shock_bps, horizon_years=inputs.horizon_years,
            reference_yield_percent=yield_percent, spread_bps=inputs.spread_bps,
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    with localcontext(DecimalContext(prec=CALCULATION_PRECISION)):
        sensitivity = [
            {"shock_bps": decimal_string(shock), "incremental_interest_usd": decimal_string(
                result.repricing_principal_usd * shock / 10000 * result.horizon_years
            )}
            for shock in (result.shock_bps - 50, result.shock_bps, result.shock_bps + 50)
        ]
    return {"context": context, "curve": curve, "reference_maturity": inputs.maturity if curve else None,
            "sensitivity": sensitivity, "maturity_source": source, **result.to_dict()}


class ToolRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchFilingsCall(ToolRequest):
    tool: Literal["search_filings"]
    arguments: research_tools.FilingSearchArguments


class GetMetricCall(ToolRequest):
    tool: Literal["get_metric"]
    arguments: research_tools.MetricArguments


class CalculateFundingCall(ToolRequest):
    tool: Literal["calculate_funding_scenario"]
    arguments: ScenarioInputs


ResearchToolCall = Annotated[SearchFilingsCall | GetMetricCall | CalculateFundingCall, Field(discriminator="tool")]


class ToolDefinition(BaseModel):
    name: str
    description: str
    input_schema: dict


TOOL_DEFINITIONS = [
    ("search_filings", "Find eligible SEC periodic filings or citations from published reviewed annual debt notes.",
     research_tools.FilingSearchArguments),
    ("get_metric", "Read one approved financial metric and its filing evidence for an eligible fiscal period.",
     research_tools.MetricArguments),
    ("calculate_funding_scenario", "Run the existing funding calculator with explicit scenario assumptions.",
     ScenarioInputs),
]


class FilingSearchResult(BaseModel):
    company: Company
    topic: research_tools.FilingTopic
    status: Literal["available", "no_results", "not_in_snapshot", "no_reviewed_note_by_cutoff", "reviewed_note_superseded"]
    filings: list[research_tools.PublishedFiling]
    citations: list[research_tools.ReviewedCitation]
    review: str | None
    coverage: str | None
    truncated: bool


class MetricToolResult(BaseModel):
    company: Company
    status: Literal["available", "unavailable", "no_eligible_period"]
    requested_metric: research_tools.MetricName
    duration: Duration
    period: Period | None
    metric: Metric | None
    sources: list[FilingFact]
    sources_truncated: bool


class ToolResponse(BaseModel):
    context: Context
    snapshot_id: str
    contract_version: Literal["g10.1"] = "g10.1"


class SearchFilingsResponse(ToolResponse):
    tool: Literal["search_filings"]
    result: FilingSearchResult


class GetMetricResponse(ToolResponse):
    tool: Literal["get_metric"]
    result: MetricToolResult


class CalculateFundingResponse(ToolResponse):
    tool: Literal["calculate_funding_scenario"]
    result: Scenario


def require_research_tools(request: Request):
    if (public or hosted_runtime() or os.environ.get("K_SERVICE")
            or os.environ.get("FILING_RESEARCH_TOOLS") != "1"
            or request.client is None or request.client.host not in {"127.0.0.1", "::1"}):
        raise HTTPException(404, "Research tools are unavailable")


@app.get(RESEARCH_TOOLS_PATH, response_model=list[ToolDefinition], dependencies=[Depends(require_research_tools)])
def list_research_tools():
    return [ToolDefinition(name=name, description=description, input_schema=arguments.model_json_schema())
            for name, description, arguments in TOOL_DEFINITIONS]


def require_public_research():
    if os.environ.get("FILING_PUBLIC_RESEARCH_ENABLED") != "1":
        raise HTTPException(404, "Public research is unavailable")


@app.post(
    PUBLIC_RESEARCH_TOOLS_PATH,
    response_model=Annotated[SearchFilingsResponse | GetMetricResponse | CalculateFundingResponse, Field(discriminator="tool")],
    dependencies=[Depends(require_public_research)],
)
@app.post(
    RESEARCH_TOOLS_PATH,
    response_model=Annotated[SearchFilingsResponse | GetMetricResponse | CalculateFundingResponse, Field(discriminator="tool")],
    dependencies=[Depends(require_research_tools)],
)
def run_research_tool(
    call: ResearchToolCall,
    dataset_version: Annotated[str, Query(pattern=r"^v[0-9]{4,8}$")],
    snapshot_id: Annotated[str, Query(pattern=r"^[a-f0-9]{64}$")],
    filed_by: date | None = None,
):
    dataset, context = pin_research_snapshot(dataset_version, snapshot_id, filed_by)
    return {"tool": call.tool, "context": context, "snapshot_id": dataset.snapshot_id,
            "result": execute_research_tool(call, dataset, context)}


def pin_research_snapshot(dataset_version, snapshot_id, filed_by):
    dataset, context = selection(mode="platform_snapshot", dataset_version=dataset_version)
    if dataset.snapshot_id != snapshot_id:
        raise HTTPException(409, "The selected snapshot identity changed. Select it again.")
    if filed_by is not None:
        if filed_by > context.filing_cutoff:
            raise HTTPException(422, "The selected date is after the dataset's filing coverage")
        context = context.model_copy(update={"mode": "filed_by", "filed_by": filed_by})
    return dataset, context


def execute_research_tool(call, dataset, context):
    cutoff = context.as_of
    if isinstance(call, SearchFilingsCall):
        return research_tools.search_filings(dataset, cutoff, call.arguments)
    if isinstance(call, GetMetricCall):
        return research_tools.read_metric(dataset, cutoff, call.arguments)
    return funding_scenario(call.arguments, selected=(dataset, context))


class BriefRow(BaseModel):
    cik: str
    current: MetricToolResult | None
    baseline: MetricToolResult | None
    change_status: Literal["not_requested", "period_unavailable", "metric_unavailable", "incompatible",
                           "incomplete_evidence", "unchanged", "changed"]
    delta: Decimal | None
    new_sources: list[FilingFact]
    recent_filings: list[research_tools.PublishedFiling]


class BriefHighlight(BaseModel):
    id: str
    kind: Literal["value", "change"]
    cik: str


class ResearchBrief(BaseModel):
    contract_version: Literal["g10.2"] = "g10.2"
    context: Context
    snapshot_id: str
    metric: research_tools.MetricName
    compare_to: date | None
    rows: list[BriefRow]
    highlights: list[BriefHighlight]
    synthesis: Literal["local", "no_evidence", "model_unavailable", "model_fallback", "model_selected"]


class PublicBriefArguments(research_briefs.BriefArguments):
    use_model: Literal[False] = False


@app.post(PUBLIC_RESEARCH_BRIEFS_PATH, response_model=ResearchBrief, dependencies=[Depends(require_public_research)])
def run_public_research_brief(
    inputs: PublicBriefArguments,
    dataset_version: Annotated[str, Query(pattern=r"^v[0-9]{4,8}$")],
    snapshot_id: Annotated[str, Query(pattern=r"^[a-f0-9]{64}$")],
    filed_by: date | None = None,
):
    return run_research_brief(inputs, dataset_version, snapshot_id, filed_by)


@app.post(RESEARCH_BRIEFS_PATH, response_model=ResearchBrief, dependencies=[Depends(require_research_tools)])
def run_research_brief(
    inputs: research_briefs.BriefArguments,
    dataset_version: Annotated[str, Query(pattern=r"^v[0-9]{4,8}$")],
    snapshot_id: Annotated[str, Query(pattern=r"^[a-f0-9]{64}$")],
    filed_by: date | None = None,
):
    dataset, context = pin_research_snapshot(dataset_version, snapshot_id, filed_by)
    cutoff = context.as_of
    if inputs.compare_to is not None and inputs.compare_to >= cutoff:
        raise HTTPException(422, "The earlier filing cutoff must precede the current cutoff.")

    def execute(name, arguments, as_of):
        scope = context.model_copy(update={"mode": "filed_by", "filed_by": as_of})
        if name == "get_metric":
            call = GetMetricCall(tool=name, arguments=research_tools.MetricArguments(**arguments))
        else:
            call = SearchFilingsCall(tool=name, arguments=research_tools.FilingSearchArguments(**arguments))
        return execute_research_tool(call, dataset, scope)

    rows = research_briefs.assemble_brief(inputs, cutoff, execute)
    highlights, synthesis = research_brief_model.ordered_highlights(
        research_briefs.highlights_for(rows), rows, inputs.use_model,
    )
    return ResearchBrief(context=context, snapshot_id=dataset.snapshot_id, metric=inputs.metric,
                         compare_to=inputs.compare_to, rows=rows, highlights=highlights, synthesis=synthesis)
