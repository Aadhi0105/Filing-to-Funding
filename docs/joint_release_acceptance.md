# Joint acceptance for metric history and daily data

Modules 14A.4 and 14B.4 share one release check. **Both are pending.** The local checks below passed on 27 December 2026. The browser tests also passed on the owner's computer. The rehearsal catalog is ready on the hosted database. The other hosted steps are outstanding. Nothing was deployed and no data was published.

## Japan history chart

The Japan page now charts six annual measures for each company. They are operating cash flow, cash, current assets, current liabilities, working capital, and current ratio. It adds no quarterly, free cash flow, or borrowing figures.

**One cutoff cannot cover both years.** The March 2025 filings were reviewed through 31 July 2025. March 2026 filings start after that. The chart therefore:

- applies the selected Tokyo cutoff to every year, and never shows a filing after it
- shows a year whose review stopped earlier with its own "Filings reviewed through" date and a note that later amendments are not included
- never joins years reviewed through different dates with a line
- gives each missing point a reason, such as a year that has not ended or a report not yet filed

Extending the March 2025 review to a later date needs a separate source check. The chart joins the years by itself once they share a review date.

`GET /api/v1/japan/history` serves the points with exact values, statuses, and filing pages. It rejects a stale snapshot like the existing Japan routes. The page reads it on the server, so the public proxy did not change. There is no Japan CSV. A page released before this API shows no chart and no error.

## Checks run in the cloud session

| Check | Result |
| --- | --- |
| Existing Japan responses, before and after | 94 requests identical, including rejected ones |
| History against the published single-year view | Every point agrees at seven cutoffs, including both sides of the 31 July 2025 amendment |
| New page with the API that is live now | Table shown, chart left out, no error |
| API suite | 84 run, 29 skipped because they need the full local release |
| Browser tests on a production build | Japan, metric history, coverage, and Explorer tests passed where the data was available |

Eight browser tests failed because the cloud copy lacks Treasury rows, some filings, and versions v0003 and v0005. The same eight failed on the unchanged `main` build. They passed in the full runs below.

**First full run on the owner's computer, 27 December 2026.** 32 passed, 2 failed, and 14 were skipped. All the Japan, metric history, coverage, peer, funding export, and Explorer tests that ran passed. The two failures were filing assistant tests. The check had not turned on that feature, which is off in production. The debt, refinancing, and public research tests were among those skipped. The check now turns all of these on.

**Second run, same day.** The filing assistant, debt, refinancing, and public research tests all passed, 9 of 9. Every browser test that applies to this release has now passed on the full data. The tests still skipped cover the private analyst workspace and its local research tools, or a build with the Japan pages turned off.

## Daily data scenarios

The real publisher, database functions, API, and production website ran together on the controlled release from the [update rehearsal](update_release.md#rehearsal-evidence). The amendment is made up. Hubbell did not file it. Each row is what the page showed.

| Scenario | Version | Verified through | Last checked, New York | Message | Free cash flow |
| --- | --- | --- | --- | --- | --- |
| Before | v0001 | None | Not shown | New source data is awaiting review | $213.8M |
| Update published | v0002 | None | Not shown | New source data is awaiting review | $213.8M |
| Holiday, Friday 25 December | v0002 | 25 Dec 2026 | 26 Dec, 7:15 PM | New source data is awaiting review | $213.8M |
| Weekend, with the current day only part checked | v0002 | 26 Dec 2026 | 27 Dec, 7:15 PM | New source data is awaiting review | $213.8M |
| Check failed | v0002 | 26 Dec 2026 | 27 Dec, 7:15 PM | The last source check failed | $213.8M |
| No successful check for 49 hours | v0002 | 26 Dec 2026 | 27 Dec, 7:15 PM | The next source check is overdue | $213.8M |
| Late amendment found | v0002 | 26 Dec 2026 | 28 Dec, 7:15 PM | 1 new filing is awaiting review, and coverage is on hold | $213.8M |
| Amendment published | v0003 | None | Not shown | New source data is awaiting review | $194.8M |
| Rolled back | v0002 | 26 Dec 2026 | 29 Dec, 7:15 PM | Coverage is on hold | $213.8M |
| Restored | v0003 | None | Not shown | New source data is awaiting review | $194.8M |

The "awaiting review" message covers newer Treasury days in this setup. The Treasury date moved from 19 to 24 November 2026 only when an update was published. The page shows **Last checked** only when a coverage record applies to the serving version.

## Remaining steps

Each hosted step needs the owner's approval.

1. **Hosted facts. Done, 27 December 2026.** The read-only [inspection](../infrastructure/postgres/hosted_inspection.sql) found v0006 active in both catalogs and the same published data in each. The API, source check, and heartbeat logins expire on 21 February 2027 (UTC).
2. **Rehearsal catalog. Done, 27 December 2026, with the owner's approval.** `ftf_release_drill` was refreshed from the live catalog, and `hosted_coverage.sql` and `hosted_release.sql` were applied to it in one transaction. Afterwards its tables, functions, and permissions matched a tested local copy. Both logs are empty. Three coverage roles were added. They cannot sign in, and the shared role has no access to the live catalog. The live catalog's data, permissions, and policies were unchanged.
3. **Rehearsal database.** Restore the reviewed v0007 beside the existing databases. Readers cannot see it until it is published.
4. **Private API.** Build one image and add it to `ftf-api-rehearsal` with no traffic, reading the rehearsal catalog with coverage turned on.
5. **Hosted scenarios.** Run a source check, a coverage record, and a simulated failure against the rehearsal catalog. Then publish v0007 there, repeat, roll back, and restore.
6. **Watchdog and access.** Confirm the overdue alert, refused anonymous access, and the closed private pilot.
7. **Protected preview.** The owner reviews the pages.
8. **Signoff.** Compare speed, job time, database size, and cost, then decide on activation.

## Cost before measurement

| Item | Estimate |
| --- | --- |
| One coverage job a day | About US$0.05 a month before included usage, scaled from the [heartbeat estimate](hosting_and_budget.md#monthly-cost-model) at a one-minute minimum per run |
| One more retained release | About 11 MB of database storage, from the average of four local releases. The free plan allows 500 MB |
| API | No new always-on capacity |

These are projections. On 27 December 2026 the hosted databases used an estimated 85 MB. The size of the four older versions was not readable and is assumed. Actual size, job time, and billed cost have to be read from the hosted accounts in step 8. The limit stays US$5 a month.

To pause daily coverage, turn off `FILING_COVERAGE_LOG` and stop the coverage job. The published cutoff returns and no record is deleted. The rehearsal must prove this.
