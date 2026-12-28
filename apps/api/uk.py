"""Read-only UK dataset catalog and London registry-receipt replay."""

import os
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from pipelines.qualify_uk import CANDIDATE, CANDIDATE_ID, derived_metrics, read_candidate, replay

VERSION = "uk-v0001"
DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
VERSION_PATTERN = r"^uk-v[0-9]{4}$"
Metric = Literal["cash", "current_assets", "current_liabilities", "operating_cash_flow"]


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


def require_enabled():
    if os.environ.get("FILING_UK_DATASETS") != "1":
        raise HTTPException(404, "UK datasets are unavailable")


router = APIRouter(prefix="/api/v1/uk", dependencies=[Depends(require_enabled)])


def reviewed_candidate():
    try:
        return read_candidate(CANDIDATE, CANDIDATE_ID)
    except (OSError, ValueError, KeyError) as error:
        raise HTTPException(503, "The reviewed UK dataset could not be verified") from error


def uk_catalog(candidate):
    periods = {(report["period_end"], report["period_start"]) for report in candidate["reports"]}
    return UkCatalog(active_version=VERSION, versions=[UkVersion(
        version=VERSION, snapshot_id=candidate["candidate_id"], status="active",
        periods=[UkPeriod(period_start=start, period_end=end, reviewed_through=candidate["reviewed_through"])
                 for end, start in sorted(periods, reverse=True)])])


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
    return uk_catalog(reviewed_candidate())


@router.get("/liquidity", response_model=UkLiquidity)
def uk_liquidity(
    request: Request,
    dataset_version: Annotated[str | None, Query(pattern=VERSION_PATTERN)] = None,
    period_end: Annotated[str | None, Query(pattern=DATE_PATTERN)] = None,
    filed_by: Annotated[str | None, Query(pattern=DATE_PATTERN)] = None,
    expected_snapshot_id: Annotated[str | None, Query(pattern=r"^[a-f0-9]{64}$")] = None,
):
    for name in ("dataset_version", "period_end", "filed_by", "expected_snapshot_id"):
        if len(request.query_params.getlist(name)) > 1:
            raise HTTPException(422, "Choose one value for each UK filter")
    candidate = reviewed_candidate()
    version = uk_catalog(candidate).versions[0]
    if dataset_version not in (None, version.version):
        raise HTTPException(404, "UK dataset version unavailable")
    if expected_snapshot_id not in (None, version.snapshot_id):
        raise HTTPException(409, "The selected UK snapshot changed. Reload the page.")
    period = version.periods[0] if period_end is None else next(
        (item for item in version.periods if item.period_end.isoformat() == period_end), None)
    if period is None:
        raise HTTPException(422, "The reporting year is unavailable in this UK dataset")
    try:
        cutoff = date.fromisoformat(filed_by) if filed_by is not None else period.reviewed_through
    except ValueError as error:
        raise HTTPException(422, "Choose a valid London cutoff") from error
    if not period.period_end <= cutoff <= period.reviewed_through:
        raise HTTPException(422, "The London cutoff is outside this reporting year's reviewed window")
    return UkLiquidity(dataset_version=version.version, snapshot_id=version.snapshot_id, period=period,
                       filed_by=cutoff, accounting_basis=candidate["accounting_basis"],
                       issuers=uk_issuers(candidate, period.period_end.isoformat(), cutoff))
