"""Derive analyst alert candidates from two reviewed, published snapshots."""

from apps.api import company_data, research


def snapshot_filings(connection, cutoff):
    issuers = {row["cik"]: row["ticker"] for row in company_data.company_rows(connection, cutoff)}
    filings = connection.execute("""
        SELECT cik, accession, form_type, filed_on, filing_url
        FROM core.filings
        WHERE form_type IN ('10-K', '10-K/A', '10-Q', '10-Q/A')
          AND filed_on <= %(cutoff)s
          AND accepted_at < ((%(cutoff)s::date + 1)::timestamp AT TIME ZONE 'America/New_York')
        ORDER BY filed_on DESC, accession
    """, {"cutoff": cutoff}).fetchall()
    return issuers, {row["accession"]: row for row in filings if row["cik"] in issuers}


def filing_events(previous, current, followed, tickers):
    return [
        {"kind": "filing", "key": f"filing:{accession}", "ticker": tickers[row["cik"]], **row}
        for accession, row in current.items()
        if accession not in previous and row["cik"] in followed
    ]


def verified_metric_events(previous, current, novel_accessions, version):
    previous_by_cik = {row["company"]["cik"]: row for row in previous}
    events = []
    for row in current:
        issuer = row["company"]
        older = previous_by_cik.get(issuer["cik"])
        period = row["period"]
        if not older or not period or older["period"] != period:
            continue
        prior = {metric["metric"]: metric for metric in older["metrics"]}
        for metric in row["metrics"]:
            before = prior.get(metric["metric"])
            if not before or before["status"] != "available" or metric["status"] != "available":
                continue
            comparison_fields = ("unit", "period_start", "period_end", "reporting_basis", "scope_key")
            if any(before[field] != metric[field] for field in comparison_fields):
                continue
            if metric["reporting_basis"] != "consolidated" or metric["scope_key"] == "rok_sensia_transition_year":
                continue
            if before["value"] is None or metric["value"] is None or before["value"] == metric["value"]:
                continue
            evidence = sorted(set(metric["source_accessions"]) & novel_accessions)
            if not evidence:
                continue
            events.append({
                "kind": "metric",
                "key": f'metric:{issuer["cik"]}:{period["period_end"]}:{metric["metric"]}:{version}',
                "cik": issuer["cik"], "ticker": issuer["ticker"], "metric": metric["metric"],
                "period_end": period["period_end"], "unit": metric["unit"],
                "before": before["value"], "after": metric["value"], "source_accessions": evidence,
                "fiscal_year": period["fiscal_year"], "quarter": period["quarter"],
            })
    return events


def published_changes(previous, current, reader):
    with reader(previous) as connection:
        old_issuers, old_filings = snapshot_filings(connection, previous.filing_cutoff)
    with reader(current) as connection:
        new_issuers, new_filings = snapshot_filings(connection, current.filing_cutoff)
    rows = filing_events(old_filings, new_filings, old_issuers.keys() & new_issuers.keys(), new_issuers)
    if not rows:
        return rows
    with reader(previous) as connection:
        older_results = research.overview(connection, previous, previous.filing_cutoff)
    with reader(current) as connection:
        newer_results = research.overview(connection, current, current.filing_cutoff)
    return rows + verified_metric_events(
        older_results, newer_results, {row["accession"] for row in rows}, current.version,
    )
