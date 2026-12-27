"""Read-only Japan dataset catalog and Tokyo filing replay."""

import hashlib
import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal, get_args

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from pipelines.ingest_japan import MOF_RATES, filing_order, liquidity_metrics, read_candidate, replay, replay_filings
from pipelines.publish_dataset import ROOT, digest
from pipelines.qualify_japan_roster import read_roster

BASELINE = ROOT / "apps/web/app/international/japan/japan-v0001.json"
BASELINE_ID = "3a222ceb2df0016699d4849e157f54bd268e8eef392fcb41cae31c23ae3d9b6e"
CANDIDATE_ID = "8ff4b00f10aea601aa27217ba7a72f3112ac86f8fd6ce574a6e58bc217635b7a"
BASE_VERSION = "jp-v0001"
NEXT_VERSION = "jp-v0002"
ROSTER_VERSION = "jp-v0003"
ROSTER = ROOT / "apps/api/data/japan/roster-preview.json"
ROSTER_ID = "748e137e73996bb3d1f6cecce6bdfb426af8cb6d17643cfeeca2abb951f3a054"
DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
VERSION_PATTERN = r"^jp-v[0-9]{4}$"
FACT_KEYS = {
    "cash": "cash", "currentAssets": "current_assets",
    "currentLiabilities": "current_liabilities", "operatingCashFlow": "operating_cash_flow",
}


class JapanPeriod(BaseModel):
    period_start: date
    period_end: date
    reviewed_through: date


class JapanVersion(BaseModel):
    version: str
    snapshot_id: str
    status: Literal["active", "archived", "candidate"]
    periods: list[JapanPeriod]


class JapanCatalog(BaseModel):
    active_version: str
    versions: list[JapanVersion]


class JapanFiling(BaseModel):
    document_id: str | None
    document_type: Literal["annual", "amendment"]
    filed_on: date
    eligible_on: date
    evidence_url: str
    amendment_scope: str | None = None


class JapanFact(BaseModel):
    amount_jpy_millions: int
    citation: str


class JapanIssuer(BaseModel):
    name: str
    ticker: str
    filings: list[JapanFiling]
    facts: dict[str, JapanFact]
    working_capital: int | None
    current_ratio: str | None
    scope_note: str | None = None


class JapanBenchmark(BaseModel):
    observed_on: date
    eligible_on: date
    yields_percent: dict[str, str] | None
    source_url: str
    method_url: str


class JapanLiquidity(BaseModel):
    dataset_version: str
    snapshot_id: str
    period: JapanPeriod
    filed_by: date
    cutoff_timezone: Literal["Asia/Tokyo"] = "Asia/Tokyo"
    currency: Literal["JPY"] = "JPY"
    amount_scale: Literal[1000000] = 1000000
    accounting_basis: Literal["IFRS"] = "IFRS"
    scope: Literal["consolidated"] = "consolidated"
    issuers: list[JapanIssuer]
    benchmark: JapanBenchmark


JapanMetric = Literal["operating_cash_flow", "cash", "current_assets", "current_liabilities",
                      "working_capital", "current_ratio"]


class JapanHistoryPoint(BaseModel):
    period_start: date | None
    period_end: date
    value: str | None
    status: Literal["available", "period_not_ended", "not_filed_by_cutoff", "no_reviewed_filing",
                    "missing_compatible_operands", "nonpositive_denominator"]
    # Filings for this year were reviewed up to this day. It can be earlier than the selected cutoff.
    evidence_through: date | None
    covers_cutoff: bool
    citations: list[str]


class JapanMetricHistory(BaseModel):
    metric: JapanMetric
    unit: Literal["JPY_millions", "x"]
    points: list[JapanHistoryPoint]


class JapanIssuerHistory(BaseModel):
    name: str
    ticker: str
    metrics: list[JapanMetricHistory]


class JapanHistory(BaseModel):
    dataset_version: str
    snapshot_id: str
    filed_by: date
    cutoff_timezone: Literal["Asia/Tokyo"] = "Asia/Tokyo"
    currency: Literal["JPY"] = "JPY"
    amount_scale: Literal[1000000] = 1000000
    accounting_basis: Literal["IFRS"] = "IFRS"
    scope: Literal["consolidated"] = "consolidated"
    issuers: list[JapanIssuerHistory]


def require_enabled():
    if os.environ.get("FILING_JAPAN_DATASETS") != "1":
        raise HTTPException(404, "Japan datasets are unavailable")


router = APIRouter(prefix="/api/v1/japan", dependencies=[Depends(require_enabled)])


def baseline_snapshot():
    try:
        payload = BASELINE.read_bytes()
        if hashlib.sha256(payload).hexdigest() != BASELINE_ID:
            raise ValueError("Unexpected baseline identity")
        return json.loads(payload)
    except (OSError, ValueError) as error:
        raise HTTPException(503, "The original Japan snapshot could not be read") from error


def reviewed_candidate():
    configured = os.environ.get("FILING_JAPAN_CANDIDATE")
    if not configured:
        return None
    try:
        candidate = read_candidate(Path(configured))
        if candidate["candidate_id"] != CANDIDATE_ID:
            raise ValueError("Unexpected candidate identity")
        return candidate
    except (OSError, ValueError, KeyError) as error:
        raise HTTPException(503, "The reviewed Japan candidate could not be verified") from error


def japan_catalog(baseline, candidate, roster, active):
    base_period = JapanPeriod(period_start=baseline["periodStart"], period_end=baseline["periodEnd"],
                              reviewed_through=baseline["coverageEnd"])
    versions = [
        JapanVersion(version=BASE_VERSION, snapshot_id=BASELINE_ID, periods=[base_period],
                     status="active" if active == BASE_VERSION else "archived"),
    ]
    if candidate is not None:
        backfill = JapanPeriod(period_start=candidate["period_start"], period_end=candidate["period_end"],
                               reviewed_through=candidate["reviewed_through"])
        identity = digest({"baseline_id": BASELINE_ID, "candidate_id": candidate["candidate_id"]})
        versions.append(JapanVersion(version=NEXT_VERSION, snapshot_id=identity, periods=[base_period, backfill],
                                     status="active" if active == NEXT_VERSION else
                                     "archived" if active == ROSTER_VERSION else "candidate"))
        if roster is not None:
            parent_periods = [base_period, backfill]
            if set(roster) != {period.period_end.isoformat() for period in parent_periods} or any(
                JapanPeriod.model_validate(roster[period.period_end.isoformat()]) != period for period in parent_periods
            ):
                raise HTTPException(503, "The Japan roster review windows do not match the parent dataset")
            successor_id = digest({"parent_id": identity, "roster_id": ROSTER_ID})
            versions.append(JapanVersion(version=ROSTER_VERSION, snapshot_id=successor_id, periods=parent_periods,
                                         status="active" if active == ROSTER_VERSION else "candidate"))
    if active not in {record.version for record in versions}:
        raise HTTPException(503, "The active Japan dataset is unavailable")
    return JapanCatalog(active_version=active, versions=versions)


def snapshot_inputs():
    baseline = baseline_snapshot()
    active = os.environ.get("FILING_JAPAN_ACTIVE_VERSION", BASE_VERSION)
    try:
        candidate = reviewed_candidate()
        candidate_unavailable = False
    except HTTPException:
        if active != BASE_VERSION:
            raise
        candidate = None
        candidate_unavailable = True
    roster = None
    if os.environ.get("FILING_JAPAN_ROSTER_PREVIEW") == "1":
        try:
            if candidate is None:
                raise ValueError("The reviewed parent dataset is unavailable")
            roster = read_roster(ROSTER, ROSTER_ID)
        except (OSError, ValueError, KeyError) as error:
            raise HTTPException(503, "The Japan roster preview could not be verified") from error
    return baseline, candidate, japan_catalog(baseline, candidate, roster, active), candidate_unavailable, roster


def source_page(url, page):
    return f"{url}#page={page}"


def original_issuers(baseline, cutoff):
    result = []
    for issuer in baseline["issuers"]:
        original = issuer["filing"]
        eligible = original["filedOn"] <= cutoff.isoformat()
        filings = []
        facts = {}
        if eligible:
            filings.append(JapanFiling(document_id=None, document_type="annual", filed_on=original["filedOn"],
                                       eligible_on=original["filedOn"],
                                       evidence_url=source_page(original["url"], original["coverPage"])))
            facts = {FACT_KEYS[key]: {"amount_jpy_millions": fact["amount"],
                                      "citation": source_page(original["url"], fact["page"])}
                     for key, fact in issuer["facts"].items()}
        result.append(JapanIssuer(name=issuer["name"], ticker=issuer["ticker"], filings=filings, facts=facts,
                                  scope_note=issuer.get("scopeNote") if eligible else None,
                                  **liquidity_metrics(facts)))
    return result


def replayed_issuers(issuers):
    result = []
    for issuer in issuers.values():
        filings = [
            JapanFiling(document_id=filing["document_id"],
                        document_type="annual" if filing["document_type"] == "120" else "amendment",
                        filed_on=filing["filed_at"][:10], eligible_on=filing["eligible_on"],
                        evidence_url=source_page(filing["source"]["url"],
                                                 filing.get("cover_page", 1 if filing["document_type"] == "120" else 2)),
                        amendment_scope=filing.get("amendment_scope"))
            for filing in issuer["filings"]
        ]
        result.append(JapanIssuer(name=issuer["name"], ticker=issuer["ticker"], filings=filings, facts=issuer["facts"],
                                  working_capital=issuer["working_capital"], current_ratio=issuer["current_ratio"],
                                  scope_note=issuer.get("scope_note") if filings else None))
    return sorted(result, key=lambda issuer: issuer.ticker)


def benchmark_at(observed_on, eligible_on, yields_percent, cutoff):
    return JapanBenchmark(observed_on=observed_on, eligible_on=eligible_on,
                          yields_percent=yields_percent if eligible_on <= cutoff.isoformat() else None,
                          source_url=f"{MOF_RATES}/index.htm", method_url=f"{MOF_RATES}/qa.htm")


def select_version(request, dataset_version, expected_snapshot_id):
    for name in ("dataset_version", "period_end", "filed_by", "expected_snapshot_id"):
        if len(request.query_params.getlist(name)) > 1:
            raise HTTPException(422, "Choose one value for each Japan filter")
    baseline, candidate, catalog, candidate_unavailable, roster = snapshot_inputs()
    selected = dataset_version or catalog.active_version
    if selected == NEXT_VERSION and candidate_unavailable:
        raise HTTPException(503, "The reviewed Japan candidate could not be verified")
    version = next((entry for entry in catalog.versions if entry.version == selected), None)
    if version is None:
        raise HTTPException(404, "Japan dataset version unavailable")
    if expected_snapshot_id is not None and version.snapshot_id != expected_snapshot_id:
        raise HTTPException(409, "The selected Japan snapshot changed. Reload the page.")
    return baseline, candidate, version, roster if selected == ROSTER_VERSION else None


def tokyo_day(value, default):
    try:
        return date.fromisoformat(value) if value is not None else default
    except ValueError as error:
        raise HTTPException(422, "Choose a valid Tokyo cutoff") from error


def period_issuers(baseline, candidate, period, cutoff, roster):
    end = period.period_end.isoformat()
    if end == baseline["periodEnd"]:
        original = original_issuers(baseline, cutoff)
    else:
        original = replayed_issuers(replay(candidate, cutoff)["issuers"])
    if roster is None:
        return original
    filings = roster[end]["filings"]
    issuers = {filing["issuer_id"]: {key: filing[key] for key in ("name", "ticker", "scope_note")}
               for filing in filings if filing["document_type"] == "120"}
    ordered = sorted(filings, key=filing_order)
    return original + replayed_issuers(replay_filings(issuers, ordered, cutoff))


def history_value(metric, facts):
    """Return an exact value, its status, and its sources from one year's reported facts."""
    if metric in facts:
        return str(facts[metric].amount_jpy_millions), "available", [facts[metric].citation]
    inputs = [facts.get(key) for key in ("current_assets", "current_liabilities")]
    if metric not in ("working_capital", "current_ratio") or None in inputs:
        return None, "missing_compatible_operands", []
    assets, liabilities = (fact.amount_jpy_millions for fact in inputs)
    citations = list(dict.fromkeys(fact.citation for fact in inputs))
    if metric == "working_capital":
        return str(assets - liabilities), "available", citations
    if liabilities <= 0:
        return None, "nonpositive_denominator", citations
    return format(Decimal(assets) / liabilities, "f"), "available", citations


@router.get("/datasets", response_model=JapanCatalog)
def japan_datasets():
    return snapshot_inputs()[2]


@router.get("/liquidity", response_model=JapanLiquidity)
def japan_liquidity(
    request: Request,
    dataset_version: Annotated[str | None, Query(pattern=VERSION_PATTERN)] = None,
    period_end: Annotated[str | None, Query(pattern=DATE_PATTERN)] = None,
    filed_by: Annotated[str | None, Query(pattern=DATE_PATTERN)] = None,
    expected_snapshot_id: Annotated[str | None, Query(pattern=r"^[a-f0-9]{64}$")] = None,
):
    baseline, candidate, version, roster = select_version(request, dataset_version, expected_snapshot_id)
    period = version.periods[0] if period_end is None else next(
        (item for item in version.periods if item.period_end.isoformat() == period_end), None)
    if period is None:
        raise HTTPException(422, "The reporting year is unavailable in this Japan dataset")
    cutoff = tokyo_day(filed_by, period.reviewed_through)
    if not period.period_end <= cutoff <= period.reviewed_through:
        raise HTTPException(422, "The Tokyo cutoff is outside this reporting year's reviewed window")

    if period.period_end.isoformat() == baseline["periodEnd"]:
        original = baseline["benchmark"]
        benchmark = benchmark_at(original["observedOn"], original["availableOn"], original["yieldsPct"], cutoff)
    else:
        rates = candidate["benchmark"]
        benchmark = benchmark_at(rates["observed_on"], rates["eligible_on"], rates["yields_percent"], cutoff)
    issuers = period_issuers(baseline, candidate, period, cutoff, roster)
    return JapanLiquidity(dataset_version=version.version, snapshot_id=version.snapshot_id, period=period,
                          filed_by=cutoff, issuers=issuers, benchmark=benchmark)


@router.get("/history", response_model=JapanHistory)
def japan_history(
    request: Request,
    dataset_version: Annotated[str | None, Query(pattern=VERSION_PATTERN)] = None,
    filed_by: Annotated[str | None, Query(pattern=DATE_PATTERN)] = None,
    expected_snapshot_id: Annotated[str | None, Query(pattern=r"^[a-f0-9]{64}$")] = None,
):
    """Apply one Tokyo cutoff to every reviewed year and say where a year's evidence stops before it."""
    baseline, candidate, version, roster = select_version(request, dataset_version, expected_snapshot_id)
    periods = sorted(version.periods, key=lambda period: period.period_end)
    latest = max(period.reviewed_through for period in periods)
    cutoff = tokyo_day(filed_by, latest)
    if not periods[0].period_end <= cutoff <= latest:
        raise HTTPException(422, "The Tokyo cutoff is outside this dataset's reviewed dates")

    issuers = {}
    for period in periods:
        ended = period.period_end <= cutoff
        through = min(cutoff, period.reviewed_through) if ended else None
        # An issuer's name is needed even for a year that has not ended, so read that year's first day.
        for issuer in period_issuers(baseline, candidate, period, through or period.period_end, roster):
            entry = issuers.setdefault(issuer.ticker, JapanIssuerHistory(
                name=issuer.name, ticker=issuer.ticker,
                metrics=[JapanMetricHistory(metric=metric, unit="x" if metric == "current_ratio" else "JPY_millions", points=[])
                         for metric in get_args(JapanMetric)]))
            for history in entry.metrics:
                if not ended:
                    value, status, citations = None, "period_not_ended", []
                elif not issuer.filings:
                    value, citations = None, []
                    status = "not_filed_by_cutoff" if through == cutoff else "no_reviewed_filing"
                else:
                    value, status, citations = history_value(history.metric, issuer.facts)
                history.points.append(JapanHistoryPoint(
                    period_start=period.period_start if history.metric == "operating_cash_flow" else None,
                    period_end=period.period_end, value=value, status=status, evidence_through=through,
                    covers_cutoff=through == cutoff, citations=citations))
    return JapanHistory(dataset_version=version.version, snapshot_id=version.snapshot_id, filed_by=cutoff,
                        issuers=sorted(issuers.values(), key=lambda issuer: issuer.ticker))
