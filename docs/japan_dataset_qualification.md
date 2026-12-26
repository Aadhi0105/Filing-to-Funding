# G12.1 · Japan annual-period qualification

## Scope and result

Qualify the year from 1 April 2024 through 31 March 2025 for Hitachi, Ltd. (TSE 6501, EDINET E01737) and Mitsubishi Heavy Industries, Ltd. (TSE 7011, EDINET E02126). Both issuers report consolidated IFRS statements in JPY millions. This is the immediately preceding annual period to the live March 2026 pilot, and it provides a same-cohort backfill with a real amendment to test historical replay. The evidence below qualifies the period for ingestion and reconciliation in 12.2. The public Japan dataset is now `jp-v0002`, which includes this period. `jp-v0001` remains available as an archived version. [G11 qualification](japan_pilot.md)

## Filing inventory

| Issuer | Filing event | EDINET document ID | EDINET submission time (JST) | Eligible Tokyo date | Evidence |
| --- | --- | --- | --- | --- | --- |
| Hitachi | Original annual report, term 156 | `S100W56G` | 2025-06-25 15:18 | 2025-06-25 | [Original EDINET cover](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100W56G.pdf#page=1) |
| Mitsubishi Heavy Industries | Original annual report, issuer fiscal 2024 | `S100W6XE` | 2025-06-27 14:13 | 2025-06-27 | [Original EDINET cover](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100W6XE.pdf#page=1) |
| Hitachi | Amendment to term 156, parent `S100W56G` | `S100WFSJ` | 2025-07-31 16:49 | 2025-07-31 | [EDINET amendment cover](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100WFSJ.pdf#page=1) · [Scope and parent filing date](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100WFSJ.pdf#page=2) |

On 15 December 2026, the EDINET public search with all periods and the securities-report family selected showed these submission times and displayed `S100WFSJ` under Hitachi's original annual report. The same search by `E02126` returned 35 documents on one page and showed no amendment attached to the March 2025 report. This is the result of the reviewed public search as of that day. PDF covers independently confirm the dates. The listed minutes are submission metadata and the replay is at Tokyo calendar-day precision. Keep a separately evidenced public availability time if one is later available. [EDINET public search](https://disclosure2.edinet-fsa.go.jp/WEEK0010.aspx) · [Search guidance](https://disclosure2dl.edinet-fsa.go.jp/guide/static/disclosure/download/ESE140133.pdf#page=50)

Hitachi's July amendment changes the executive-remuneration disclosure. It leaves all four selected liquidity inputs unchanged. EDINET provides the original and the amendment separately. Hitachi's current investor-relations copy incorporates the July amendment. Use the original document ID and original statement pages for the four facts. Surface the amendment in filing history from July 31 and record that it did not affect any of the four facts. Exclude the confirmation document and the same-day amendments for other fiscal years from this dataset. [EDINET amendment](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100WFSJ.pdf#page=2) · [Hitachi securities-report archive](https://www.hitachi.com/ja-jp/ir/library/stock/)

## Statement reconciliation

The table uses the current-year column of each **original** consolidated statement. Balances are point-in-time as at 31 March 2025. Operating cash flow covers the 12 months ended on that date. Amounts are JPY millions. Preserve the filed reporting scope. The March 2026 PDFs also show these eight values in their comparative columns. Those later documents corroborate the amounts and carry their own availability dates. [Hitachi original cash flow and accounting basis](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100W56G.pdf#page=114) · [MHI original accounting basis](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100W6XE.pdf#page=86) · [March 2026 scope and statement sources](japan_pilot.md#113--reconciliation)

| Issuer | Cash and cash equivalents | Current assets | Current liabilities | Operating cash flow | Working capital | Current ratio |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Hitachi | [866,242](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100W56G.pdf#page=111) | [6,597,843](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100W56G.pdf#page=111) | [5,907,845](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100W56G.pdf#page=111) | [1,172,240](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100W56G.pdf#page=114) | 689,998 | 1.12× |
| Mitsubishi Heavy Industries | [657,816](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100W6XE.pdf#page=78) | [3,911,632](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100W6XE.pdf#page=78) | [3,146,299](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100W6XE.pdf#page=79) | [530,459](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100W6XE.pdf#page=83) | 765,333 | 1.24× |

Working capital is current assets less current liabilities. Current ratio is current assets divided by positive current liabilities, displayed to two decimal places. A missing input makes the derived metric unavailable. Cash and equivalents are measured as reported and may include restricted amounts. Keep comparative classifications from each source, including held-for-sale disclosures and the cash-flow basis, separate from the headline figures. The public pilot's rules still apply to any cross-market use. [G11 comparison rules](japan_pilot.md#114--local-release-and-cross-market-rules)

## Year-end benchmark

| MOF observation | Eligible Tokyo date | 2-year | 5-year | 10-year |
| --- | --- | ---: | ---: | ---: |
| 2025-03-31 | 2025-04-01 | 0.854% | 1.113% | 1.497% |

The historic CSV contains one March 31 row with these three values in percent. The next business day was April 1, which also has its own observation row. The eligible date is based on the Ministry of Finance's 09:30 JST next-business-day publication schedule. The downloaded history verifies the values currently shown for March 31. It does not establish a contemporaneous file vintage or the exact historical first-publication event. Save the observation date, schedule-derived eligibility date, and retrieval time separately. [MOF historical CSV](https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/historical/jgbcme_all.csv) · [MOF methodology and publication schedule](https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/qa.htm)

## Source use and local evidence

- **Filings.** Use public EDINET PDFs and the public search for this bounded dataset. Public output should carry selected numeric facts, filing metadata, citations and derived metrics. Keep source PDFs and their text in private evidence storage. Respect applicable third-party rights. Identify Filing-to-Funding's selections and calculations when attributing EDINET material. [EDINET terms](https://disclosure2dl.edinet-fsa.go.jp/guide/static/submit/WZEK0030.html) · [Public Data License 1.0](https://www.digital.go.jp/en/resources/open_data/public_data_license_v1.0)
- **EDINET API v2.** An optional server-side connector can use `GET /api/v2/documents.json` with `date` and `type=2` for the dated list. Use EDINET's `120` and `130` document types for annual reports and their amendments. Registration is free and the API requires a key. Query strings containing it must stay out of public URLs, logs and fixture files. This qualification verified the public registry and PDFs without an API account. A live API connector and its behavior remain to be verified if adopted. [EDINET API specification](https://disclosure2dl.edinet-fsa.go.jp/guide/static/disclosure/download/ESE140206.pdf) · [EDINET API FAQ](https://disclosure2dl.edinet-fsa.go.jp/guide/static/disclosure/WZEK0090_001.html#04)
- **JGBs.** Attribute the published sovereign yields to the Ministry of Finance and identify Filing-to-Funding's tenor selection and formatting. The MOF methodology credits Japan Securities Dealers Association reference prices as an input. Use the ministry's derived values for this scope. [MOF terms](https://www.mof.go.jp/english/about_mof/notice/index.html) · [MOF methodology](https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/qa.htm)

The following files were retrieved on 15 December 2026 into the repository's ignored `.local/g12-japan.nosync/` directory. The CSV digest identifies this retrieval. Future downloads can add new dates, so reconcile the selected row even if the full-file digest changes. Use EDINET document IDs as filing identifiers because download URL formats can change. [EDINET public notices](https://disclosure2.edinet-fsa.go.jp/WEEK0010.aspx)

| Local evidence | SHA-256 |
| --- | --- |
| `S100W56G.pdf` | `961d6341a28027f32ef5721f40b9f7eb4a37420b5c98cce3c75c6ef4e6a60176` |
| `S100W6XE.pdf` | `7b8dfd28bf03063d50bfa9a2bbd9781080eba7f525d387c2869bcc7cf3d2a650` |
| `S100WFSJ.pdf` | `5c42f8d303274ef769235150ab35cf92afe1a9fe52d3b06d75c008a4f4e33fca` |
| `jgb.csv` | `85710e5037db557a8e1a81455f477c0e07738e3b041c7dda6d7c8248eda15908` |

## Acceptance cases for 12.2

1. **Keep the dates distinct.** Store the period start and end, document ID, issuer ID, document type, parent link, original submission time and precision, Tokyo eligibility date and its evidence, retrieval time, and source hash. Store the fiscal label as filed and use the explicit period end in the application. An API list date, a later operation timestamp, or the time we fetched the document cannot substitute for its original submission date.
2. **Preserve replay boundaries.** For the March 2025 period, March 31 shows neither the year-end benchmark nor an eligible annual report. April 1 shows the benchmark alone. June 24 still has no eligible annual reports. June 25 shows Hitachi alone through June 26. June 27 shows both originals. July 30 excludes the amendment. July 31 includes it in filing history and keeps Hitachi's four original facts and citations. Interpret each date through the end of that day in `Asia/Tokyo`.
3. **Apply corrections only to the affected facts.** Keep both original and amendment records. Use the amendment's own eligible date for any facts it explicitly changes. Treat an unresolved parent, scope, withdrawal, disclosure-status change or source hash mismatch as requiring review before publication. A later API response can revise metadata on past list dates, so preserve raw observations and status events separately. [EDINET API update and status rules](https://disclosure2dl.edinet-fsa.go.jp/guide/static/disclosure/download/ESE140206.pdf#page=60)
4. **Reconcile and rerun.** Check all eight original statement values, four derived metrics, and three year-end yield points against the tables above. Re-importing the same evidence must create no duplicate filings or facts. Use a synthetic value-changing correction to test that updated facts appear only at their own eligible cutoff. Keep this real Hitachi amendment as the unchanged-value case.

## Run the G12.2 import and replay

Install `pypdfium2` in the local Python environment and run from the repository root. Save the original EDINET PDFs as `S100W56G.pdf`, `S100W6XE.pdf`, and `S100WFSJ.pdf`, and the ministry CSV as `jgb.csv`, in `.local/g12-japan.nosync/`. The [review manifest](../pipelines/japan_2025_review.json) records the source hashes, the file capture times from the reviewed local download, the filing metadata, and the expected statement rows and amounts.

~~~sh
japan_sources=.local/g12-japan.nosync
japan_candidate=$(python -B -m pipelines.ingest_japan ingest "$japan_sources")
python -B -m pipelines.ingest_japan replay "$japan_candidate" --filed-by 2025-07-31
FILING_TEST_JAPAN_SOURCE_DIR="$japan_sources" python -B -m unittest pipelines.tests.test_ingest_japan -v
~~~

The importer verifies the source bytes and statement values before writing one JSON candidate under `candidates/` in the source directory. The filename hashes the **normalized content and provenance**. The same evidence produces the same file. The candidate contains reviewed values and filing citations. The PDFs and their extracted text stay local. For a refreshed MOF CSV, pass `--benchmark-retrieved-at` with its actual ISO 8601 capture timestamp and UTC offset. The import checks the original observation and next business day even when the file contains additional dates.

The local replay covers **31 March through 31 July 2025** in Tokyo time. It returns filing history, each eligible fact and its source page, and the working capital and current ratio calculated from the latest eligible facts. Hitachi's actual amendment adds a filing-history event with no liquidity replacement. The tests exercise a synthetic value-changing correction separately. The source loader covers the specific reviewed filings and amendment in this manifest. Additional EDINET formats or new amendments require source qualification and reconciliation before ingestion.

The candidate is local JSON for the 12.3 API and dataset selector. The G12.2 commands require no PostgreSQL connection or EDINET API key.

## Preview the G12.3 dataset selector

Start FastAPI with the [local candidate](#run-the-g122-import-and-replay) as `FILING_JAPAN_CANDIDATE`, and set `FILING_JAPAN_DATASETS=1`. Set both `NEXT_PUBLIC_FILING_JAPAN_PILOT_ENABLED=1` and `NEXT_PUBLIC_FILING_JAPAN_DATASETS=1` when starting the web app. Use the existing `FILING_API_ORIGIN` setting if the API runs on a different local port. Choose **Japan Pilot** from the navigation.

- **Japan dataset** defaults to the API's active version. A local API uses `jp-v0001` unless `FILING_JAPAN_ACTIVE_VERSION` is set. The public app uses `jp-v0002`, which has the same March 2026 coverage plus the March 2025 backfill. The reporting-year picker shows only the annual periods in the selected version. Changing years sets the cutoff to that year's reviewed end date. The URL carries the dataset, reporting year and cutoff so a saved link can replay the same view.
- **Read-only API.** `GET /api/v1/japan/datasets` lists the Japan versions and their periods. `GET /api/v1/japan/liquidity` accepts `dataset_version`, `period_end`, `filed_by`, and an optional `expected_snapshot_id`. An identity mismatch returns 409. An invalid year or cutoff returns 422. When the original is active, it stays available if the candidate is unreadable. A request explicitly naming that candidate returns 503.
- **Release.** The API verifies the original and the candidate against their pinned identities. The pipeline output and raw evidence stay Git-ignored. The API image includes a pinned copy of the reviewed numeric and citation data. The existing Japan page continues using the original pilot when the new selector flag is off. G12.3 left `jp-v0001` active. Module 12.4 then covered hosted preview, activation and rollback, and `jp-v0002` is now active in the public app. U.S. datasets keep their current endpoints and New York cutoff.

Run the API tests with the path to the candidate in `FILING_TEST_JAPAN_CANDIDATE`. Run the Japan browser test with `FILING_TEST_JAPAN_PILOT=1`, `FILING_TEST_JAPAN_DATASETS=1`, and `FILING_WEB_TEST_ORIGIN` set to the preview origin.

## Hosted release procedure

The API image packages the two reviewed inputs. The [original Japan snapshot](../apps/web/app/international/japan/japan-v0001.json) retains its original content. The [March 2025 release input](../apps/api/data/japan/march-2025.json) matches the candidate produced by the checked local import. The API binds both inputs to the identity of `jp-v0002`. Original PDFs, source text and raw benchmark history remain in local evidence storage.

Stage the image first on the private rehearsal service. Set `FILING_JAPAN_DATASETS=1` and `FILING_JAPAN_CANDIDATE=/opt/filing-to-funding/apps/api/data/japan/march-2025.json`. Use `FILING_JAPAN_ACTIVE_VERSION` to select `jp-v0001` or `jp-v0002`. Verify the protected Vercel preview from the release branch against both revisions. Check the original and the backfill on each side of the traffic switch. Retain the serving Cloud Run revisions and the previous Vercel deployment for rollback.

Before assigning production traffic, check the candidate revision directly with IAM, including anonymous denial, the Japan replay boundaries, and all U.S. archives. Switch the production API first, then enable the selector in the production Vercel build. Check the public domain against the merged release and confirm that the U.S. active version and archived rosters are intact.
