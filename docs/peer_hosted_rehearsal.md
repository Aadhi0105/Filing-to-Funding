# Ten-company hosted rehearsal

On 3 December 2026, the verified `v0006` backup was restored over TLS to an isolated Supabase database and registered in the private Cloud Run rehearsal catalog. The restore matched the archived snapshot identity and row counts, including 10 issuers, 268 SEC filings, 2,192 qualified statement observations, 5,166 Treasury yields, and eight reviewed debt notes. The temporary restore login was disabled after the read-only grants were in place. [Local release record](peer_release.md)

The private API verified the company list, filing history, and original SEC citations for all ten issuers. The four new companies each returned 27 qualified filings. The checks also verified Xylem's filing-date boundary, a CSV export, Flowserve's unavailable quarterly cash ratio, and replay of the six-company `v0004` archive. IAM denied the anonymous request to the rehearsal endpoint. [Cloud Run rehearsal service](https://console.cloud.google.com/run/detail/us-east4/ftf-api-rehearsal?project=filing-to-funding)

## Hosted source check

The old Treasury XML download returned HTTP 404. The checker now reads Treasury's official annual CSV and checks the required 2-, 5-, and 10-year yields and the published coverage date. The XML files in existing immutable snapshots remain usable for replay. The hosted checker selects the reviewed issuer cohort from the catalog and records the count it checked. [Treasury rates table](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve&field_tdr_date_value=2026)

The successful private run completed on **4 December 2026 at 00:11 IST**. Its archived receipt contains SEC submissions for all ten issuers. The job found **zero newer SEC filings** and **Treasury data through 2 December 2026**. It returned `review_required` for the newer Treasury observations, with a successful source-check timestamp. The reviewed `v0006` cutoff remains 19 November 2026. [Private source-check execution](https://console.cloud.google.com/run/jobs/executions/details/us-east4/filing-to-funding-refresh-g84-vct8v?project=541217278254)

The repaired scheduled job completed at **00:18 IST** and checked the six issuers in the public catalog. It recorded a fresh successful source check and flagged the same newer Treasury observations for review. [Scheduled checker execution](https://console.cloud.google.com/run/jobs/executions/details/us-east4/filing-to-funding-refresh-768gm?project=541217278254)

During this rehearsal the live demo served `v0004`. The private catalog served `v0006` and retained `v0004` for replay. [Subsequent public release](peer_public_release.md)
