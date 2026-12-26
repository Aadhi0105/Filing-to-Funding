"""Verify the alert sender's bounded retries and partial response contract."""

from contextlib import redirect_stdout
from http.client import IncompleteRead
from io import BytesIO, StringIO
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from pipelines import notify_analyst_alerts as alerts


def pass_result(**overrides):
    return {"version": "v0101", "advanced": 0, "delivered": 0, "skipped": 0,
            "failed": 0, "remaining": 0, **overrides}


class AlertDeliveryTest(unittest.TestCase):
    def setUp(self):
        self.logs = self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.dict(os.environ, {
            "FILING_ANALYST_BACKGROUND_ORIGIN": "http://127.0.0.1:3096",
            "FILING_ANALYST_BACKGROUND_TOKEN": "f" * 64,
        }))

    def test_partial_work_is_reported_then_retried_from_the_saved_checkpoint(self):
        first = pass_result(advanced=1, delivered=2, failed=1)
        second = pass_result(advanced=1, delivered=1, remaining=1)
        with patch.object(alerts, "notify", side_effect=[first, second, pass_result()]) as request:
            with patch.object(alerts.time, "sleep") as pause:
                alerts.run_delivery()
        self.assertEqual(request.call_count, 3)
        pause.assert_called_once_with(1)
        log = [json.loads(line) for line in self.logs.getvalue().splitlines()]
        self.assertEqual([x["event"] for x in log], [
            "analyst_alert_check_pending", "analyst_alert_check_pending", "analyst_alert_check_completed",
        ])
        self.assertEqual([x["delivered"] for x in log], [2, 1, 0])

    def test_persistent_failure_has_a_budget_and_remains_pending(self):
        with patch.object(alerts, "notify", side_effect=alerts.AlertNotificationRetryable) as request:
            with patch.object(alerts.time, "sleep") as pause:
                with self.assertRaisesRegex(alerts.AlertNotificationFailed, "pending after three passes"):
                    alerts.run_delivery("v0101", "d" * 64)
        self.assertEqual(request.call_count, 3)
        self.assertEqual([call.args for call in pause.call_args_list], [(1,), (2,)])

    def test_rollback_response_is_not_retried(self):
        denied = HTTPError("http://127.0.0.1:3096", 409, "conflict", {}, BytesIO(b""))
        with patch.object(alerts, "build_opener") as client:
            client.return_value.open.side_effect = denied
            with self.assertRaisesRegex(alerts.AlertNotificationFailed, "rollback"):
                alerts.run_delivery()
        client.return_value.open.assert_called_once()
        message = client.return_value.open.call_args.args[0]
        self.assertEqual(json.loads(message.data), {"mode": "reconcile"})

    def test_partial_http_503_preserves_only_aggregate_counts(self):
        progress = pass_result(advanced=1, delivered=2, failed=1)
        upstream = HTTPError("http://127.0.0.1:3096", 503, "failed", {},
                             BytesIO(json.dumps({**progress, "extra": "ignore"}).encode()))
        with patch.object(alerts, "build_opener") as client:
            client.return_value.open.side_effect = upstream
            self.assertEqual(alerts.notify("v0101", "d" * 64), progress)

    def test_lost_response_can_be_retried(self):
        with patch.object(alerts, "build_opener") as client:
            client.return_value.open.return_value.read.side_effect = IncompleteRead(b"")
            with self.assertRaises(alerts.AlertNotificationRetryable):
                alerts.notify()
