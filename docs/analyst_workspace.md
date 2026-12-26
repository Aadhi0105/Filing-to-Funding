# Analyst accounts and private workspaces

G9.1 adds a local account pilot. An analyst can create a test account, sign in, rename a personal workspace, return to it in another session, and sign out. The public research pages remain available without an account. The same workspace includes named watchlists, saved comparisons, saved funding scenarios, and opt-in research alerts.

## Data and access

- Better Auth handles credentials and server-validated sessions. The browser stores an HttpOnly, SameSite=Lax cookie scoped to `/workspace`. Sessions expire after 24 hours and sign-out revokes the database session. Local sign-in and sign-up share database-backed rate limits across app restarts.
- Account emails, password hashes, session records, and workspace names live in a dedicated PostgreSQL database. The research API and published dataset snapshots have no connection to it. Apply the analyst migration separately from `database/migrate.sql` as a database administrator. The app connects as `ftf_analyst_app`, without schema ownership or permission to delete accounts or workspaces.
- Each workspace belongs to the authenticated account's immutable ID. The server derives that ID from the verified session on each read and write. The query filters for that owner and a PostgreSQL row-level policy enforces ownership again. Transaction-local identity is cleared before the connection goes back to the pool.
- Private pages and account responses are marked `no-store`. Browser mutations require the exact local origin. Use test emails and unique passwords. Alert delivery uses the private in-app inbox.
- To remove a local test account, a database administrator can delete the matching row in `analyst."user"` in the analyst database. PostgreSQL cascades the removal to its credentials, sessions, and personal workspace.

[Better Auth security reference](https://better-auth.com/docs/reference/security) · [Next.js authentication guide](https://nextjs.org/docs/app/guides/authentication)

## Run locally

Use a separate PostgreSQL instance bound to loopback. For example, from the repository root with Docker Desktop running:

```sh
umask 077
mkdir -p .local/analyst-postgres
printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .local/analyst-postgres.env
docker run -d --name ftf-analyst-postgres \
  --env-file .local/analyst-postgres.env -e POSTGRES_DB=ftf_analyst \
  -p 127.0.0.1:55493:5432 \
  --mount "type=bind,src=$PWD/.local/analyst-postgres,dst=/var/lib/postgresql/data" \
  postgres:17.12
```

Run the next commands once PostgreSQL is ready. Choose a separate random password for the restricted app login when prompted.

```sh
docker exec -it ftf-analyst-postgres createuser -U postgres --login --pwprompt ftf_analyst_app
docker exec -i ftf-analyst-postgres psql -X -v ON_ERROR_STOP=1 -U postgres -d ftf_analyst <<'SQL'
REVOKE CONNECT, TEMPORARY ON DATABASE ftf_analyst FROM PUBLIC;
GRANT CONNECT ON DATABASE ftf_analyst TO ftf_analyst_app;
SQL
docker exec -i ftf-analyst-postgres psql -X -U postgres -d ftf_analyst \
  < database/analyst/001_accounts_and_workspaces.sql
docker exec -i ftf-analyst-postgres psql -X -U postgres -d ftf_analyst \
  < database/analyst/002_watchlists_and_comparisons.sql
docker exec -i ftf-analyst-postgres psql -X -U postgres -d ftf_analyst \
  < database/analyst/003_saved_funding.sql
docker exec -i ftf-analyst-postgres psql -X -U postgres -d ftf_analyst \
  < database/analyst/004_research_alerts.sql
docker exec -i ftf-analyst-postgres psql -X -U postgres -d ftf_analyst \
  < database/analyst/007_alert_delivery_preferences.sql
```

For an existing analyst database, apply only the missing migrations shown above in order. Migrations 005 and 006 cover hosted admission and backups.

Put the following settings in a file under the Git-ignored `.local/` directory with permissions `600`. URL-encode the database password if needed. Use `openssl rand -hex 32` locally to generate the signing secret.

```sh
NEXT_PUBLIC_FILING_ANALYST_WORKSPACE=1
BETTER_AUTH_URL=http://127.0.0.1:3091
BETTER_AUTH_SECRET="<random-signing-secret>"
FILING_ANALYST_DATABASE_URL="postgresql://ftf_analyst_app:<app-login-password>@127.0.0.1:55493/ftf_analyst"
```

Then load the settings and start the app.

```sh
set -a
. .local/analyst-workspace.env
set +a
npm --prefix apps/web ci
NEXT_TELEMETRY_DISABLED=1 npm --prefix apps/web run dev -- --hostname 127.0.0.1 --port 3091
```

Open [Private Workspace](http://127.0.0.1:3091/workspace). For research alongside the workspace, start the API as described in [Company Explorer setup](company_explorer.md). If a database container already exists, use `docker start ftf-analyst-postgres` and reuse its volume and credentials.

## Watchlists and saved comparisons

Create a named watchlist, add issuers from the current catalog, then edit it or use it to start a comparison. The comparison runs for 2–12 issuers using the existing consolidated reporting-basis and financial-window checks. If you leave the period end blank, the service chooses the most common latest period end among those issuers, breaking a tie with the later date.

A saved comparison stores the selected SEC issuer IDs, metric, duration, resolved period end, published dataset version, filing cutoff, and methodology version. Reopening replays that snapshot. A removed or mismatched version yields an unavailable state. The comparison keeps its original issuer set when its source watchlist changes. Evidence links and CSV downloads use the same reporting context.

The private database stores names and saved records under the account owner. The local read-only research service receives the public issuer IDs and comparison settings. Private names, saved-record IDs, account information and cookies stay in the workspace service.

## Saved funding scenarios

Open Saved funding scenarios from the private workspace and choose a published dataset. Calculate a scenario, name it, and save. The server validates the assumptions using the funding calculator against the selected snapshot and stores the original inputs, calculated outputs, dataset version and content ID, and calculation methodology. The saved result remains viewable when the active dataset changes.

Manual principal and published maturity buckets use the same calculator. To carry a filing-linked maturity into the private calculator, open it from Company Explorer and choose the private calculator link. The CSV includes original assumptions, sensitivity rows, snapshot identifiers, applicable Treasury observations, and debt evidence. The private calculator uses the selected snapshot’s filing cutoff.

## Opt-in research alerts

Choose an existing watchlist and opt into filing alerts, liquidity alerts, or both. **When I open the inbox** is the default check timing. Workspaces with background delivery can opt into **After each reviewed publication**. **Check for updates** runs a check on demand in either mode. New subscriptions and changes to what you follow begin at the active reviewed version. Changing timing preserves the cursor. Removing the followed watchlist or turning off alerts ends the subscription and retains past inbox entries.

- Filing alerts identify periodic SEC accessions newly present in the published dataset for issuers already covered. The filed date is distinct from when the platform published the record.
- Liquidity alerts identify supported changes to free cash flow, working capital or current ratio for the same fiscal quarter, calculation window, unit, and consolidated scope. The new value must cite a newly published filing. A basis change, methodology-only movement, or a new reporting period alone does not qualify.
- Each check compares the last processed version with the next retained reviewed release up to the active version. It deduplicates events and stores the inbox and cursor together in one transaction. Replaying releases in order preserves changes that later reverse. A temporary rollback preserves the previous baseline. Restart from active snapshot re-establishes the baseline if a referenced archive is unavailable. [Background delivery and recovery](background_analyst_alerts.md#phase-142--delivery-recovery)

Publication delivery has been verified in the local synthetic pilot. The hosted pilot uses its existing signed-in inbox. [Phase 14.3 verification](background_analyst_alerts.md#phase-143--inbox-delivery-preferences) · [Phase 13.4 hosted verification](hosted_alert_inbox.md)

## Verify the pilot

```sh
docker exec -i ftf-analyst-postgres psql -X -U postgres -d ftf_analyst \
  < database/analyst/test_workspace_isolation.sql

FILING_TEST_ANALYST_WORKSPACE=1 FILING_WEB_TEST_ORIGIN=http://127.0.0.1:3091 \
  npm --prefix apps/web run test:e2e -- analyst-workspace.spec.ts
```

To verify watchlists, saved comparisons, funding exports and alert opt-in, start the local research API with `v0006` and set `FILING_TEST_WORKSPACE_RESEARCH=1` for the browser run. Run `database/analyst/test_research_isolation.sql` and `database/analyst/test_funding_alerts_isolation.sql` for owner isolation and alert deduplication. The API test suite covers filing and comparable-metric event rules using controlled fixtures.

The SQL tests roll back their fixtures. Run the browser tests against a disposable analyst database. Signed-in browser tests create synthetic accounts. The test also covers anonymous access, an incorrect password, name persistence, sign-out, and an off-origin mutation.

## Hosted release gate

The flag is off by default and startup rejects it on Vercel. Before enabling hosted accounts, agree on the sign-in and recovery method, verify the production cookie and HTTPS configuration, and demonstrate account removal, retention, and private-database recovery in a hosted test environment. Keep analyst backups and account records out of the public snapshot workflow.
