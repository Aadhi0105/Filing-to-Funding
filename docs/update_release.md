# Update release and rollback

Module 14B.3 publishes later filings and Treasury days as a new version, after review, with a way back. It is proven in a disposable database and in a private copy of the owner's catalog. The owner published the first update, `v0007`, on 27 December 2026. [Release record](joint_release_acceptance.md#going-live) Every later update needs its own review and approval.

## Path from evidence to release

| Step | Command | Changes what readers see |
| --- | --- | --- |
| 1. Download and review the latest check | `bash infrastructure/review_backlog.sh` | No |
| 2. Capture a waiting filing, only when there is one | `python -m pipelines.prepare_update_candidate capture <folder> --accession <number>` | No |
| 3. Build and check the candidate | `python -m pipelines.prepare_update_candidate build <folder>` (add `--with-filings` after step 2) | No |
| 4. Rehearse it on a private copy | `bash infrastructure/rehearse_update.sh` | No |
| 5. Print the limits, then complete the review file | `python -m pipelines.release_update_candidate <candidate>` | No |
| 6. Publish to the local catalog | Add `--decision <file> --expected-version v0006 --publish` | Local only |
| 7. Restore it beside the hosted releases | `python -m pipelines.hosted_release prepare` | No |
| 8. Publish it on the hosted catalog | `python -m pipelines.hosted_release publish` | **Yes** |

Every candidate names the exact version it extends. Both catalogs refuse it if a different version is serving. Version numbers come from the local catalog. The hosted catalog accepts any newer number, because it never held v0005. The hosted commands use the rehearsal catalog unless `--catalog-schema ftf_release` is given.

Publishing needs a named reviewer, notes, and acceptance of each printed limit. A `hold` or unfinished review stops the release.

## What a candidate may change

- **Filings.** Each new filing passes the existing statement qualification, then a separate comparison with SEC Company Facts. A mismatch stops the build.
- **Amendments.** A value may change only for a period and measure that the new filing reports, and only from its filing date. An earlier **Filed by date** keeps the earlier value. Every changed value is listed in the packet and becomes a limit to accept.
- **Late filings.** A filing dated inside an interval already published or verified is added with its true filing date and marked as late. If the coverage log had already claimed that day, the log records `corrected` and keeps the earlier claim.
- **Treasury.** Treasury is reviewed on its own. If a published yield changed or the file cannot be read, the packet reports `treasury_status: held` with the reason, and clean filings can still proceed. A Treasury hold never moves the filing date.
- **Published rows.** They must stay identical. Checks that pin the original totals run with the update's own rows set aside inside a transaction that is always rolled back.

## Retries, failures, and rollback

| Event | Result |
| --- | --- |
| The candidate fails a check, or its file is damaged | Nothing is saved to the catalog. The serving version stays |
| The database copy cannot be prepared | Same |
| The same request is sent again | `already_active`, with no second version |
| A different version is serving | Refused |
| Readers already see a later verified filing date than the candidate offers | Refused, unless the earlier date is explicitly approved |
| Rollback | Only the active version changes. Versions, archives, and the coverage log stay |
| Publishing a version again after rolling it back | Refused. Reactivating it needs a new approval |

`release_log` records each hosted change: both versions and snapshots, the verified date and coverage record that readers had before it, the reason, and the database login. It cannot be edited.

To roll back the hosted catalog, read the last row of `release_log` for the previous version, then run:

```sh
python -m pipelines.hosted_release activate --catalog-schema ftf_release \
  --expected-version v0007 --version v0006 --reason "Who approved this and why"
```

The verified date returns to the last one recorded for that version, because coverage belongs to one snapshot. For the local catalog use `python -m pipelines.refresh_dataset activate --version v0006 --expected v0007`. The API reads the catalog on each request, so neither direction needs a website deployment.

## Dismiss an irrelevant notice

An 8-K or late-filing notice holds coverage until it is reviewed. `hosted_coverage.sql` adds an append-only `coverage_exceptions` table where an administrator records `dismissed` with a reviewer and reason, or later `reinstated`. A 10-K, 10-Q, or amendment cannot be dismissed. It needs a reviewed release.

## Rehearsal evidence

`pipelines/tests/test_update_release.py` runs the whole path on a small controlled release: ten companies, 268 filing records, one company's statements, and one Treasury day. The amendment is a made-up 10-Q/A for Hubbell. Hubbell did not file it. The table shows Hubbell's third-quarter free cash flow and the 10-year yield returned by the API.

| Boundary | Version | Filing cutoff | Verified through | Free cash flow | 10-year yield |
| --- | --- | --- | --- | --- | --- |
| Before | v0001 | 19 Nov 2026 | None | $213.8M | 5.04% (19 Nov) |
| Treasury update published | v0002 | 24 Dec 2026 | None | $213.8M | 5.01% (24 Nov) |
| Same request repeated | v0002 | 24 Dec 2026 | None | $213.8M | 5.01% |
| Quiet day verified | v0002 | 24 Dec 2026 | 25 Dec 2026 | $213.8M | 5.01% |
| Candidate failed three ways | v0002 | 24 Dec 2026 | 25 Dec 2026 | $213.8M | 5.01% |
| Late amendment published | v0003 | 27 Dec 2026 | None | $194.8M | 5.01% |
| Same version, filed by 9 Dec 2026 | v0003 | 27 Dec 2026 | None | $213.8M | 5.01% |
| Rolled back | v0002 | 24 Dec 2026 | 25 Dec 2026 | $213.8M | 5.01% |
| Restored | v0003 | 27 Dec 2026 | 28 Dec 2026 | $194.8M | 5.01% |

The old archives passed their checksums at the end, and v0001 still returned its original response after the first update. Four deliberate faults, introduced one at a time, each made the rehearsal fail.

```sh
FILING_COVERAGE_DRILL_DSN='host=/tmp port=55499 user=admin dbname=postgres' FILING_DRILL_PG_BIN=/usr/lib/postgresql/16/bin \
  python -B -m unittest pipelines.tests.test_update_release
```

`infrastructure/rehearse_update.sh` does the same with the real candidate on the owner's computer. It copies the catalog, publishes there, compares every company's responses, repeats, rolls back, and removes the copy. It stops if the real catalog changed.

The owner ran it on 27 December 2026 with candidate `c174271d7868…`, and it passed.

| Boundary | Version | Filing cutoff | Treasury date | 10-year yield |
| --- | --- | --- | --- | --- |
| Before, and after two refused requests | v0006 | 19 Nov 2026 | 19 Nov 2026 | 5.04% |
| Published in the copy | v0007 | 24 Dec 2026 | 24 Dec 2026 | 5.04% |
| Rolled back | v0006 | 19 Nov 2026 | 19 Nov 2026 | 5.04% |
| Restored | v0007 | 24 Dec 2026 | 24 Dec 2026 | 5.04% |

Only the funding rate response changed. A repeat returned `already_active`. The restored archive passed five recovery checks with 268 filings, 2,192 statement observations, and 5,238 yields over 1,746 days. The rehearsal used a placeholder review, which does not approve publication.

## Limits

- The filing download in step 2 has not been run against the SEC. The amendment test supplies the files directly.
- AOS, IEX, and LECO filings are refused because their statements need reviewed samples first.
- A revised Treasury yield for a published day stays held. There is no path yet to publish the revision.
- The drill used PostgreSQL 16. The hosted database uses 17. The hosted rehearsal and the live release both passed on it.
- `publish_dataset.py` is part of the v0006 methodology record, and this module edited it. Existing archives still verify, but rebuilding v0006 from its captures would produce a new snapshot ID.

## Steps completed for v0007

1. Complete the owner's review of the real candidate with [the source review script](https://github.com/Aadhi0105/Filing-to-Funding/blob/695a601078189f24be3ae721e23cb37c0d39c521/infrastructure/review_update.py).
2. Refresh the hosted drill catalog, then apply `hosted_coverage.sql` and `hosted_release.sql` with `-v schema=ftf_release_drill`.
3. Prepare, publish, repeat, and roll back on the drill catalog, and compare the private API responses.
4. Rebuild the recovery job image, because the old one rejects any update.
5. Repeat on the live catalog after approval with [the release script](https://github.com/Aadhi0105/Filing-to-Funding/blob/695a601078189f24be3ae721e23cb37c0d39c521/infrastructure/release_update.py). Alert dispatch stayed off.
