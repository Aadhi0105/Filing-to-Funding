# Filing-to-Funding roadmap · Phases 14A, 14B and 15

**Status:** Planning handoff for Claude Code and Codex. The scope and ordering below reflect the agreed roadmap. Implementation, infrastructure changes, and production publication each require explicit owner direction. The public analyst workspace rollout is outside these phases.

**Source baseline:** Repository `main` at `cd6a994` when this roadmap was drafted. Use this baseline for context and recheck the current branch and live catalog at the start of each approved module.

## 1. Outcome and order of work

| Phase | Deliverable | Exit condition |
| --- | --- | --- |
| **14A · Metric History** | Chart each qualified Company Explorer metric using its reported period, units, cutoff, and evidence. Apply the same chart to Japan’s supported annual metrics. | The chart, accessible table, and export agree exactly for the selected version and cutoff. Missing observations and accounting boundaries are visible. |
| **14B · Daily Data Freshness** | Clear the U.S. coverage backlog and make verified filing coverage advance on completed, checked days. Use reviewed publication for changes. | A quiet day, a new filing, an amendment, a failed check, and a rollback all produce the expected public state. Measured recurring cost fits the **US$5/month** budget. |
| **15 · International Coverage** | Put U.S. and Japanese issuers in one market-aware Overview, qualify two additional Japanese issuers, then qualify and release one additional market if it passes review. | Existing archives and links replay, new issuers reconcile to filings, and all public values respect their market’s time rules. |

1. Agree on the shared selection contract in section 3. Start **14A.1** and **14B.1**. The first inventories data already published. The second sizes and reconciles the backlog.
2. Build **14A.2 → 14A.3** on existing immutable snapshots while **14B.2 → 14B.3** build and rehearse the coverage and publication workflow in isolation.
3. Run **14A.4 and 14B.4** as a joint release gate. Release compatible API changes before a frontend depends on them. Review hosted activation separately from code merge.
4. Proceed **15.1 → 15.2 → 15.3 → 15.4**. Prepare the region-aware Overview and Japan roster in 15.1. Naming the next market is a decision at the 15.2 gate.
5. The first approved task should be **14A.1 or 14B.1**. A request to complete one module does not authorize the rest of the phases.

## 2. Baseline and feasibility review

| What exists | Consequence for the roadmap |
| --- | --- |
| The public U.S. catalog reported active `v0006`, with both the filing and Treasury coverage ending **19 November 2026**. The latest source check visible in the catalog at review was **26 December 2026 00:15 UTC**, successful with `review_required`. Both coverage flags were stale. The release record describes ten U.S. issuers. | The job is alive, but the serving version is stale. The aggregate review flag can reflect newer Treasury observations, filings, or both. Inspect the archived source-check inventories and independently reconcile the backlog before claiming new coverage. [Live catalog](https://filing-to-funding.vercel.app/api/v1/datasets) · [10-company release](docs/peer_public_release.md) |
| The U.S. API calculates several metrics for the selected period, then returns a nine-period FCF series. Its current CSV includes a `free_cash_flow_history` section. ECharts and an accessible history table already exist. | Reuse the calculations and chart. Multiplying the existing per-period database calls by every metric is a performance risk. Measure one selected, bounded series first. [API calculation](apps/api/company_data.py) · [API and export](apps/api/main.py) · [Chart](apps/web/app/flow-chart.tsx) |
| The U.S. catalog verifies an archived snapshot’s filing cutoff against its immutable manifest. The hosted source job updates refresh status using a narrow role and a lease. Its schedule is documented at **19:15 America/New_York**. | A quiet-day advance requires separate, verified coverage metadata associated with the serving snapshot. The existing job neither qualifies newer statement facts nor promotes a release. Broadening its write grants is a separate security decision. [Catalog reader](apps/api/dataset_access.py) · [Hosted job](pipelines/hosted_source_check.py) · [Refresh runbook](docs/refresh_and_recovery.md) |
| Japan’s `jp-v0002` serves Hitachi and Mitsubishi Heavy Industries for March 2025 and March 2026. The code pairs a bundled baseline with one known reviewed backfill, pins both hashes, and selects different period-specific inputs. | Extending the roster across two years needs versioned multi-period inputs and a compatible read path. Simply adding names to the bundled baseline would change archive identity and leave the other reporting year unhandled. [Japan read path](apps/api/japan.py) · [Japan qualification](docs/japan_dataset_qualification.md) |
| The private analyst pilot is deployed behind IAM with admissions closed and dispatch paused. Vercel serves the public research frontend. | Keep refresh and publication tests isolated from private workspace accounts and production dispatch. Check that existing public and private access boundaries still hold after any approved rollout. [Hosted signoff](docs/hosted_pilot_recovery_and_monitoring.md) |

### Where the proposal is most likely to fail

- **Metric History is feasible for every supported metric, with uneven depth.** Some issuers already lack qualified ratios or compatible trailing inputs. One verified number is a valid observation and a weak trend. A broad filing backfill for chart completeness is a separately sized deliverable. Use published gaps as test cases. [Existing coverage limits](docs/company_explorer.md#local-company-explorer) · [Historical ratios](docs/financial_ratios.md)
- **“Automatically up to today” is a poor guarantee.** EDGAR can accept filings until 22:00 Eastern on ordinary business days, after the current check. Source delays, gaps, and amendments can remain even when a request returns successfully. Promise the **latest completed, verified coverage day**, supported by a recorded check, and display when sources were last checked. During rollout, prefer automatic quiet-day verification plus human-reviewed promotion of changed data. Unattended publication of every new filing is a separate decision after representative examples establish that the validation catches failures. [SEC access and filing hours](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) · [SEC source API](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
- **14B is the largest operational risk.** A scheduled source check is cheaper and simpler than a full restore, validation, backup, and published release every day. Reuse snapshot content on quiet days. Size retained snapshots, database connections and storage, Cloud Run minutes, requests, egress, alerting, and backup retention before committing to a cadence. Use gross estimates as well as billed net spend so trial credits do not mask recurring cost. A Cloud Billing alert is a signal with reporting lag. Demonstrate a safe pause of publishing if cost or health drifts. [Project budget](docs/hosting_and_budget.md) · [Cloud Billing budget behavior](https://docs.cloud.google.com/billing/docs/how-to/budgets)
- **15.1 is more than a page redesign.** The current Japan code only knows one baseline and one backfill input. Plan compatibility and rollback before adding data. A small version-indexed manifest for reviewed Japan packs is the preferred starting point. An international database redesign is justified only if measured limits or qualification requirements rule out extending the existing pattern.
- **The UK is a candidate with a credible starting source.** NSM search distinguishes filing and publication dates and has structured annual reports. Those facts alone do not establish completeness, usable public timestamps, permitted automation, redistribution rights, or sustainable coverage for our metrics. 15.2 can end with *defer the UK* and a documented gap. [FCA National Storage Mechanism](https://www.fca.org.uk/markets/primary-markets/regulatory-disclosures/national-storage-mechanism) · [NSM investor guide](https://www.fca.org.uk/publication/primary-market/nsm-investor-user-guide.pdf#page=12)

## 3. Shared selection and data contract

Use the following as the acceptance contract. Names for new fields and routes are proposals until the owning module records the final API decision. Reuse existing names where they already carry the right meaning.

| Concept | Required meaning |
| --- | --- |
| **Market and issuer** | Market determines the filing and cutoff system. Keep issuer IDs market-qualified. Preserve U.S. CIKs as strings with leading zeroes, and Japan’s TSE code and EDINET ID where evidenced. The display name, issuer market, accounting framework, reporting currency, and debt currency are separate fields. |
| **Reporting period** | Use an actual period end and actual start for flows, alongside an unambiguous fiscal label. A balance is a point in time. Keep quarterly, annual, and trailing cash flows distinct. A balance displayed beside a trailing flow still represents the ending date. |
| **Filing availability** | Keep period end, official filing date, public acceptance or dissemination timestamp when evidenced, eligible market-local date, and retrieval timestamp separately. Preserve the existing U.S. filing-date replay semantics on existing archives. If new evidence exposes a mismatch between official date and actual public availability on a boundary, record the case and agree a versioned rule before changing what replay means. Japan continues to use the verified Tokyo eligibility date and Tokyo end of day. |
| **Immutable dataset** | Version, snapshot ID, and applicable methodology identify the content that was published. Archived membership, bound data, calculations, and original cutoff must be replayable after new releases. Restated figures only appear in a later selection when eligible and supported by that snapshot. |
| **Coverage extension** | An append-only or otherwise auditable record tied to market, serving snapshot ID, issuer roster, verified completed day, source evidence, and run ID. It can extend the active date range for unchanged content. An independent record records when checks ran and any pending review. Never migrate an extension to a different snapshot by inference. |
| **User selection** | Keep market, issuer or roster, selected version and cutoff stable across related calls. Preserve existing U.S. `latest`, `filed_by`, and `platform_snapshot` combinations. Japan has its own version, reporting year, and cutoff. Use the existing stale-pin conflict behavior for inconsistent multi-request reads, including export. Define and test whether a new context pin also includes a coverage-record generation. |
| **Metric point** | Stable metric key, fiscal period, exact decimal or null, unit and scale, quality status, reporting basis and scope, and evidence reference. Carry debt-basis metadata when used and identifiers needed to show the filing or input facts for derived numbers. Keep exact values in tables and exports even if chart rendering rounds them. |

One shared format can display the result. The APIs may still read from different market adapters. Load only the selected market’s content on Overview. A market switch should apply that market’s valid defaults or restore its own saved selection and preserve back-button and share-link behavior. Unknown markets, invalid dates, and unavailable datasets should be distinguishable from a temporary source failure.

Keep the roadmap scope at published metrics and public filing-backed research. New index filters, cross-market rankings or conversion, multi-currency funding, public account signup, and private alert dispatch are separate work. The proposed currency-aware Funding Scenarios belong in Phase 16.3.

## 4. Phase 14A · Metric History

### 14A.1 · Audit historical coverage

**Status: Complete, 26 December 2026.** [PR 34](https://github.com/Aadhi0105/Filing-to-Funding/pull/34)

- **Result.** All 12 Explorer metrics map to an existing calculation, a fixed unit, and an explicit status when withheld. Japan's annual metrics are listed separately. No calculation, API, page, or published data changed. [Coverage report](docs/metric_history_coverage.md) · [Coverage data](docs/metric_history_coverage.csv) · [Evidence cases](testdata/metric_history/cases.json)
- **Hosted read-only verification.** 1,140 public selections with 13,680 metric points from `v0001`, `v0003` (annual), `v0004`, and `v0006` passed the value, status, and lineage checks. All 12 evidence cases passed. All 1,920 `v0006` flow and liquidity points for the four newest peers matched a separate calculation from the reconciled statement evidence.
- **Local verification.** 139 offline Python tests ran, with 111 passed and 28 skipped because they need a database or archived sources. The SQL suites and browser tests were not run.
- **Limitations.** SEC.gov was not reachable, so expected values rely on evidence already reviewed in this repository. `v0002`, the quarterly and trailing views of `v0003`, and local-only `v0005` were not read.
- **Follow-ups.** Close the four contract decisions in the report before finalizing 14A.2 and 14A.3. Backfills and new borrowing coverage are separately sized. Keep automated reads of the public API sequential, since a parallel first attempt coincided with a brief `v0006` outage.

**Deliverable.** A checked metric inventory and targeted coverage report, with independent cases to use as regression fixtures. Start with the Explorer’s period metrics and separately list Japan’s qualified annual metrics.

- Trace U.S. definitions from `selected_metrics()` and `cash_flow()` to [the analytics SQL](database/analytics/metrics). Include operating cash flow, cash capex, FCF, FCF margin, cash conversion, working capital, current ratio, cash ratio, borrowing debt, net borrowing debt, debt-to-assets, and cash-to-debt. Export or report the coverage on the baseline snapshot and representative older archives. Verify the canonical keys and units in those snapshots before finalizing the inventory.
- Track available periods and explicit statuses by issuer, version, period type, basis, and source. Separate unsupported older methodology, missing inputs, incompatible scope, conflicting values, and invalid denominators. Use existing statuses when they fit. Record where quarterly or trailing calculations require compatible cumulative filings and where borrowing metrics require a verified lease basis.
- Select independent evidence cases from [financial methodology](docs/financial_methodology.md), [ratio reconciliation](docs/financial_ratios.md), and [peer qualification](docs/peer_expansion_qualification.md). Include ITW FCF, Dover scope change, sparse coverage for a newer issuer, a borrowing-basis gap, and a version lacking annual support. Obtain an exact expected evidence link and value for each positive case.

**Gate.** Every current Explorer metric maps to an existing calculation and an honest availability policy. Flag backfills or new calculations as separately sized work. Do not infer a zero, trend, or chartable ratio from an absent value.

### 14A.2 · Serve metric history by selection

**Status: Complete, 26 December 2026.** [PR 35](https://github.com/Aadhi0105/Filing-to-Funding/pull/35) The API went live on 26 December 2026. The release record is under 14A.3.

- **Result.** `analysis` and `export.csv` accept an optional `history_metric` for the 12 audited keys. It adds up to nine periods with units, exact values, statuses, scope, and filing facts. No route, proxy rule, stored data, or SQL calculation changed. [Contract](docs/company_explorer.md#metric-history)
- **Prepared snapshots.** On the owner's Mac, all six local versions passed preparation on PostgreSQL 17.12. All 11 metric history tests then passed with none skipped, using `v0001` and `v0006`. Five trailing cash conversion requests for Flowserve took a median of 1.06 seconds, against 1.03 seconds without history. The owner ran these checks and shared the output.
- **Rebuilt test database.** The published dumps are not in the cloud checkout. The value, existing-call, cost, and JIT results below used PostgreSQL 16 and the repository's SQL, with facts rebuilt from public responses. That covers 1,739 of the 2,192 statement observations in `v0006`, plus 806 of 1,044 in `v0001`. The project runs PostgreSQL 17.
- **Values.** All 9,216 metric points for `v0001` and `v0006` matched the published period view, including status, unit, scope, and fact references. Another 432 points matched on either side of an ITW and a Dover filing date.
- **Existing calls.** 456 requests without the new parameter returned the same bytes before and after the change. A stale version pin returns 409. A release change during a request cannot mix versions.
- **Cost.** History adds one connection and 6 to 15 queries. The slowest case tested, trailing cash conversion for Flowserve, took a median of 118 ms against 85 ms without history, and 147 ms against 101 ms straight after a database restart. The largest history was 33 KB.
- **JIT.** With PostgreSQL's default JIT setting, trailing requests took about 2 seconds on the test database, before and after this change. The history query turns JIT off for its own transaction. Three hosted trailing reads for each of two issuers took 0.5 to 0.7 seconds, so the hosted database did not show this delay.
- **Other checks.** 150 offline Python tests ran, with 119 passed and 31 skipped. The new integration tests, the web typecheck, and the web build passed. The SQL suites and browser tests were not run.
- **Limitations.** Query counts, payload sizes, and the timing after a database restart come only from the rebuilt database. Hosted latency with history is unmeasured.
- **API release, 26 December 2026.** With the owner's approval at each stage, the image built from `74df4f4` ran on the private rehearsal service, in a protected preview, on production with no public traffic, and then live. Production serves `ftf-api-production-g14a-history`, image digest `sha256:8668b5664272e1f732823151a5c3b05f1a7b782c02f618c6a413983bd6ec9857`. No setting, access rule, or database changed. The rehearsal service serves the same image.
- **Release checks.** On both services, 25 existing requests returned the same responses as the previous revision, all 12 metrics matched the CSV for two companies, and anonymous access was blocked. The owner ran these checks and shared the output. Afterwards all 13 Explorer browser tests passed on the public site.
- **Speed.** The last check on production measured a median of 0.62 s with history and 0.52 s on the previous revision. The p95 was 0.76 s and 0.69 s.
- **Rollback.** Run `bash infrastructure/release_api.sh rollback` to return traffic to `ftf-api-production-g12-jp2`. The page then shows only free cash flow. This rollback was not exercised on production. [Release script](infrastructure/release_api.sh) · [Release check](infrastructure/release_check.py)
- **Release order.** The owner approved releasing this API before the joint 14A.4 and 14B.4 gate. That gate still applies to the Japan chart and daily data work.
- **Mac checkout.** On 26 December 2026 the owner's checkout was copied from the iCloud-synced Desktop to `~/Developer/Filing-to-Funding`. iCloud had offloaded the old database files, so PostgreSQL could not read them. In the new folder, all six snapshots passed preparation, the 11 metric history tests passed, and the web build passed. Use the new folder for local work. The Desktop copy is kept for now and its database does not start.

**Deliverable.** A bounded, typed history response for one selected metric, with a matching export path and filing provenance.

- Start with the current nine-period bound anchored to the chosen fiscal period. Prefer one optional metric selection on the existing analysis and export contracts if it preserves existing consumers. An explicit bounded history endpoint is acceptable if testing shows that separating work is needed to avoid calculating history for ordinary period reads. Inspect research callers and the [public API proxy](apps/web/app/api/v1/%5B...path%5D/route.ts) before altering the route or response.
- Allowlist stable metric keys. Preserve default FCF, default API fields, and the legacy FCF CSV section for existing calls. Give explicitly selected non-FCF history a documented section and real metric and unit fields. Use the same visibility, SQL calculations, temporal context, and serialization code for chart data and export. Fetch evidence in a bounded batch or use a vetted period and metric drill-down. For any new public route, update only the required proxy allowlist and generated [web types](apps/web/app/api-types.ts).
- Keep money as exact source units on the API. Apply scaling only at presentation. Display ratio multiples as multiples, fractions such as FCF margin as percentages, and signed flows and net debt with their original sign. Keep a missing value and a reported zero distinguishable. Use actual fiscal dates when aligning marks and retain explicit gaps for known missing periods.
- Measure query count, payload bytes, and warm and cold latency for the baseline request and the slowest new metric on a representative archive. Keep the existing statement timeout and public request bounds. Use the measurements to decide between targeted queries and small batches. A regression that exhausts timeout or incurs unacceptable repeat reads blocks the gate.

**Gate.** Assert exact selected-period parity, correct signs, units, precision and missing statuses, consistent version and cutoff pins, and filing references no later than the selection. A latest-version change mid-flow triggers refresh or an explicit conflict and cannot produce a mixed export.

### 14A.3 · Build the chart and metric selection

**Status: Complete, 26 December 2026.** [PR 38](https://github.com/Aadhi0105/Filing-to-Funding/pull/38) The page and the API that serves its metric history are live on the public site.

- **Result.** Company Explorer has one chart with a switch for the 12 audited metrics, starting on free cash flow. The chart, data table, filing evidence, and CSV use the same version, cutoff, and period. The metric stays in the shared link. No API, SQL, or published data changed. [How it works](docs/company_explorer.md#metric-history)
- **Points and gaps.** Choosing a chart point or table row shows that period's filings. The chart states how many periods have a value and explains an empty chart. Lines break at withheld values, missing fiscal periods, and changes of reporting or debt basis.
- **Prepared snapshots.** On the owner's Mac, all 29 browser tests that ran have passed against the six local versions, including all nine new chart tests and all four Explorer tests. Another 15 were skipped because they need optional features. The first run had three failures. One chart test assumed Linux keyboard behavior and was corrected. Two filing assistant tests needed a build with that feature switched on. All three passed on the rerun. The owner ran these checks and shared the output.
- **New browser tests.** The nine tests cover metric switching, cutoff and version changes, chart, table and CSV agreement, one-point and empty charts, a late response, a release change, keyboard use, and a phone layout. Published data has no debt basis change or reported zero, so that test edits a real response.
- **Other checks.** The typecheck and production build passed. After the merge, the live page showed the free cash flow chart and data table for Illinois Tool Works and Dover with no errors.
- **Before the API is deployed.** The page was also run against the API code from before 14A.2. It kept the free cash flow chart, hid the switch, and logged no errors.
- **Limitations.** The page asks for metric history on every period load, which adds the cost measured in 14A.2. No published period is missing between two others, so that break was checked with sample data only.
- **Follow-ups.** Deploy the API, with owner approval, then check the metric switch and measure its speed on the public site.

**Deliverable.** One chart in Company Explorer, FCF initially selected, and a metric switch using the same evidence and export context.

- Generalize [the current chart](apps/web/app/metric-chart.tsx) and [Explorer](apps/web/app/page.tsx). Keep one active chart rather than mounting a chart for each metric. Show selected metric, units, period type, dataset version, and as-of context. Keep the chart selection shareable or define intentional reset behavior for navigation. Handle rapid switches so late results cannot overwrite the current selection.
- Show a point and a count for one valid observation, explain an empty chart, and break lines across missing observations and changes of reporting scope or debt basis. Keep the existing keyboard-accessible data-table path with precise values, end dates, statuses, and filing links. Provide a usable mobile layout without depending on the canvas or hover.
- Clicking a point or its table row should provide the corresponding evidence, or route to an explicitly pinned evidence view for that period. When changing period or market, preserve the valid selection and avoid exposing stale markers or a stale export action while loading.

**Gate.** Browser tests cover metric switching, version and date changes, chart and data-table agreement, one-point and zero-point states, keyboard operation, narrow layout, and selection-specific export.

### 14A.4 · Verify, then release with 14B.4

**Status: Complete, 27 December 2026. Live.** The Japan history chart is public, and the website and API changes are released.

- **What changed.** Six annual Japan measures on the existing chart, from one new read-only API route. The two reviewed years have no common cutoff, so the chart gives each year its own reviewed-through date and does not join them. [Rules and evidence](docs/joint_release_acceptance.md)
- **Checked.** 94 existing Japan responses are unchanged, and the page works without the new API. The API suite ran 84 tests with 29 skipped because they need the full local release. Eight browser tests could not pass on the partial cloud data and also fail on the previous `main`.
- **Full browser check on the owner's computer.** Passed in two runs on 27 December 2026. The first run failed two tests and skipped the debt, refinancing, and public research tests because the check had left those features off. All nine passed once it turned them on.
- **Protected preview.** The owner confirmed the Japan charts and research pages on 27 December 2026. The full browser check passed again, with 42 passed and 7 skipped.
- **Live.** Website through [pull request 46](https://github.com/Aadhi0105/Filing-to-Funding/pull/46), merge `baa4749`. API version `g14-joint`, with the owner's approval. Existing and research responses matched the previous version, and the public pages passed a browser check. [Release steps](docs/joint_release_acceptance.md#going-live)

**Deliverable.** Verification matrix and a release candidate exercising both market experiences with their existing qualified history.

- Cover latest, Filed by date, and explicit archives. Verify before and at a real filing or amendment boundary and verify that a missing scope stays missing. Compare exact API, accessible table, and CSV values, statuses, version, period, and cutoff. Recheck Peer Comparison, Overview, Debt & revolvers, and the manual funding flow for unintended side effects.
- Reuse the chart for Japan’s approved annual metrics in JPY. Use the same Tokyo cutoff across every period being compared. Japan currently has reviewed windows per reporting year. Resolve intervals using verified per-period evidence and report when a period’s coverage ends earlier. Never silently clamp different points to different dates while labeling the chart as one common as-of view. Validate Japan chart and table, and any Japan history export introduced by the module, against the same selection. Do not manufacture Japan quarterly, FCF, or borrowing data to match the U.S. UI.
- Run a production build and protected preview. Capture the versions, date filters, source references, performance measurements, and browser results. Pair this signoff with 14B.4.

## 5. Phase 14B · Daily Data Freshness

### 14B.1 · Close the coverage gap

**Status: Complete, 26 December 2026.** The backlog review qualified the Treasury update later published as v0007. The public release followed on 27 December.

- **Filing backlog.** Empty. All ten companies are verified through 24 December 2026, with no later 10-K, 10-Q, or amendment, and all 268 published filings still match the SEC record. An evidence-backed coverage extension is enough.
- **Treasury backlog.** 24 new observation days, through 24 December 2026. No published 2026 yield changed.
- **Candidate.** `c174271d7868…` adds only those Treasury days to v0006. Its checks, a fresh restore, and read-only access passed before the owner approved the hosted release. Raw evidence remains in the project’s local storage.
- **What changed.** A backlog review, a candidate builder, and scripts to repeat both. The pipeline suite ran 85 tests with 2 skipped. [Evidence and limits](docs/coverage_backlog_review.md)
- **Follow-ups for 14B.2 and 14B.3.** The publisher and the hosted recovery check are fixed to the v0006 dates and Treasury total. The filing and Treasury dates must advance together for the Funding page to use the new rates.

**Deliverable.** An inventoried November 20 onward backlog, a reconciled candidate when needed, and a short operator review showing exactly what can be claimed.

- Start from the live catalog and source evidence, not a calendar guess. Inspect the latest source-check runs for the ten reviewed issuers. Reconcile eligible forms using the current form set in [the SEC backfill](pipelines/backfill_sec.py), currently centered on 10-K and 10-Q plus their amendments. For each later filing, identify the accession, reporting period, availability evidence, facts it affects, and outstanding reconciliation. Keep Treasury backlog and hold reasons separate.
- Keep checks bounded, declare the authorized contact through existing runtime configuration, preserve cooldown and retries, and archive source bytes and capture metadata privately. Create repeatable reviewed manifests with source hashes. Existing coverage includes known conflict and scope rules. A new filing for an existing issuer still needs statement-level validation before it can move the public cutoff.
- Use [candidate preparation](docs/peer_candidate_workflow.md), [reviewed publication](docs/local_dataset_publication.md), and the [refresh runbook](docs/refresh_and_recovery.md). Run applicable financial, historical, and disclosure checks on an isolated candidate and prove restore and read-only access. Document when the backlog only requires an evidence-backed coverage extension.

**Gate.** Report the ten-issuer evidence count, verified interval, relevant unhandled filings, latest qualified Treasury observation, material changes, release/restore evidence, and what remains pending. If any relevant issuer or period cannot be verified, carry the last proven day or hold the release.

### 14B.2 · Verify quiet days and partial checks

**Status: Complete.** The local drill passed on 26 December 2026. The owner enabled live coverage on 27 December. The first scheduled run passed at 00:30 UTC on 28 December.

- **What changed.** An append-only coverage log with one guarded write function, a recorder job, an optional `verified_through` in the API, and page controls and notices that use it. `filing_cutoff`, the snapshot, and its values keep their published identity. [Rules, access, and enabling steps](docs/coverage_extension.md)
- **Gate evidence.** The drill covers quiet days, a partial day, a missing issuer, failed or replaced checks, duplicates and four simultaneous writes, a pending filing, a late arrival, a missing filing, and rollback. The pipeline suite ran 103 tests with 2 skipped. The API suite ran 83 with 29 skipped because they need the full local release. Three coverage browser tests and nine Metric History tests passed.
- **Same content.** 140 successful API responses were identical with and without an extension, apart from the new date field. Reviewed debt notes and Treasury values were not compared because the cloud copy lacks them. The rate request did stay on the published 19 November date.
- **Decisions.** Treasury dates never move with a coverage record. A context pin excludes the coverage record because coverage cannot change a pinned value. The 19:15 schedule is unchanged and verifies the previous New York day.
- **Limits.** The drill used PostgreSQL 16, while the hosted database uses 17. The hosted rehearsal and live recorder subsequently ran on the hosted data after separate approvals. The first scheduled run was a quiet day and preserved the existing coverage date.
- **Follow-up for 14B.3.** Dismissing a notice that proves irrelevant needs a reviewed exception process. Until then it holds coverage.

**Deliverable.** A durable process for advancing active U.S. filing coverage without daily content versions. Implement the proof in a drill before changing any schedule.

- Record source-check success, filing verification, publication status, and Treasury freshness separately. Use the ten-issuer selection for the target snapshot and an explicit time interval. Continue using the existing request pacing and source checks, but test coverage completeness, prior boundaries, late arrivals, and overlapping runs. Document how amended, withdrawn, corrected, or briefly unavailable source records are detected. A count of zero newer accessions is necessary for a quiet day and does not by itself prove completeness.
- Default to a trailing **completed** New York day. Use a check after the full day with a documented buffer and evidence of coverage, or approve a separate schedule change after rehearsal if earlier completion is needed. Handle weekends, holidays, daylight-saving boundaries, source delays, and the difference between filed date and public availability. A successfully checked quiet non-filing day may advance coverage. A success partway through a day may update **Last checked** and still leave **Verified through** on the previous verified day.
- Associate every permitted extension with the active version, snapshot ID, roster, start/end interval, evidence references, and check run. Make duplicate records idempotent and reject a stale lease or changed active snapshot. A controlled publisher or narrowly scoped coverage operation should enforce those checks. Document backward compatibility for the public catalog and update active date validations and UI controls together. Preserve archived `filing_cutoff` metadata and document the new effective active date distinctly. Never grant the public reader or existing source-check role permission to promote snapshots as a shortcut.
- Audit every consumer that currently reads the immutable cutoff, including Explorer, Overview, research pins, CSV, filing history, and funding/Treasury context. An extended SEC date permits no unsourced statement values and no implied Treasury curve extension. Check the existing 36-hour source watchdog and separately surface a persistent review backlog if checks are healthy but coverage is stale.

**Gate.** Demonstrate quiet-day advance with identical financial content and snapshot identity. A partial day, missing issuer, blocked or delayed upstream, duplicate, stale lease, pending relevant change, or active rollback cannot advance unverified coverage. The linked evidence and visible status explain each outcome.

### 14B.3 · Publish changed data with recovery

**Status: Complete, 27 December 2026.** The owner approved and published v0007 after the controlled and hosted rehearsals. The production rollback procedure remains available, and the v0006 archive still loads.

- **What changed.** A candidate builder that extends the active version, a named review, conditional publication for the local and hosted catalogs, a release log that links each change to the previous version and its coverage record, and reviewed dismissal of irrelevant notices. [Process, evidence, and limits](docs/update_release.md)
- **Controlled drill.** One continuous drill covers a positive Treasury update, a late value-changing amendment, failed candidates, a repeated request, and a rollback with the old archives intact. It records the API response at each boundary. The amendment is a controlled fixture. The pipeline suite ran 111 tests with 2 skipped, and the API suite ran 83 with 29 skipped because they need the full local release.
- **Real candidate.** `c174271d7868…` moved the private copy from v0006 to v0007, with both dates at 24 December 2026 and 5,238 Treasury yields. Only the rate response changed. Two bad requests were refused, a repeat added no version, recovery checks passed, and the rollback returned the v0006 responses exactly.
- **Limits.** The drill used PostgreSQL 16, while the hosted database uses 17. The SEC filing download is untested. New AOS, IEX, and LECO filings need reviewed samples first. A revised yield for a published Treasury day stays held.
- **Correction, 27 December 2026.** The first merged version required hosted version numbers without gaps. The hosted catalog never held v0005, so it would have refused v0007. The rule now accepts any newer number, and the drill covers the gap.
- **Separate approvals.** The owner's review of the candidate, its publication, the hosted migrations, and a rebuilt recovery image.

**Deliverable.** A reviewable path from archived evidence through a validated candidate to an approved activation, with hold and rollback behavior.

- For relevant filings or amendments, stage compatible facts with scope, sign, periods, and units. Reuse the current candidate validation, selection and source-link rules. An amendment changes only supported facts when it becomes eligible. Keep original evidence replayable. Use a lookback or exception process for late or corrected disclosures. Document what happens if evidence contradicts an earlier quiet-day claim. Record and correct the claim rather than concealing a coverage regression.
- For Treasury updates, reconcile availability and observation dates independently. When published curve data changes, use the existing versioned publication mechanism and update the applicable rate window. Coordinate release metadata so a Treasury hold is visible and cannot falsely hold or advance a clean SEC status.
- Stage candidate and backup first. Verify snapshot hash, row counts, applicability of methodology, read-only API paths, and security grants. Use a conditional atomic activation on the expected serving state. Support retries and publication without frontend lockstep. Maintain a rollback instruction linking the previous version and the compatible coverage record. Promotion and rollback do not delete backups or rewrite version history.
- Require explicit operator review for the first rollout and for source conflicts, unusual scope, unclear filing availability, or validation failures. Leave the private alert dispatch idle during rehearsals. Quiet-day metadata changes are not data publications and should not dispatch Phase 14 alerts.

**Gate.** Prove one reviewed positive update, a late or value-changing amendment using a real or controlled fixture, a failed candidate, a repeat activation request, and a rollback with a preserved old archive. Capture the expected public response at each boundary.

### 14B.4 · Joint hosted acceptance and cost review

**Status: Complete, 28 December 2026.** The first scheduled production coverage run passed. The public site serves v0007, with SEC filings verified through 26 December and Treasury rates through 24 December 2026.

- **Checked.** Holiday, weekend, part-checked day, failed and missed checks, a late amendment, publication, and rollback, with the page message recorded for each. [Scenario table](docs/joint_release_acceptance.md#daily-data-scenarios)
- **Rehearsal catalog.** Refreshed and extended on 27 December 2026 with the owner's approval. The live catalog was unchanged. [Steps 1 and 2](docs/joint_release_acceptance.md#remaining-steps)
- **Private API.** Added to the rehearsal service with no traffic on 27 December 2026. Existing responses and speed match the current version. [Step 4](docs/joint_release_acceptance.md#remaining-steps)
- **Hosted coverage.** Six runs passed on the rehearsal catalog on 27 December 2026. They covered a first record, a repeat, a failed check, a refusal, and recovery. [Results](docs/joint_release_acceptance.md#hosted-coverage-results)
- **Hosted release rehearsal.** v0007 was published, repeated, rolled back, and restored on the rehearsal catalog on 27 December 2026 with a placeholder review. Only the funding curve changed. [Results](docs/joint_release_acceptance.md#hosted-v0007-rehearsal)
- **Final hosted checks.** A day-to-day advance, a safe pause, the overdue alert, and refused anonymous access passed on 27 December 2026. Alerts had no receiver. They now have a subscription that does not expire, and failed and missed checks also go to the owner's email. [Results](docs/joint_release_acceptance.md#final-hosted-checks)
- **Speed and cost.** Measured on 27 December 2026. Speed is close to the public API's, and the estimate is US$2.02 a month at list price against the US$5 limit. [Measurements](docs/joint_release_acceptance.md#speed-and-cost)
- **Deadline.** The Google Cloud free trial ends on 22 February 2027. The API and jobs stop then unless the owner upgrades the billing account.
- **Live release.** On 27 December 2026 the owner reviewed the candidate and approved publication. Only the funding rates changed, the v0006 archive is unchanged, and a cloud backup of v0006 and v0007 restored in 17 s. [Release record](docs/joint_release_acceptance.md#going-live)
- **Daily coverage.** `filing-to-funding-coverage` runs at 19:30 New York after the 19:15 source check. A failure or a filing that needs review alerts the owner by email, and that alert was tested. The job's login expires on 27 March 2027.
- **Not rechecked at release.** The private analyst pilot. Alert dispatch stayed off.
- **First scheduled run.** Cloud Scheduler triggered the coverage job at 19:30 New York on 27 December (00:30 UTC on 28 December). The single task succeeded. Coverage record 3 returned `unchanged` with no findings, and the live Filed by view accepted 26 December for all ten companies. [Evidence](docs/joint_release_acceptance.md#first-scheduled-production-coverage-run)
- **Separate operations follow-up.** Rehearsal cleanup remains pending owner approval.

**Deliverable.** A protected-preview signoff and an activation decision for the owner.

- Rehearse privately against a copy of the active catalog. Show a completed quiet day, current-day partial check, weekend or holiday, actual or simulated transient failure, successful new filing, late amendment, and old-version rollback. In each case record visible **Verified through**, **Last checked**, any review message, Treasury date, snapshot, and exact evidence behavior.
- Keep the existing job identity, TLS, read-only API and private database controls. Check the public proxy only exposes approved routes. Confirm the watchdog still fires for a missed check and the UI can report review lag separately. Confirm private workspace access and dispatch remain as recorded in the signoff.
- Compare before/after API latency, job runtime, DB and backup footprint, and projected recurring cost against US$5/month. Show included usage and credits separately. Prove a safe pause, confirm previous release restoration, and present evidence and any gaps for explicit approval before public activation.

## 6. Phase 15 · International Coverage

### 15.1 · Shared Market Overview and Japan roster expansion

**Status: Complete and live, 28 December 2026.** The owner approved publication after [PR #47](https://github.com/Aadhi0105/Filing-to-Funding/pull/47) closed the Phase 14 rollout gate and the hosted preview passed. [PR #48](https://github.com/Aadhi0105/Filing-to-Funding/pull/48) merged as `8b35ae1`. The [public Overview](https://filing-to-funding.vercel.app/overview?market=jp) serves four Japan companies under `jp-v0003` alongside the existing U.S. market. [Hosted preview evidence](docs/shared_market_overview.md#hosted-preview-signoff)

- **Production activation.** Vercel deployment `dpl_AzPiFFT4iNyQGsPCyBcazwHmkHH9` enabled the shared Overview and first served the two-company `jp-v0002`. The verified API image was staged on `ftf-api-production-g151-live` with zero default traffic. After the archive, cutoff and access checks passed, the service routed 100% to the new revision. The active Japan snapshot ID is `3922c7ac54210ccdf706b28814a4424b23c4b81767ee1d9cd3ff9b722404f49c`. U.S. `v0007` remained active.
- **Live checks.** All four cards opened the expected filing evidence and agreed with the comparison table. Both reporting years passed day-before and day-of checks for all issuers. Hitachi's 31 July 2025 amendment became visible on that day and preserved the original cash figure. The API rejected dates beyond the reviewed window. Switching markets preserved the Tokyo cutoff and the U.S. selection.
- **Archives.** The browser replayed U.S. `v0004` and `v0006` and Japan `jp-v0001` and `jp-v0002`. Seven archived or pinned API responses matched the prior production revision byte for byte, and both Japan archive IDs were preserved. The legacy Japan route still works, and the public proxy still keeps the Japan history route private.
- **Rollback target.** The existing `ftf-api-production-g14-joint` revision remains available and serves `jp-v0002` when selected. The shared website was verified with that API before activation. Its tagged endpoint was used for the archive comparison after activation. Production traffic was left on the new revision.

**Deliverables.** One public Overview with a **United States | Japan** selector, and a reviewed Japan release candidate with Hitachi, Mitsubishi Heavy Industries, Mitsubishi Electric, and MinebeaMitsumi if both additions reconcile.

- Model region and filing market separately. The visible selector is two labeled choices at launch, backed by Americas → United States and APAC → Japan. Use a route state such as `/overview?market=jp` once the URL convention is selected. Honor existing U.S. links without a market parameter. Keep existing Japan URLs working with their snapshot, year and Tokyo cutoff. Resolve settings independently for each market and use the explicit market in queries, cache keys, navigation, errors, and exports.
- Reuse the U.S. company card layout in [the Overview UI](apps/web/app/research-workspace.tsx). Place Hitachi and Mitsubishi Heavy Industries into that grid in preview before expanding the roster. Show TSE code, company name, fiscal period, units, evidence link and filing status. Show annual operating cash flow, working capital and current ratio in Japan, and the existing quarter-based FCF cards in the U.S. Carry material accounting scope notes into the card or linked detail. Keep Japan’s [side-by-side table](apps/web/app/international/japan/japan-liquidity.tsx) as a detail view, with a company link focused on the correct filing evidence.
- At a selected cutoff earlier than an issuer’s filing, identify the issuer and indicate that the filing is unavailable. Omit its figures from both the card and the comparison table. Show fiscal period, filing time or date where known, reviewed-through date and local cutoff separately. Label annual values and JPY scale visibly. Avoid a combined USD and JPY ranking.
- Prepare an architecture note before extending [the Japan catalog](apps/api/japan.py). Prefer version-indexed reviewed manifests with immutable period payload hashes and explicit issuer and reviewed-through boundaries. Keep the original `jp-v0001` and `jp-v0002` identities and behavior. Load a successor as a separate version, validate its payload before activation, support rollback, and check the API and frontend feature flags and proxy boundaries together. Retain the old route during compatibility validation.
- Qualify **Mitsubishi Electric (TSE 6503)** and **MinebeaMitsumi (TSE 6479)** for March 2025 and March 2026. They passed an initial source screen only. Match EDINET identity and each report to the correct company. Check original statutory filing, available date and evidence, report period, consolidated IFRS scope, units, page or fact references, amended or replaced reports, and restrictions on reused source material. Reconcile cash and equivalents, current assets, current liabilities, and operating cash flow, then derive working capital and current ratio from matching eligible values. Keep raw copies and evidence manifests within approved project storage and publish only qualified values and citations under the reviewed terms. [Mitsubishi Electric filings](https://www.mitsubishielectric.co.jp/investors/data/negotiable-securities/) · [MinebeaMitsumi March 2025 filings](https://www.minebeamitsumi.com/investors/disclosure/filings/2025/) · [MinebeaMitsumi March 2026 filings](https://www.minebeamitsumi.com/investors/disclosure/filings/2026/)
- Adapt [the Japan reconciler](pipelines/ingest_japan.py) to multiple reviewed issuer-period inputs without relaxing evidence checks. Store review expectations independently from parser outputs. Validate a rerun, a missing or misidentified input, a synthetic value-changing amendment, and the known Hitachi March 2025 amendment whose filing history changed without changing the displayed facts. **IHI and NSK are reserved for later qualification.**

**Gate.** In protected preview, switch markets in both directions. Open each issuer’s evidence and verify cards and detail values at the same market cutoff. Replay Japan’s existing March 2025 July 30/31 amendment boundary and the March 2026 original filing boundaries. Replay the previous Japan snapshots and representative U.S. archives with the same evidence as before. If one new issuer falls short, report the specific gate and obtain approval before releasing a reduced roster.

### 15.2 · Qualify the next market

**Deliverable.** A source and cohort decision record, with a go, defer, or stop recommendation.

- Start with the FCA NSM for the UK. Find a small industrial candidate group, propose two annual periods, and demonstrate the needed statement values and source links on original filed documents. Compare issuer identity, listing and filing jurisdiction, accounting framework, market time zone and calendar, and units.
- Demonstrate a safe publication or eligible-date rule with at least one original-and-amendment pair or document why real amendment coverage is unproven and use a fixture to test mechanics. Separate public availability from the date an issuer submitted the report. Record timestamp precision and evidence. Test versions, corrections and source disappearance where the source allows.
- Review programmatic access and usage limits, terms for captured and published material, stable source links, exact statement access, and a relevant official currency-specific benchmark with observation and availability rules. Demonstrate an affordable means to retrieve and retain evidence. A public search interface alone does not establish a supported bulk connector.
- Do not select or advertise UK coverage based on its name or available reports. The owner approves the market and pilot scope after reviewing the evidence. A blocked source leads to a documented defer or investigation of another candidate.

**Gate.** Every proposed metric and date claim has an evidenced source and scope. Manual ingestion is a valid pilot if repeatable and permitted. A market with no trustworthy replay date or unresolved publication terms does not enter the public selector.

### 15.3 · Ingest and reconcile a small cohort

**Deliverable.** A reproducible, versioned candidate with a proposed **two to four issuers** and **two annual periods each**, adjusted only if the approved qualification establishes a different valid scope.

- Reuse the reviewed manifest and provenance pattern with a thin source-specific adapter. Keep raw evidence separate from normalized facts. Record source versions, retrieval time, document identity and amendment chain, public eligible date, exact values, units, scope and evidence location. Keep the first slice on qualified liquidity metrics and publish metric-level gaps with reasons.
- Reconcile against independently checked expected values from the original reports. Verify derived working capital and current ratio from eligible underlying balances. Resolve or quarantine conflicts. Derive dates in the market’s approved time zone. Prevent a later report, corrected data or benchmark from appearing earlier than its own eligible date.
- Prove deterministic re-import and replay, identity and duplicate validation, useful error behavior, extension to one more issuer through a reviewed manifest, and bounded cost. Record archive hashes and reproduction instructions.

**Gate.** The candidate matches reviewed counts and source values, withstands a missing or corrupt input, and is stable across reruns. Preserve the existing U.S. and Japan routing and access boundaries.

### 15.4 · Preview, publish and rehearse rollback

**Deliverable.** A preview signoff and, after explicit approval, a public version with verifiable rollback.

- Stage a protected preview with separate market identity, units, periods, date controls, freshness labels, card evidence and historical links. Do not show the new selector option until the active catalog and frontend are compatible. Validate archived and current selections for the three markets, direct linked evidence, and malformed, stale, or unavailable inputs.
- Capture the candidate archive hash, manifest, source references, checks, cost evidence and signoff. Verify backup retrieval with an isolated restore. Rehearse disabling the new market or restoring the previous active pointer while U.S. and Japan continue serving. The restoration procedure must identify the active market version and coverage after rollback.
- Request release approval with the exact roster, data scope, known gaps and rollback target. After any approved activation, smoke-test the public market selector, active and archived versions, date boundaries and evidence. Record the verification with commit and PR links.

## 7. Verification and agent handoff

### Verification commands

Follow [local setup and OpenAPI generation](docs/company_explorer.md#verify) and any applicable `AGENTS.md` before editing. `apps/web/AGENTS.md` is Git-ignored, so it is present only in checkouts that already have it. Use the repository’s pinned dependencies and local Postgres setup. Run focused tests while iterating and capture full relevant results before a release. The commands below use the activated project Python environment.

~~~sh
python3 -m unittest discover -s apps/api/tests
python3 -m unittest discover -s pipelines/tests
FILING_TEST_LOCAL_API=1 python3 -m unittest discover -s apps/api/tests
npm --prefix apps/web run typecheck
FILING_BROWSER_CHANNEL=chrome npm --prefix apps/web run test:e2e
NEXT_TELEMETRY_DISABLED=1 npm --prefix apps/web run build
~~~

The local API suite needs prepared read-only snapshot databases. Browser tests need the correct local processes, fixtures, and feature flags. Read the suite setup before enabling debt or Japan checks. Run SQL validations in an isolated candidate or restored database using [the project’s check instructions](docs/financial_methodology.md) and [peer release checks](docs/peer_release.md). Record the commands actually run, dates and version pins tested, skipped tests, and why. A passing test that skipped data-dependent assertions does not satisfy a data release gate.

| Area | Start with these tests | Add focused regression cases for |
| --- | --- | --- |
| U.S. metrics and public UI | [Explorer API](apps/api/tests/test_explorer_api.py), [public boundary](apps/api/tests/test_public_boundary.py), [Explorer browser](apps/web/tests/explorer.spec.ts), [period SQL](database/tests/fiscal_period_metrics.sql), [filing revisions](database/tests/filing_revisions.sql) | Selected metric parity, sparse coverage, preserved legacy CSV, stale pins, decimal precision, scope and cutoff boundaries |
| Freshness and release | [Refresh](pipelines/tests/test_refresh_dataset.py), [hosted source check](pipelines/tests/test_hosted_source_check.py), [watchdog](pipelines/tests/test_hosted_heartbeat.py), [publication](pipelines/tests/test_publish_dataset.py) | Quiet day vs partial day, delayed or corrected filings, independent Treasury status, complete roster, lease/pointer races, dry runs, rollback and old archives |
| Japan and regional Overview | [Japan ingest](pipelines/tests/test_ingest_japan.py), [Japan API](apps/api/tests/test_japan.py), [Japan browser](apps/web/tests/japan-pilot.spec.ts), [peer expansion browser](apps/web/tests/peer-expansion.spec.ts) | Multi-issuer and multi-year compatibility, unavailable filings in cards and details, evidence links, market switching, failed catalog load, old routes |
| Hosted regression | [Performance and release readiness](docs/performance_and_release_readiness.md), [public release](docs/peer_public_release.md), [private pilot signoff](docs/hosted_pilot_recovery_and_monitoring.md) | Preview and production separation, public request bounds, no access widening, latency and budget, backup and rollback, private dispatch stays paused |

### Handoff between Claude Code and Codex

1. Confirm the authorized module, current branch and clean baseline before editing. Review existing work and preserve the owner’s local repository as the source for Git. Use separate branches or serial ownership when two agents would touch the same files or generated types. Assign one owner to the shared selection contract so the API and UI do not evolve separately.
2. Give the next agent the module ID, base commit and branch, exact scope, prerequisite evidence, file/symbol entry points, any contract choices still open, and expected verification. Keep sample manifests, dumps and secrets in their authorized location. Commit only approved code, documented methodology and safe fixtures or evidence pointers.
3. In the handoff record include migration or release compatibility, rollback instructions, test commands and results, evidence, remaining risks, and the actual deployment status. Scope one reviewable PR to a module or tightly related pair. A merge, protected preview and live release are independently verified milestones.
4. Escalate decisions that change public semantics, broaden IAM or data access, exceed the budget, alter provider terms, require new resources, reduce the approved issuer roster, or widen the phase. If feasibility depends on one of these, finish unaffected work and record the precise blocker.
5. **Merge rule, set by the owner on 26 December 2026.** A merge to `main` automatically deploys the public Vercel site. After an authorized module's checks pass, an agent may merge its completion PR without asking only when `Roadmap.md` is the sole changed file. For a PR that changes any other file, including code, tests, or other docs, report the checks and ask the owner before merging. Include the roadmap update in the module's PR while that PR is still under review. This rule does not authorize starting a module, any other deployment, cloud changes, or wider access.

### Decisions to close in the approved implementation

| When | Decision evidence |
| --- | --- |
| Before 14A.2 | Coverage audit, backward compatibility for default FCF and CSV, final history contract and performance baseline |
| Before any 14B activation | Backlog inventory, definition of a complete day, source-specific evidence, overlap and late-arrival handling, where active coverage is recorded, rollback, and measured cost |
| Before 15.1 Japan rollout | Reviewed successor pack approach, preserved snapshot identities and URLs, reconciled values for each candidate and year, Tokyo boundary checks |
| Before 15.3 | Approved market, source access and use, selected cohort and periods, reproducible date and amendment evidence |
| Before 15.4 public rollout | Protected-preview report, exact version and source catalog, restore and rollback results, operator ownership, budget, explicit approval |

## 8. Acceptance examples for both implementers

Run these against the pinned archive or an isolated fixture where indicated. Record observed and expected values, the date and time zone used, the data and coverage identities, and applicable source references. For synthetic cases, assert the behavior without encoding the synthetic figures into any production manifest.

| Case | Expected outcome |
| --- | --- |
| **U.S. filing boundary** | Select ITW FY2026 Q2 in a snapshot containing the expected filing. On 5 August 2026 New York time the quarter’s flows are unavailable. On 6 August the documented values are **US$723M operating cash flow**, **US$92M capex**, and **US$631M FCF**. Selecting each chart metric should agree with that period’s row and source lineage. [Verified reconciliation](docs/financial_methodology.md#reconciled-examples) |
| **Ratios and zero** | The same ITW period displays a **14.67% FCF margin** at presentation precision, with the exact underlying ratio in the output. In a separate fixture, a reported zero is plotted as zero. A missing or invalid ratio has a null value and explanatory status. [Ratio reconciliation](docs/financial_ratios.md#reconciled-results) |
| **Discontinuity and archive** | A known Dover reporting scope change breaks the line at its boundary and carries explanatory evidence. An earlier U.S. archive with unsupported annual methodology shows its own status. A newer active release cannot backfill a selected archive. |
| **Cutoff advances on a quiet day** | Start with a synthetic active snapshot through day D. A reviewed complete check of day D+1 with no relevant changes advances only verified coverage. The payload, immutable manifest, version, methodology, filing citations and financial values retain their identity. A same-day request partway through D+2 can advance the last-check timestamp while the verified full day remains D+1. |
| **Source success with review pending** | A newly detected filing remains unpublished until validated. The UI shows review pending without implying that all relevant facts are available. When activation succeeds, replay before the filing’s eligible date still excludes it. A narrower Treasury-only hold shows a Treasury status and leaves proven SEC coverage independently reportable. |
| **Failed, overlapping or discarded check** | An incomplete issuer set, stale lease, or active snapshot changed during verification does not attach a new coverage record to a different snapshot. The last good public data loads. A job that ran but failed validation differs from a job that was missed entirely. |
| **Publication race or rollback** | An export opened from a stale chart selection must fail with an explicit refresh path or resolve the originally pinned data. It cannot export the new snapshot under the old chart’s label. A rollback restores the old serving identity and only its compatible coverage. |
| **Japan March 2025 archive** | On 30 July 2025 Tokyo time, the Hitachi amendment is absent. On 31 July, the amendment appears in filing history while the four original fact values and citations stay unchanged. Compare the archived detail view with the new Overview cards at the same selection. [Japan replay evidence](docs/japan_dataset_qualification.md#acceptance-cases-for-122) |
| **Japan March 2026 filing boundary** | The existing Hitachi report becomes eligible on 22 June 2026 and Mitsubishi Heavy Industries on 24 June 2026. A pre-filing card has no figures or source link to the future report. Older snapshots keep their historical cohort. For each new issuer, add equivalent day-before and eligible-day assertions using its verified dates. [Existing filing boundaries](docs/japan_pilot.md#114--local-release-and-cross-market-rules) |
| **New market qualification stops** | If a representative filing has only a submission timestamp and no defensible public availability evidence, or its reuse terms remain unresolved, record the gap and keep the new market out of the public selector. Complete the U.S. and Japan regression checks independently. |
