import json
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from pipelines import hosted_source_check, refresh_dataset


class HostedSourceCheckTest(unittest.TestCase):
    def test_private_release_checks_all_ten_issuers(self):
        catalog = {"active_version": "v0006", "versions": [{
            "version": "v0006", "row_counts": {"issuers": 10},
            "sec_filing_cutoff": "2026-11-19", "treasury_window": ["2020-01-01", "2026-11-19"],
        }]}
        attempt = {"run_id": "private-run"}
        with (
            patch.object(hosted_source_check, "acquire", return_value=(catalog, attempt)) as acquire,
            patch.object(hosted_source_check, "finish") as finish,
            patch.object(hosted_source_check, "CloudArchive") as cloud,
            patch.object(refresh_dataset, "check_sec", return_value=([{}] * 10, 0)) as sec,
            patch.object(refresh_dataset, "check_treasury", return_value=([{}], date(2026, 12, 2))),
            patch.object(refresh_dataset, "emit"),
        ):
            hosted_source_check.check(catalog_schema="ftf_release_drill")
            acquire.assert_called_once_with(False, "ftf_release_drill")
            self.assertEqual(len(sec.call_args.kwargs["issuers"]), 10)
            finish.assert_called_once_with(attempt, "review_required", "ftf_release_drill",
                                           active_version="v0006", new_sec_filings=0,
                                           treasury_latest="2026-12-02", sec_issuers_checked=10)
            self.assertEqual(len(json.loads(cloud.return_value.upload.call_args.args[1])["sec"]), 10)

    def test_unknown_cohort_fails_and_existing_public_cohort_checks_six(self):
        issuers = hosted_source_check.select_issuers({"row_counts": {"issuers": 6}})
        self.assertEqual(len(issuers), 6)
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            hosted_source_check.select_issuers({"row_counts": {"issuers": 9}})


class CurrentTreasuryCSVTest(unittest.TestCase):
    def test_reads_required_maturities(self):
        curves = refresh_dataset.treasury_csv_curves(
            b"Date,1 Yr,2 Yr,5 Yr,10 Yr\r\n11/19/2026,4.50,4.76,4.86,5.04\r\n"
        )
        self.assertEqual(curves[date(2026, 11, 19)], {24: Decimal("4.76"), 60: Decimal("4.86"), 120: Decimal("5.04")})

    def test_rejects_duplicate_dates_and_invalid_rates(self):
        header = b"Date,2 Yr,5 Yr,10 Yr\n"
        row = b"11/19/2026,4.76,4.86,5.04\n"
        with self.assertRaisesRegex(ValueError, "repeated"):
            refresh_dataset.treasury_csv_curves(header + row + row)
        with self.assertRaisesRegex(ValueError, "Invalid Treasury yield"):
            refresh_dataset.treasury_csv_curves(header + b"11/19/2026,4.76,NaN,5.04\n")


if __name__ == "__main__":
    unittest.main()
