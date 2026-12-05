"""Assemble a brief from a fixed plan of approved research tool calls."""

from datetime import date
from decimal import Decimal, localcontext
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from apps.api.research_tools import CIK, MetricArguments, MetricName
from apps.api.funding_scenario import CALCULATION_PRECISION


class BriefArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    companies: list[CIK] = Field(min_length=2, max_length=3)
    metric: MetricName
    duration: Literal["quarter", "annual", "ttm"] = "quarter"
    fiscal_year: int | None = Field(default=None, ge=1900, le=9999, strict=True)
    quarter: int | None = Field(default=None, ge=1, le=4, strict=True)
    compare_to: date | None = None
    use_model: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def validate_scope(self):
        if len(set(self.companies)) != len(self.companies):
            raise ValueError("Choose distinct companies")
        self.metric_request(self.companies[0])
        return self

    def metric_request(self, cik):
        return MetricArguments(cik=cik, metric=self.metric, duration=self.duration,
                               fiscal_year=self.fiscal_year, quarter=self.quarter)


def run_issuer_tool(execute, name, args, cutoff):
    try:
        return execute(name, args, cutoff)
    except HTTPException as error:
        if error.status_code == 404:
            return None
        raise


def compare_results(before, after):
    if not before or not after or not before["metric"] or not after["metric"]:
        return "period_unavailable", None, []
    old, new = before["metric"], after["metric"]
    if old["value"] is None or new["value"] is None or old["status"] != "available" or new["status"] != "available":
        return "metric_unavailable", None, []
    scope_fields = ("unit", "period_start", "period_end", "reporting_basis", "scope_key")
    if before["period"] != after["period"] or any(old[key] != new[key] for key in scope_fields):
        return "incompatible", None, []
    if (before["sources_truncated"] or after["sources_truncated"] or not before["sources"] or not after["sources"]
            or {fact["fact_id"] for fact in before["sources"]} != set(old["fact_ids"])
            or {fact["fact_id"] for fact in after["sources"]} != set(new["fact_ids"])):
        return "incomplete_evidence", None, []
    with localcontext() as context:
        context.prec = CALCULATION_PRECISION
        delta = new["value"] - old["value"]
    if not delta:
        return "unchanged", Decimal(0), []
    new_accessions = set(new["source_accessions"]) - set(old["source_accessions"])
    return "changed", delta, [fact for fact in after["sources"] if fact["accession"] in new_accessions]


def assemble_brief(inputs, cutoff, execute):
    rows = []
    for cik in inputs.companies:
        requested = inputs.metric_request(cik)
        after = run_issuer_tool(execute, "get_metric", requested.model_dump(), cutoff)
        baseline = None
        state = "not_requested"
        delta, new_sources = None, []
        filings = []
        if after:
            filing_result = execute("search_filings", {"cik": cik, "limit": 3}, cutoff)
            filings = filing_result["filings"]
        if inputs.compare_to:
            if after and after["period"]:
                period = after["period"]
                prior = requested.model_copy(update={"fiscal_year": period["fiscal_year"], "quarter": period["quarter"]})
                baseline = run_issuer_tool(execute, "get_metric", prior.model_dump(), inputs.compare_to)
            state, delta, new_sources = compare_results(baseline, after)
        rows.append({"cik": cik, "current": after, "baseline": baseline, "change_status": state,
                     "delta": delta, "new_sources": new_sources, "recent_filings": filings})
    return rows


def highlights_for(rows):
    highlights = []
    for row in rows:
        current = row["current"]
        if not current:
            continue
        metric = current["metric"]
        if metric and metric["value"] is not None and current["sources"]:
            highlights.append({"id": row["cik"] + "-value", "kind": "value", "cik": row["cik"]})
        if row["change_status"] == "changed":
            highlights.append({"id": row["cik"] + "-change", "kind": "change", "cik": row["cik"]})
    return highlights
