"""Bounded history for one published metric. Values come from the same SQL functions as the period view.

This stays outside company_data.py, whose digest is part of the reviewed peer methodology.
"""

from typing import Literal

from fastapi import HTTPException

from apps.api import company_data as company
from apps.api.dataset_access import reader

MAX_PERIODS = 9
HistoryMetric = Literal[
    "operating_cash_flow", "cash_capex", "free_cash_flow", "fcf_margin", "cash_conversion",
    "working_capital", "current_ratio", "cash_ratio",
    "borrowing_debt", "net_borrowing_debt", "debt_to_assets", "cash_to_debt",
]
UNITS = {
    **dict.fromkeys(company.FLOW_METRICS, "USD"), **company.RATIO_UNITS,
    "working_capital": "USD", "current_ratio": "x", "cash_ratio": "x",
    "borrowing_debt": "USD", "net_borrowing_debt": "USD", "debt_to_assets": "x", "cash_to_debt": "x",
}
LIQUIDITY = ("working_capital", "current_ratio", "cash_ratio")
FLOW_SQL = """
SELECT selected.position, result.{starts} AS period_start, result.{metric} AS value,
       result.status, result.fact_ids, result.source_accessions
FROM unnest(%(years)s::integer[], %(quarters)s::integer[], %(bases)s::text[], %(scopes)s::text[])
     WITH ORDINALITY AS selected(fiscal_year, quarter, basis, scope, position)
CROSS JOIN LATERAL analytics.{function}(
    %(cik)s, selected.fiscal_year, {quarter} selected.basis, selected.scope, %(cutoff)s::date
) AS result
"""
RATIO_SQL = """
SELECT selected.position, result.period_start, result.value, result.numerator, result.denominator,
       result.status, result.fact_ids, result.source_accessions
FROM unnest(%(years)s::integer[], %(quarters)s::integer[], %(bases)s::text[], %(scopes)s::text[])
     WITH ORDINALITY AS selected(fiscal_year, quarter, basis, scope, position)
CROSS JOIN LATERAL analytics.historical_cash_flow_ratios(
    %(cik)s, selected.fiscal_year, selected.quarter, selected.basis, selected.scope, %(duration)s, %(cutoff)s::date
) AS result
WHERE result.metric = %(metric)s
"""
LIQUIDITY_SQL = """
SELECT selected.position, result.value, result.status, result.fact_ids, result.source_accessions
FROM unnest(%(ends)s::date[]) WITH ORDINALITY AS selected(period_end, position)
CROSS JOIN LATERAL analytics.pilot_balance_sheet(
    %(cik)s, selected.period_end, 'historical_balance_sheet', %(cutoff)s::date
) AS result
WHERE result.metric = %(metric)s
"""
BORROWING_SQL = """
SELECT selected.position, result.value, result.status, result.debt_basis, result.fact_ids, result.source_accessions
FROM unnest(%(ends)s::date[]) WITH ORDINALITY AS selected(period_end, position)
CROSS JOIN LATERAL analytics.historical_borrowing_metrics(
    %(cik)s, selected.period_end, %(cutoff)s::date
) AS result
WHERE result.metric = %(metric)s
"""


def history_sql(metric, duration):
    if metric in company.FLOW_METRICS:
        function, starts, _ = company.FLOW_FN[duration]
        quarter = "" if duration == "annual" else "selected.quarter,"
        return FLOW_SQL.format(metric=metric, function=function, starts=starts, quarter=quarter)
    if metric in company.RATIO_UNITS:
        return RATIO_SQL
    return LIQUIDITY_SQL if metric in LIQUIDITY else BORROWING_SQL


def metric_points(connection, dataset, cik, periods, duration, cutoff, metric):
    """Return one point per period, oldest first. A withheld value stays null with its status."""
    covers_period = metric in company.FLOW_METRICS or metric in company.RATIO_UNITS
    if covers_period:
        scopes = [company.flow_scope(connection, cik, period, cutoff) for period in periods]
    else:
        scopes = [("consolidated", "historical_balance_sheet")] * len(periods)
    points = [{
        "metric": metric, "unit": UNITS[metric], "fiscal_year": period["fiscal_year"], "quarter": period["quarter"],
        "period_end": period["period_end"], "reporting_basis": basis, "scope_key": scope,
    } for period, (basis, scope) in zip(periods, scopes)]
    if covers_period and duration == "annual" and not dataset.annual_and_revisions:
        return [{
            **point, "period_start": period["period_start"], "value": None, "status": "unsupported_by_snapshot",
            "fact_ids": [], "source_accessions": [],
        } for point, period in zip(points, periods)]
    rows = connection.execute(history_sql(metric, duration), {
        "cik": cik, "cutoff": cutoff, "duration": duration, "metric": metric,
        "years": [period["fiscal_year"] for period in periods],
        "quarters": [period["quarter"] for period in periods],
        "ends": [period["period_end"] for period in periods],
        "bases": [basis for basis, _ in scopes], "scopes": [scope for _, scope in scopes],
    }).fetchall()
    results = {row.pop("position"): row for row in map(dict, rows)}
    if len(rows) != len(periods) or len(results) != len(periods):
        raise ValueError("Metric history does not match the selected periods")
    return [{"period_start": None, **point, **results[position]} for position, point in enumerate(points, start=1)]


def metric_history(dataset, cik, duration, cutoff, fiscal_year, quarter, metric):
    with reader(dataset) as connection:
        # Compiling the trailing-ratio plan can take seconds, while running it takes milliseconds.
        connection.execute("SET LOCAL jit = off")
        company.require_company(connection, cik, cutoff)
        periods = company.period_rows(connection, cik, duration, cutoff)
        position = next((index for index, period in enumerate(periods)
                         if period["fiscal_year"] == fiscal_year and period["quarter"] == quarter), None)
        if position is None:
            raise HTTPException(404, "Fiscal period unavailable for the selected company and cutoff")
        selected = periods[position:position + MAX_PERIODS][::-1]
        points = metric_points(connection, dataset, cik, selected, duration, cutoff, metric)
        return {"metric": metric, "unit": UNITS[metric], "points": points,
                "sources": company.sources_for(connection, points, [])}
