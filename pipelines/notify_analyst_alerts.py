"""Deliver and reconcile reviewed releases in the private analyst inbox."""

import argparse
import json
import os
import re
import time
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


MAX_ATTEMPTS = 3
REQUEST_TIMEOUT = 30
TRANSIENT_HTTP_STATUS = {408, 429, 500, 502, 503, 504}
COUNT_FIELDS = ("advanced", "delivered", "skipped", "failed", "remaining")


class AlertNotificationFailed(ValueError):
    """The reviewed catalog remains committed if the private handoff fails."""


class AlertNotificationRetryable(AlertNotificationFailed):
    """The delivery pass can be retried from committed checkpoints."""


class DoNotRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def notify(version=None, snapshot_id=None):
    origin = os.environ.get("FILING_ANALYST_BACKGROUND_ORIGIN", "")
    token = os.environ.get("FILING_ANALYST_BACKGROUND_TOKEN", "")
    identity = os.environ.get("FILING_ANALYST_BACKGROUND_IDENTITY_TOKEN", "")
    try:
        url = urlsplit(origin)
        loopback = url.hostname in ("127.0.0.1", "localhost") and url.scheme == "http" and url.port
        cloud_run = url.scheme == "https" and re.fullmatch(r"[a-z0-9.-]+\.run\.app", url.netloc) and identity
        if not (loopback or cloud_run) or url.username or url.password or url.path not in ("", "/") or url.query or url.fragment:
            raise ValueError
        if not re.fullmatch(r"[a-f0-9]{64}", token):
            raise ValueError
        if version is None and snapshot_id is None:
            payload = {"mode": "reconcile"}
        else:
            if not re.fullmatch(r"v[0-9]{4,8}", version or "") or not re.fullmatch(r"[a-f0-9]{64}", snapshot_id or ""):
                raise ValueError
            payload = {"version": version, "snapshot_id": snapshot_id}
        headers = {"Content-Type": "application/json", "X-Filing-Alert-Token": token}
        if cloud_run:
            headers["Authorization"] = "Bearer " + identity
        request = Request(origin.rstrip("/") + "/workspace/api/internal/reviewed-release",
                          data=json.dumps(payload).encode(), headers=headers, method="POST")
    except ValueError:
        raise AlertNotificationFailed("The private alert handoff configuration is invalid.") from None

    try:
        response = build_opener(DoNotRedirect()).open(request, timeout=REQUEST_TIMEOUT)
    except HTTPError as error:
        if error.code == 409:
            error.close()
            raise AlertNotificationFailed("Alert delivery is paused for a rollback or superseded release.") from None
        if error.code == 503:
            response = error
        else:
            status = error.code
            error.close()
            if status in TRANSIENT_HTTP_STATUS:
                raise AlertNotificationRetryable("The private alert worker is temporarily unavailable.") from None
            raise AlertNotificationFailed(f"The private alert worker denied the request (HTTP {status}).") from None
    except (OSError, HTTPException):
        raise AlertNotificationRetryable("The private alert worker could not be reached.") from None

    try:
        with response:
            result = json.loads(response.read(1024))
        if (not isinstance(result, dict) or not re.fullmatch(r"v[0-9]{4,8}", str(result.get("version")))
                or (version is not None and result["version"] != version)
                or any(type(result.get(key)) is not int or result[key] < 0 for key in COUNT_FIELDS)):
            raise ValueError
    except (OSError, HTTPException, ValueError):
        raise AlertNotificationRetryable("The private alert worker could not confirm delivery.") from None
    return {key: result[key] for key in ("version", *COUNT_FIELDS)}


def run_delivery(version=None, snapshot_id=None):
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            progress = notify(version, snapshot_id)
        except AlertNotificationRetryable:
            print(json.dumps({"event": "analyst_alert_check_unavailable", "attempt": attempt, "version": version}), flush=True)
            wait = True
        else:
            complete = progress["failed"] == 0 and progress["remaining"] == 0
            event = "analyst_alert_check_completed" if complete else "analyst_alert_check_pending"
            print(json.dumps({"event": event, "attempt": attempt, **progress}), flush=True)
            if complete:
                return
            wait = progress["failed"] > 0
        if wait and attempt < MAX_ATTEMPTS:
            time.sleep(2 ** (attempt - 1))
    raise AlertNotificationFailed("Alert delivery is pending after three passes. Reconcile from the saved checkpoints.")


def notify_if_published(attempt):
    if attempt.get("publication") == "published" and os.environ.get("FILING_ANALYST_BACKGROUND_ORIGIN"):
        run_delivery(attempt["active_version"], attempt["snapshot_id"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--version")
    mode.add_argument("--reconcile", action="store_true", help="Resume at the latest active reviewed version")
    parser.add_argument("--snapshot-id")
    args = parser.parse_args()
    if bool(args.version) != bool(args.snapshot_id):
        parser.error("--version and --snapshot-id must be supplied together")
    try:
        run_delivery(args.version, args.snapshot_id)
    except AlertNotificationFailed as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
