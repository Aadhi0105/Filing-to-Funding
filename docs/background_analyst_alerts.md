# Phase 14.1 — Background analyst alert checks

The [26 December hosted signoff](hosted_pilot_recovery_and_monitoring.md) records the later Phase 14 deployment and its verification while admissions stayed closed.

**Verified locally with two synthetic accounts on 26 December 2026.** At the time of this rehearsal, the private hosted service was on Phase 13.4. The rehearsal used a disposable PostgreSQL database and a loopback research feed. The synthetic events are test data.

## Publication and delivery

- The reviewed `refresh` workflow and peer release share [the publication boundary](../pipelines/refresh_dataset.py). Once the active catalog and successful publication record are written and the publication lock has been released, the publisher can post the version and snapshot ID to [the private alert worker](../apps/web/app/workspace/api/internal/reviewed-release/route.ts). Source checks, activation-only operations and already-active candidates leave the hook idle.
- The worker verifies that the published identity matches the newest active reviewed U.S. snapshot. It processes only configured pilot accounts with an alert subscription. It loads a single change feed for shared baselines, then applies each watchlist and alert-type filter inside the workspace. The shared [alert check](../apps/web/app/workspace/alert-check.ts) and [owner-scoped store](../apps/web/app/workspace/alerts-store.ts) keep the cursor and unread items in one transaction. When hosted, the operation also checks for active admission.
- The request and reported counts contain published release identifiers and aggregates. The worker requires a dedicated server credential and rejects browser-origin requests. The production build on public Vercel keeps the workspace disabled. The hosted path is designed for the existing Cloud Run IAM boundary and uses a separate audience-bound identity token for platform access.

## Rehearsal and budget

- The controlled publication advanced `v0098` to `v0099` and delivered three unread entries before either test account opened the inbox. Account A received its issuer's filing and liquidity alert. Account B received only a filing from its own issuer. The run requested one shared change feed and filtered out a duplicate filing.
- Repeating the release delivered zero new alerts. An unpublished release, a mismatched snapshot identity, an active rollback, an unauthorized request and invalid payloads made no writes. Both signed-in browsers showed their own pre-delivered entries.
- TypeScript, four analyst SQL checks, two funding input tests and 15 Python pipeline and change-feed tests passed. The pipeline test verifies that a failed handoff leaves the committed catalog and publication record intact and that the handoff runs outside the publication lock.
- The rehearsal added zero cloud resources or costs. The 26 December Google Cloud report showed ₹0 net posted and ₹0 net forecast for the month. Anonymous traffic to the hosted inbox received HTTP 403. [Existing hosting and budget](hosting_and_budget.md)

## Running and recovering the handoff

For a disposable local workspace, configure the worker with `FILING_ANALYST_BACKGROUND_OWNERS` (up to three comma-separated local owner IDs) and a dedicated random 32-byte token encoded as lowercase hex in `FILING_ANALYST_BACKGROUND_TOKEN`. Set the same token and the worker's loopback origin in `FILING_ANALYST_BACKGROUND_ORIGIN` on the release command. Keep those values in ignored runtime configuration.

The shared publication workflow runs the handoff when configured. For an operator-managed hosted promotion, the same [sender](../pipelines/notify_analyst_alerts.py) can serve as the final release command after the new catalog is confirmed active. That path requires a private Cloud Run origin and a short-lived IAM identity token supplied in `FILING_ANALYST_BACKGROUND_IDENTITY_TOKEN`. The [hosted signoff](hosted_pilot_recovery_and_monitoring.md#phase-14-hosted-verification) records the IAM rehearsal and the decision to pause publication dispatch while admissions are closed.

If the handoff fails, the reviewed version remains available and the publisher reports a separate alert-check failure. A repeated request for the same active release uses the stored per-account cursor. Use the original release identity to retry manually.

```sh
python -B -m pipelines.notify_analyst_alerts --version <version> --snapshot-id <snapshot-id>
```

## Phase 14.2 — Delivery recovery

**Verified locally with two synthetic accounts on 26 December 2026.** The worker and the manual inbox check walk retained snapshots in publication order from each owner's saved cursor. Each pass processes up to one transition per owner. The publisher or operator command runs up to three passes, with a one- then two-second backoff on retryable failures. A subsequent publication or `--reconcile` resumes from the committed cursor. Earlier transitions already past a cursor are outside that replay window.

The durable state is the published catalog plus the existing PostgreSQL cursor and inbox. Each transition advances the cursor and inserts matching alerts in a single owner-scoped transaction. A failed write rolls back that owner's transition. The other owners can finish independently. The unique event key and the conditional cursor update handle repeated requests and overlapping runs. The worker confirms the active catalog and identities again before each write and defers delivery during a rollback.

Use the same private worker configuration as Phase 14.1 when recovering a missed handoff. Reconciliation discovers the latest active reviewed version and checks each owner from its own checkpoint.

```sh
python -B -m pipelines.notify_analyst_alerts --reconcile
```

Per-pass logs report counts and version identifiers. If the third pass leaves work pending, the command exits nonzero and preserves completed progress. A rollback or superseded pinned release returns a conflict. After resuming the latest reviewed release, use reconciliation to process any remaining transitions. A missing baseline or unavailable intermediate snapshot requires restoring the reviewed evidence or deliberately rebaselining that subscription.

| Rehearsal | Result |
| --- | --- |
| Partial write failure | At `v0100`, a synthetic database error rolled back account B's cursor. Account A received its two entries once across three passes. The reviewed catalog and successful publication record remained intact. |
| Missed handoff | A fresh reconciliation after `v0101` recovered both releases in order. Account A retained both the rise and the reversal in the same-period metric. |
| Overlapping runs and rollback | Two concurrent requests for `v0102` added one filing per owner. A repeat added zero. Rolling back during the `v0103` feed request preserved both cursors, all inbox history and the item already marked as read. Restoring `v0103` delivered the two pending items. |
| Privacy and cost | Both signed-in inboxes showed only their own recovered history. Anonymous requests to the hosted pilot still returned HTTP 403. The private one-instance limit remained in place. The local rehearsal added zero cloud resources or costs. |
| Regression | Twenty Python tests, four analyst SQL checks, two funding input tests and the web type check passed. [Sender tests](../pipelines/tests/test_notify_analyst_alerts.py) |

## Phase 14.3 — Inbox delivery preferences

**Verified locally with two synthetic accounts on 26 December 2026.** A subscribed analyst can choose **When I open the inbox** or **After each reviewed publication**. Both modes use the private inbox, and **Check for updates** works in either mode. Publication delivery requires an explicit opt-in and a workspace authorized for the private worker. Email remains an optional later decision based on pilot feedback and cost.

Apply [the delivery preference migration](../database/analyst/007_alert_delivery_preferences.sql) to the analyst database before running this app version. Existing subscriptions default to on-open checks. The migration keeps the existing cursor, watchlist, alert history and read state. A timing-only change updates the owner-specific setting and its generation without fetching the research catalog or resetting the cursor.

The worker checks the delivery preference before fetching changes and checks eligibility again when writing the new cursor. Turning off publication delivery while a check is in flight invalidates its old generation. If publication checks are paused for a workspace, the inbox resumes on-open checks while keeping the saved preference available for review.

| Check | Result |
| --- | --- |
| Upgrade and opt-in | Both migrated synthetic subscriptions kept their history and defaulted to on-open checks. Only the opted-in account received the next reviewed filing before opening the inbox. |
| Manual check | The opted-in account skipped the automatic check on opening. **Check for updates** recovered a filing after a synthetic missed handoff. |
| Consent withdrawal | Switching to on-open mode during a paused feed prevented the old worker request from updating the cursor or inbox. Opening the inbox afterward caught up. Changing timing preserved previously read entries. |
| Verification and cost | Both signed-in browsers showed their own delivery choices and entries. The web type check, two funding input tests, five analyst SQL checks and 20 Python tests passed. The hosted pilot still denied anonymous traffic and retained its one-instance limit. The rehearsal ran locally at zero added cloud cost. |

## Phase 14.4 — Synthetic pilot signoff

**Passed locally with two synthetic accounts on 26 December 2026.** The rehearsal used a local production Next.js build, the FastAPI dataset and change-event routes, the reviewed-publication hook, and an isolated PostgreSQL workspace. Synthetic roster, filing and overview records replaced the research data reads. The existing change qualification and private inbox code handled delivery. [Synthetic cases and expected inbox rows](../apps/api/tests/alert_monitoring_fixture.py) · [Change-event regression tests](../apps/api/tests/test_change_events.py)

| Gate | Measured result |
| --- | --- |
| Accuracy and evidence | The eight releases produced all 15 expected alerts across the two accounts, with zero missing, unexpected or duplicate rows. Every row matched its expected owner, issuer, source accession and snapshot pair. The controls covered existing accessions, new-issuer backfill, off-watchlist filings, a filings-only subscription, no new evidence, incompatible accounting basis, scope or units, and a change of reporting quarter. The no-change release advanced both cursors with zero alerts. |
| Routine delivery lag | Across six warm local publications, the 10 new alert rows recorded a median of **9.6 ms** and a maximum of **24.0 ms** from the active catalog write to PostgreSQL's alert timestamp. The six publisher handoffs were acknowledged in a median of **11.5 ms** and a maximum of **28.8 ms**, measured from the start of the release operation. |
| Missed handoff and rollback | Two releases published without dispatch while the inbox cursors stayed at `v0113`. Reconciliation paused during an active rollback. After restoring `v0115`, it delivered all five pending alerts in two passes and acknowledged completion in **20.6 ms**. The oldest pending alert arrived about **2.13 seconds** after its release, including a deliberate two-second delay before recovery. Repeating reconciliation added zero alerts. Both the liquidity movement and its subsequent reversal stayed visible. |
| Isolation and regression | Both signed-in browsers showed their own expected history, unread counts, and evidence links. The rehearsal preserved the prior read state. A worker request without its credential returned 403. The local production build, 21 Python tests and five analyst SQL checks passed. |
| Hosted privacy and budget | The existing hosted pilot rejected anonymous requests with HTTP 403 and retained its one-instance maximum. The rehearsal added zero cloud resources or costs. The 26 December Google Cloud report showed ₹0 net posted and ₹0 net forecast for December. [Existing hosting and budget](hosting_and_budget.md) |

These timing samples describe a warm loopback rehearsal. Hosted cold-start latency, external source latency and live-user validation remain open. The hosted pilot stays in its current private configuration. Real-user validation is gated by Phase 13.5 and approval to open admissions. Hosted background delivery also needs a private deployment and IAM rehearsal.

For a missed delivery, confirm the expected reviewed release is active, run `python -B -m pipelines.notify_analyst_alerts --reconcile` using the private worker configuration, and check the completion summary for remaining or failed work. During rollback, wait for the newest reviewed release to be restored before reconciling. The existing per-owner cursor and event keys provide recovery without resetting preferences or read history.
