# Phase 15.1 shared Market Overview

The Overview selects a filing market. U.S. URLs keep their original parameters. Japan uses the same annual replay as the Japan comparison page, with its own snapshot, reporting year and end-of-day Tokyo cutoff. The cards share a layout. Each market keeps its reporting periods, metric definitions, currency and evidence links. Region is separate from filing market because future markets may share a region without sharing a filing source or calendar. The switch remembers each market's last selection in the current browser tab. A shared URL carries the selected market and its filters.

## Japan qualification

On 27 December 2026, the EDINET public search returned one page for each issuer when searched over all dates with annual, semiannual and quarterly reports and their amendments selected. Mitsubishi Electric (E01739) returned 35 records and MinebeaMitsumi (E01607) returned 38. For each of the four originals, the public index gave the local submission time and showed no annual-report amendment through the relevant reviewed date. The windows are bounded by the existing snapshot dates of July 31, 2025 and June 24, 2026. A report becomes eligible at its public record's Tokyo calendar day for end-of-day replay. The recorded submission minute is EDINET metadata. The preview does not offer intraday replay or independently establish the exact public posting instant. [Official EDINET filing index](https://disclosure2.edinet-fsa.go.jp/WEEK0010.aspx)

| Issuer | Year ended | EDINET document and submission (JST) | Cash | Current assets | Current liabilities | Operating cash flow | Working capital | Current ratio |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mitsubishi Electric (6503) | 2025-03-31 | [S100W0EM](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100W0EM.pdf), June 20 at 12:44 | 757,331 | 3,747,535 | 1,847,029 | 455,905 | 1,900,506 | 2.03× |
| MinebeaMitsumi (6479) | 2025-03-31 | [S100W5ZE](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100W5ZE.pdf), June 26 at 09:30 | 214,256 | 904,144 | 477,232 | 133,672 | 426,912 | 1.89× |
| Mitsubishi Electric (6503) | 2026-03-31 | [S100YD3V](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100YD3V.pdf), June 19 at 16:47 | 731,609 | 4,027,161 | 2,281,504 | 575,993 | 1,745,657 | 1.77× |
| MinebeaMitsumi (6479) | 2026-03-31 | [S100YISS](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100YISS.pdf), June 24 at 15:40 | 227,522 | 1,028,731 | 602,200 | 94,850 | 426,531 | 1.71× |

Amounts are in JPY millions. The reconciler checks the current-year column, fiscal period, consolidated IFRS scope and unit, then derives working capital and current ratio from the same balances. The 2026 Mitsubishi Electric report reclassifies some prior-year line items, so the 2025 replay uses the original annual report. MinebeaMitsumi's 2026 reporting scope includes Minebea Linear Motion from its October 2025 acquisition. [Mitsubishi Electric statutory report archive](https://www.mitsubishielectric.co.jp/investors/data/negotiable-securities/) · [MinebeaMitsumi FY2026 results and acquisition note](https://www.minebeamitsumi.com/english/investors/disclosure/financial/p2026/summary04/)

The [review manifest](../pipelines/japan_roster_review.json) publishes selected facts, citation pages, dates and hashes. The issuer and EDINET copies agree on all 16 source figures. The MinebeaMitsumi copies are byte-identical. Mitsubishi Electric adds three pages at the front of its copies, and citations map to the specific copy used. The four originals and the four issuer archive copies are retained in the project's ignored local evidence directory. Git carries only the narrow fact selection, provenance and Filing-to-Funding's derived figures. [EDINET terms](https://disclosure2dl.edinet-fsa.go.jp/guide/static/submit/WZEK0030.html) · [Japan Public Data License](https://www.digital.go.jp/en/resources/open_data/public_data_license_v1.0)

## Versioning, preview and rollback

`jp-v0003` extends the existing March 2025 and March 2026 payloads with the reviewed roster. It pins the parent `jp-v0002` identity and the supplement, which hashes each reviewed period independently. It preserves the `jp-v0001` and `jp-v0002` data and snapshot IDs. The candidate uses the same Japan API and the same Tokyo cutoff in the cards, table and history. Before eligibility the cards show the issuer name with a filing status. The table shows no figures or source evidence for that issuer.

The two opt-ins are `FILING_SHARED_MARKET_OVERVIEW=1` on the web process and `FILING_JAPAN_ROSTER_PREVIEW=1` on the API. The latter requires the existing `FILING_JAPAN_CANDIDATE` parent pack and the normal Japan dataset flag. Select `FILING_JAPAN_ACTIVE_VERSION=jp-v0003` only in the isolated preview. For rollback, select `jp-v0002` and unset both opt-ins. The protected preview reuses the existing Vercel project and Cloud Run rehearsal service. It adds a tagged revision with zero default traffic. There are no database migrations or new public proxy routes. The first scheduled coverage run passed and the Phase 14 record merged in [PR #47](https://github.com/Aadhi0105/Filing-to-Funding/pull/47) before this hosted signoff.

To reproduce the data locally, save each issuer copy as `<EDINET ID>.pdf` and each regulator copy as `edinet-<EDINET ID>.pdf` under the same evidence directory. With the project Python environment and `pypdfium2` active, run:

~~~sh
python -m pipelines.qualify_japan_roster /path/to/ignored/evidence /path/to/ignored/roster-rebuild.json
~~~

Compare the printed digest with `ROSTER_ID` in [the API catalog](../apps/api/japan.py). The manifest requires an original for each company and year. A new real amendment or changed filing status needs a separate review of its parent, applicability and evidence. The synthetic correction test verifies the replay semantics independently.


## Local acceptance

- Both issuers' filing-day boundaries passed in both years with the original PDFs available. The first import and two reruns produced the same pack. Invalid evidence, a missing file, a changed source amount, an ambiguous parent, and a tampered pack fail validation. Replay preserved Hitachi's July 31 amendment and its original values. A synthetic correction changed only the affected fact from its own eligible day.
- The production-mode browser preview passed six enabled cases, including U.S. and Japan market switches, independent filter restore, all four filing links and matching values, invalid cutoffs, archive replay and the narrow screen layout. One default-build-only case was skipped in this enabled preview.
- Ten direct API comparisons against pre-change main were byte-identical across U.S. Overview and company endpoints and the prior Japan liquidity and history versions. The local U.S. test originally treated only `v0006` as a ten-issuer version. The same assertion failed on the pre-change server when `v0007` was active. Its test expectation now recognizes both versions.


## Hosted preview signoff

Verified on 28 December 2026. The hosted build uses commit `42187ce11be2e237e44d9905bfa9781da28cac3b` in Vercel deployment `dpl_BX8U4XrhMX4ZK3k842nNCnMNfc2t`. It connects to `ftf-api-rehearsal-g151-preview`, with container manifest `sha256:26104a71213acb0dae608e789cd8442fe87dea3379579106aa1f706f7df13030`. The candidate Japan snapshot ID is `3922c7ac54210ccdf706b28814a4424b23c4b81767ee1d9cd3ff9b722404f49c`. [Protected preview](https://filing-to-funding-ipqgl96x0-psat0501-5187.vercel.app/overview?market=jp)

| Check | Result |
| --- | --- |
| Company cards and filing pages | Opened all four cards from the hosted Overview. Every link kept the selected version, year, Tokyo date and issuer anchor. Annual report and cash-flow statement links resolved to the issuer documents. The displayed operating cash flows matched in the cards and table. |
| Tokyo replay | For each issuer and year, the API withheld facts on the day before the original and returned them on its filing day. In the browser, MinebeaMitsumi showed its filing as unavailable on June 23, 2026. Its figures appeared on June 24. Hitachi's July 31, 2025 amendment was absent on July 30 and appeared the next day with the cash figure and its original citation intact. |
| Market settings | Switching from the U.S. to Japan and back preserved the U.S. snapshot and the Japanese Tokyo cutoff independently. |
| U.S. archives | Hosted browser views returned six issuers for `v0004` and ten for `v0006`. Direct `v0004`, `v0006`, and `v0007` Overview responses matched the previous rehearsal revision byte for byte. |
| Japan archives | Both archive IDs matched the previous rehearsal revision. Four replay responses across `jp-v0001` and `jp-v0002` matched byte for byte. Both archive selections opened in the browser. The older URLs and statement links remained valid. |
| Access and isolation | Vercel redirected anonymous visitors to sign-in. Cloud Run denied anonymous access. The tagged revision uses the existing rehearsal identity and catalog, has zero default traffic and can scale to zero. The normal rehearsal revision remained `g14-review`. The production API stayed at `g14-joint`, and the public catalog still served U.S. `v0007` and Japan `jp-v0002`. |

The originals for all eight issuer-year combinations were checked. Mitsubishi Heavy Industries' issuer site challenged the automated download of the March 2026 report. An independent document read of the exact issuer URL confirmed its June 24 filing cover and operating cash flow on physical page 89. EDINET also returned the same statutory filing, `S100YHZG`. [Issuer report](https://www.mhi.com/jp/finance/library/financial/pdf/2025/2025_04_all.pdf#page=89) · [EDINET filing](https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100YHZG.pdf)

The production merge, frontend activation and Japan catalog switch await explicit owner approval. For preview rollback, remove only the Phase 15.1 branch settings and tagged route. The default rehearsal and production traffic assignments are independent of this preview.
