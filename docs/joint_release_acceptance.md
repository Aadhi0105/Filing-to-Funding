# Joint acceptance for metric history and daily data

Modules 14A.4 and 14B.4 share one release check. **Both modules are complete.** The [first scheduled production coverage run](#first-scheduled-production-coverage-run) passed at 00:30 UTC on 28 December 2026. The local checks below passed on 27 December 2026. The browser tests also passed on the owner's computer. The private API and daily coverage passed on the hosted rehearsal catalog. So did the v0007 release, rollback, and restore. The final checks passed too. The preview and cost review passed, and the owner approved each public step on the same day. [What is live](#going-live)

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
3. **Rehearsal database. Done, 27 December 2026, with the owner's approval.** v0007 was restored beside the existing databases. [Setup](#hosted-v0007-rehearsal)
4. **Private API. Done, 27 December 2026, with the owner's approval.** `ftf-api-rehearsal-g14-joint` was added with no traffic and reads the rehearsal catalog. All 26 existing requests matched the current version, anonymous access was refused, and Japan history returned both companies. Median and p95 over 20 requests were 0.49 s and 0.60 s, against 0.49 s and 0.64 s for the current version. Japan history took 0.14 s and 0.22 s. The coverage job was then created with its own identity and a login that expires on 10 January 2027. [Stages](#private-api-and-coverage-job)
5. **Hosted scenarios. Passed, 27 December 2026, with the owner's approval.** [Daily coverage](#hosted-coverage-results), and the [v0007 release, rollback, and restore](#hosted-v0007-rehearsal).
6. **Final checks. Passed, 27 December 2026, with the owner's approval.** A day-to-day advance, a safe pause, the overdue alert, and refused anonymous access. [Results and limits](#final-hosted-checks)
7. **Protected preview.** On 27 December 2026 the owner moved the private rehearsal service from `g14a-history` to `g14-joint`, so Vercel previews show v0007 with daily coverage and the Japan chart. Production is a separate service and did not change. The owner confirmed the Japan charts and the research pages. [Findings](#preview-review)
8. **Signoff.** Speed, job time, database size, and cost passed on 27 December 2026. [Measurements](#speed-and-cost). The owner then approved each step under [Going live](#going-live).

## Going live

Each step needs the owner's approval.

1. **Website. Done, 27 December 2026.** [Pull request 46](https://github.com/Aadhi0105/Filing-to-Funding/pull/46) merged as `baa4749`. In a browser, the public Research Tools, Research Briefs, and Japan pages worked on v0006 with no page errors.
2. **Live coverage tables. Done, 27 December 2026, with the owner's approval.** `hosted_coverage.sql` was applied to `ftf_release` in one transaction, which also turned off the rehearsal login. Both tables were empty immediately after migration. The catalog, snapshot list, and last check kept the same fingerprints. The recording function matches the merged file, and differs from the rehearsed copy only by a comment line. The API reader can read coverage records and cannot write them. The coverage logins were disabled at migration time.
3. **Production API. Live, 27 December 2026, with the owner's approval.** `ftf-api-production-g14-joint` serves all public traffic with `FILING_COVERAGE_LOG=1`. All 26 existing and five research requests matched the previous version twice. In the last comparison, median and p95 were 0.49 s and 0.69 s, against 0.48 s and 0.80 s. The release script then reported one failure: it asked the public proxy for `japan/history`, a route the proxy leaves closed on purpose. The page reads it on the server. A browser check showed the Japan chart working, the new Treasury notice, and no page errors. The [script](https://github.com/Aadhi0105/Filing-to-Funding/blob/695a601078189f24be3ae721e23cb37c0d39c521/infrastructure/release_joint.py) now checks the page. Undo with its `rollback` stage, which returns to `g14a-history`.
4. **Daily coverage job.** Created on 27 December 2026 with the owner's approval. It ran twice that day with the owner's approval, in 9 s each. Record 1 extended filing coverage from 20 November to 25 December for all 10 companies with nothing needing attention, and the repeat added no record. The public pages show the new date. Six published results, the catalog, and the last check did not change. The schedule was turned on that day with the owner's approval. Its [first scheduled run](#first-scheduled-production-coverage-run) passed at 19:30 New York on 27 December. Its login works until 27 March 2027, cannot write to the tables directly, and cannot change the catalog. [Script](https://github.com/Aadhi0105/Filing-to-Funding/blob/695a601078189f24be3ae721e23cb37c0d39c521/infrastructure/release_coverage.py) stages: `access` creates a separate identity, password, and 90-day login (`ftf_coverage_runner_b`). `job` creates `filing-to-funding-coverage` with no schedule. `run` records coverage once and checks the public site. `schedule` repeats it at 19:30 New York, 15 minutes after the source check. `pause` stops the schedule and keeps every record. The `alert` stage added one log-based alert for a failed job, a failed trigger, or a filing that needs review, using the same email and subscription as the missed-check alert, and the alert exists. Its first test on 27 December, two minutes after creation, was not seen within five minutes. The second arrived in 38 s, and the owner confirmed an alert email. From [Google's pricing](https://cloud.google.com/products/observability/pricing), alerts of this type appear to carry no charge.
5. **v0007. Published 27 December 2026 at 12:42 UTC, with the owner's review and approval.** The filing date read 24 December for about 45 seconds, until a new source check and coverage run moved it to 26 December. The check reads `ok`, and the Treasury notice is gone. Only the funding rates changed for the 10 companies, and v0006 still replays with its 19 November curve. In a browser, every public page worked. The release log holds one record, and the earlier versions are unchanged. The temporary login works until 30 December and can roll back with `release_update.py rollback`. After that, an administrator can call `activate_release`.

   **How it was prepared.** The owner accepted both limits after all 24 days matched Treasury. The [release script](https://github.com/Aadhi0105/Filing-to-Funding/blob/695a601078189f24be3ae721e23cb37c0d39c521/infrastructure/release_update.py) and its [temporary access](https://github.com/Aadhi0105/Filing-to-Funding/blob/695a601078189f24be3ae721e23cb37c0d39c521/infrastructure/postgres/update_release_access.sql) passed a full local run on scratch PostgreSQL 16 with stand-ins for Google Cloud: missing approval, repeat, failed recovery, failed source check, daily-run window, publication, and rollback. `hosted_release.sql` and the access file were applied to the live catalog that day with the owner's approval. The catalog, snapshots, and last check did not change, and the login started turned off. `prepare` then restored `ftf_api_v0007_c17de104f0ac` beside the live databases (15 MB, 9,454 counted rows). The first `recovery` attempt changed nothing because the script had the wrong job name. It now finds the job by its settings and checks its archive access first. `recovery` then passed the same day. It saved six versions under `backups/v0007-ca3a9156a284fe56/`, moved `filing-to-funding-recovery-g84` to a rebuilt image, and restored v0006 and v0007 in 17 s. That job previously used `backups/v0006-1f0f15a0250e6b67` and image `recovery@sha256:5241f1ad5104…`. Stages: `access`, `prepare` (database beside the live ones), `recovery` (cloud backup, rebuilt image, trial restore), `publish` (public), and `rollback`. The [review script](https://github.com/Aadhi0105/Filing-to-Funding/blob/695a601078189f24be3ae721e23cb37c0d39c521/infrastructure/review_update.py) shows the new rates beside Treasury's current file, asks for each limit, and saves the decision privately. It publishes nothing. On 27 December 2026 Treasury's file had the expected 24 days, and the SEC lists showed no new 10-K, 10-Q, amendment, late notice, or Item 4.02 disclosure for the 10 companies. The owner also accepted that the filing date would step back until the next check.

## First scheduled production coverage run

Cloud Scheduler reported success for `filing-to-funding-daily-coverage` at 19:30 New York on 27 December 2026 (00:30 UTC on 28 December). The schedule was enabled in `us-east4` with the production coverage job as its target. The matching Cloud Run execution `filing-to-funding-coverage-jrnmn` was created at 00:30:00 UTC by the scheduler identity. It completed at 00:30:14 UTC with one successful task, exit code 0, and no retry. [Cloud Scheduler](https://console.cloud.google.com/cloudscheduler?project=filing-to-funding) · [Cloud Run execution history](https://console.cloud.google.com/run/jobs/details/us-east4/filing-to-funding-coverage/executions?project=filing-to-funding)

At 00:30:11 UTC, the task logged `coverage_recorded`, sequence 3, outcome `unchanged`, with no findings. The active snapshot stayed on `v0007` (`c17de104f0ac4ea93bee0a05151faadaba71b7a9728c80deaf8a899c7fbc8d3b`). The source attempt at 00:15:13 UTC succeeded at 00:15:20 UTC. The public catalog reported zero filings awaiting review and SEC coverage through 26 December. The published filing cutoff and the Treasury end stayed on 24 December. The 27 December New York day was still in progress at the time of the job. The live Filed by response for 26 December returned all ten issuers with the expected New York reference date. A request for 27 December returned HTTP 422. Archived `v0006` and `v0004` still replayed 10 and six issuers at their published 19 November cutoffs. [Public catalog](https://filing-to-funding.vercel.app/api/v1/datasets) · [Filed by 26 December](https://filing-to-funding.vercel.app/overview?mode=filed_by&filed_by=2026-12-26)

This was the scheduled quiet-day acceptance check. The release rehearsal covers a controlled later amendment, held review, and rollback. The private analyst pilot was outside this signoff, and its alert dispatch was kept idle during the rollout. Rehearsal cleanup requires separate approval.

## Private API and coverage job

Run each stage from the repository root with `python3 infrastructure/rehearse_joint.py <stage>`. Both images are built from the merged commit `a1476bc`.

| Stage | What it changes |
| --- | --- |
| `check` | Nothing. It confirms the login, Docker, and the settings of the daily source check |
| `api` | Builds the API image and adds it to `ftf-api-rehearsal` with no traffic, then compares it with the current version |
| `access` | Creates a job identity and a stored password. The identity can read that password, the database certificate, and archived source checks. The stage puts the command that turns on the database login on the clipboard. The login lasts 14 days |
| `job` | Builds the job image and creates `ftf-coverage-rehearsal`, with no schedule and no retries |
| `run` | Runs six jobs against the rehearsal catalog and checks the private API after each one. It fails if the live catalog's version or last check changes |
| `remove` | Removes the job, identity, password, and private address, and copies the command that turns the login off. Images stay |

- **Source checks reuse the daily job.** The script names the rehearsal catalog for that run only. The saved job and its schedule do not change. One new check contacts the SEC and the Treasury in the usual way. The simulated failure can send the existing internal alert.
- **Do not start `run` near 19:15 New York.** The daily check would change the live record and fail the comparison.
- **The next deployment to `ftf-api-rehearsal` must remove the rehearsal settings** with `--remove-env-vars FILING_ROLLBACK_DRILL,FILING_COVERAGE_LOG`. Cloud Run keeps them for later versions of that service. Production is a separate service.

The stages passed against a simulated Google Cloud on 27 December 2026. The installed `gcloud` accepted every command, the generated password command worked on a real PostgreSQL server, and a simulated change to the live catalog was caught.

## Hosted coverage results

The owner ran six jobs against the rehearsal catalog on 27 December 2026. The version stayed v0006 and the Treasury date stayed 19 November 2026 throughout.

| Run | Verified through | Last checked, UTC | Source check | Coverage | Job time |
| --- | --- | --- | --- | --- | --- |
| Before | None | 27 Dec, 00:15 | Review required | None | |
| 1. Record coverage | 25 Dec 2026 | 27 Dec, 00:15 | Review required | Extended, record 1 | 13 s |
| 2. Repeat | 25 Dec 2026 | 27 Dec, 00:15 | Review required | No new record | 11 s |
| 3. Simulated failed check | 25 Dec 2026 | 27 Dec, 00:15 | Failed | Unchanged | 17 s |
| 4. Coverage after the failure | 25 Dec 2026 | 27 Dec, 00:15 | Failed | Refused | 10 s |
| 5. New source check | 25 Dec 2026 | 27 Dec, 09:17 | Review required | Unchanged | 16 s |
| 6. Coverage from it | 25 Dec 2026 | 27 Dec, 09:17 | Review required | Unchanged, record 2 | 14 s |

No filing needed attention. "Review required" refers to newer Treasury days. Run 6 did not add 26 December because the check started at 04:17 New York, before that day counts as complete at 06:00. The database holds two records, and the live catalog's data and last check were unchanged. A hosted day-to-day advance has not been shown yet.

## Hosted v0007 rehearsal

Setup finished on 27 December 2026 with the owner's approval. The role works until 3 January 2027. `prepare` restored `ftf_api_v0007_a443040f441e` (15 MB, 9,454 counted rows, filings and Treasury through 24 December). `run` then passed the same day. `infrastructure/rehearse_joint_update.py` publishes the reviewed candidate to `ftf_release_drill` with a placeholder review. That review does not approve v0007 for publication. The final reviewed snapshot will have a different identifier and its own database.

| Stage | What it does |
| --- | --- |
| Permissions | `update_rehearsal_access.sql` adds one role that can create its own database and change the rehearsal catalog. It cannot read or change the live catalog. |
| `access` | Saves a new password in a private file on the Mac and copies the command that turns the role on for seven days |
| `prepare` | Publishes in a private copy of the local catalog, then restores that snapshot beside the hosted releases |
| `run` | Refuses an earlier filing date and a wrong serving version, publishes, repeats, runs a new source check and coverage, rolls back, and restores |
| `remove` | Drops the rehearsal database and the private files after the rehearsal catalog stops listing the version |

Every stage passed locally on PostgreSQL 16, and on 17.12 with the same container commands and a verified certificate. These runs used the small controlled release. The role was denied the live schema, the refresh status, the release history, and new roles. Tests that changed the live catalog view and the archived results were both caught.

| Hosted run | Version | Verified through | Treasury | Result |
| --- | --- | --- | --- | --- |
| Before | v0006 | 25 Dec 2026 | 19 Nov 2026 | |
| Earlier filing date, then a wrong serving version | v0006 | 25 Dec 2026 | 19 Nov 2026 | Both refused, nothing changed |
| 1. Publish with the earlier date allowed | v0007 | None, filings through 24 Dec | 24 Dec 2026 | Published |
| 2. Same request again | v0007 | None | 24 Dec 2026 | Already active |
| 3. Coverage from the old check | v0007 | None | 24 Dec 2026 | Refused |
| 4 and 5. New source check, then coverage | v0007 | 25 Dec 2026 | 24 Dec 2026 | Check `ok`, coverage extended |
| 6. Every company compared with v0006 | v0007 | | | Only the funding curve changed, and the v0006 archive is intact |
| 7. Roll back | v0006 | 25 Dec 2026 | 19 Nov 2026 | Every result matched the start |
| Publish again, then 8. coverage, while rolled back | v0006 | 25 Dec 2026 | 19 Nov 2026 | Both refused |
| 9. Restore | v0007 | 25 Dec 2026 | 24 Dec 2026 | Every result matched step 6 |

The source check took 17 seconds and the coverage jobs 10 to 11. The database holds three release records and three coverage records. The first five versions in the rehearsal history are unchanged, and so is the live catalog. The source check now reads `ok` because v0007 holds every Treasury day available. The rehearsal catalog stays on v0007 for the preview.

## Final hosted checks

**Passed on 27 December 2026 with the owner's approval.**

| Check | Result |
| --- | --- |
| Anonymous access | Every address of the three Cloud Run services answered 403 |
| Schedules | Daily check at 19:15 New York and hourly watchdog are on. None runs the coverage rehearsal |
| Day-to-day advance | A new check left the date alone. Coverage then moved it from 25 to 26 December, a Saturday |
| Pause | The paused version showed v0007's published date and no result changed. The active version kept its records |
| Watchdog | The normal run read the live check. The overdue test sent an alert that reached the subscription 46 seconds after the test started |
| Email | The owner received the same alert by email at 11:08 UTC |
| Live catalog | Unchanged |

**Fixed during this check: alerts had no receiver.** Three hosted alerts were on, but their topic `ftf-hosted-alerts` had no subscription. Pub/Sub removes a subscription after 31 unused days by default, which is the likely cause but is not confirmed. The owner created `ftf-hosted-alerts-review`, which does not expire, and added email to the failed and missed alerts. The review-required alert goes to the subscription only.

Run each stage with `.local/phase2-python/bin/python infrastructure/rehearse_joint_checks.py <stage>`.

| Stage | What it does |
| --- | --- |
| `check` | Reads settings only. Every Cloud Run address must refuse anonymous visitors, no service may have a public caller, the daily check must be on, and one watchdog job and one overdue alert must exist |
| `run` | Records coverage for the next complete day, compares a paused private API with the active one, then runs the watchdog normally and with its built-in overdue test. It waits up to five minutes for the alert |

- **Timing.** `run` stops without changing anything unless a new day is complete. A day is complete at 06:00 New York on the next day.
- **Pause.** The paused version `g14-paused` receives no traffic. Its private address is removed afterwards.
- **Watchdog.** The test uses a made-up time and does not change the live record. The alert is read from the private subscription without acknowledging it.
- **Private pilot.** The script confirms that the pilot refuses anonymous visitors. It does not read the pilot's database, so it cannot confirm admissions.
- **Public site.** On 27 December 2026 the public address returned 404 for API documentation, private, and unknown routes.

Both stages passed on a simulated Google Cloud. Nine faults were each caught: a public caller, an open address, a paused schedule, a date that did not move, a changed live catalog, a pause that kept the date, a pause that changed other results, a missing alert, and a run before 06:00. The script reuses the paused version if it already exists.

## Preview review

The owner's first look, on 27 December 2026, confirmed v0007 and the three dates on the Overview and research pages. It also found three problems. None comes from the v0007 data.

| Problem | Cause | Status |
| --- | --- | --- |
| Research Tools and Research Briefs rejected every request | Their two requests left out the browser's sign-in cookies, so the protected preview refused them. The public site has no sign-in, so it works there | Fixed on the branch. A local copy of the sign-in wall showed the same messages with the old code and results with the new code |
| A brief with a fiscal year and no quarter gave an unclear message | The API needs both. The public site gives the same message | The form now says to choose a quarter or clear the year |
| The Japan page is missing | The two Japan settings exist for production and two older preview branches only | Added on 27 December 2026 with the owner's approval, for this branch's preview only |
| With the sign-in fixed, both research pages said "Public research is unavailable" | The private API never had `FILING_PUBLIC_RESEARCH_ENABLED=1`, which the public API has | [Script](../infrastructure/rehearse_joint_research.py) passed on 27 December 2026 with the owner's approval. The preview now uses `g14-review`. The owner confirmed that both pages work |

The owner confirmed on the second look that the Japan charts work.

The research script adds a private API version, `g14-review`, with no traffic. It runs both pages' requests on v0007, with and without a filing cutoff, and compares v0006 results with the public site. The preview moves to `g14-review` only if every check passes. All five requests worked on v0007 in 0.20 to 0.89 s and matched the public site on v0006. Undo it with `gcloud run services update-traffic ftf-api-rehearsal --project filing-to-funding --region us-east4 --to-revisions ftf-api-rehearsal-g14-joint=100`.

The full browser check then passed on the owner's computer: 42 passed and 7 were skipped, including the public research test that the cloud session's data could not support.

## Speed and cost

The owner ran the read-only [measuring script](../infrastructure/measure_joint_cost.py) on 27 December 2026. Both APIs read v0006, one request at a time, with 20 timed requests per page after three warm-ups.

| Request | Public API, median and p95 | New API, median and p95 |
| --- | --- | --- |
| Company page | 0.48 s, 0.62 s | 0.48 s, 0.59 s |
| Overview | 0.76 s, 0.91 s | 0.74 s, 1.00 s |
| Yield curve | 0.29 s, 0.51 s | 0.29 s, 0.45 s |

All are under the two-second target. The Overview p95 is 0.09 s higher and its median is slightly lower. Twenty requests cannot show whether that is more than normal variation.

| Item | Use in the last 30 days | Monthly estimate after release |
| --- | --- | --- |
| Three API services | 5,108 requests, 1,709 s billed | US$0.05 |
| Hourly watchdog | 720 runs, median 14 s | US$0.85 |
| Daily source check | 36 runs, median 20 s, longest 38 s | US$0.04 |
| Daily coverage job, new | 8 rehearsal runs, median 11 s, longest 14 s | US$0.04 |
| Container images | 0.39 GiB | US$0.04 |
| Stored files and backups | 13 MB | Under US$0.01 |
| Passwords and certificates | 12 stored versions | US$0.72 |
| Schedules | 2, plus 1 to add | US$0.30 |
| **Total at list price** | | **US$2.02 of US$5** |

- **After included usage: about US$0.40 a month.** This is an estimate for the current traffic. It covers stored password versions beyond the six that are free. The other rows fit inside Google's monthly allowances, which are shared across the billing account.
- **Billing report.** 1–27 December shows ₹77.98 of usage, ₹77.98 of savings, and ₹0.00 to pay. The welcome credit stands at ₹28,568 of ₹28,569.
- **Database.** All hosted databases use 98 MB of the 500 MB allowance. v0007 uses 14.2 MB.
- **Not measured.** Supabase data transfer. The API and jobs sent 95 MB in total over 30 days. Supabase's own figure is on its Usage page.
- **Prices.** Read on 27 December 2026 from Google's pages for [Cloud Run](https://cloud.google.com/run/pricing), [Artifact Registry](https://cloud.google.com/artifact-registry/pricing), [Secret Manager](https://cloud.google.com/secret-manager/pricing), and [Cloud Scheduler](https://cloud.google.com/scheduler/pricing). Storage uses a rounded-up US$0.023 per GiB.

**The Google Cloud free trial ends on 22 February 2027.** Google then stops the API and every job unless the billing account is upgraded first, so the public site would lose its data. Resources can be recovered for 30 days by upgrading, and are deleted after that. Google says the remaining credit is kept after an upgrade until it expires. [Google's trial rules](https://cloud.google.com/signup-faqs). The API, source check, and watchdog logins expire on 21 February 2027 UTC, and their [rotation](security_and_access.md) starts by 23 January.

To pause daily coverage, turn off `FILING_COVERAGE_LOG` and stop the coverage job. The published cutoff returns and no record is deleted. The rehearsal proved this on 27 December 2026.
