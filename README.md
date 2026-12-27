# Filing-to-Funding

**A corporate liquidity and financial resilience monitoring platform**

Filing-to-Funding uses regulatory filings to show how companies' cash, debt, working capital, and operating cash flow change over time. It is designed for analysts who need to compare companies, check how a metric was calculated, and reconstruct what had been disclosed by a specific date.

**Live demo.** Explore ten qualified U.S. industrial companies in the current dataset, `v0007`. The public app includes filing evidence, historical cutoff views, six published snapshots, a funding scenario calculator, and public [Research Tools](https://filing-to-funding.vercel.app/research-tools) and [Research Briefs](https://filing-to-funding.vercel.app/research-briefs). [Open Filing-to-Funding](https://filing-to-funding.vercel.app/overview) · [Public release evidence](docs/peer_public_release.md)

**Japan pilot.** Replays two Japanese annual filings with JPY liquidity metrics and a year-end JGB reference. [Scope, evidence and local setup](docs/japan_pilot.md) · [March 2025 dataset qualification](docs/japan_dataset_qualification.md)

[Portfolio case study](docs/portfolio_case_study.md) · [Technical evidence](docs/technical_evidence.md) · [Reproduce locally](docs/reproduce_locally.md) · [Three-minute live demo](docs/demo_walkthrough.md) · [CV project entry](docs/cv_project_entry.md)

[Private workspaces, saved research and alerts](docs/analyst_workspace.md) · [Read-only research tools](docs/research_tools.md) · [Research brief pilot](docs/research_brief_pilot.md) · [Debt maturities and revolver pilot](docs/debt_note_pilot.md) · [Local Filing Assistant](docs/filing_assistant.md) · [Six-issuer debt qualification](docs/debt_note_qualification.md) · [Local debt snapshot and replay](docs/debt_note_publication.md)

[v1.2 architecture and audit](docs/filing-to-funding-audit-v1.2.md) · [Pilot company coverage matrix](docs/coverage_matrix.md) · [Pilot filing reconciliation](docs/pilot_reconciliation.md) · [Pilot database model and setup](docs/data_dictionary.md) · [Source register and import](docs/source_register.md) · [Financial methodology and checks](docs/financial_methodology.md) · [Pilot readiness review](docs/pilot_readiness.md) · [Historical SEC backfill](docs/sec_backfill.md) · [Historical accounting qualification](docs/historical_correctness.md) · [Financial ratios](docs/financial_ratios.md) · [Treasury history](docs/treasury_history.md) · [Funding calculator](docs/funding_scenario.md) · [Local dataset publication](docs/local_dataset_publication.md) · [G2 correctness review](docs/correctness_review.md) · [Run the local Company Explorer](docs/company_explorer.md) · [Cohort expansion qualification](docs/cohort_expansion.md) · [U.S. industrial peer screen](docs/peer_expansion_screen.md) · [Ten-company candidate reconciliation](docs/peer_expansion_qualification.md) · [Candidate preparation and review](docs/peer_candidate_workflow.md) · [Local ten-company release](docs/peer_release.md)

## What the application does

| View | What an analyst can do |
|---|---|
| Overview | See recent filings, data freshness, and explainable changes in liquidity and cash flow. |
| Company explorer | Follow annual, quarterly, and trailing twelve-month trends. Inspect original filing lines, calculation inputs, and later revisions. |
| Peer comparison | Compare companies where reporting periods, consolidation scopes, and metric definitions are compatible. See why a value is excluded. |
| Funding scenarios | View 2-, 5-, and 10-year U.S. Treasury par yields and model the effect of a hypothetical rate change on a specified amount of debt. |
| Filing history and data quality | Review filing dates, conflicts, missing disclosures, and dataset publication status. |

The current dataset covers **ten qualified U.S. industrial companies reporting under U.S. GAAP**, with five complete fiscal years and later published quarters where coverage supports them. The first public release covered six, and that snapshot (`v0004`) can still be replayed. Other regions need local filing sources and mappings for accounting standards, currencies, and rate benchmarks. The Japan pilot tests this separately for two companies.

## How historical views work

| Mode | Meaning |
|---|---|
| Latest reported | Use the latest eligible disclosure for each period and identify later revisions. |
| Filed by date | Use supported filings available by the selected date. Each input to a derived metric must satisfy the same cutoff. |
| Platform snapshot | Reproduce a dataset that Filing-to-Funding actually published. Coverage begins with the application's own snapshot archive. |

For example, suppose annual operating cash flow was first reported as $100 million in February and revised to $80 million in May. A March **Filed by date** view shows $100 million. **Latest reported** can show $80 million with the later filing attached. This reconstruction covers supported 10-Ks, 10-Qs, and amendments. Earlier earnings releases and intraday dissemination are out of scope.

## Financial methodology

- **Liquidity and leverage.** Calculate working capital, cash and current ratios, and borrowing-based debt measures from compatible balance-sheet inputs. Count current debt maturities once. Identify restricted cash and bundled lease liabilities where the filing supports it.
- **Cash flow.** Derive standalone quarters from compatible year-to-date disclosures. For example, Q2 operating cash flow is first-half cash flow minus Q1 cash flow. Trailing twelve-month flows require four consecutive, comparable quarters. The application's free cash flow is operating cash flow minus qualifying cash purchases of property, plant, and equipment.
- **Data quality.** Distinguish reported zeros from missing, conflicting, stale, and non-comparable values. Carry the filing accession, observation period, units, calculation version, and source links with each published metric.
- **Funding.** A simple scenario multiplies principal by the share that reprices, the assumed rate change, and the number of years. For example, 25% of $2 billion repricing by 100 basis points for one year produces $5 million of illustrative incremental interest. Treasury yields are reference rates. The scenario depends on the analyst's inputs.

The metrics measure reported balance-sheet liquidity and cash generation. Company Explorer also shows reviewed annual debt maturities and revolving credit for the original six companies, as separate disclosures. Covenants, guarantees, and hedges are outside the assessment.

## Architecture

The application uses SEC filing metadata, financial facts, and Treasury yields. Python jobs preserve source evidence and validate incoming data. PostgreSQL normalizes and versions filing facts, then SQL selects the appropriate historical records and computes comparable metrics. FastAPI serves the results, and Next.js presents the dashboard.

| Layer | Implementation |
|---|---|
| Web | Next.js, React, TypeScript, Tailwind CSS, a shadcn-style button component, and Apache ECharts. |
| API | Python and FastAPI with a versioned REST interface and types generated from OpenAPI. |
| Data | PostgreSQL with `raw`, `core`, and `analytics` schemas. Stage and validate each refresh before publishing a new dataset version. |
| Local development | Docker and local PostgreSQL. |
| Hosting | Vercel for the web app, Google Cloud Run for the API and source-check jobs, Cloud Scheduler for the daily source check and hourly watchdog, private Cloud Storage for source payloads and dataset backups, and Supabase for managed PostgreSQL. |
| Delivery | Pull requests, locally run test suites, protected Vercel previews, and owner-approved releases with a rehearsed rollback. New source data is published only after review. |

Primary sources are [SEC EDGAR](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) and the [U.S. Treasury daily interest-rate feed](https://home.treasury.gov/treasury-daily-interest-rate-xml-feed). Company Facts supplies standard entity-wide XBRL facts. The source filing and notes provide evidence for custom tags, conflicting contexts, and disclosures that need review.

## Repository layout

```text
apps/
  web/                 Next.js dashboard, generated API types, and browser tests
  api/                 FastAPI routes, scenario calculator, and API tests
pipelines/             SEC and Treasury ingestion, validation, and refresh tests
database/              PostgreSQL migrations, normalized facts, analytics, and SQL tests
testdata/              Synthetic edge cases and small filing-backed fixtures
infrastructure/        Docker images and PostgreSQL setup
docs/                  Architecture, coverage, methodology, and operating notes
```

Run and test the database with the [local setup instructions](docs/data_dictionary.md#run-locally).

## Pilot and release history

This list covers the work up to the first public release and summarizes what followed. See the [roadmap](Roadmap.md) for planned work.

1. **Select the pilot companies — complete.** The coverage matrix records the evidence and known comparison issues for Illinois Tool Works, Dover, and Rockwell Automation. The historical backfill verifies the filing and amendment inventory.
2. **Record expected values from the filings — complete.** The reconciliation records balance-sheet and cash-flow examples, including a later disclosure that changed the reporting scope.
3. **Set up the local PostgreSQL model — complete.** Store fiscal periods, filing metadata, versioned financial observations, Treasury rates, and source references.
4. **Load the pilot data — complete.** Import the reviewed SEC and Treasury extracts, preserve their source evidence, and verify that replay adds no duplicates.
5. **Verify calculations and historical cutoffs — complete.** Reconcile quarterly cash flow, working capital, and debt. Check that the chosen date excludes later or unverified disclosures.
6. **Review the pilot — complete.** The local pilot passed for its reviewed sample. The readiness review records the remaining requirements for expansion.
7. **Verify live sources and backfill — complete for the three-company filing window.** The original downloads, accession inventory, and repeatable import are documented.
8. **Qualify historical liquidity and cash flow — complete for the reviewed scope.** Filing-level evidence supports historical balances, standalone quarters, and compatible trailing results.
9. **Complete the financial ratios — complete for the reviewed scope.** Qualify revenue and net income, calculate FCF margin and cash conversion, and publish borrowing-debt ratios where the filing supports the basis.
10. **Backfill Treasury history — complete for the pilot window.** Archive the 2-, 5-, and 10-year par curves, and show the observation date, age, and vintage status.
11. **Build the funding scenario calculator — complete.** Calculate signed interest changes and optional illustrative coupons from explicit inputs.
12. **Publish versioned datasets locally — complete.** Validate candidates, preserve the last good version on refresh failure, and replay archived versions.
13. **Close the G2 correctness gate — complete.** The [correctness review](docs/correctness_review.md) records the validated local snapshot, filing lineage, temporal checks, and refresh recovery.
14. **Build and verify the local Company Explorer — complete.** The three-company slice includes the read-only API, historical modes, filing evidence, and matching CSV exports.
15. **Qualify three additional issuers — complete.** A. O. Smith, IDEX, and Lincoln Electric have a verified filing inventory and reconciled sample metrics.
16. **Complete and validate the six-company web app — complete for the reviewed local release.** Module 3.2 connects the five views to the published cohort. Module 3.3 passed the local G3 checks against v0004. [Run the app](docs/company_explorer.md) · [Review the release evidence](docs/local_release_validation.md).
17. **Prepare and publish the first public release — complete.** The six-company `v0004` went live on 24 November 2026. Module 4.1 records the hosting setup and the decision to start on Supabase Free. Module 4.2 adds source checks, last verified data status, and local recovery. Module 4.3 adds API, PostgreSQL, and browser safeguards. Module 4.4 restores the reviewed snapshots and verifies performance locally. Hosted recovery, security, and performance were release gates. [Hosting and budget](docs/hosting_and_budget.md) · [Refresh and recovery](docs/refresh_and_recovery.md) · [Security and access controls](docs/security_and_access.md) · [Performance and release readiness](docs/performance_and_release_readiness.md).
18. **Extend the public release — complete.** The ten-company `v0006` went live on 4 December 2026 with reviewed debt disclosures. Research Tools, Research Briefs, and the Japan pilot followed. [Public ten-company release](docs/peer_public_release.md) On 27 December 2026, `v0007` extended Treasury rates to 24 December, and a daily job began recording how far filings are verified. [Release checks](docs/joint_release_acceptance.md#going-live)

Financial verification uses independently checked SEC filing examples for real reporting cases and synthetic fixtures for edge cases. The test plan covers amendments, missing quarters, different fiscal calendars, incompatible reporting bases, and interrupted refreshes.
