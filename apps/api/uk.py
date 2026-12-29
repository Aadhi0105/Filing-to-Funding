"""Read-only UK dataset catalog and London registry-receipt replay."""

import os
import re
from datetime import date
from pathlib import Path
from typing import Annotated, Literal, get_args

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from pipelines.qualify_uk import CANDIDATE, CANDIDATE_ID, derived_metrics, read_candidate, replay

VERSION = "uk-v0001"
HISTORY_VERSION = "uk-v0002"
DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
VERSION_PATTERN = r"^uk-v[0-9]{4}$"
Metric = Literal["cash", "current_assets", "current_liabilities", "operating_cash_flow"]
HistoryMetric = Literal[Metric, "working_capital", "current_ratio"]


class UkPeriod(BaseModel):
    period_start: date
    period_end: date
    reviewed_through: date


class UkVersion(BaseModel):
    version: str
    snapshot_id: str
    status: Literal["active", "archived"]
    periods: list[UkPeriod]


class UkCatalog(BaseModel):
    active_version: str
    versions: list[UkVersion]


class UkReport(BaseModel):
    document_id: str
    report_type: Literal["original", "replacement", "withdrawal"]
    # The day Companies House received the report. Companies publish their reports earlier.
    registry_received_on: date
    eligible_on: date
    evidence_url: str
    evidence_format: Literal["pdf", "zip"]
    interest_paid_in: Literal["operating", "financing"] | None
    notes: list[str]


class UkFact(BaseModel):
    amount_gbp_millions: str
    reported_label: str
    page: int | None
    citation: str


class UkComparative(BaseModel):
    metric: Metric
    amount_gbp_millions: str
    reason: str
    eligible_on: date
    citation: str


class UkIssuer(BaseModel):
    lei: str
    name: str
    ticker: str
    company_number: str
    status: Literal["reported", "withdrawn", "unavailable"]
    reports: list[UkReport]
    facts: dict[Metric, UkFact]
    working_capital: str | None
    current_ratio: str | None
    later_comparatives: list[UkComparative]


class UkLiquidity(BaseModel):
    dataset_version: str
    snapshot_id: str
    period: UkPeriod
    filed_by: date
    cutoff_timezone: Literal["Europe/London"] = "Europe/London"
    availability_basis: Literal["companies_house_receipt_day"] = "companies_house_receipt_day"
    currency: Literal["GBP"] = "GBP"
    amount_scale: Literal[1000000] = 1000000
    accounting_basis: str
    scope: Literal["consolidated"] = "consolidated"
    issuers: list[UkIssuer]


class UkHistoryPoint(BaseModel):
    period_start: date
    period_end: date
    value: str | None
    status: Literal["available", "period_not_ended", "not_filed_by_cutoff", "withdrawn", "missing_input",
                    "nonpositive_denominator"]
    eligible_on: date | None = None
    citations: list[str]
    scope_key: str | None = None
    notes: list[str]


class UkHistorySeries(BaseModel):
    metric: HistoryMetric
    unit: Literal["GBP_millions", "x"]
    points: list[UkHistoryPoint]


class UkHistory(BaseModel):
    dataset_version: str
    snapshot_id: str
    filed_by: date
    cutoff_timezone: Literal["Europe/London"] = "Europe/London"
    ticker: str
    name: str
    metrics: list[UkHistorySeries]


def require_enabled():
    if os.environ.get("FILING_UK_DATASETS") != "1":
        raise HTTPException(404, "UK datasets are unavailable")


router = APIRouter(prefix="/api/v1/uk", dependencies=[Depends(require_enabled)])


def reviewed_candidate():
    try:
        return read_candidate(CANDIDATE, CANDIDATE_ID)
    except (OSError, ValueError, KeyError) as error:
        raise HTTPException(503, "The reviewed UK dataset could not be verified") from error


def reviewed_history(baseline):
    path = os.environ.get("FILING_UK_HISTORY_CANDIDATE")
    expected = os.environ.get("FILING_UK_HISTORY_SNAPSHOT_ID")
    if not path and not expected:
        return None
    try:
        if not path or not expected or not re.fullmatch(r"[a-f0-9]{64}", expected):
            raise ValueError("Missing or invalid history pin")
        candidate = read_candidate(Path(path), expected)
        coverage = {(report["lei"], report["period_end"]) for report in candidate["reports"]}
        original_reports = {report["document_id"]: report for report in candidate["reports"]}
        periods = {f"{year}-12-31" for year in range(2020, 2026)}
        if (candidate["issuers"] != baseline["issuers"] or candidate["accounting_basis"] != baseline["accounting_basis"]
                or candidate["reviewed_through"] < baseline["reviewed_through"]
                or coverage != {(lei, end) for lei in baseline["issuers"] for end in periods}
                or any(report["availability_basis"] != "companies_house_receipt_day" for report in candidate["reports"])
                or any(original_reports.get(report["document_id"]) != report for report in baseline["reports"])):
            raise ValueError("History does not extend the complete archived UK dataset")
        return candidate
    except (OSError, ValueError, KeyError) as error:
        raise HTTPException(503, "The reviewed UK history could not be verified") from error


def snapshot_inputs(requested=None):
    baseline = reviewed_candidate()
    active = os.environ.get("FILING_UK_ACTIVE_VERSION", VERSION)
    if active not in {VERSION, HISTORY_VERSION}:
        raise HTTPException(503, "The active UK dataset is unavailable")
    snapshots = {VERSION: baseline}
    if requested == VERSION:
        return snapshots, active
    try:
        history = reviewed_history(baseline)
    except HTTPException:
        if active != VERSION or requested is not None:
            raise
        history = None
    if history is not None:
        snapshots[HISTORY_VERSION] = history
    if active not in snapshots:
        raise HTTPException(503, "The active UK dataset is unavailable")
    return snapshots, active


def version_record(candidate, version, active):
    periods = {(report["period_end"], report["period_start"]) for report in candidate["reports"]}
    return UkVersion(version=version, snapshot_id=candidate["candidate_id"],
                     status="active" if version == active else "archived",
                     periods=[UkPeriod(period_start=start, period_end=end, reviewed_through=candidate["reviewed_through"])
                              for end, start in sorted(periods, reverse=True)])


def select_version(request, dataset_version, expected_snapshot_id, keys):
    if any(len(request.query_params.getlist(name)) > 1 for name in keys):
        raise HTTPException(422, "Choose one value for each UK filter")
    snapshots, active = snapshot_inputs(dataset_version)
    selected = dataset_version or active
    candidate = snapshots.get(selected)
    if candidate is None:
        raise HTTPException(404, "UK dataset version unavailable")
    if expected_snapshot_id not in (None, candidate["candidate_id"]):
        raise HTTPException(409, "The selected UK snapshot changed. Reload the page.")
    return candidate, version_record(candidate, selected, active)


def selection_cutoff(filed_by, first_day, reviewed_through):
    try:
        cutoff = date.fromisoformat(filed_by) if filed_by is not None else reviewed_through
    except ValueError as error:
        raise HTTPException(422, "Choose a valid London cutoff") from error
    if not first_day <= cutoff <= reviewed_through:
        raise HTTPException(422, "The London cutoff is outside this reporting year's reviewed window")
    return cutoff


def source_link(report, page=None):
    url = report["statutory"]["url"]
    return url if page is None else f"{url}#page={page}"


def uk_issuers(candidate, period_end, cutoff):
    reports = {report["document_id"]: report for report in candidate["reports"]}
    eligible = replay(candidate, cutoff)
    result = []
    for lei, identity in candidate["issuers"].items():
        period = eligible.get(lei, {}).get(period_end)
        if period is None:
            period = {"status": "unavailable", "reports": [], "facts": {}, "later_comparatives": [],
                      **derived_metrics({})}
        filed = [reports[document_id] for document_id in period["reports"]]
        result.append(UkIssuer(
            lei=lei, **identity, status=period["status"],
            reports=[UkReport(
                document_id=report["document_id"], report_type=report["kind"],
                registry_received_on=report["statutory"]["received_on"], eligible_on=report["eligible_on"],
                evidence_url=source_link(report),
                evidence_format="zip" if report["statutory"]["format"] == "tagged" else "pdf",
                interest_paid_in=report.get("interest_paid_in"), notes=report.get("notes", []),
            ) for report in filed],
            facts={metric: UkFact(
                amount_gbp_millions=fact["amount"], reported_label=fact["label"], page=fact.get("page"),
                citation=source_link(reports[fact["document_id"]], fact.get("page")),
            ) for metric, fact in period["facts"].items()},
            working_capital=period["working_capital"], current_ratio=period["current_ratio"],
            later_comparatives=[UkComparative(
                metric=item["metric"], amount_gbp_millions=item["amount"], reason=item["reason"],
                eligible_on=item["eligible_on"], citation=source_link(reports[item["document_id"]], item.get("page")),
            ) for item in period["later_comparatives"]],
        ))
    # Alphabetical. Operating cash flows are not comparable enough to rank.
    return sorted(result, key=lambda issuer: issuer.name)


@router.get("/datasets", response_model=UkCatalog)
def uk_datasets():
    snapshots, active = snapshot_inputs()
    return UkCatalog(active_version=active, versions=[version_record(candidate, name, active)
                                                     for name, candidate in snapshots.items()])


@router.get("/liquidity", response_model=UkLiquidity)
def uk_liquidity(
    request: Request,
    dataset_version: Annotated[str | None, Query(pattern=VERSION_PATTERN)] = None,
    period_end: Annotated[str | None, Query(pattern=DATE_PATTERN)] = None,
    filed_by: Annotated[str | None, Query(pattern=DATE_PATTERN)] = None,
    expected_snapshot_id: Annotated[str | None, Query(pattern=r"^[a-f0-9]{64}$")] = None,
):
    candidate, version = select_version(request, dataset_version, expected_snapshot_id,
                                        ("dataset_version", "period_end", "filed_by", "expected_snapshot_id"))
    period = version.periods[0] if period_end is None else next(
        (item for item in version.periods if item.period_end.isoformat() == period_end), None)
    if period is None:
        raise HTTPException(422, "The reporting year is unavailable in this UK dataset")
    cutoff = selection_cutoff(filed_by, period.period_end, period.reviewed_through)
    return UkLiquidity(dataset_version=version.version, snapshot_id=version.snapshot_id, period=period,
                       filed_by=cutoff, accounting_basis=candidate["accounting_basis"],
                       issuers=uk_issuers(candidate, period.period_end.isoformat(), cutoff))

def history_point(period, selected, cutoff, documents, metric):
    common = {"period_start": period.period_start, "period_end": period.period_end}
    if period.period_end > cutoff:
        return UkHistoryPoint(**common, value=None, status="period_not_ended", citations=[], notes=[])
    if selected is None or selected["status"] == "withdrawn":
        status = "withdrawn" if selected else "not_filed_by_cutoff"
        return UkHistoryPoint(**common, value=None, status=status, citations=[], notes=[])
    facts = selected["facts"]
    keys = ("current_assets", "current_liabilities") if metric in {"working_capital", "current_ratio"} else (metric,)
    sources = [facts[key] for key in keys if key in facts]
    if len(sources) != len(keys):
        return UkHistoryPoint(**common, value=None, status="missing_input", citations=[], notes=[])
    reports = [documents[fact["document_id"]] for fact in sources]
    citations = list(dict.fromkeys(source_link(document, fact.get("page"))
                                   for document, fact in zip(reports, sources, strict=True)))
    eligible = max(document["eligible_on"] for document in reports)
    notes = list(dict.fromkeys(note for document in reports for note in document.get("notes", [])))
    value = selected[metric] if metric in {"working_capital", "current_ratio"} else facts[metric]["amount"]
    basis = [document.get("interest_paid_in") for document in reports] if metric == "operating_cash_flow" else []
    # Join only points whose reviewed statement scope agrees.
    scope = "|".join([str(treatment) for treatment in basis] + notes) or "consolidated"
    return UkHistoryPoint(**common, value=value,
                          status="available" if value is not None else "nonpositive_denominator",
                          eligible_on=eligible, citations=citations, scope_key=scope, notes=notes)


@router.get("/history", response_model=UkHistory)
def uk_history(
    request: Request,
    ticker: Annotated[str, Query(pattern=r"^[A-Z]{2,5}$")],
    dataset_version: Annotated[str | None, Query(pattern=VERSION_PATTERN)] = None,
    filed_by: Annotated[str | None, Query(pattern=DATE_PATTERN)] = None,
    expected_snapshot_id: Annotated[str | None, Query(pattern=r"^[a-f0-9]{64}$")] = None,
):
    candidate, version = select_version(request, dataset_version, expected_snapshot_id,
                                        ("ticker", "dataset_version", "filed_by", "expected_snapshot_id"))
    identity = next(((lei, issuer) for lei, issuer in candidate["issuers"].items() if issuer["ticker"] == ticker), None)
    if identity is None:
        raise HTTPException(404, "Unknown UK company")
    lei, issuer = identity
    ordered = list(reversed(version.periods))
    cutoff = selection_cutoff(filed_by, ordered[0].period_end, ordered[-1].reviewed_through)
    periods = replay(candidate, cutoff).get(lei, {})
    documents = {report["document_id"]: report for report in candidate["reports"]}
    return UkHistory(
        dataset_version=version.version, snapshot_id=version.snapshot_id, filed_by=cutoff, ticker=ticker,
        name=issuer["name"], metrics=[
            UkHistorySeries(metric=metric, unit="x" if metric == "current_ratio" else "GBP_millions",
                            points=[history_point(period, periods.get(period.period_end.isoformat()), cutoff,
                                                  documents, metric) for period in ordered])
            for metric in get_args(HistoryMetric)
        ],
    )
