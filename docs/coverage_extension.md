# Verified coverage on quiet days

Module 14B.2 lets the active U.S. release show a later verified filing date when a completed check finds nothing to review. The release, its financial values, and its original filing cutoff stay as published.

This is implemented and proven in a disposable database. It is **not enabled on the hosted service**. The migration, the recorder job, its login, and the API setting each need separate approval.

## Four separate facts

| Fact | Where it comes from | What moves it |
| --- | --- | --- |
| **Last checked** | `refresh_status.sources` | Any successful source check, including one partway through a day |
| **Filings verified through** | Latest `coverage_log` row for the active snapshot, otherwise the published filing cutoff | A complete, clean check of a finished New York day |
| **Publication status** | `refresh_status.publication` | A reviewed release |
| **Treasury rates through** | The release's `treasury_end` | A reviewed release. A coverage record never moves it |

## Rules

- A New York day is complete at **06:00 the next morning**. EDGAR accepts filings until 22:00 on business days, so the 19:15 daily check can verify only the previous day. Weekends and holidays count as normal days. The rule uses New York local time, so clock changes need no special handling.
- Every check is compared with the reviewed inventories from the **original** filing cutoff, not from the last verified day. That finds a filing that arrives late with an earlier filing date.
- All ten issuers must be present. No newer filing is not enough on its own: each issuer's recent list must reach back past the cutoff, and every reviewed filing must still match its form, dates, and document. [Coverage backlog review](coverage_backlog_review.md)
- The evidence must have been captured inside the check run named by the current lease.

| Situation | Recorded outcome | Verified date |
| --- | --- | --- |
| Finished day, nothing to review | `extended` | Moves to that day |
| Second check on the same day | `unchanged` | Stays |
| New report, amendment, late-filing notice, or non-reliance notice | `extended` or `held` | Stops the day before the filing |
| Reviewed filing missing or changed, or an unreviewed earlier filing appears | `held` | Stays |
| Pending filing disappears before review | `held` | Stays |
| Filing appears inside an earlier verified interval | `corrected` | Moves back to the day before it. The earlier record remains |
| Failed, blocked, running, or replaced check | None | Stays |
| Missing issuer, stale evidence, changed snapshot, or active rollback | None, the job fails with an alert | Stays |

A withdrawn or briefly unavailable reviewed filing appears as missing. If it returns unchanged, the next clean check advances again. A new filing stays pending until a reviewed release includes it. A reviewer can dismiss a notice that proves irrelevant. [Reviewed exceptions](update_release.md#dismiss-an-irrelevant-notice)

The check reads the SEC submissions list. It does not detect a document replaced at the same address without a change to the listed details.

## Who can change it

`infrastructure/postgres/hosted_coverage.sql` adds an append-only `coverage_log` and one function, `record_coverage`. Each row holds the market, version, snapshot ID, issuer roster, interval, check run, evidence checksum, and findings.

- Only the new `ftf_coverage_recorder` role can call the function. It cannot write the table directly, change the catalog, or change the source status.
- The function locks the catalog row, then checks the active snapshot, the check run and its result, the roster, the previous verified date, and the completed-day rule. A caller cannot bypass these.
- Repeating a run returns the original row. A different claim for the same run is refused.
- The public reader can only read the log. The source-check role has no access to it. Neither gains any right to publish.

## What readers see

- `filing_cutoff` keeps its original meaning everywhere. A new optional `verified_through` appears on the dataset and on the context of current views. Existing clients can ignore it.
- **Latest reported** uses the verified date as its as-of date, exactly as **Filed by date** would for that day. Filed by accepts dates up to it. This affects date-based rules such as a revolver reaching its stated expiry or a debt maturity year passing.
- **Platform snapshot**, saved research, and research tools keep the published cutoff. Coverage never carries over to another snapshot, including after a rollback.
- Funding rates stop at the earlier of the selected date and `treasury_end`.
- CSV files add a final `verified_through` column only when a coverage record applies.
- A context pin does **not** include a coverage generation. Coverage cannot change a value in a pinned dataset. If a correction moves the date back, a shared link with a later Filed by date returns the existing coverage message.

## Alerts

The 36-hour watchdog still proves only that checks run. The recorder logs `coverage_recorded` as a warning when something needs review, `coverage_failed` when nothing was recorded, and `coverage_backlog_overdue` when coverage is five or more days behind even though checks are healthy. The page names the filings waiting and says when coverage is on hold.

## Run the drill

Point the test at a disposable PostgreSQL server where the login can create databases and roles. It creates and removes its own database. The roles remain on that server.

```sh
FILING_COVERAGE_DRILL_DSN='host=/tmp port=55499 user=admin dbname=postgres' \
  python -B -m unittest pipelines.tests.test_coverage_extension
```

## Before enabling it

Each step needs approval. Rehearse on `ftf_release_drill` first.

1. Refresh the drill catalog, then apply `hosted_coverage.sql` with `-v schema=ftf_release_drill -v reader=ftf_phase2_reader`.
2. Create one recorder login with an expiry, and a job identity that can only read the source archive.
3. Rebuild the source-check image and run `pipelines.hosted_coverage` against the drill. Review its records.
4. Release the API with `FILING_COVERAGE_LOG=1` to the private route. Set this only after the table exists in the schema that API reads.
5. Repeat on the live catalog. Run the recorder after each source check.

To turn it off, remove `FILING_COVERAGE_LOG` from the API. Every view returns to the published cutoff and the log is kept.
