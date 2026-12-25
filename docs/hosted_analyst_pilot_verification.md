# Phase 13.2 — Analyst pilot verification

**Status: Closed.** The two hosted test sign-ins, isolation, revocation, recovery, cost check, and IAM cleanup passed. Verification was recorded on 2026-12-25 UTC. Any wider pilot admission requires review under the [approved Phase 13.1 design](hosted_analyst_pilot_design.md).

## Hosted signoff

| Gate | Verified result |
| --- | --- |
| Sign-in and persistence | Both approved Google test accounts completed sign-in on the pilot's Cloud Run hostname. Account A and account B saved different workspace names and saw them after a reload. Each browser session showed only its own workspace. Account A also recovered its own name on a returning sign-in. Account B signed out successfully. |
| Database isolation | A test through the deployed runtime role connected to the dedicated Supabase project over certificate- and hostname-verified TLS. Each owner read its own saved record. Both cross-owner reads and writes were denied. Reusing the connection after commit returned no owner-scoped rows. The runtime role lacks the privilege to bypass row-level security. |
| Revocation and privacy | Revoking account A in the database returned its still-open browser session to the sign-in screen. After testing, both admissions were closed and there were zero application sessions. Both verified account and workspace records were preserved for the recovery check. Google access was limited to basic identity scopes. No Google access, refresh, or ID tokens were retained in PostgreSQL. |
| Infrastructure | Google OAuth stayed in Testing with the two approved accounts. The OAuth client uses the exact pilot callback and PKCE. The separate Cloud Run identity can access only its pilot secrets. The service uses request-based billing, zero minimum instances, and a service maximum of one instance. The dedicated Supabase Free project has SSL enforcement enabled and the Data API disabled. |
| Logging and exposure | Ordinary workspace request logs remained available. The approved callback filter prevented retention of callback request URLs during the hosted sign-ins. The temporary `allUsers` Cloud Run Invoker binding was removed after testing. The IAM policy showed zero `allUsers` bindings and an anonymous workspace request returned HTTP 403 after propagation. |
| Backup and recovery | The dedicated backup role exported both hosted workspaces over verified TLS. It could not read session, verification, or rate-limit records. The 35,191-byte archive passed a byte-for-byte Cloud Storage round-trip in the restricted seven-day bucket. The retrieved archive restored both workspaces and all six application owner policies into a disposable database, with empty session and verification tables. Replaying removal of account A in that restore preserved account B. The backup login was disabled after export. |
| Budget | The latest Google Cloud report showed ₹0 posted and ₹0 net forecast for December 2026 after the verification run. The report showed ₹70.33 in usage offset by credits for December 1–25. The dedicated database remains on the $0/month Supabase Free plan. No paid upgrade was required. The Google Cloud planning limit was $5/month. Billing data can lag metered usage. |
| Public compatibility | After pilot closure, all five U.S. dataset versions served their reviewed rosters. Versions `v0001`, `v0002`, and `v0003` each returned three issuers, `v0004` returned six, and `v0006` returned ten. Japan's `jp-v0002` returned the expected original and amendment history across five `Asia/Tokyo` cutoff dates. |

## Implementation and evidence

- The [pilot container](../infrastructure/docker/analyst.Dockerfile) runs Next.js standalone as an unprivileged user. The [pilot route gate](../apps/web/proxy.ts) limits the service to the workspace entry, auth routes, and assets. The Vercel build still rejects workspace enablement.
- [Better Auth](../apps/web/app/analyst-auth.ts) uses Google-only sign-in on the pilot host. The server fixes the provider and redirects and checks live admission on every session lookup. The [admission migration](../database/analyst/005_hosted_pilot_admission.sql) consumes an active invitation when a Google subject binds to an account. The hosted sign-in endpoint uses a shared limit of 12 attempts per minute.
- The [two-account SQL test](../database/analyst/test_hosted_pilot_admission.sql) and three existing analyst SQL isolation suites passed against the local PostgreSQL 17.12 rehearsal. The production container compiled and type-checked. A local Google fixture also verified the cookie flags, rejection of uninvited and conflicting identities, session expiry, and provider token exclusion.
- The initial hosted smoke test found that the Next.js proxy rejected a relative root redirect. The revised image uses the configured HTTPS origin. The hosted root then returned 307 with the correct location and unrelated routes returned 404. The tested Cloud Run revision was `ftf-analyst-pilot-00003-8nx`, using image digest `sha256:7861a2838cba860f9aeb24cc8a13e027f9527107bc60214f60d78eca11949867`.
- Phase 13.2 exercised the initial and returning browser sign-in flows. It did not establish a controlled cold-start or p95 latency benchmark.

## Repeating recovery verification

1. Use the [restricted backup role](../database/analyst/006_hosted_pilot_backup_role.sql) with a short-lived login. Require certificate and hostname verification. Export only the analyst schema and exclude `analyst.session`, `analyst.verification`, and `analyst."rateLimit"` with `pg_dump --exclude-table`. Disable the login after export.
2. Upload the archive to the restricted backup bucket and check a retrieved copy. Restore to a disposable database. Apply the empty session, verification, and rate-limit definitions and grants from a separate schema-only export generated from the same migrations.
3. Reapply the independent removal records before admitting sessions. Verify grants, owner isolation, and workspace contents while access is closed. Require a fresh Google sign-in after restore.

No live workspace reads or writes are available to the two test accounts following closure. The deployed service remains IAM-private and scales to zero.
