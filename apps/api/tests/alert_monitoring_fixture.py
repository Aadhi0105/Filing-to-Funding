"""Synthetic reviewed snapshots used to rehearse Phase 14 inbox delivery."""

from datetime import date
from decimal import Decimal

AOS = "0000091142"
DOV = "0000029905"
ITW = "0000049826"
NEW = "0001524472"
TICKERS = {AOS: "AOS", DOV: "DOV", ITW: "ITW", NEW: "XYL"}
BASELINE = "v0107"

# Qualifying filing groups. The last two transitions rehearse a missed handoff.
FILINGS = {
    107: (AOS, DOV, ITW),
    108: (AOS, DOV, ITW, NEW),
    109: (AOS,),
    110: (),
    111: (AOS, DOV),
    112: (AOS,),
    113: (AOS,),
    114: (AOS, DOV),
    115: (AOS, ITW),
}

# Expected inbox rows are specified independently of the feed implementation.
# A follows AOS and accepts both alert types. B follows DOV and accepts filings.
EXPECTED = {
    108: ((AOS, "filing"), (AOS, "free_cash_flow"), (DOV, "filing")),
    109: ((AOS, "filing"), (AOS, "free_cash_flow")),
    110: (),
    111: ((AOS, "filing"), (DOV, "filing")),
    112: ((AOS, "filing"), (AOS, "working_capital")),
    113: ((AOS, "filing"),),
    114: ((AOS, "filing"), (AOS, "free_cash_flow"), (DOV, "filing")),
    115: ((AOS, "filing"), (AOS, "free_cash_flow")),
}


def accession(cik, release):
    return f"{cik}-26-{994000 + release}"


def ticker(cik):
    return f"{TICKERS[cik]} (synthetic)"


def filings_at(release):
    roster = (AOS, DOV, ITW) if release == 107 else (AOS, DOV, ITW, NEW)
    filings = {}
    for number in range(107, release + 1):
        for cik in FILINGS[number]:
            key = accession(cik, number)
            filings[key] = {"cik": cik, "accession": key, "form_type": "10-Q", "filed_on": date(2026, 11, 18),
                            "filing_url": "https://example.test/phase-14-4"}
    return {cik: ticker(cik) for cik in roster}, filings


def overview_at(release):
    quarter = 2 if release < 113 else 3
    first = date(2026, 4 if quarter == 2 else 7, 1)
    last = date(2026, 6 if quarter == 2 else 9, 30)
    period = {"fiscal_year": 2026, "quarter": quarter, "period_end": last}

    def metric(cik, name, value, **fields):
        source = max(number for number in range(107, release + 1) if cik in FILINGS[number])
        return {"metric": name, "value": Decimal(value), "unit": "ratio" if name == "current_ratio" else "USD",
                "period_start": first, "period_end": last, "status": "available", "reporting_basis": "consolidated",
                "scope_key": "verified", "source_accessions": [accession(cik, source)], **fields}

    cash = {107: "100", 108: "120", 109: "100", 110: "105", 111: "900",
            112: "105", 113: "100", 114: "150", 115: "100"}[release]
    basis = "continuing_operations" if release == 111 else "consolidated"
    ratio = "1.5" if release == 107 else ("9.0" if release == 111 else "1.7")
    ratio_scope = "verified" if release == 107 else "changed_scope"
    return [
        {"company": {"cik": AOS, "ticker": ticker(AOS)}, "period": period, "metrics": [
            metric(AOS, "free_cash_flow", cash, reporting_basis=basis),
            metric(AOS, "current_ratio", ratio, scope_key=ratio_scope, unit="percent" if release == 111 else "ratio"),
            metric(AOS, "working_capital", "400" if release < 112 else "430"),
        ]},
        {"company": {"cik": DOV, "ticker": ticker(DOV)}, "period": period, "metrics": [
            metric(DOV, "free_cash_flow", "80" if release == 107 else ("95" if release >= 114 else "90")),
        ]},
    ]


def expected_rows(release):
    """Return issuer, event key, triggering SEC accession and target release."""
    version = f"v{release:04d}"
    end = "2026-06-30" if release < 113 else "2026-09-30"
    return [
        (cik, f"filing:{accession(cik, release)}" if kind == "filing" else f"metric:{cik}:{end}:{kind}:{version}",
         accession(cik, release), version)
        for cik, kind in EXPECTED[release]
    ]
