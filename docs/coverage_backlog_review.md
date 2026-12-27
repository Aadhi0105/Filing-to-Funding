# Coverage backlog review, 20 November to 24 December 2026

The ten released companies filed no 10-K, 10-Q, or amendment in this interval. The filing backlog needs an evidence-backed coverage extension and no new statement facts. Treasury published 24 new observation days, which are staged in a private candidate. The public site still serves v0006, with both cutoffs at 19 November 2026.

## Evidence

The review reads the source check archived by the hosted job at 00:15 UTC on 26 December 2026, run `210b23c5a2254a4d8e721bfa802bceca`. The owner ran the review on 26 December and shared the output.

| Check | Result |
| --- | --- |
| Companies covered | 10 of 10 |
| Verified interval | 20 November through 24 December 2026, New York filing dates |
| Later 10-K, 10-Q, or amended filings | 0 |
| Late-filing notices, transition reports, or 8-K Item 4.02 disclosures | 0 |
| Published filings that still match the SEC record | 268 of 268 |
| Latest Treasury observation | 24 December 2026 |
| New Treasury observation days | 24. The only weekday without one is Thanksgiving, 26 November |
| Published 2026 Treasury days that still match the source | 222 of 222 |

A second download from Treasury on 26 December had the same SHA-256 as the archived file.

## Rules for a verified day

- A New York day counts after 06:00 the next morning. EDGAR accepts filings until 22:00, so a check at 19:15 can verify only the previous day.
- The slowest company sets the date for all ten.
- A later filing or related disclosure stops coverage on the day before it was filed.
- A published filing that is missing or changed, or an earlier filing that was never reviewed, holds coverage at the published date.
- Treasury gaps and revised yields are reported separately. They never move the filing date.

## Candidate

Candidate `c174271d78683ba202da6fef0a2013c1abc261daa89cec232ee161d1361a4181` was built from the v0006 archive on the owner's computer. It proposes a filing cutoff and Treasury end of 24 December 2026.

| Coverage | v0006 | Candidate |
| --- | ---: | ---: |
| Companies | 10 | 10 |
| SEC filings | 268 | 268 |
| Qualified statement observations | 2,192 | 2,192 |
| Treasury observation days | 1,722 | 1,746 |
| Treasury yields | 5,166 | 5,238 |

- Every published row, table definition, and calculation is unchanged. The only additions are 72 yields and their source record.
- The Treasury curve is correct on all 37 days from 19 November through 25 December, including weekends and holidays.
- The Treasury history and peer checks passed on v0006. The statement conflict, filing revision, and peer checks passed on the candidate. The peer check pins the v0006 total of 5,181 Treasury rows, so the candidate run expects 5,253 and changes nothing else.
- The backup restored into a second empty database with identical contents and passed the same checks. The API reader could read it and had no write access.

The packet stays in the ignored `.local` folder with its evidence, checksums, and database backup.

## Repeat the review

The first command reads the private archive in Google Cloud. The second uses temporary local databases. Neither publishes anything.

```sh
bash infrastructure/review_backlog.sh
bash infrastructure/build_coverage_candidate.sh
```

If the review finds nothing and Treasury has no new days, only the coverage date can advance. If it finds a filing, use the [candidate workflow](peer_candidate_workflow.md) to qualify its statements first.

## Before publication

- When this review ran, [the publisher](../pipelines/publish_dataset.py) fixed both cutoffs at 19 November 2026 and had no path for this candidate. Module 14B.3 adds one. [Update release](update_release.md)
- [The hosted recovery job](../pipelines/hosted_recovery.py) runs the peer check with the v0006 Treasury total, so it would have rejected the candidate. Module 14B.3 changes the check to set aside reviewed additions first.
- The Funding page limits its Treasury date to the filing cutoff. Extending Treasury alone would leave it on 19 November rates.

## Limits

- The review compares filing records. It does not download the financial statements again or look for revised XBRL values in filings that are already published.
- It uses the latest archived check. The earlier checks were counted, not reviewed one by one.
- Treasury days before 2026 were not compared with the source again.
- Rockwell filed a prospectus supplement and a term sheet (forms 424B5 and FWP) in the interval. They do not change published figures. New debt terms would need the separate debt-note review.
