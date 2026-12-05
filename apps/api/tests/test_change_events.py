"""The alerts feed exposes published evidence and genuinely comparable revisions."""

from datetime import date
from decimal import Decimal
from unittest import TestCase

from apps.api.change_events import filing_events, verified_metric_events


class ChangeEventsTest(TestCase):
    def test_filing_events_exclude_existing_accessions_and_new_issuer_backfill(self):
        prior = {"old": {"cik": "existing", "accession": "old"}}
        current = {
            **prior,
            "new": {"cik": "existing", "accession": "new"},
            "backfill": {"cik": "new-issuer", "accession": "backfill"},
        }
        events = filing_events(prior, current, {"existing"}, {"existing": "EX", "new-issuer": "NEW"})
        self.assertEqual(events, [{"kind": "filing", "key": "filing:new", "ticker": "EX",
                                   "cik": "existing", "accession": "new"}])

    def test_metric_alert_requires_same_period_and_basis_with_new_verified_evidence(self):
        def row(value, accession, **overrides):
            period = {"period_end": date(2026, 9, 30), "fiscal_year": 2026, "quarter": 3}
            return {"company": {"cik": "0000091142", "ticker": "AOS"}, "period": period, "metrics": [{
                "metric": "free_cash_flow", "value": Decimal(value), "unit": "USD",
                "period_start": date(2026, 7, 1), "period_end": period["period_end"],
                "status": "available", "reporting_basis": "consolidated", "scope_key": "verified",
                "source_accessions": [accession], **overrides,
            }]}

        prior = [row("250", "old")]
        current = [row("275", "new")]
        [event] = verified_metric_events(prior, current, {"new"}, "v0007")
        self.assertEqual((event["before"], event["after"], event["source_accessions"]),
                         (Decimal("250"), Decimal("275"), ["new"]))
        self.assertEqual(event["key"], "metric:0000091142:2026-09-30:free_cash_flow:v0007")
        for different in (
            row("275", "old"),
            row("250", "new"),
            row("275", "new", scope_key="different"),
            row("275", "new", reporting_basis="continuing_operations"),
            row("275", "new", status="missing_compatible_inputs"),
            row("275", "new", period_start=date(2026, 7, 2)),
        ):
            with self.subTest(metric=different["metrics"][0]):
                self.assertEqual(verified_metric_events(prior, [different], {"new"}, "v0007"), [])
        current[0]["period"] = {"period_end": date(2026, 12, 31), "fiscal_year": 2026, "quarter": 4}
        self.assertEqual(verified_metric_events(prior, current, {"new"}, "v0007"), [])
