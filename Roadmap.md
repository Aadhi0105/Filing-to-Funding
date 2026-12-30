# Filing-to-Funding roadmap · Phases 14A, 14B, 15 and 16

**Status:** Planning handoff for Claude Code and Codex. The scope and ordering below record approved constraints and proposals awaiting approval. Implementation, infrastructure changes, and production publication each require explicit owner direction. The public analyst workspace rollout is outside these phases.

**Source baseline:** This roadmap was drafted against `main` at `cd6a994`. The UK qualification and earlier cross-market planning used `4c6e44a`. The governed pipeline plan uses `5c916c4`, after Phase 15.7 and the UK corrections guide update. Recheck the latest GitHub `main`, roadmap status, and live catalog at the start of each approved module.

## 1. Outcome and order of work

| Phase | Deliverable | Exit condition |
| --- | --- | --- |
| **14A · Metric History** | Chart each qualified Company Explorer metric using its reported period, units, cutoff, and evidence. Apply the same chart to Japan’s supported annual metrics. | The chart, accessible table, and export agree exactly for the selected version and cutoff. Missing observations and accounting boundaries are visible. |
| **14B · Daily Data Freshness** | Clear the U.S. coverage backlog and make verified filing coverage advance on completed, checked days. Use reviewed publication for changes. | A quiet day, a new filing, an amendment, a failed check, and a rollback all produce the expected public state. Measured recurring cost fits the **US$5/month** budget. |
| **15 · International Coverage** | Put U.S. and Japanese issuers in one market-aware Overview, expand Japan to four issuers, and release a ten-issuer UK pilot. Extend UK history to FY2020–FY2025 in 15.5. | Every released UK issuer reconciles to original reports with eligible dates and permitted evidence links. All ten UK company charts and evidence tables agree. Existing U.S., Japan and UK archives still replay. |
| **16 · Governed Data Pipeline and Semantic Layer** | Prove a shared Bronze, Silver and Gold workflow and versioned metric rules in preview for one issuer per market, using current ratio and working capital. | Reproduce both metrics from evidence through API, chart and export. Verify eligibility dates, archive replay and recovery, then record a decision on production adoption. |

1. Agree on the shared selection contract in section 3. Start **14A.1** and **14B.1**. The first inventories data already published. The second sizes and reconciles the backlog.
2. Build **14A.2 → 14A.3** on existing immutable snapshots while **14B.2 → 14B.3** build and rehearse the coverage and publication workflow in isolation.
3. Run **14A.4 and 14B.4** as a joint release gate. Release compatible API changes before a frontend depends on them. Review hosted activation separately from code merge.
4. **15.1–15.4 are complete.** The public Overview includes the expanded Japan roster and ten UK companies for FY2024–FY2025. **15.5 is complete.** The live UK Overview and company charts now cover FY2020–FY2025.
5. **15.6A is complete and live.** It corrected the UK history as `uk-v0003`. **15.6B is complete and live.** All 24 companies open in Company Explorer. **15.6C is complete and live.** The three markets share one filing history, and Japan Pilot is retired. **15.7 is complete and live.** It makes the shared layout consistent.
6. With 15.7 complete, the next planned sequence is **16.1 → 16.2 → 16.3 → 16.4**. Agree on the data and metric contracts first, prove Bronze and Silver from existing evidence, then verify Gold and the governed read path in isolation.
7. Review the Phase 16 evidence before choosing the next scope. [Cross-market comparison and funding](#deferred-work--cross-market-comparison-and-funding-analysis) remain deferred without a phase number. An [AI proposal](#draft-proposal--ai-assisted-evidence-review-and-research-access) is an initial draft, not approved work.
8. Start only the module the owner authorizes. Roadmap approval, code merge, preview signoff and production activation are separate milestones.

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
- **The UK is the approved next market with a credible starting source.** NSM search distinguishes filing and publication dates and has structured annual reports. Those facts alone do not establish completeness, usable public timestamps, permitted automation, redistribution rights, or sustainable coverage for our metrics. 15.2 can end with *defer the UK* and a documented gap. [FCA National Storage Mechanism](https://www.fca.org.uk/markets/primary-markets/regulatory-disclosures/national-storage-mechanism) · [NSM investor guide](https://www.fca.org.uk/publication/primary-market/nsm-investor-user-guide.pdf#page=12)

## 3. Shared selection and data contract

Use the following as the acceptance contract. Names for new fields and routes are proposals until the owning module records the final API decision. Reuse existing names where they already carry the right meaning.

| Concept | Required meaning |
| --- | --- |
| **Market and issuer** | Market determines the filing and cutoff system. Keep issuer IDs market-qualified. Preserve U.S. CIKs as strings with leading zeroes, and Japan’s TSE code and EDINET ID where evidenced. The display name, issuer market, accounting framework, reporting currency, and debt currency are separate fields. |
| **Reporting period** | Use an actual period end and actual start for flows, alongside an unambiguous fiscal label. A balance is a point in time. Keep quarterly, annual, and trailing cash flows distinct. A balance displayed beside a trailing flow still represents the ending date. |
| **Filing availability** | Keep period end, official filing date, public acceptance or dissemination timestamp when evidenced, eligible market-local date, and retrieval timestamp separately. Preserve the existing U.S. filing-date replay semantics on existing archives. If new evidence exposes a mismatch between official date and actual public availability on a boundary, record the case and agree a versioned rule before changing what replay means. Japan continues to use the verified Tokyo eligibility date and Tokyo end of day. UK `uk-v0001` uses the Companies House registry receipt day in London. |
| **Immutable dataset** | Version, snapshot ID, and applicable methodology identify the content that was published. Archived membership, bound data, calculations, and original cutoff must be replayable after new releases. Restated figures only appear in a later selection when eligible and supported by that snapshot. |
| **Coverage extension** | An append-only or otherwise auditable record tied to market, serving snapshot ID, issuer roster, verified completed day, source evidence, and run ID. It can extend the active date range for unchanged content. An independent record records when checks ran and any pending review. Never migrate an extension to a different snapshot by inference. |
| **User selection** | Keep market, issuer or roster, selected version and cutoff stable across related calls. Preserve existing U.S. `latest`, `filed_by`, and `platform_snapshot` combinations. Japan has its own version, reporting year, and cutoff. Use the existing stale-pin conflict behavior for inconsistent multi-request reads, including export. Define and test whether a new context pin also includes a coverage-record generation. |
| **Metric point** | Stable metric key, fiscal period, exact decimal or null, unit and scale, quality status, reporting basis and scope, and evidence reference. Carry debt-basis metadata when used and identifiers needed to show the filing or input facts for derived numbers. Keep exact values in tables and exports even if chart rendering rounds them. |

One shared format can display the result. The APIs may still read from different market adapters. Load only the selected market’s content on Overview. A market switch should apply that market’s valid defaults or restore its own saved selection and preserve back-button and share-link behavior. Unknown markets, invalid dates, and unavailable datasets should be distinguishable from a temporary source failure.

Keep Phases 14A through 15 scoped to published metrics and public filing-backed research. Section 7 applies this contract to a bounded governed pipeline pilot. The [deferred work](#deferred-work--cross-market-comparison-and-funding-analysis) retains eligible comparisons, currency conversion and currency-aware Funding Scenarios. Index filters, broad cross-market rankings, blended debt portfolios, public account signup and private alert dispatch remain separate work.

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

### 15.2 · Qualify the United Kingdom

**Status: Completed 28 December 2026.** The owner approved the UK, the ten companies, both annual periods, the access workflow, the figure and date rules, and leaving the GBP benchmark out of the first release. This module changed documentation only. No UK data has been ingested, deployed or published. All 20 issuer-periods have now been read from original annual reports, including Essentra and Marshalls FY2024. The figures, page references, presentation differences, source terms and five approved decisions are in the [UK qualification record](docs/uk_dataset_qualification.md). The review recommends the UK as the next market with bounded manual collection. A public release still depends on completing source, rights, reconciliation, and replay checks. This roadmap records the findings and the owner’s minimum roster requirement.

**First release.** At least **10 fully qualified companies**, with audited consolidated annual reports for the years ended **31 December 2024 and 31 December 2025**. Start with GBP-reporting UK industrial and infrastructure issuers with London Main Market ordinary shares. Check UK-adopted international accounting standards and the consolidated group scope in each report. Model Europe as the region and the UK as the filing market, with exchange, reporting currency and debt currency held separately.

| Candidate | Ticker | LEI | Companies House number | Useful coverage or review case | Report evidence |
| --- | --- | --- | --- | --- | --- |
| Spirax Group | SPX | `213800WFVZQMHOZP2W17` | `00596337` | Steam and thermal engineering. Cash pooling, overdrafts and a tagged original report. | [FY2024](https://www.spiraxgroup.com/en/investors/results-reports-and-presentations/2024-digital-annual-report) · [FY2025](https://www.spiraxgroup.com/en/investors/results-reports-and-presentations/2025-digital-annual-report) |
| IMI | IMI | `2138002W9Q21PF751R30` | `00714275` | Fluid and motion control. Cash, overdrafts and assets held for sale. | [FY2024](https://www.imiplc.com/media/hyld141s/imi-ara-2024.pdf) · [FY2025 rendition](https://financialfilings.com/filings/imi-plc/annual-report-esef/2026/33556340/) |
| Weir | WEIR | `549300KDR56WHY9I3D10` | `SC002934` | Mining equipment. Historical issuer-name continuity and short-term deposits. | [FY2024 filing history](https://find-and-update.company-information.service.gov.uk/company/SC002934/filing-history) · [FY2025](https://www.global.weir/globalassets/investors/reporting-centre/2026/annual-report/weir-2025-annual-report.pdf) |
| Morgan Advanced Materials | MGAM | `I4K14LL95N2PHDL7EG85` | `00286773` | Specialist materials. IFRS 5 discontinued operations and comparative presentation. | [FY2024](https://www.morganadvancedmaterials.com/media/r3tgmk5m/morgan-advanced-materials-2024-annual-report.pdf) · [FY2025](https://www.morganadvancedmaterials.com/media/tznobfqa/morgan-advanced-materials_annual-report-2025.pdf) |
| Essentra | ESNT | `5493007MOZNA03BVNE96` | `05444653` | Industrial components. Original FY2024 values read. Assets held for sale sit outside its current-asset total. | [FY2024 lead](https://financialfilings.com/filings/essentra-plc/annual-report/2025/5815997/) · [FY2025](https://a.storyblok.com/f/288893663143939/x/e527b66540/32845-essentra-ar2025-interactive.pdf) |
| Genuit Group | GEN | `2138005IF1N2RKJ6KO18` | `06059130` | Water, ventilation and building systems. A baseline for the balance and flow checks. | [FY2024](https://www.genuitgroup.com/wp-content/uploads/2025/04/Genuit-ARA24.pdf) · [FY2025](https://www.genuitgroup.com/wp-content/uploads/2026/04/Genuit_AR25_Hyperlinked_260413.pdf) |
| Marshalls | MSLH | `213800S21IFC367J5V62` | `05100353` | Building and landscaping products. Tagged FY2025 report. Original FY2024 values read from the statutory copy. | [FY2024 filing history](https://find-and-update.company-information.service.gov.uk/company/05100353/filing-history) · [FY2025](https://www.marshalls.co.uk/media/pwodwvwl/grp-marshalls-plc-annual-report-accounts-2025.pdf) |
| Keller Group | KLR | `549300QO4MBL43UHSN10` | `02442580` | Geotechnical engineering. Project working capital and joint-venture disclosures. | [FY2024](https://investors.keller.com/~/media/Files/K/Keller-IR/reports/2025rep/keller-group-plc-annual-report-2024.pdf) · [FY2025](https://investors.keller.com/~/media/Files/K/Keller-IR/reports/2026rep/keller-group-plc-annual-report-2025.pdf) |
| Travis Perkins | TPK | `2138001I27OUBAF22K83` | `00824821` | Builders’ merchant. A value-changing cash-flow comparative across annual report vintages. | [FY2024](https://www.travisperkinsplc.co.uk/media/uc0oz433/travis-perkins-plc-2024-annual-report.pdf) · [FY2025](https://www.travisperkinsplc.co.uk/media/d5fp1kob/travis-perkins-annual-report-2025.pdf) |
| Costain Group | COST | `213800PKIJBZ2EDTKC88` | `01393773` | Infrastructure delivery. Restricted cash and joint-venture scope. | [FY2024](https://www.costain.com/media/glch3maq/costain-annual-report-2024.pdf) · [FY2025](https://www.costain.com/media/5sthahwm/ara-2025-final_for-web.pdf) |

**Reserves.** [Forterra](https://www.forterra.co.uk/investors/) and [Morgan Sindall](https://www.morgansindall.com/investors/reports-and-presentations) are candidates for the same qualification process. Check their original reports, evidence rights, publication history, and listing status before substitution. Recheck corporate actions and listing status for the final cohort. The initial screen set aside Rotork, Bodycote, and Vesuvius because of announced acquisitions. Bunzl and Hill & Smith introduce reporting-currency changes that would widen the first cohort’s scope. [Rotork notice](https://www.lse.co.uk/rns/ROR/offer-update-satisfaction-of-regulatory-conditions-wc6nj8cbblk21xt.html) · [Bodycote notice](https://www.lse.co.uk/rns/BOY/recommended-cash-acquisition-of-bodycote-plc-wfv3l2lpmoxxcmm.html) · [Vesuvius notice](https://www.rhimagnesita.com/rhi-magnesita-announces-recommended-cash-and-share-acquisition-of-vesuvius/) · [Bunzl FY2025 report](https://www.bunzl.com/media/5msdlthc/bunzl-annual-report-2025.pdf#page=199) · [Hill & Smith currency notice](https://www.lse.co.uk/rns/HILS/change-in-reporting-currency-ggsb0o2qbr57wx9.html). If only nine companies pass, qualify a reserve or hold the release.

#### Sources and what remains open

| Source | Use | Requirements for the next gate |
| --- | --- | --- |
| [FCA National Storage Mechanism](https://www.fca.org.uk/markets/primary-markets/regulatory-disclosures/national-storage-mechanism) | Verify annual disclosure identity, structured original, deposit and publication metadata, and corrections when available. Start with LEI, financial report type and period. | The [investor guide](https://www.fca.org.uk/publication/primary-market/nsm-investor-user-guide.pdf) describes manual search and exports. The documented submission interface serves disclosure providers. A supported bulk reader remains unqualified. Review approved access, the [NSM terms](https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf) and [acceptable use](https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf) before deciding what evidence to collect or retain. |
| Issuer investor relations and issuer notices distributed by a Primary Information Provider | Verify that the exact audited report became public, and link readers to the issuer-hosted report or a permitted disclosure copy. | Record the notice and report together. Check stable URLs and reuse permission. Keep the report’s earliest verified publication distinct from preliminary results, board approval, a later upload and the registry receipt. |
| [Companies House](https://find-and-update.company-information.service.gov.uk/) and [GLEIF](https://api.gleif.org/) | Match LEI and registration, reconcile historical legal names, and recover corroborating statutory copies. | Verify parent versus subsidiary, document period, consolidated versus standalone accounts, and actual file type. A registry receipt is evidence of statutory filing only. Check trading and listing status separately. |
| [Bank of England yield curves](https://www.bankofengland.co.uk/statistics/yield-curves) | Candidate GBP market context from 2-, 5- and 10-year nominal UK government spot yields. | Record curve, compounding basis, tenor, observation, actual or conservatively evidenced availability, and revision vintage. Clear exact-series [reuse terms](https://www.bankofengland.co.uk/legal) before public display. Keep the GBP benchmark and any dependent calculator presets gated independently from the annual filing release. |

The initial review located original-report materials for the cohort and read all four metrics from original-report content or its rendition for 18 of 20 issuer-periods. Essentra and Marshalls FY2024 were corroborated using the later comparative. The 28 December review read both originals and found the same values. Tagged packages demonstrate feasibility for [Spirax FY2024](https://find-and-update.company-information.service.gov.uk/company/00596337/filing-history/MzQ3MDc2NTQzNmFkaXF6a2N4/document?format=zip&download=1) and [Marshalls FY2025](https://find-and-update.company-information.service.gov.uk/company/05100353/filing-history/MzUyMzcwMjA0N2FkaXF6a2N4/document?format=zip&download=1). This evidence does not establish a common extraction template, verified original versions, or complete NSM timestamps for every row. NSM click-through acceptance and a full roster-wide metadata review remain open. Prefer issuer or authorized provider links on public cards because NSM restricts deep linking. Use only permitted, attributed facts and public links. Keep source bytes and internal identifiers in authorized evidence storage.

#### UK cutoff, metrics, and review requirements

- **Metric contract.** Reconcile the consolidated balance-sheet cash and cash equivalents line, current assets, current liabilities as a positive magnitude, and net cash flow from operating activities. Retain the source label, currency, scale, period, consolidation scope and any qualifier. Keep operating cash flow distinct from the cash-flow statement’s closing cash balance, cash generated before tax and issuer-adjusted measures. Document cash pooling and overdraft netting, restricted cash, assets held for sale and discontinued operations. Derive working capital and current ratio from the same eligible balances. Suppress the ratio with a reason when the denominator is zero, missing, or invalid. Qualify new FCF, maturities and revolving facilities separately.
- **Historical replay.** For `uk-v0001`, the cutoff is **Received by registry (London)**. Include a report from the end of the `Europe/London` calendar day Companies House received it. A cutoff on the receipt day includes the report. The preceding day withholds it. Keep registry receipt, fiscal period end, report identity, first publication date where verified, any NSM deposit time, retrieval time and reviewed-through date separate. Test the day before receipt, the receipt day and both London clock changes. First-publication replay is deferred to a later verified version. Preserve receipt-day replay for `uk-v0001`. [UK date decision](docs/uk_dataset_qualification.md#date-decision)
- **Version evidence.** Travis Perkins’s FY2024 full-report notice is dated 2 April 2025, one day after its results announcement. The original FY2024 net operating cash flow is **£222.5m** and is eligible from **3 June 2025**, when Companies House received the FY2024 report. Travis Perkins announced publication of its FY2025 report on **17 March 2026**. That report presents a **£277.4m** FY2024 comparative after moving specified interest payments from operating to financing cash flows. The FY2025 report arrived at Companies House on **9 June 2026**, so the comparative is eligible in `uk-v0001` from the end of that London day. Display it separately alongside the original. Coverage of same-report replacements remains unproven for this cohort. Test a synthetic original and replacement, a metadata-only correction, a withdrawal, and a lost source link with a recoverable permitted copy. [FY2024 notice](https://www.lse.co.uk/rns/TPK/travis-perkins-publication-of-the-annual-report-and-accounts-2024-bomq34542pgpbxy.html) · [FY2024 statement](https://www.travisperkinsplc.co.uk/media/uc0oz433/travis-perkins-plc-2024-annual-report.pdf#page=137) · [FY2025 notice](https://tools.eurolandir.com/tools/Pressreleases/GetPressRelease/?ID=7919929&companycode=uk-tpk&lang=en-GB&v=) · [FY2025 statement](https://www.travisperkinsplc.co.uk/media/d5fp1kob/travis-perkins-annual-report-2025.pdf#page=121) · [Registry receipt evidence](docs/uk_dataset_qualification.md#evidence-ledger)
- **Affordability.** The bounded review used free sources. Price the ongoing manual audit and evidence retention before promising a UK daily coverage cadence. Record reviewer time and identify who handles missing documents, ambiguous timestamps, and late corrections. A check time and a verified-through date describe different facts.

**Source restriction found on 28 December.** [Investegate's terms](https://www.investegate.co.uk/terms-of-use) prohibit automated access and republication without written permission. Do not use it as a source or public link. The qualification record describes the correction and the publication dates that still need manual lookup.

**Gate to 15.3: met on 28 December 2026.** The owner approved the UK, the two annual periods, and the permitted access and reuse workflow. The owner authorized 15.3 later that day. Open work carried into 15.3 includes the 20 publication dates, Costain’s FY2024 statutory filing, unread reuse terms, a repeat listing and corporate-event check, and a second reading of the figures. Carry the owner’s ten-company minimum into the acceptance criteria. Record remaining qualifications as specific work in 15.3. A public launch requires all original report checks, evidenced eligible dates and permitted public links. The owner approved omitting the GBP benchmark from the initial release.

### 15.3 · Ingest and reconcile the UK cohort

**Status: Completed 28 December 2026.** The candidate holds 10 issuers, 20 original reports, 80 sourced figures and 40 derived figures. Every figure matches the statutory copy, and 48 also match the issuer’s own PDF. The owner chose Companies House receipt days for the first release, labelled as such. First-publication days are deferred to a later version. The [15.3 record](docs/uk_dataset_qualification.md#phase-153--candidate-dataset) has the identity, checks and reproduction steps. Local verification passed 132 pipeline tests and 88 API tests, with 22 and 29 skipped because they need private evidence or a database. The five skipped UK evidence tests passed separately with the evidence folder. No API, database, deployment or public route has changed. The owner confirmed by hand that no report was replaced or withdrawn and that all ten companies remain listed. No source was given, so 15.4 repeats and documents those checks before release. The second reading used a separate method but not a separate person.

Build a reproducible, versioned candidate for at least **10 issuers × 2 audited annual periods**. A smaller private sample can prove the method. Release acceptance uses the full cohort.

- Reuse the reviewed manifest and provenance pattern with a thin source-specific adapter. Keep raw evidence separate from normalized facts. Record source identity and version, immutable digest, resolution and retrieval dates, eligibility metadata and evidence location. Distinguish repeated copies, revised reports, and later comparative observations. Independently validate the tagged context, period, scale and sign against the rendered statement, including untagged report inputs if their evidence is permitted.
- Reconcile at least **20 original issuer-periods, 80 sourced figures and 40 derived observations**. The [15.2 record](docs/uk_dataset_qualification.md) holds one reading of all 20 originals. Complete an independent second reading. Keep the ledger of registry receipt days across the whole roster, resolve known scope and vintage differences, and verify any replacements or withdrawals against their own eligibility. Make expected values independently reviewed inputs for reconciliation. Hold failed entries out until resolved.
- Prove deterministic re-import and replay, identity and duplicate validation, useful error behavior, extension to another qualified issuer through a reviewed manifest, and bounded review time and storage. Validate that a missing or corrupt original cannot create a new version. Record archive hashes and reproduction instructions. Preserve the existing U.S. and Japan market routing, public data, and access boundaries.

**Gate.** The immutable candidate reproduces all qualified counts and source values, withstands missing and malformed inputs, and replays the London boundary and comparative cases. Each of the 20 report periods has a verified disclosure and permitted evidence link. At least 10 issuers pass independently.

### 15.4 · Preview, publish and rehearse rollback

**Status: Completed and public, 28 December 2026.** `uk-v0001` is live in the shared [Overview](https://filing-to-funding.vercel.app/overview?market=uk) with ten companies and the years ended 31 December 2024 and 2025. Reports were reviewed through 28 December 2026.

- **Approvals.** The owner signed off the protected preview and the hosted switch-off rehearsal, reported all ten companies clear on the London Stock Exchange website, and approved the release request.
- **Local and private checks.** API and pipeline tests passed, with the database and private-evidence tests skipped. The private API returned 16 unchanged U.S. and Japan answers and passed day-before and day-of checks for all 20 UK reports. The archived evidence rebuilt the candidate exactly in an isolated folder, and the owner's Mac holds all 66 source files, checked by fingerprint.
- **Activation.** The API moved first to `ftf-api-production-g154-uk`, after 21 unchanged U.S., Japan and research answers. [PR 53](https://github.com/Aadhi0105/Filing-to-Funding/pull/53), merge `e6c5d5f`, then deployed the website with the UK off. `FILING_UK_MARKET=1` was set for Production last.
- **Public checks.** All 20 reports passed the date-boundary and value checks, and all 20 Companies House links opened. Invalid dates, years, versions and snapshots returned 422, 404 or 409. Browser tests passed (12 passed, 2 skipped) across the three-market selector, both UK years, the mobile layout and the U.S. and Japan archives. Six U.S. and Japan answers, four of them archived, were identical before and after. One UK request failed just after the switch, and its status was not captured. The full repeat had no unexpected errors.
- **Rollback.** Set `FILING_UK_MARKET=0` for Production and redeploy, then run `infrastructure/release_uk.py rollback` to return to `ftf-api-production-g151-live`. The active versions are then U.S. `v0007` and Japan `jp-v0003`, with no UK market. The website switch-off was rehearsed on the protected preview. The API rollback command has only been simulated. **Outdated since 15.5:** that API target would now remove all UK data. Use [the current undo steps](docs/uk_market_preview.md#undo-a-uk-release).
- **Known gaps.** Registry receipt dates are later than the companies' own publication. Both readings of the figures came from the same assistant, with no second human check. New or replaced UK reports are not detected automatically, and no review cadence or owner is set. A second copy of the source files on separate storage is unconfirmed. The cost estimate is about US$0.01 per 1,000 UK page views, from list prices and not a bill.

[Full preview, check and release record](docs/uk_market_preview.md)

Deliver protected UK preview signoff and, after explicit approval, a public version with verifiable rollback.

- Stage a protected preview with **United Kingdom** under Europe in the shared Overview, GBP annual units, the **Received by registry (London)** cutoff, market-specific freshness and evidence. Verify at least **10 qualified issuer cards** and their filing evidence for both annual periods. Confirm that the cutoff on the day before each annual report’s Companies House receipt withholds its figures and that the receipt day includes them. The roster minimum applies to the dataset. At an earlier cutoff, issuer identities may be visible while their figures remain unavailable.
- Wait for a compatible API catalog and frontend before enabling the public selector option. Validate current and archived contexts for all three markets, direct evidence links, and clearly distinguish malformed requests from unavailable or stale data.
- Capture the candidate archive hash, manifest, source references, checks, cost evidence and signoff. Verify backup retrieval with an isolated restore. Rehearse disabling the new market or restoring the previous active pointer while U.S. and Japan continue serving. The restoration procedure must identify the active market version and coverage after rollback.
- Request release approval with the exact roster, data scope, known gaps and rollback target. Require at least **10 signed-off companies**. A candidate with fewer must wait for a qualified substitute. After any approved activation, smoke-test the public market selector, active and archived versions, date boundaries and evidence. Record the verification with commit and PR links.

### 15.5 · UK Annual History and Company Charts

**Status: Complete and live.** Superseded by `uk-v0003` in [15.6A](#156a-correct-the-uk-history). At release the public UK catalog served `uk-v0002` with ten issuers and FY2020–FY2025 annual history. Companies House supplied 40 original reports for FY2020–FY2023. The snapshot contains 60 company-years, 240 statement inputs and 120 derived values. Its identity is `aa6098c193d2c0537cb03e1eb3a2921e82d79155e3de1c3b8c6b180f2b0ae26b`. `uk-v0001` remains selectable with the original identity `1b10503b5bcfabb399dcfd67dc5c4febb819a5686b6814bf1980558345184965`. [Live UK Overview](https://filing-to-funding.vercel.app/overview?market=uk) · [Normalized snapshot](pipelines/uk_history_candidate.json)

**Release.** The owner approved publication after protected preview verification. [PR #58](https://github.com/Aadhi0105/Filing-to-Funding/pull/58) packaged the exact reviewed snapshot in the API image and merged at `f6a75d9`. Cloud Run served `g155-uk-compat` while the website rolled out, keeping `uk-v0001` active and supporting the chart requests. Vercel deployment `dpl_EiUXwaQk1JF8Ar7DjoghcvKm2sjE` became ready on the production alias before API traffic moved to `ftf-api-production-g155-uk-history`. The two revisions denied anonymous direct requests. Restore the former UK catalog and charts by routing the production API back to `ftf-api-production-g155-uk-compat`. The earlier `g154-uk` revision remains available for emergency recovery.

**Live evidence.** The production API replayed all 60 reports on the day before and the day of London registry receipt. All 360 chart values and source links matched the reviewed data in the live browser. Marshalls’ FY2020 cash of £103.707m was withheld on 9 June 2021 and available on 10 June. The archived Travis Perkins and historical Essentra comparative checks passed. The public website returned the same 19 archive responses as before release, covering the archived UK, U.S. and Japan catalogs and the Tokyo cutoff. The U.S. still serves `v0007` and Japan still serves `jp-v0003`.

**Recovery evidence.** The 121-file backfill evidence package was restored locally and rebuilt the same candidate without the API key. Archive SHA-256 begins `95e4355793f5e0df`. The source PDFs and credential stay outside Git. The protected preview measured a 13 KB history response at a median 0.21 seconds across 12 samples. Using the joint release pricing, the additional request is estimated at approximately $0.006 per 1,000 company-chart visits before included usage. This is a request-cost estimate based on measured latency. The billing statement has not been reconciled. [Protected preview](https://filing-to-funding-5s1naek6r-psat0501-5187.vercel.app/overview?market=uk)

**Deliverable.** Annual history for FY2020–FY2025 across all ten issuers in the Phase 15.2 shortlist, with a chart and accessible data table on each UK company’s detail view. Add 40 original reports for FY2020–FY2023. Together with the 20 already reviewed for FY2024–FY2025, the target is **60 audited consolidated issuer-periods**, **240 statement inputs** and **120 derived observations**. Use the existing GBP liquidity metrics. Half-year and quarterly coverage, UK FCF, and cross-market comparisons are separate work.

#### A. Retrieve and reconcile historical accounts

- Use the official Companies House Public Data API to list accounts filings for each approved company number and the Document API to inspect available formats and retrieve the original annual accounts. Match each report to the issuer, fiscal period, filing type and consolidated scope. Retain the company number, LEI, historical legal name where needed, stable filing reference, registry receipt date, evidence link and file hash. Keep the receipt date separate from the fiscal period end, first publication and retrieval. Confirm that the date used for replay matches the registry’s receipt evidence. [Filing history API](https://developer-specs.company-information.service.gov.uk/companies-house-public-data-api/resources/filinghistorylist) · [Document API](https://developer-specs.company-information.service.gov.uk/document-api/reference)
- Prefer tagged accounts where the authoritative report provides them. For PDF-only periods, extract from the original financial statements and reconcile against a separate reading. Verify group context, period duration, currency, scale, sign and page or tag evidence. Retain original figures and track later comparatives, replacements and withdrawals as separately dated evidence. Preserve scope notes for disposals, changes to interest classification and other breaks. Resolve or quarantine conflicting facts. Keep approved copies and credentials outside Git. Respect the API’s documented limits, use bounded retries and retain an auditable record of missing or changed documents. [Existing UK reconciler](pipelines/qualify_uk.py) · [UK qualification and evidence ledger](docs/uk_dataset_qualification.md#evidence-ledger)
- Reconcile four source figures per period: cash and cash equivalents from the balance sheet, current assets, current liabilities and net operating cash flow. Derive working capital and current ratio from the eligible balance-sheet inputs. Carry units, actual fiscal dates and metric-level status into the reviewed candidate. A missing, conflicting or invalid input stays visible as unavailable. Resolve gaps across all ten issuers before requesting signoff for full coverage.

#### B. Serve company charts with the London cutoff

- Use a successor UK dataset for the annual backfill. Keep `uk-v0001` selectable with its original FY2024–FY2025 roster, data and replay rules. Pin the version, issuer and cutoff for each chart and related evidence. Apply **Received by registry (London)** using end of day in `Europe/London`: a report appears at the cutoff for the day Companies House received it. Before that day, its figures remain unavailable. A missing receipt date blocks eligibility for that report. Later comparatives or corrections stay behind their own receipt dates.
- Reuse the [shared metric chart](apps/web/app/metric-chart.tsx) and the [UK evidence view](apps/web/app/international/uk/uk-replay.tsx). Put the metric selector and history on company detail, keeping the Overview cards compact. Offer all six approved UK metrics, with GBP millions for amounts and a multiple for the current ratio. Plot actual fiscal period ends, show the registry receipt date and evidence with each observation, and mark material reporting changes. Distinguish zero from a gap and avoid connecting observations across a material break in scope. Keep the chart and accessible table on the same pinned values and citations.

#### C. Verify, then review the release

- Verify all 60 issuer-periods, with independent expected values for the newly added reports, deterministic rebuilds, and matching charts and evidence tables for all ten companies. Test day-before and receipt-day boundaries, a later comparative, a renamed issuer, a missing or unreadable document, and stale version pins. Verify chart selection, keyboard access, mobile layout and bounded payloads in protected preview.
- Prove archive replay for `uk-v0001` and sample the U.S. and Japan archives. Rehearse restoring the previous UK active version if the expanded dataset fails production checks. Record the archive identity, evidence recovery, review effort and operating cost. Request explicit approval before public activation.

**Gate.** The historical candidate covers all ten issuers and six annual periods with checked values, eligibility dates and permitted evidence links. The chart and table agree for the same selected snapshot and London cutoff. The governed pipeline pilot can use the reviewed UK years for replay and parity. Later cross-market comparisons require their own period, scope and comparability review.

### 15.6 · One Company Explorer and filing history for all markets

**Status: 15.6A, 15.6B and 15.6C complete and live, 29 December 2026.** The owner authorised each part separately.

**Problem.** Company Explorer covers the ten U.S. companies only. UK charts exist but open only through a second link on the evidence page, so visitors miss them. A UK card opens a table of all ten companies, and a Japan card opens a table of all four. Japan has its own menu entry although its companies are already in the Overview.

**Deliverable.** All 24 companies open in one Company Explorer with one layout, and their filings appear in one filing history. The Japan Pilot menu entry is then retired. The layout is shared. The content differs where a market does not report it here.

| | U.S. | Japan | UK |
| --- | --- | --- | --- |
| Companies | 10 | 4 | 10 |
| Periods | Quarter, fiscal year, trailing 12 months | 2 fiscal years | 6 fiscal years |
| Accounting and currency | U.S. GAAP, USD | IFRS, JPY | IFRS, GBP |
| Cash, current assets, current liabilities, operating cash flow, working capital, current ratio | Yes | Yes | Yes |
| Free cash flow, margins, borrowing metrics, debt notes | Where qualified | No | No |

**Out of scope.** Cross-market comparison or ranking, currency conversion, new companies, new metrics, and one combined database. International Peer Comparison and Funding Scenarios are [deferred](#deferred-work--cross-market-comparison-and-funding-analysis). Peer Comparison, Funding Scenarios, Research Tools and Research Briefs state that they cover U.S. companies only.

#### 15.6A. Correct the UK history

**Status: Complete and live, 29 December 2026.** The public UK catalog serves `uk-v0003`. Record, evidence and known gaps: [UK history corrections](docs/uk_history_corrections.md). [PR #61](https://github.com/Aadhi0105/Filing-to-Funding/pull/61).

- Built as `uk-v0003`, identity `18ede6c6605803f1…`. Costain's FY2023 figures match the original filing. The later figures come from a real restatement and are absent on 27 May 2025 and present on 28 May.
- Charts now have 25 breaks in 300 year-to-year joins, each with a stated reason. Operating cash flow has 6 in 50, down from 30.
- Successor rule: a new version may add later comparatives, breaks and corrected notes from a reviewed file. It may not change an original figure or date.
- 1,025 answers from `uk-v0001` and `uk-v0002` match the previous code. The history answer gains one empty field.
- Also corrected: a Travis Perkins note that described a report a year before it was received.
- **Release.** The owner approved the merge and publication. PR #61 merged at `08867a8`, and Vercel deployed the website. `release_uk.py prepare` and `live` then passed on Google Cloud. Public API traffic moved to `ftf-api-production-g156-uk`, which uses the previewed image. The database and scheduled jobs were not changed.
- **Live check.** On the public site all 60 reports match the reviewed figures. Costain's later figures are absent on 27 May 2025 and present on 28 May. `uk-v0001` and `uk-v0002` remain selectable. The 13 UK chart browser tests passed against the live site, covering all ten companies, the break reasons, hover text and phone layout. U.S. `v0007` and Japan `jp-v0003` are unchanged.
- **Undo.** `python3 infrastructure/release_uk.py rollback` returns the API to `ftf-api-production-g155-uk-history` and `uk-v0002`. This stage has only been simulated.
- **Follow-ups.** No second person has checked the break reasons or the 5% level. `docs/uk_history_corrections.md` still says "Not published" and needs that line updated in the next change that is not roadmap-only.

The points below are the original request.

A check of the live site on 29 December 2026 found these points. Settle them before the new page inherits them.

- **Chart gaps.** The line breaks whenever a company's review notes change between years, even when the note concerns another figure. This affects 30 of 50 year-to-year joins. Break it only for a reviewed reason that applies to the charted metric, such as a disposal or a change in interest treatment. Record that reason as its own field instead of comparing note text.
- **Hover text.** The chart shows internal scope text such as `financing|The cash line includes…`. Replace it with plain wording.
- **Costain FY2023.** The site shows the filed current assets of £324.5m, current liabilities of £233.0m and operating cash flow of £55.7m. The FY2024 report shows £398.1m, £306.6m and £69.8m for the same year. Confirm the FY2023 figures against the original filing. Then add the later figures as dated comparatives, visible only from the FY2024 report's receipt day, 28 May 2025.
- **Versions.** Do not edit `uk-v0001` or `uk-v0002`. Publish corrected data as a successor, expected to be `uk-v0003`, and keep both earlier versions selectable. The current history check requires the archived FY2024 and FY2025 reports to match `uk-v0001` exactly, so decide how a successor may add a comparative to one of them.
- **Rebuild and tests.** Commit the reviewed inputs for the 40 FY2020–FY2023 reports, which are not in Git. Keep the source files and API key outside Git. Add browser tests for the UK charts.
- **Undo instructions.** `docs/uk_market_preview.md` and `infrastructure/release_uk.py` still name `g151-live`, which would remove UK data. Correct both to the target recorded in 15.5.

**Gate.** The original 60 reports keep their values and dates. Every break in a chart line has a stated reason. Costain's later figures are absent on 27 May 2025 and present on 28 May. All earlier versions still replay.

#### 15.6B. Open every company in Company Explorer

**Status: Complete and live, 29 December 2026.** The owner reviewed the protected previews and approved publication separately.

- **Change.** Website only. Japan and UK figures load on the website's server, so the public proxy is not widened. No API, database or schedule changes. The setting is `FILING_SHARED_EXPLORER`, off by default.
- **Local checks.** All 24 cards open one company with its chart, values and evidence, and no other company's name outside the picker. UK chart values and break reasons match the reviewed dataset for all ten companies. Japan values match the API for both years. Address pinning, market switching, keyboard, phone width, archived versions and each error message pass.
- **Existing behaviour.** The Explorer, chart, export, UK, Japan and Overview browser tests pass with the setting off. The U.S. Explorer, chart and export tests also pass with it on.
- **Protected previews, 29 December 2026.** Commit `8fd0572`, reading the private API revision `g156-uk`. The owner opened the preview with the setting on (`dpl_B2N2C2vcPFQz7yrsJvTgi9hyExX1`) and confirmed it looks right. The owner opened a second preview with the setting off (`dpl_GbnE1Va3ZytiUEq93mdhEQbSqVdX`) and confirmed the switch-off works. Automated browser tests ran locally only, because the previews need the owner's sign-in.
- **Publication.** [PR 63](https://github.com/Aadhi0105/Filing-to-Funding/pull/63) merged as `a1ffdaf`. `FILING_SHARED_EXPLORER=1` was then set for production and the website redeployed (`dpl_2advDXJR2hqEpnWYKygzd28grWPC`).
- **Live checks.** All 10 new browser tests passed on the live site and one was skipped because it needs the setting off. They cover all 24 cards, UK and Japan figures, address pinning, market switching, error messages, keyboard and phone width. All 13 U.S. Explorer, chart and export tests passed. The older Japan and UK pages still open, the public proxy still refuses the UK history route, and no runtime warnings or errors were logged. A UK company page took about 0.26 seconds and the older UK page 0.27 seconds.
- **Release baseline.** Public API `g156-uk`, unchanged by this release. Active versions are `v0007` (U.S.), `jp-v0003` and `uk-v0003`. To undo, set the production `FILING_SHARED_EXPLORER` to 0 and redeploy the website. The switch-off was rehearsed in a protected preview, not on the live site.
- **Page size and speed (local).** A UK company page is 70 KB, against 100 KB for the older UK page, with similar response times of about 0.02 seconds.
- **Known test gap.** Three older tests in `coverage.spec.ts` and `peer-expansion.spec.ts` fail locally. They fail the same way on `main`, because they expect an older U.S. sample dataset.
- **Limitation.** Later restatements are tracked for the UK only. The Japan page says so.

See the [Explorer guide](docs/company_explorer.md#japan-and-uk-companies).

- **Selection.** Choose the market, then the company. Pin the market, company, version and cutoff in the address. Treat an address without a market as a U.S. link, so existing bookmarks and exports keep working. Restore each market's own selection when switching.
- **Overview cards.** Every card opens that one company in Explorer with its chart showing. The page shows only that company's figures, notes and filing evidence. It does not list the market's other companies outside the company picker. This applies to all three markets.
- **Layout.** Use one page order for every market: company and dataset, metric chart, table of values, filing evidence, then notes and later restatements. Reuse the shared metric chart. Show native currency, actual fiscal dates, accounting basis and the market's own cutoff label.
- **Defaults and gaps.** The U.S. keeps free cash flow. Japan and the UK open on operating cash flow. Hide quarterly, trailing, borrowing and debt-note controls where a market has none, and state the reason once. Keep a missing value distinct from an unsupported metric.
- **Data access.** Keep the three datasets, their versions and their cutoff rules separate behind small market adapters. Explorer reads through the public proxy, which does not allow the Japan or UK history routes today. Choose between allowing those two bounded reads and loading them on the server, and check request limits either way.
- **Errors.** An unknown market or company, an invalid date, an unavailable version and a temporary failure each show their own message. Never fall back to another market's figures.

**Gate.** All 24 companies open from the Overview with the correct chart, values and evidence, and no other company's figures on the page, on desktop, on mobile and by keyboard. Chart and table agree. Existing U.S. addresses, exports and archived versions return the same results as before.

#### 15.6C. Share the filing history and retire Japan Pilot

**Status: Complete and live, 29 December 2026.** [PR 65](https://github.com/Aadhi0105/Filing-to-Funding/pull/65), merge commit `53ace8d`, production deployment `dpl_CPxzSEqPi91vgUi1rMFKmTwkWYFk`. The owner approved publication separately.

- **Live checks.** 31 browser tests passed and two were skipped. They cover the filing lists, redirects, yields, labels, Explorer and charts. Vercel showed no runtime errors just after release. Active versions are unchanged.
- **Live page time.** Three loads each: UK filing history about 0.30 seconds, Japan 0.23 and U.S. 0.17.

- **Change.** Website only, behind `NEXT_PUBLIC_FILING_SHARED_FILINGS`, off by default and on in production. No API, database or schedule changes. The build stops if this setting is on without the shared Explorer.
- **Report review.** The owner reviews new and replaced UK and Japan reports every three months. The next review is due by 29 March 2027. The filing history says that these markets are not checked daily.
- **Bond yields and rules.** Both moved to Company Explorer, as decided below. The yields follow the selected year and cutoff, as on the old page.
- **Redirects.** Old Japan and UK addresses keep every value. They use a temporary status, because browsers remember a permanent one and it would outlast switching the setting off.
- **Local checks.** All 60 UK reports and all nine Japan reports, including one amendment, appear once with the correct date and link. All 20 later UK figures are listed. Old addresses reach the same pinned figures. Menu, labels, archived versions, error messages and phone width pass.
- **Existing behaviour.** With the setting off, the Explorer, chart, UK, Japan and public research tests pass. With it on, the Explorer and chart tests pass. Some U.S. tests first timed out because the local data relay paces its requests. They passed when repeated with the data loaded.
- **Known test gap.** Two tests in `release.spec.ts` fail locally and fail the same way on `main` before this change, because they expect an older U.S. sample dataset.
- **Protected previews.** The owner approved the preview with the setting on (`dpl_hdUWpHwM5bCXqWRT6D2xcDkbhjpm`) and the switch-off preview of the same commit (`dpl_6Cttff51FzSr3CsyEG7P5czuVUEZ`). The owner checked both in a browser. Automated tests did not run against them.
- **Before release.** API revision `ftf-api-production-g156-uk`, U.S. `v0007`, Japan `jp-v0003`, UK `uk-v0003`. This release changes none of them.
- **Undo.** Set the setting to 0 in production and redeploy. Do this before turning off `FILING_SHARED_EXPLORER`.
- **Added requests.** A UK filing history page reads the catalog and one page of data per fiscal year, seven requests in total. A Japan page makes three.

- **Filing history.** Extend Data Quality & Filing History to list each market's reports with type, fiscal period, availability date and its basis, evidence link, and any amendment, withdrawal or later comparative. Name the date rule: SEC filing date, EDINET public record day or Companies House receipt day. Show each market's reviewed-through date. Do not suggest that Japan or the UK is checked daily.
- **Japan Pilot.** Remove the menu entry only after Explorer and filing history cover its content. Move its government bond yields and comparison rules to a suitable page first. Redirect `/international/japan` and `/international/uk` to the matching company in Explorer and keep the version, period and cutoff. Send an old link that names no company to that market's Overview.
- **All-company tables.** Retire the ten-company UK table and four-company Japan table with those pages. The Overview keeps the side-by-side cards, and each company page keeps every figure from its row. Any side-by-side international view belongs to the deferred Peer Comparison work and requires its own comparability review.
- **Labels.** Add the U.S.-only statement to the four pages named above.

**Gate.** Every Japan and UK report in the active datasets appears once with the correct date and link. Old Japan and UK addresses reach the same pinned figures. Nothing shown only on the Japan page is lost.

#### Release and rollback

- Put 15.6B and 15.6C behind a website setting that is off by default. Release any API change first, with no public traffic until the U.S., Japan and UK answers match the current version.
- Rehearse turning the setting off in a protected preview. Record the API revision and the active version for each market before release.
- Measure added requests and page speed. No new database, scheduled job or paid service is expected.
- The owner reviews a protected preview and approves publication separately.

#### Decisions for the owner

| Decision | Recommendation |
| --- | --- |
| Correct the UK data before or after the new Explorer | Before, in 15.6A |
| Where Japan's bond yields and comparison rules go | A Japan market context panel in Explorer. Benchmark presentation belongs to the deferred currency and benchmark work. |
| What the separate Japan and UK evidence pages become | Redirects to the single company in Explorer after 15.6C passes. The all-company tables retire with them. |
| Whether Research Tools and Briefs add Japan and UK lookups | Review after the governed read path is proven. Evaluate metric and filing lookups first. |
| Who reviews new or replaced UK and Japan reports, and how often | The owner, every three months. Next review due by 29 March 2027 |

### 15.7 · Polish the shared layout

**Status: Complete and live, 29 December 2026.** [PR 68](https://github.com/Aadhi0105/Filing-to-Funding/pull/68), merge commit `ad8fc8c`, production deployment `dpl_8oHu87H2E9W81oYC5zRyBGuhQDVZ`. The owner authorised the module and its three recommendations, and approved publication separately.

- **Live checks.** 47 browser tests passed and nine were skipped. Vercel showed no runtime errors just after release. Active versions are unchanged: `v0007`, `jp-v0003` and `uk-v0003`.
- **Live page time.** Three loads each: UK Overview 0.25 to 0.46 seconds; Explorer, Peer Comparison and Funding Scenarios 0.14 to 0.21.

- **Change.** Website only, behind `NEXT_PUBLIC_FILING_POLISHED_LAYOUT`, off by default and on in production. No API, database, schedule or dataset change.
- **Protected previews.** The owner checked and approved the preview with the setting on (`dpl_DbvGZ8FhMJdVW7iwE3zZiPyQ7Csm`) and the switch-off preview of the same commit, `3562fe0` (`dpl_G4aowPN4QqRkdv9RfneHn8Pfg6WD`). Automated tests did not run against them.
- **Undo.** Set the setting to 0 in production and redeploy.
- **Calculation steps.** Worked out from the filed amounts already listed as evidence. For the ten companies' latest quarter, trailing and annual periods, steps appeared for every published cash flow, margin, conversion and liquidity figure that combines inputs. Dover and Rockwell debt figures use a reviewed debt basis, so they list the filings as before.
- **Company name position.** 394 px at 1280 px wide (was 596) and 792 px at 390 px wide (was 1,087), measured with the short status line. A full warning moves it lower.
- **Status line.** Only a routine review delay is shortened. Tests cover failed, late, held, corrected and unknown checks, a failed publication and old filing coverage.
- **Peer chart.** Matches the table for all three metrics on offer, for the default quarter.
- **Setting off.** Text matches the live site on ten pages. Positions match too, apart from one invisible wrapper on Explorer.
- **Local checks.** The 20 new and Explorer tests pass with the setting on, as do the related filing, funding, chart and research tests. The older Japan and UK page tests pass (22) on a build that still shows those pages.
- **Known test gap.** `coverage.spec.ts` (two), `release.spec.ts` (one) and `peer-expansion.spec.ts` (one) fail with the setting on or off, because they expect older sample data. The two `filing-assistant.spec.ts` tests also fail either way, because that page is switched off in these builds. Its green button was type-checked only.

**Why now.** Layout consistency prepares the shared views for future Peer Comparison and Funding Scenarios changes. That product work is deferred.

#### 15.7A. Make the pages consistent

- **Amounts.** Japan and UK Overview cards show plain numbers such as "51.3". Show the currency and unit, as U.S. cards do, and give the three markets the same emphasis. Keep each figure's published precision and the interest-paid row.
- **Dropdowns.** Use Explorer's dropdown arrow on every page. The Japan and UK Overviews, Peer Comparison, Funding Scenarios, U.S. filing history, Research Tools and Research Briefs lack it.
- **Buttons.** Give each form one green main button. "Calculate scenario" is white today.
- **Inputs.** Enter share repricing as a percentage and show principal with thousands separators. The API still receives the same values, and old links and exports keep their meaning.
- **Wording.** Replace "cash capex outflow" with the metric's display name. Match page titles to the menu.
- **Tables.** Right-align figures and shorten large amounts on screen. Exports keep exact values.

**Gate.** Each displayed amount matches the API value at its stated precision on all three markets. Exports and saved links are unchanged.

#### 15.7B. Make the figures easier to reach and understand

- **Calculated figures.** Show the steps when the U.S. evidence combines filings. For example, Illinois Tool Works' operating cash flow for FY2026 Q3 is nine months ($2.3B) minus six months ($1.35B), which gives $953M. Show steps only when they reproduce the published value from the listed filings. Otherwise list the filings as today.
- **Status notice.** Keep the full Treasury notice on Funding Scenarios. Elsewhere show one short line with the verified-through date and a link to the details. A failed or late check keeps its full warning on every U.S. page.
- **Filters.** Combine Explorer's tabs and filters into a more compact bar. Today the U.S. company name starts 596 px down the page at 1280 px wide and 1,087 px down on a phone. The aim is under 450 px and 800 px.
- **Peer chart.** Add a bar chart above the Peer Comparison table, using the same rows. Leave out companies the table marks as not comparable and state the reason beside the chart. Do not rank them or add a market average.

**Gate.** Every calculation shown reproduces its published value. Every warning the page shows today can still be reached, and failed checks stay prominent. The chart matches the table for every metric. Keyboard use, screen readers and phone width pass.

#### Later options, not in this module

- Small trend lines on Overview cards and a compact table view.
- A collapsible phone menu and shorter phone cards.
- CSV export for Japan and the UK.
- An example result in Research Tools and Research Briefs.

#### Release and rollback

- Website only. No API, database, schedule or dataset change is expected. If a calculation step needs data the API does not return, stop and ask the owner.
- Put both parts behind one website setting that is off by default. Rehearse turning it off in a protected preview.
- Release 15.7A and 15.7B together. The owner reviews the preview and approves publication separately.

#### Decisions for the owner

| Decision | Recommendation |
| --- | --- |
| Order relative to the data pipeline work | Complete layout polish first. The live layout provides a baseline for preview parity. |
| Shorten the Treasury notice outside Funding Scenarios | Yes, for routine review delays only |
| Include any of the later options | Decide after reviewing the 15.7 preview |

## 7. Phase 16 · Governed Data Pipeline and Semantic Layer

**Status: Planned.** The owner approved this roadmap scope. Each module requires separate direction to begin. The pilot runs in isolation. Any production adoption requires its own review and approval after 16.4.

**Outcome.** Prove that the three markets can use one evidence-to-metric workflow and one versioned set of metric rules while retaining their separate regulators, filing cadences, currencies, cutoff rules and release identities. The pilot covers **one issuer per market** and **two metrics**, current ratio and working capital. Select the issuers and periods in 16.1. Use enough historical evidence to test original filings, later evidence and archive replay.

**Current baseline.** The U.S. uses PostgreSQL `raw`, `core` and `analytics` schemas and versioned snapshot databases. Japan and the UK publish reviewed JSON packaged with FastAPI. All three are served through the public Next.js application. Reuse existing Python adapters, SQL, reviewed manifests, release catalogs and regression evidence. The starting reference versions are `v0007`, `jp-v0003` and `uk-v0003`. Recheck those versions at the start of approved work and pin the exact snapshots used in the pilot. [Hosted architecture](docs/technical_evidence.md#hosted-architecture) · [Japan release](docs/shared_market_overview.md) · [UK corrections](docs/uk_history_corrections.md)

| Responsibility | Proposed design for the pilot |
| --- | --- |
| **Bronze · Source evidence** | Keep original files or responses in approved evidence storage where retention is permitted. Record source and document IDs, capture time, checksum and evidence pointer. Keep independently retrievable metadata about each capture. |
| **Silver · Qualified observations** | Use PostgreSQL to represent reviewed filings, versions, original line items and evidence references. Normalize units and issuer identities while recording native currency, fiscal dates, accounting scope and market-local eligibility. Retain amendments, replacements, withdrawals and later comparatives as dated records. |
| **Gold · Analytical outputs** | Calculate the two pilot metrics from qualified, eligible inputs. Keep exact values and input references together with the metric definition version, market snapshot, selected date and availability status. |
| **Semantic contract · Governed definitions and selection** | Keep reviewed definitions and executable rule implementations under version control. The contract governs Gold calculations and API selection. Use the same governed results in charts, reports and exports. Future AI tools can read the approved interface once separately scoped. |

Keep existing market-specific Python extraction and reconciliation. Use PostgreSQL for deterministic selection and calculation in the isolated pilot. Reuse repository-local Docker/PostgreSQL and the existing API and web stack. Decide on additional infrastructure, a wider migration or changes to source collection frequency only when the pilot supplies evidence and the owner authorizes the scope. Cross-market rankings, FX, new benchmark series, multi-currency funding, public workspace signup and agent integration are outside the pilot.

### 16.1 · Define the shared data and metric contracts

**Deliverable.** A reviewed design record, a mapping from the existing three serving paths, and an evidence matrix for the pilot. Record which decisions are held for later approval. Use [the existing selection contract](#3-shared-selection-and-data-contract) and [the roadmap's archive acceptance examples](#9-acceptance-examples-for-both-implementers) as the starting point.

- Inventory sources, data models and runtime owners. Trace one existing U.S. PostgreSQL metric, one Japan JSON result and one UK JSON result through the source evidence, calculation, API and view. Identify which behaviours can share a rule and which require explicit market-specific handling.
- Select an issuer and relevant fiscal periods in each market with qualified current assets and current liabilities and retrievable evidence. Record the pinned version, snapshot ID, exact inputs and expected results. Include a useful cutoff example per market. Use Costain FY2023 and its later figures as a UK replay case where evidence permits.
- Specify the canonical observation grain and keys. Include market-qualified issuer ID, document and revision IDs, source line or tag, financial concept, actual period dates, amount, unit and scale, currency, reporting scope, eligibility, capture and publication metadata. Keep source fact, filing and dataset identities distinct.
- Separate a market-local eligibility date, an official timestamp when evidenced, capture time, published snapshot identity and methodology version. Preserve New York, Tokyo and London replay semantics for existing archives. Record how missing timestamps and a request beyond reviewed coverage are represented.
- Define working capital as eligible current assets less eligible current liabilities in the same currency and reporting context. Define current ratio as those assets divided by positive eligible liabilities. Agree on precision, output rounding, eligible inputs, availability statuses and evidence expectations. Preserve differences in existing presentation precision as explicit decisions.
- Define owners for source mapping, metric approval, operational review and publication. Record evidence retention and reuse constraints, and decide how to show a withheld observation and its reason.

**Gate.** The owner approves the contracts and sample evidence matrix before 16.2. A reviewer can identify the inputs, cutoff and rule version behind each expected value and distinguish a later comparative from the original disclosure.

### 16.2 · Prove shared ingestion and normalization

**Deliverable.** An isolated Bronze and Silver build for three reviewed issuers using existing archived evidence. Record each source pointer, checksum, expected facts and validation result. Reuse [SEC qualification](pipelines/qualify_sec.py), [Japan ingestion](pipelines/ingest_japan.py), [UK backfill](pipelines/fetch_uk_history.py) and [UK qualification](pipelines/qualify_uk.py) where their existing behaviour applies.

- Start from the reviewed local or authorized evidence files and manifests. Verify evidence access and integrity before loading. For records with restricted retention, use an approved pointer and describe the exception. An unreadable or unavailable required document leaves that case unqualified.
- Define what identifies a capture, document and observation. Record a repeat retrieval without creating a duplicate logical filing or fact. Preserve separately dated and authorized evidence where the content, identity or reporting scope changes. Keep corrections, withdrawals and later comparatives eligible from their own dates.
- Qualify originals against their reported period, group scope, unit and sign. Keep explicit source mappings for SEC XBRL contexts, Japan EDINET statement pages and UK Companies House PDFs or tagged facts. Use exact decimal amounts and keep the original printed scale. Preserve reconciliation evidence for the selected rows.
- Test idempotent reruns, partial batch failure, an altered payload, a conflicting row, a missing required field and a duplicate document. A failed sample remains visible with its reason and cannot become eligible in the candidate. Confirm a repeat run yields the same normalized contents and lineage.
- Run in local or otherwise isolated PostgreSQL with approved access. Keep source credentials and restricted evidence in authorized storage. Keep rehearsal writes separate from public snapshot readers, scheduled jobs and private workspace records.

**Gate.** All three reviewed samples match independently checked expected facts and citations. A rerun adds no duplicate observations. Captured evidence can rebuild the accepted sample, and an incomplete or conflicting input remains withheld with a clear reason.

### 16.3 · Build and test the governed serving path

**Deliverable.** A protected-preview path from reviewed Silver facts through Gold metrics to a read-only API, chart and export for the pilot scope. Keep one implementation of each approved calculation and selection rule for this path.

- Implement the 16.1 metric contracts on the scoped facts with their reporting period, currency, scope and availability checks. Return exact numeric values, typed statuses, cutoff and time zone, snapshot identity, rule version, and filing references for the numerator and denominator or the two component balances. Apply display rounding at presentation.
- Preserve the original-versus-comparative distinction for UK replay and the existing rule for amendments that leave the selected inputs unchanged. Reuse the API's stale snapshot handling. When multiple requests form a chart and export, retain the pinned selection or return a clear conflict and refresh path.
- Begin with bounded SQL reads and views or functions. Measure query time and payload size for the sample. Evaluate materialization only if the measurements justify it, with a specific rule for when a published, pinned result becomes available.
- Verify API, chart and export parity for the same market, issuer, fiscal period, version and cutoff. Check missing evidence, zero and nonpositive denominators, precision, and a mismatched scope or period. Use the current public results and archives as the regression baseline. Record any deliberate methodology difference for separate review.
- Keep the new path limited to its approved preview audience. Any future report or read-only AI tool can use the same bounded contract after its own scope review.

**Gate.** Both metrics reproduce the expected values, cutoff behaviour and evidence in all three markets. The same pinned selection yields the same results through the preview API, chart and export. Requests with insufficient inputs show the expected reason.

### 16.4 · Verify parity, recovery, and operating cost

**Deliverable.** A signoff record with replay and recovery results, operating measurements, known gaps and a recommendation on whether to adopt the proven scope, expand the pilot or revise the design.

- Run independent comparisons from the retained evidence and existing results. Include the day before and the day of a filing, the Costain later comparative, an archived version in each market, and a snapshot or rule-version mismatch. Record expected and actual exact values, visible status, citations and context across the preview outputs.
- Rehearse a failed or partial load and a recovery into an isolated location. Rebuild the pilot from the retained evidence, reproduce its identities or record the supported equivalent checks, and confirm the last verified output can still be selected. Show how an approved future rollout would return to the previous serving path.
- Record baseline and pilot query latency, payload and storage size, job runtime, recovery effort, projected recurring cost and any access changes needed for adoption. Compare against the existing services and budgets. Identify who reviews source updates, failures and exceptions.
- Preserve the documented public U.S., Japan and UK version and replay checks. Summarize which cases passed, any deliberate deviations and which cases depend on private evidence. Agree whether a small production cutover is warranted or the pilot remains in preview.

**Phase exit.** Reproduce **two metrics for one issuer per market** from approved evidence through the API, chart and export, and pass the cutoff, archive and recovery checks. A full roster migration, expansion to more metrics, greater automation, reporting and AI integrations remain follow-up options. A production rollout requires separate owner approval even after the phase exit passes.

## Deferred work · Cross-market comparison and funding analysis

**Status: Deferred, with no phase number assigned.** Retain these requirements as the earlier product plan. Revisit the order and scope after reviewing the governed pipeline pilot. Cross-market comparison needs separately approved metric comparability, eligible market coverage and a cutoff policy. Funding scenarios need separately qualified currency and benchmark context. The first proposed scope covers reviewed metrics and one debt currency per scenario. Public workspace signup, index rankings, blended debt portfolios and forecasts remain separate work.

### Define comparable metrics

**Deliverable.** A reviewed comparability matrix and selection contract for qualified U.S., Japan, and UK observations. Decide which metrics can be directly compared, which can be shown with a material caveat, and which should be suppressed from a common comparison or ranking. Decide this metric by metric and by reporting context.

- Record metric definition, numerator and denominator, accounting framework, consolidation and continuing-operations scope, point-in-time or flow basis, fiscal start and end, currency, scale, and known presentation differences. Compare current ratio only when current asset and liability definitions and periods are sufficiently aligned, even though its units cancel. A ratio with an unavailable or invalid input carries a reason. None of the markets may supply a substitute result for that issuer.
- Treat U.S. quarterly FCF, Japanese annual operating cash flow and UK annual operating cash flow as distinct series. A shared card layout makes navigation consistent. A shared metric key or display label alone does not establish equivalence. Compare annual operating cash flow only across compatible duration and scope. Surface material policy differences such as interest classification or a discontinued operation. Preserve actual fiscal dates even when annual periods have similar names.
- Preserve the exact dataset version, snapshot ID, market-local cutoff, reporting period, methodology and evidence for each comparison leg. Specify whether the UI is using independent local end-of-day views or a common UTC instant. A shared calendar date at local end of day in New York, Tokyo and London represents three different instants. Label each leg explicitly and choose the policy before using it as a comparison filter.
- Prefer a narrow first matrix with enough positive and negative examples to prove the rules. Start with current ratio and working capital where scope supports them. Add operating cash flow only with compatible annual duration and definitions. Compare working capital in native currency by default and apply the [currency and benchmark rules](#add-currency-and-benchmark-context) before presenting a common-currency amount.

**Gate.** Independent reviewers can reproduce a permitted comparison and identify the reason a mismatched period or scope is withheld. The same pinned selection produces the same result and comparison status in the UI and export.

### Add currency and benchmark context

**Deliverable.** A reviewed source register and presentation policy for currency, FX and benchmark context. Users can inspect the original amount, any displayed conversion, and the exact rate that produced it.

- Keep issuer filing market, reporting currency, selected display currency and debt currency separate. Make native values the default. If FX conversion is appropriate, publish the base and quote currencies, quote direction, rate source, observation time, eligible date and source vintage. Show that a translated GBP or JPY figure is a display conversion, while retaining the original value and filing. Preserve exact precision until presentation and avoid inferring that FX conversion fixes a reporting-period or accounting difference.
- Qualify the source’s access, redistribution, observation/calendar convention, revision history and retention rules. Before supporting converted flows, approve a period-rate method for each flow and distinguish it from the date-specific conversion of a point-in-time balance. Omit conversions when a required rate, date or permissible source is missing. Test the direction of the quote and document any approved holiday or previous-observation policy.
- Maintain as-of curves separately from filings. Qualify USD Treasury data already used by the app, JPY government bond observations for the periods they actually cover, and candidate GBP nominal gilts. Distinguish par and spot yields, compounding conventions, tenor, observation date, actual availability and revisions. Show what kind of rate the user selected. A delayed or backfilled observation cannot appear in historical replay before it became available. Fiscal year-end-only JPY observations cannot support an arbitrary daily yield picker without additional coverage.
- Start with a conservative set of supported benchmark tenors. Display the exact tenor and methodology. Require a reviewed method before interpolating, substituting a tenor, carrying a stale rate forward, or placing unlike curves on a shared spread scale. Record the Bank of England’s December 2026 pause and January 2027 planned backfill as a real availability test case. [Treasury vintages](docs/treasury_history.md#date-selection-and-vintages) · [Japan benchmark methodology](docs/japan_pilot.md) · [Bank of England yield curves](https://www.bankofengland.co.uk/statistics/yield-curves)

**Gate.** A permitted conversion and benchmark selection can be reproduced from the pinned input and source rate. Missing, stale, future, or unsupported observations return a visible status. Previous markets’ native values and archived selections replay independently of later rates.

### Extend funding scenarios

**Deliverable.** Keep the existing calculator’s scenario model and support one explicitly selected debt currency per scenario. Separate the simple rate-sensitivity calculation from the optional benchmark-linked coupon illustration. Land the relevant data contracts before changing caller behavior. [Existing methodology](docs/funding_scenario.md)

- For sensitivity, retain the exact decimal calculation: principal × repricing share × signed shock in basis points ÷ 10,000 × horizon in years. Return repricing principal and incremental interest in the debt currency. Keep the one-year, 150 million principal, 30% repricing, +100 bp case at **450,000** units of the selected debt currency. Confirm the principal and benchmark assumptions again on currency changes. A manually entered USD principal is not converted or relabelled when the user selects JPY or GBP.
- For an illustrative coupon, use a qualified debt-currency benchmark and supported tenor, add the user’s credit spread as a separately identified assumption, then apply the scenario shock. For example, a UK issuer refinancing a USD obligation uses the qualified USD reference. If benchmark coverage is unavailable, the user can still calculate rate sensitivity from explicit inputs. Avoid treating a sovereign yield as the company’s all-in borrowing rate. Keep rounding, signed shocks, and existing simple-interest assumptions explicit. State any new coupon floor or other modelling change only after approval.
- Keep existing filing-backed U.S. maturity hydration and its validation compatible. Start new currencies with manual principal until the corresponding market has qualified original-filed maturity schedules. A future filing-backed principal must carry source reference, eligible date, exact amount, debt currency, maturity year, and scope. Distinguish debt currency from the reporting currency of the filing, particularly when a note aggregates borrowings into a group-level total.
- Verify old bookmark and export compatibility and current USD examples. Add evidence and assumptions to new scenario exports, including manual or filing-backed origin, benchmark vintage if used, principal currency, tenor, spread, shock and horizon. Inspect the marked selection, saved assumptions and calculation result together before enabling any new currency in public.

**Gate.** Existing USD scenarios reproduce their results. Approved new currencies pass independent signed-shock and coupon checks, reject mismatched or unsupported benchmarks and never reuse a stale principal after a currency switch.

### Verify comparisons and exports

**Deliverable.** A private signoff with parity, replay, availability and compatibility evidence. Agree separately on any later public release.

- Verify every released comparison row and scenario export against the corresponding screen. Check market, issuer, selected snapshot, cutoff and local time zone, actual fiscal period, scope and comparison status, exact native amount, display conversion, source references and methodology. For scenarios, include funding assumptions and benchmark evidence or an explicit absence status. Reproduce calculations from the exported inputs without relying on what happens to be active at export time.
- Replay a date before and after a filing, delayed benchmark, FX revision and value-changing comparative. Switch markets and test bookmarked and archived views. If a data version changes between display and export, resolve the pinned context or return the documented conflict with a refresh path. Include unsupported markets or tenors, mixed fiscal durations, missing or malformed inputs, a zero denominator and a negative rate shock.
- Verify public UI accessibility and restrained request volume, export precision, private workspace boundaries and costs in protected preview. Capture the rollback or feature-disable path and recheck existing U.S., Japan and any live UK archive views. Review what the feature exposes against the approved source licences and scope before asking for release approval.

**Gate.** A different reviewer can recreate the comparison and scenario from the pinned evidence, and unavailable inputs fail safely. Publish only after explicit approval once all relevant dataset and benchmark gates pass.

## Draft proposal · AI-assisted evidence review and research access

**Status: Initial draft for discussion, 30 December 2026. Not approved, not scheduled and not started.** It has no phase number. Everything below can change. Merging this text approves nothing, and each part needs separate owner direction.

**Idea.** Use AI first where the input is messy and the answer can be checked, which is reading filings. Then let outside AI clients query the published results. Build an agent into the site only if real use shows a need.

| Part | Question it answers | Website change |
| --- | --- | --- |
| **A · Evidence reviewer** | Does a separate reading of the UK reports support the recorded line breaks? | None |
| **B · Read-only MCP server** | Do Claude Code and Codex answer filing questions better with our tools than without them? | One endpoint, off by default |
| **C · Claim checker** | Is it useful to check a written claim against the evidence at a chosen date? | None at first |

**Suggested order.** A, then B, then C only if B passes. A and B do not depend on each other or on Phase 16. Phase 16 excludes agent work, so this proposal stays outside its modules and gates. If 16.3 later changes the governed contract, B adopts it in a separate change.

### Part A · Evidence reviewer

**Why.** The same assistant made and corrected the UK review, and no second person has checked the reasons. The owner's next report review is due by 29 March 2027. [Known gaps](docs/uk_history_corrections.md#known-gaps)

- **Scope.** One run outside the website. Cover the 25 recorded breaks at Costain, Essentra, Keller, Travis Perkins and Weir. Add Morgan and Marshalls, which have none, to test for false alarms.
- **Separate reading.** Use a different model family from the original review. Give it the reports, the metric definitions and the three break rules. Withhold the recorded answers. It must not reach this repository, the live site or the web, because all three could reveal them.
- **Output.** For each company, year and metric: break or no break, the rule applied, both amounts, and the document and page. "Could not determine" is a valid answer.
- **Checks in code.** Recalculate every percentage and confirm that quoted amounts appear on the cited page. Code compares the results with the recorded review.
- **Limits.** Agreement between two models is supporting evidence, not proof, and does not replace a person. The reviewer cannot edit or publish data. A confirmed error becomes a separate correction with its own approval.

**Gate.** Every recorded break and every control has a result with a page reference. The owner decides each disagreement against the report. Record missed breaks, false alarms, unresolved cases, cost and the owner's review time.

**If it passes.** Consider using the same method to draft figures from new UK and Japan reports for the quarterly review. That needs its own scope.

### Part B · Read-only MCP server

**Why.** `search_filings`, `get_metric` and `calculate_funding_scenario` are already public through the website and need no sign-in. A thin MCP endpoint can reuse them. [Research Tools](docs/research_tools.md)

- **Scope.** Published U.S. data only. Offer those three tools and one that lists covered companies and dataset versions. Test in Claude Code and Codex.
- **Placement.** Prefer a website route that reuses the existing connection to the API. It should need no new cloud service, database access or model key. Confirm this before building.
- **Pinned answers.** Every result names its dataset version, snapshot ID, cutoff, period, unit, status and SEC links. The current contract keeps version and snapshot outside the model's arguments. Decide how a client that keeps no session will carry them.
- **Limits to design for.** Each API process handles one research request at a time, so parallel calls can be refused as busy. The tools cover eight metrics. Six of the ten companies have reviewed debt maturities.
- **What it cannot promise.** The tools respect the cutoff. An outside AI client can still search the web or recall later figures. Measure the tool's accuracy and the final answer's accuracy separately.
- **Safety.** No writes, SQL, file access, private workspace data or general web fetch. Treat filing text as data. Keep request limits and one setting that turns the endpoint off.

**Test.** Fix about 25 questions and their answers before building. Include the day before and the day of a filing, zero, missing and unavailable results, unsupported companies and metrics, and ambiguous wording. Run each client with and without the server. One known case: Illinois Tool Works' FY2026 Q2 free cash flow has no eligible result on 5 August 2026 and is $631 million on 6 August.

**Gate.** Tool results match the existing API exactly, with no cutoff errors. Both clients can connect and complete the set. Answers with the server are clearly better than without it, against a target agreed beforehand. Rehearse switching it off in a protected preview. Publication needs separate approval.

### Part C · Claim checker

**Why.** The site cannot currently take a written paragraph and check it. The model only splits the text into claims. The published tools supply the evidence.

- **Scope.** Start as a saved prompt that uses Part B, with no website feature. For each claim, return supported, contradicted, not covered or unclear, with the period, cutoff and filing.
- **Known limit.** Many claims will be "not covered", because the data has ten U.S. companies and eight metrics.

**Gate.** Test on a fixed set of true, false and unsupported claims. It must not mark an unsupported claim as supported. Consider a website version only if the owner uses it repeatedly.

### Stop conditions

- **A.** Checking its false alarms takes longer than reviewing the reports directly.
- **B.** Answers do not clearly improve, or a client cannot connect reliably.
- **C.** Most real claims are not covered, or the owner does not return to it.

### Outside this proposal

An in-app chat agent, a chatbot over raw PDFs, automatic publication, investment recommendations, credit ratings, forecasts, private or paid access, and Japan or UK tools. A refinancing memo and a debt-note reader are possible later ideas.

### Decisions for the owner

| Decision | Starting recommendation |
| --- | --- |
| Main goal | More reliable evidence first. If a portfolio demonstration matters more, start with Part B. |
| Start before or after Phase 16 | A and B can start before it. The owner sets the order. |
| Which model reviews the UK reports, and may the report files be sent to its provider | Codex, after checking the source terms and the provider's data settings |
| Who settles disagreements in Part A | The owner. A second qualified person would be stronger. |
| Public MCP endpoint or one with sign-in | Public, because the same tools are already public. Confirm that both clients accept it. |
| Spending limit | No new recurring cost. Agree a limit for any billed model use before Part A runs. |

## 8. Verification and agent handoff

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
| UK history and replay | [UK qualifier](pipelines/tests/test_qualify_uk.py), [UK API](apps/api/tests/test_uk.py), [UK charts](apps/web/tests/uk-history.spec.ts) | Source lineage, London cutoffs, dated comparatives, accounting breaks, snapshot identity and archived version replay |
| Governed pipeline pilot | [Publication](pipelines/tests/test_publish_dataset.py), [Japan ingest](pipelines/tests/test_ingest_japan.py), [UK qualification](pipelines/tests/test_qualify_uk.py), [Explorer browser](apps/web/tests/company-explorer.spec.ts) | Duplicate captures, deterministic rebuild, failed loads and recovery, pinned API/chart/export parity for the three-issuer sample |
| Deferred comparison and funding | [Shared selection contract](#3-shared-selection-and-data-contract), [funding methodology and checks](docs/funding_scenario.md) | Unsupported pairs, period and scope compatibility, future rates, currency switches and pinned comparison/export parity |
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
| Before 15.3 | Owner approval of UK candidate scope and source workflow, ten-issuer minimum, two annual periods, and known gaps with owners and evidence |
| Before 15.4 public rollout | Protected-preview report, at least ten qualified issuers, twenty reconciled original reports and replay dates, exact version and source catalog, restore and rollback results, operator ownership, budget, explicit approval |
| Before 15.5 public rollout | Sixty reconciled original UK reports, all ten company charts, London cutoff evidence, preserved archives, recovery drill, measured cost and explicit approval |
| Before 15.6C publication | `uk-v0003` rule for later comparatives, U.S. address and export baseline, protected preview, rollback rehearsal and separate publication approval |
| Before 15.7 | Owner approval of the scope and the three decisions in 15.7 |
| Before 16.1 | Explicit owner direction and current repo, roadmap and live catalog baseline |
| Before 16.2 | Approved data and metric contracts, issuer and period sample, evidence access, pinned expected results and isolation plan |
| Before 16.3 | Reproducible Bronze and Silver sample, lineage checks, duplicate and failed-input evidence, approved precision and status rules |
| Before 16.4 signoff | Pinned API, chart and export parity, snapshot and cutoff regressions, evidence restore, operating measurements and a recommendation on adoption |
| Before any Phase 16 production adoption | Separate owner approval, protected preview, rollback evidence, access and cost review, and explicit rollout scope |
| Before deferred comparison and funding | Approved comparability matrix, cutoff policy, FX and benchmark terms and availability, approved tenor coverage and principal provenance, and export compatibility |

## 9. Acceptance examples for both implementers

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
| **UK comparative-vintage boundary** | In `uk-v0001`, Travis Perkins’s FY2024 operating cash flow is **£222.5m** from its Companies House receipt day, **3 June 2025**. At the **8 June 2026** London cutoff, the **£277.4m** comparative is withheld. At the **9 June 2026** cutoff, the FY2025 report’s registry receipt day, the comparative appears separately with its own evidence. The original stays at **£222.5m**. [Registry receipt evidence](docs/uk_dataset_qualification.md#evidence-ledger) |
| **UK cohort below launch floor** | A candidate with nine fully verified issuers stays private. An independently reconciled reserve can restore the cohort to ten. |
| **Governed pipeline · Duplicate capture and failed load** | Reprocessing the same source document and contents preserves the capture trail and creates no duplicate qualified fact. A changed or unreadable required input stops the affected sample and leaves the prior verified result available. A replay from the same accepted evidence reproduces the facts and citations. |
| **Governed pipeline · Costain comparative and London cutoff** | In `uk-v0003`, FY2023 current assets and liabilities remain **£324.5m** and **£233.0m** as originally filed. The later **£398.1m** and **£306.6m** figures are absent on 27 May 2025 and appear separately on 28 May with the FY2024 filing as evidence. Working capital is **£91.5m** on both bases. Current ratio is **1.39×** on the original basis and approximately **1.30×** if recomputed from the restated inputs. A selected archived version continues to use its own reviewed evidence. [UK corrections](docs/uk_history_corrections.md#costain-fy2023-gbp-millions) |
| **Governed pipeline · Pinned result and withheld value** | For the same market, issuer, fiscal period, snapshot, rule version and cutoff, API and export agree exactly. The chart applies the recorded display precision and points to the same evidence. In an isolated fixture with eligible current liabilities of zero, current ratio is unavailable with an explanatory status. An observed numeric zero stays distinct from a missing fact. |
| **Deferred comparison · Different periods and cash-flow definitions** | U.S. quarterly FCF cannot join an annual JP or UK OCF ranking. A permitted current ratio comparison shows both actual balance sheet dates, the status, and the pinned calculation inputs. |
| **Deferred funding · Funding and delay** | 150 million × 30% repricing × 100 bp × one year gives 450,000 in the debt currency. Switching currency requires principal confirmation. An observation dated before a selected cutoff but published after it cannot prefill a benchmark coupon. |
| **UK history backfill and London cutoff** | In the successor dataset, Genuit’s FY2020 point is dated 31 December 2020 and linked to the report under its former name, Polypipe Group plc. It is absent at the 6 June 2021 London cutoff and appears at the 7 June 2021 cutoff, when Companies House received the accounts. A pinned `uk-v0001` selection still contains only FY2024–FY2025. [Registry evidence](https://find-and-update.company-information.service.gov.uk/company/06059130/filing-history?page=2) |
