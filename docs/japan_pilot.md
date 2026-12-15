# G11 · Japan liquidity pilot

## 11.1 · Market and sources

Japan is the first international market. The two issuers published Japanese copies of their statutory filings with filing dates, audited consolidated IFRS statements and the same annual period. The Ministry of Finance publishes a downloadable constant-maturity JGB series for the local rate reference. The UK remains a candidate. The FCA National Storage Mechanism provides tagged reports and distinguishes filing and publication dates. Japan had a verified pair of reports and the rate reference needed for this pilot. [EDINET documentation](https://disclosure2dl.edinet-fsa.go.jp/guide/static/disclosure/WZEK0090_001.html) · [FCA National Storage Mechanism](https://www.fca.org.uk/markets/primary-markets/regulatory-disclosures/national-storage-mechanism)

| Source | Pilot use and rights |
| --- | --- |
| Japan FSA EDINET | Filing system and future source for submission times, document IDs and amendment links. The current API is free after registration and requires an API key. The FSA directs users to its EDINET terms and Japan’s Public Data License, with attribution and third-party rights conditions. The pilot uses issuer-published copies of the filed Japanese reports. No EDINET key was needed. [API FAQ](https://disclosure2dl.edinet-fsa.go.jp/guide/static/disclosure/WZEK0090_001.html) · [EDINET terms](https://disclosure2dl.edinet-fsa.go.jp/guide/static/submit/WZEK0030.html) · [Public Data License](https://www.digital.go.jp/en/resources/open_data/public_data_license_v1.0) |
| Hitachi and Mitsubishi Heavy Industries | Publish the issuer’s monetary facts, issuer name, filed date, page locations and source links. Keep the downloaded originals in local evidence storage. Issuer PDFs, logos and report text are outside the release. [Hitachi annual reports](https://www.hitachi.com/ja-jp/ir/library/stock/) · [MHI annual securities reports](https://www.mhi.com/jp/finance/library/financial) |
| Japan Ministry of Finance | Attribute the three selected yields to the Ministry of Finance and label the selection and formatting as Filing-to-Funding’s. The ministry applies PDL 1.0 unless it indicates other rights. The ministry’s methodology credits JSDA Reference Statistical Prices as an input. The pilot displays the ministry’s published derived points and links to its series. [MOF terms](https://www.mof.go.jp/english/about_mof/notice/index.html) · [Published data](https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/index.htm) · [Method and publication time](https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/qa.htm) |

## 11.2 · Accounting and time mapping

- **Identity and period.** Use country plus TSE securities code for the pilot. The population is Hitachi (6501) and Mitsubishi Heavy Industries (7011), with consolidated IFRS annual statements for 1 April 2025 through 31 March 2026. The issuer’s Japanese fiscal-year label refers to its opening year. The UI uses the unambiguous fiscal period end.
- **Statement facts.** Balances are as at 31 March. Operating cash flow covers the entire fiscal year and is as reported. Preserve integer millions of yen and derive working capital and the current ratio from the published current totals. An unavailable filing has no values. Treat any zero or negative current-liabilities denominator as unavailable for the ratio.
- **Scope.** IFRS current classifications reflect the operating cycle and other classification criteria. Reported cash and cash equivalents can include restricted balances. Mitsubishi’s current totals include held-for-sale assets and related liabilities, while its cash-flow statement includes the discontinued operation. The values are as reported and do not adjust its disposal group. [IAS 1](https://www.ifrs.org/issued-standards/list-of-standards/ias-1-presentation-of-financial-statements/) · [IFRIC discussion on restrictions on cash](https://www.ifrs.org/news-and-events/updates/ifric/2021/ifric-update-september-2021/)
- **Availability.** The Japanese covers verify date precision. The filter means filed by the end of the chosen Tokyo calendar day. The period end, original filing date and rate availability date are distinct fields. Exact filing times and amendment history are outside this snapshot. The replay window ends on 24 June 2026 and uses only the two reviewed reports. Adding a correction or later period requires an independently reviewed snapshot with its own source version and actual availability.
- **Rate benchmark.** JGB yields are published in percent. The historical row for 31 March 2026 gives 1.375%, 1.804% and 2.366% for 2, 5 and 10 years. MOF publishes at 09:30 JST the following business day, so the points first appear in day-level replay on 1 April. March 31 describes the observation and April 1 describes availability. The pilot uses the fixed fiscal year-end curve as context.

## 11.3 · Reconciliation

| Issuer | Tokyo filing date | Cash and equivalents | Current assets | Current liabilities | Operating cash flow |
| --- | --- | ---: | ---: | ---: | ---: |
| Hitachi (6501) | 22 Jun 2026 | 1,323,480 | 7,867,239 | 7,167,139 | 1,668,061 |
| Mitsubishi Heavy Industries (7011) | 24 Jun 2026 | 1,334,874 | 5,440,426 | 4,261,212 | 942,619 |

All amounts are in JPY millions. Values use the current-year column of the consolidated statement. Hitachi’s sources are physical PDF pages 2, 115, 118 and 119. MHI’s are physical pages 4, 84, 85, 89 and 92. Each displayed fact links to its statement page. [Hitachi filed report](https://www.hitachi.com/content/dam/hitachi/global/ja_jp/ir/media/library/stock/hit_sr_fy2025_2_ja.pdf#page=115) · [MHI filed report](https://www.mhi.com/jp/finance/library/financial/pdf/2025/2025_04_all.pdf#page=84)

To repeat the reconciliation, save the unmodified [Hitachi PDF](https://www.hitachi.com/content/dam/hitachi/global/ja_jp/ir/media/library/stock/hit_sr_fy2025_2_ja.pdf), [MHI PDF](https://www.mhi.com/jp/finance/library/financial/pdf/2025/2025_04_all.pdf) and [MOF CSV](https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/historical/jgbcme_all.csv) as hitachi.pdf, mhi.pdf and jgb.csv in the repository-local evidence directory. Use a Python environment with pypdfium2 and run from the repository root.

~~~sh
python -B -m pipelines.verify_japan_pilot .local/g11-japan.nosync
~~~

The checker pins both PDF hashes, checks the filing cover dates, statement scope, currency and period, and reconciles the eight figures and three yield points. It checks the selected MOF row so later additions to the history do not require changing the pilot.

## 11.4 · Local release and cross-market rules

The immutable Japan snapshot is [jp-v0001](../apps/web/app/international/japan/japan-v0001.json). Set NEXT_PUBLIC_FILING_JAPAN_PILOT_ENABLED=1 when starting or building the web app and open Japan Pilot in the main navigation. The page reads the reviewed snapshot from the repository. The G11 pack needs no database migration, credential, or refresh schedule. A build with the switch off omits the navigation entry and returns 404 on the pilot route.

Within this pilot, compare the same period, consolidated basis and JPY scale. Keep held-for-sale and discontinued operations visible when interpreting differences. Across markets, distinguish IFRS from U.S. GAAP and require reviewed agreement on definitions, scope and periods before comparing ratios. For amounts, also require a cited FX method and period-aligned rates. Use period-end FX for balances and approved transaction or representative period rates for flows. Keep raw JPY and USD amounts and ratios out of pooled rankings. Treat JGB and Treasury yields as currency-specific sovereign references. Any future funding comparison needs matched tenors, consistent conventions and separate credit spreads.

The acceptance cases cover the March 31 and April 1 benchmark boundary, no eligible reports before June 22, Hitachi only on June 22, both reports on June 24, direct evidence links, and invalid dates. Publish a successor snapshot only after validating source rights, times and amendments, reconciliation, and replay. Live production rollout is a separate release action.
