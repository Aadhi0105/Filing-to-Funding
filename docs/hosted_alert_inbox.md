# Phase 13.4 — Private hosted research alerts

**Verified on 25 December 2026.** Cloud Run revision `ftf-analyst-pilot-00006-fbt` serves the opt-in inbox on the existing private analyst service. Image digest `sha256:3fc372560c0c1afb9919277bc393f5c77653f766d438e42fbc52d5cf54aa046c`.

## Behavior and access

- An analyst follows one watchlist and selects newly published SEC filings, verified liquidity changes, or both. The inbox checks on open and on demand. Opt-in starts from the active reviewed snapshot. Turning off alerts keeps previous entries. [Alert behavior and metric rules](analyst_workspace.md#opt-in-research-alerts)
- The server compares immutable snapshot IDs before advancing the cursor and recording qualifying events in one transaction. Repeated checks deduplicate by account and event. An older active release preserves the existing cursor. [Alert actions](../apps/web/app/workspace/alerts-actions.ts) · [Storage and deduplication](../apps/web/app/workspace/alerts-store.ts)
- Cloud Run IAM, a verified application session, live admission, exact-origin mutations and owner-scoped PostgreSQL policies protect the inbox. The server calls the existing authenticated change feed using only published version identifiers. It filters events against the private watchlist inside the workspace service. [Workspace route guard](../apps/web/proxy.ts) · [Private research adapter](../apps/web/app/workspace/research-data.ts) · [Database policies](../database/analyst/004_research_alerts.sql)

## Verification

| Check | Result |
| --- | --- |
| Build and database | The container compiled and type-checked. All four analyst SQL checks passed, including funding and alert isolation. The existing analyst database schema supported the rollout. |
| Controlled delivery | A local browser test started on `v0098` and moved to synthetic `v0099`. Opening the inbox delivered one filing and one liquidity change. A duplicate filing and an off-watchlist issuer were filtered. The evidence link retained `v0099`. The manual retry added nothing. Moving the active catalog back to `v0098` preserved the `v0099` cursor. Marking entries as read and opting out retained history. |
| Hosted feed | The private feed returned zero qualifying events from each archived baseline `v0001`, `v0002`, `v0003` and `v0004` through active `v0006`. A hosted test account advanced from `v0004` to `v0006` after opening the inbox and showed no matching alerts. Positive delivery was verified with the controlled local feed. |
| Hosted browser and isolation | Two disposable application sessions exercised the real host behind IAM. A synthetic filing was seeded to confirm that its owner could read it and mark it as read. The second account saw neither that filing nor the first account's watchlist. The inbox sent `Cache-Control: no-store`. Anonymous requests received 403. An IAM-authorized guest without an app session returned to sign-in. Direct requests to the browser-facing change-feed path received 404. |
| Cleanup | The database had zero open admissions, active sessions, or temporary Phase 13.4 accounts after cleanup. The browser test used disposable sessions. The separate Google sign-in rehearsal is recorded in the [Phase 13.2 signoff](hosted_analyst_pilot_verification.md). |
| Public continuity | The public demo returned six issuers from `v0004` and ten from `v0006`. The Tokyo cutoff replay for Japan `jp-v0002` excluded Hitachi amendment `S100WFSJ` on 30 July 2025 and included it on 31 July. The private inbox and change feed returned 404 on public Vercel. |
| Budget | The December Google Cloud report showed ₹0 net posted and ₹0 net forecast after rollout, with ₹70.67 in reported usage offset by credits for December 1–25. The dedicated database remains on Supabase Free. The deployment reused Cloud Run with a minimum of zero and a service maximum of one instance, the existing private registry, and the existing research API. Checks run only during signed-in inbox use. The $5/month budget is a planning limit and posted costs can lag usage. [Cloud Run pricing](https://cloud.google.com/run/pricing) · [Google Cloud budgets](https://docs.cloud.google.com/billing/docs/how-to/budgets) |

## Operations

Set `FILING_ANALYST_HOSTED_ALERTS=0` on the pilot to pause the inbox and its server actions. The Phase 13.3 research settings and the public catalog are independent. If the deployment itself needs rollback, `ftf-analyst-pilot-00005-r9j` is the prior verified revision. The temporary pilot database login expires at **16:54 UTC on 27 December 2026**. Renew it before any further hosted testing that extends past that time. Opening admissions remains a separate decision under the [private pilot design](hosted_analyst_pilot_design.md).
