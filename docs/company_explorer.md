# Local Company Explorer

The local web app reads published snapshots through a versioned FastAPI API and Next.js. Local v0006 covers AOS, DOV, FLS, HUBB, IEX, IR, ITW, LECO, ROK, and XYL. It supports **Latest reported**, **Filed by date**, and **Platform snapshot** for the published local versions. Select an annual, quarterly, or trailing period, inspect the reported metrics and underlying SEC evidence, chart one metric's history, and export the selected period and charted series.


| View | What to check |
| --- | --- |
| Overview | Latest fiscal quarter with an eligible filing for each issuer, key liquidity indicators, and a link to the calculation evidence. |
| Company Explorer | Quarter, annual, and trailing values, the history of one chosen metric, source observations, and filing revisions. |
| Peer Comparison | Free cash flow, working capital, or current ratio on a common reporting date. Flow values require aligned start dates and consolidated scope. Dover’s continuing-operations flows and Rockwell’s Sensia transition flows are withheld in affected comparisons. |
| Funding Scenarios | 2Y, 5Y, and 10Y Treasury rates with observation age and vintage. Enter the exposure and shock to see the change in interest and sensitivity at ±50 basis points. A user-entered spread adds an illustrative coupon. |
| Data Quality & Filing History | Publication checks, verified SEC filing dates and accessions, and the number of qualified facts by filing. An issuer may have an eligible filing for a period where a displayed metric remains unavailable. |

AOS, IEX, and LECO each have 27 verified filing records. Qualified statement coverage for these issuers is limited to the samples documented in [cohort qualification](cohort_expansion.md). Some quarter and trailing calculations still lack compatible inputs. The app withholds borrowing ratios for these issuers while the lease basis is unverified. The four v0006 peers have 27 reconciled filings each. Flowserve's quarterly cash ratios stay blank and the new peers' borrowing-only metrics require separate qualification. Archived datasets retain their original membership and methodology. [Ten-company release](peer_release.md)

## Start locally

From the repository root, start the [Docker PostgreSQL database](data_dictionary.md#reproduce-the-database-with-docker-compose) and prepare the published snapshots.

```sh
python3 -m venv .local/phase2-python
.local/phase2-python/bin/python -m pip install -r apps/api/requirements.lock.txt
.local/phase2-python/bin/python -m apps.api.prepare_local
.local/phase2-python/bin/python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

The preparation command restores each published archive into a separate app database and verifies its identity. The application uses a read-only PostgreSQL login. Its generated password is stored in the Git-ignored `.local/phase2-api/password` with owner-only permissions. Run the preparation command again after publishing a new dataset.

In a second terminal with Node.js available, run the following from the repository root.

```sh
npm --prefix apps/web ci
NEXT_TELEMETRY_DISABLED=1 npm --prefix apps/web run dev -- --hostname 127.0.0.1 --port 3000
```

Use this command to select the repository-local Node installation on the review Mac.

```sh
export PATH="$PWD/.local/phase2-node/node-v24.22.3-darwin-arm64/bin:$PATH"
```

Open [Company Explorer](http://127.0.0.1:3000/) or the [FastAPI reference](http://127.0.0.1:8000/docs) while the services are running. The Next.js server proxies `/api/v1/` to the local API. Set `FILING_API_ORIGIN` on the web server if the API uses a different loopback port.

## Historical modes and evidence

| Reporting mode | Dataset and selection |
| --- | --- |
| Latest reported | Uses the active published dataset and the latest eligible disclosure in its reporting scope. |
| Filed by date | Uses the active dataset and the selected New York end-of-day cutoff within its verified filing window. |
| Platform snapshot | Uses the selected archived database and its original methodology. Snapshots before migration 008 lack annual flows and linked filing revisions. |

The Explorer preserves the company, fiscal period, duration, and reporting mode in its URL. Unavailable values retain their quality status and stay blank in the CSV. Chart lines break at missing values and changes in reporting scope. The accessible chart table shows each point, its period end, and its filings. Ratios there are rounded to four decimal places, and the CSV has the exact values. Selected metrics link to their source facts, with the original SEC accession, filing date, and document location. The export carries the same dataset, methodology, cutoff, scopes, statuses, and source accessions. If the active version changes between the chart and export requests, the API asks for a refresh before serving the export.

## Debt and revolving credit

Open **Debt & revolvers** in Company Explorer. The section follows the company and reporting view. Each note shows its own annual period and filing date. The fiscal period controls apply to the cash-flow and statement view.

The maturity chart uses qualified principal amounts. It leaves unquantified years blank and labels the combined thereafter bucket separately. Open **View maturity amounts and citations** for exact dollar values and SEC links. The revolving credit panel shows the stated commitments and expiries, year-end draws, and separately disclosed availability. It retains month-only expiries and flags when a stated expiry has been reached by the selected cutoff.

Try [Illinois Tool Works before its FY2025 filing](http://127.0.0.1:3000/?company=0000049826&section=debt&mode=filed_by&filed_by=2026-02-12) or [Rockwell’s partial maturity coverage](http://127.0.0.1:3000/?company=0001024478&section=debt&mode=platform_snapshot&dataset_version=v0005). Versions before v0005 predate published debt evidence. [Publication and replay](debt_note_publication.md)

Run `FILING_TEST_DEBT_UI=1` for the debt-view browser checks against a local catalog with v0005 active.

## Metric history

Add `history_metric` to a company `analysis` or `export.csv` request to get that metric for up to nine fiscal periods ending at the selected one. The Explorer uses it for the **Chart metric** switch.

- **Choosing a metric.** Free cash flow is the default. The choice stays in the shared link as `metric` and carries over when the company, period, or reporting view changes. Opening **Debt & revolvers** by link does not carry it.
- **Evidence.** Choose a point in the chart, or a period in its data table, to see that period's filing evidence. Changing the selection returns to the selected period.
- **Gaps.** The chart states how many periods have a value and why an empty chart has none. The line breaks at withheld values, missing fiscal periods, and changes of reporting or debt basis.
- **Export.** With another metric selected, **Export CSV** adds that metric's `metric_history` section. The free cash flow file is unchanged.

```text
/api/v1/companies/0000049826/analysis?fiscal_year=2026&quarter=2&history_metric=fcf_margin&expected_dataset_version=v0006
```

- **Metrics.** The [12 audited keys](metric_history_coverage.md#metric-inventory) are accepted. Any other key returns HTTP 422.
- **Response.** `history` holds the metric, its unit, its points from oldest to newest, and the filing facts behind them. Values are exact decimal strings in the source unit. A withheld value is null with its status, and a reported zero stays `"0"`.
- **Dates.** Every point has its fiscal label and period end. `period_start` is null for a balance and for a trailing window that is unavailable.
- **Line breaks.** Break a chart line at a null value and wherever `reporting_basis`, `scope_key`, or a borrowing metric's `debt_basis` changes.
- **Export.** The CSV adds a `metric_history` section and three final columns, `fiscal_year`, `quarter`, and `debt_basis`. The `selected_period` and `free_cash_flow_history` sections remain.
- **Existing calls.** Requests without `history_metric` return the same JSON and CSV as before.
- **Selection.** History uses the version and cutoff of the rest of the request. A stale `expected_dataset_version` returns HTTP 409. A filing date still applies only to the active release, so an archived version cannot be combined with an earlier date.

An API deployed before this change ignores the parameter and returns no `history`. The Explorer then keeps the free cash flow chart and hides the metric switch.

## Japan and UK companies

Set `FILING_SHARED_EXPLORER=1` on the website to open Japan and UK companies in Company Explorer. It also needs `FILING_SHARED_MARKET_OVERVIEW=1`, and `FILING_UK_MARKET=1` for the UK. It is off by default. With it off, Explorer covers U.S. companies only and Overview cards keep their previous links.

- **Address.** `/?market=uk&company=TPK&dataset_version=uk-v0003&period_end=2025-12-31&filed_by=2026-12-28&metric=cash`. Use `market=jp` for Japan. An address without `market` is a U.S. link and keeps its original parameters.
- **Data.** `apps/web/app/explorer` holds one adapter per market. The website's server loads the figures and sends the browser only the selected company. The public proxy still refuses the Japan and UK history routes.
- **Chart.** Japan and the UK open on operating cash flow. The line breaks where years are not comparable, and the page says why.
- **Errors.** An unknown market or company, an invalid date, an unavailable version and a temporary failure each show their own message. No other figures appear in their place.
- **Turn it off.** Remove the setting and redeploy the website. No data changes.

Run its browser tests against a build with the setting on:

```sh
FILING_TEST_SHARED_EXPLORER=1 npm --prefix apps/web run test:e2e -- company-explorer
```

## Filing history for every market

Set `NEXT_PUBLIC_FILING_SHARED_FILINGS=1` to list Japan and UK reports in Data Quality & Filing History. It is off by default and needs `FILING_SHARED_EXPLORER=1` and the settings that depends on. The build stops if one is missing.

- **Address.** `/data-quality?market=uk&dataset_version=uk-v0003&company=COST`. Without `company` it lists every company.
- **Dates.** The U.S. uses the SEC filing date, Japan the EDINET public record day and the UK the day Companies House received the report.
- **Old pages.** `/international/japan` and `/international/uk` redirect to the company in Explorer, or to the market's Overview when the address names no company. The Japan Pilot menu entry goes.
- **Japan's bond yields and each market's comparison rules** appear below the company in Explorer.
- **U.S.-only pages.** Peer Comparison, Funding Scenarios, Research Tools and Research Briefs say so.
- **Turn it off.** Set it to 0 and redeploy. The old pages and menu entry return. Turn this off before turning off `FILING_SHARED_EXPLORER`.

```sh
FILING_TEST_SHARED_FILINGS=1 npm --prefix apps/web run test:e2e -- market-filings
```

## Polished layout

Set `NEXT_PUBLIC_FILING_POLISHED_LAYOUT=1` to turn on the consistent layout for every market. It is off by default and does not depend on the other settings.

- **Amounts.** Japan and UK Overview cards show the currency and unit with the published precision. Tables right-align figures, and Explorer's Period metrics shorten large U.S. amounts. Chart data and exports keep exact values.
- **Funding inputs.** Share repricing is entered as a percentage and the principal shows thousands separators. `funding-inputs.ts` converts both to the values the API already accepts, without rounding.
- **How this is calculated.** `calculation-steps.ts` combines the filed amounts listed as evidence. The steps appear only when they give the published value exactly for amounts, or to nine significant digits for ratios.
- **Status line.** A routine review delay is one line with the full notice under Details. Funding Scenarios keeps the full notice. Failed, late, held, corrected or unknown checks and old filing coverage keep the full warning on every U.S. page.
- **Peer chart.** Bars use the comparison table's rows, in the same order. Companies without a comparable value are listed with the table's reason.
- **Turn it off.** Set it to 0 and redeploy. No data changes.

```sh
FILING_TEST_POLISHED_LAYOUT=1 npm --prefix apps/web run test:e2e -- polished-layout
```

## Verify

With the two services running, run the API and browser checks from the repository root.

```sh
FILING_TEST_LOCAL_API=1 .local/phase2-python/bin/python -m unittest discover -s apps/api/tests
python3 -m unittest discover -s pipelines/tests
npm --prefix apps/web run typecheck
FILING_BROWSER_CHANNEL=chrome npm --prefix apps/web run test:e2e
NEXT_TELEMETRY_DISABLED=1 npm --prefix apps/web run build
```

The browser tests use a fresh test session and the installed Chrome when the channel is specified. They check the filing cutoff, archived methodology, chart and CSV agreement, keyboard navigation, and phone layout.

The web types are generated from the FastAPI OpenAPI schema. Regenerate them from the repository root after API contract changes.

```sh
.local/phase2-python/bin/python -B -c 'import json; from apps.api.main import app; print(json.dumps(app.openapi()))' > .local/phase2-api/openapi.json
apps/web/node_modules/.bin/openapi-typescript .local/phase2-api/openapi.json -o apps/web/app/api-types.ts
```
