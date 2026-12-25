# Phase 13.3 — Private hosted workspace research

**Status: Deployed and verified on 25 December 2026.** The private pilot serves watchlists, snapshot-pinned comparisons, and saved funding scenarios. The local companion preview uses a disposable workspace. The hosted test accounts and sessions were removed after verification.

## Hosted design

- Cloud Run revision `ftf-analyst-pilot-00005-r9j` runs image `sha256:cc403a71382dd74aa8d20cedce0047840f4423706d0505190f17b4ce0f0964ec`. Cloud Run IAM restricts the host. A server-validated analyst session and active admission protect workspace data and actions. The pilot has zero minimum instances and a service maximum of one instance.
- The pilot service identity has a service-level Invoker grant on the existing IAM-protected research API. It obtains short-lived, audience-bound tokens without a service account key. Its [research adapter](../apps/web/app/workspace/research-data.ts) constructs fresh upstream requests with published identifiers and approved calculation inputs. The [private funding route](../apps/web/app/workspace/api/research/%5B...path%5D/route.ts) validates the snapshot, method, origin, allowed paths and payload before forwarding. The API receives no workspace names, email addresses, session cookies or saved-record IDs. [Cloud Run service authentication](https://docs.cloud.google.com/run/docs/authenticating/service-to-service)
- PostgreSQL stores the private records under the existing owner-scoped policies. Comparisons replay their original dataset, filing cutoff, methodology and issuer selection. Funding items store the selected snapshot ID, original inputs and computed result. The public Vercel deployment uses its existing API configuration.
- The first hosted browser run found that Next.js tried to fetch the save redirect from inside the server and hit Cloud Run IAM. The hosted forms now navigate after the write succeeds so requests follow the normal authenticated browser path.

## Verification

| Check | Result |
| --- | --- |
| Watchlists and comparisons | A test account saved a watchlist, seeded a comparison from it, and reopened the comparison pinned to `v0004`. Its Company Explorer evidence link carried the archived dataset. |
| Funding | A synthetic $150 million principal, 30% repricing and a 100-basis-point shock over one year produced $450,000 of incremental interest. The hosted scenario saved, reopened and exported on `v0004`. The current `v0006` filing-evidence route also passed. |
| Isolation and input handling | A second test account could not reopen the first account's watchlist, comparison or funding scenario. Cross-origin calculations and extra payload fields were denied. Logged research requests contained zero matches for the synthetic scenario-body marker. |
| Access | Anonymous access at Cloud Run returned 403. Requests lacking an analyst session received 401 at the private research route. Alerts, change events and the general API route were blocked on the pilot. The database had zero temporary fixtures, zero active admissions and zero sessions after cleanup. |
| Regression | The container compiled and type-checked. All four analyst SQL checks and both [funding input tests](../apps/web/tests/hosted-funding-input.spec.ts) passed. All five public U.S. snapshots and five Japan Tokyo cutoff checks passed after release. |
| Budget | The final Google Cloud report showed ₹0 posted and ₹0 net forecast for December, with ₹70.67 of usage offset by credits for December 1–25. The dedicated analyst database remains on Supabase Free. The release reused the existing compute, database and registry within the $5/month planning envelope. Billing data can lag metered usage. [Cloud Run pricing](https://cloud.google.com/run/pricing) |

The two hosted browser accounts were disposable application fixtures with short-lived sessions behind Cloud Run IAM. That rehearsal exercised the research features. The two real Google sign-ins are recorded in the [Phase 13.2 signoff](hosted_analyst_pilot_verification.md).

Workspace research can be paused with `FILING_ANALYST_HOSTED_RESEARCH=0` on the pilot service. The route and server-action gates then close hosted research while the baseline workspace remains behind the same IAM policy.
