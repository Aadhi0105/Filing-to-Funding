# Metric history coverage audit

**14A.1, 26 December 2026.** All 12 Company Explorer metrics map to an existing PostgreSQL calculation, a fixed unit, and an explicit status when a value is withheld. No new calculation is needed to chart what is already published. Depth varies widely, from 27 quarters of free cash flow for Illinois Tool Works to one for A. O. Smith.

- [Coverage by version, issuer, period type, metric, scope, debt basis, and status](metric_history_coverage.csv)
- [Evidence cases](../testdata/metric_history/cases.json)
- [Audit script](../pipelines/audit_metric_history.py) and [its tests](../pipelines/tests/test_audit_metric_history.py)

## Metric inventory

Keys and units were identical in every response read. The API assembles them in [`cash_flow()` and `selected_metrics()`](../apps/api/company_data.py).

| Key | Unit | Calculation in `analytics` | Definition |
| --- | --- | --- | --- |
| `operating_cash_flow` | USD | `historical_quarter_cash_flow`, `historical_ttm_cash_flow`, `historical_annual_cash_flow` | Reported operating cash flow on the period's scope |
| `cash_capex` | USD | Same | Gross cash capital expenditure, shown as a positive outflow |
| `free_cash_flow` | USD | Same | Operating cash flow less cash capex |
| `fcf_margin` | fraction | `historical_cash_flow_ratios` | Free cash flow divided by positive revenue from the same filings and scope |
| `cash_conversion` | x | `historical_cash_flow_ratios` | Operating cash flow divided by positive net income on the same basis |
| `working_capital` | USD | `pilot_balance_sheet` | Current assets less current liabilities |
| `current_ratio` | x | `pilot_balance_sheet` | Current assets divided by current liabilities |
| `cash_ratio` | x | `pilot_balance_sheet` | Cash and equivalents divided by current liabilities |
| `borrowing_debt` | USD | `historical_borrowing_metrics` | Reported debt with verified lease treatment |
| `net_borrowing_debt` | USD | `historical_borrowing_metrics` | Borrowing debt less cash and equivalents |
| `debt_to_assets` | x | `historical_borrowing_metrics` | Borrowing debt divided by total assets |
| `cash_to_debt` | x | `historical_borrowing_metrics` | Cash and equivalents divided by borrowing debt |

The first five cover a period and carry its actual start and end. The other seven are point-in-time balances with no start date. A balance shown beside a trailing flow is the ending balance, so the quarterly and trailing selections return the same balance values.

## Availability policy

Plot a point only when its status is `available`. Every other status has a null value and should appear as a gap with its reason.

| Reason | Status | Where it occurs |
| --- | --- | --- |
| Older methodology | `unsupported_by_snapshot` | Annual flow metrics in `v0001`. Balances at the same year-end remain available. |
| Missing input or incompatible scope | `missing_compatible_operands` | A required statement line, or the prior cumulative filing on the same scope, is absent. The status does not separate these two causes. |
| Incomplete trailing window | `missing_compatible_quarters` | Fewer than four consecutive quarters share a scope, including the quarters after each scope change. |
| Missing ratio input | `missing_compatible_denominator` | Dover's FY2020 quarters and the trailing period ending FY2020 Q4. |
| Invalid denominator | `nonpositive_denominator` | Loss periods for Flowserve and Ingersoll Rand. |
| Lease basis unverified | `unverified_borrowing_basis` | Debt lines exist, but no filing note establishes the lease treatment. |
| Issuer outside the debt mapping | `unsupported_issuer` | All borrowing metrics for the seven issuers other than Dover, Illinois Tool Works, and Rockwell. |

The SQL can also return `conflicting_observations`, `mixed_filings`, `unsupported_fiscal_period`, `invalid_capex_basis`, and `invalid_borrowing_basis`. None appeared in this audit, so a chart must still handle them.

**Quarterly and trailing flows.** Q2, Q3, and Q4 subtract the previous cumulative filing on the same scope. Q4 needs both the annual and nine-month filings. A trailing value needs four consecutive quarters on one scope.

**Borrowing metrics.** These need reported debt and a lease note from the same filing. In the published data only annual filings meet that test, for Dover in FY2020 to FY2025 and Rockwell in FY2023 to FY2026. Quarterly points therefore exist only at fiscal year-end.

## Coverage in the active release

Each cell shows available periods out of listed periods in `v0006`. The lists include the FY2020 opening periods, or FY2021 for Rockwell. Metrics share a column where their counts are identical.

### Quarterly

| Issuer | OCF, capex, FCF | FCF margin | Cash conversion | Working capital, current ratio | Cash ratio | Four borrowing metrics |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| AOS | 1/27 | 1/27 | 1/27 | 4/27 | 4/27 | 0/27 |
| DOV | 27/27 | 23/27 | 23/27 | 27/27 | 27/27 | 6/27 |
| FLS | 27/27 | 27/27 | 25/27 | 27/27 | 6/27 | 0/27 |
| HUBB | 25/27 | 25/27 | 25/27 | 27/27 | 27/27 | 0/27 |
| IEX | 1/27 | 1/27 | 1/27 | 3/27 | 3/27 | 0/27 |
| IR | 26/27 | 26/27 | 23/27 | 27/27 | 27/27 | 0/27 |
| ITW | 27/27 | 27/27 | 27/27 | 27/27 | 27/27 | 0/27 |
| LECO | 1/27 | 1/27 | 1/27 | 3/27 | 3/27 | 0/27 |
| ROK | 24/24 | 24/24 | 24/24 | 24/24 | 24/24 | 4/24 |
| XYL | 27/27 | 27/27 | 27/27 | 27/27 | 27/27 | 0/27 |

### Trailing 12 months

| Issuer | OCF, capex, FCF | FCF margin | Cash conversion | Working capital, current ratio | Cash ratio | Four borrowing metrics |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| AOS | 0/27 | 0/27 | 0/27 | 4/27 | 4/27 | 0/27 |
| DOV | 20/27 | 19/27 | 19/27 | 27/27 | 27/27 | 6/27 |
| FLS | 24/27 | 24/27 | 24/27 | 27/27 | 6/27 | 0/27 |
| HUBB | 13/27 | 13/27 | 13/27 | 27/27 | 27/27 | 0/27 |
| IEX | 0/27 | 0/27 | 0/27 | 3/27 | 3/27 | 0/27 |
| IR | 14/27 | 14/27 | 13/27 | 27/27 | 27/27 | 0/27 |
| ITW | 21/27 | 21/27 | 21/27 | 27/27 | 27/27 | 0/27 |
| LECO | 0/27 | 0/27 | 0/27 | 3/27 | 3/27 | 0/27 |
| ROK | 18/24 | 18/24 | 18/24 | 24/24 | 24/24 | 4/24 |
| XYL | 24/27 | 24/27 | 24/27 | 27/27 | 27/27 | 0/27 |

### Annual

| Issuer | OCF, capex, FCF | FCF margin | Cash conversion | Working capital, current ratio | Cash ratio | Four borrowing metrics |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| AOS | 2/6 | 2/6 | 2/6 | 2/6 | 2/6 | 0/6 |
| DOV | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 |
| FLS | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 | 0/6 |
| HUBB | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 | 0/6 |
| IEX | 1/6 | 1/6 | 1/6 | 1/6 | 1/6 | 0/6 |
| IR | 6/6 | 6/6 | 5/6 | 6/6 | 6/6 | 0/6 |
| ITW | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 | 0/6 |
| LECO | 1/6 | 1/6 | 1/6 | 1/6 | 1/6 | 0/6 |
| ROK | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 | 4/6 |
| XYL | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 | 0/6 |

A. O. Smith, IDEX, and Lincoln Electric have one qualified quarterly flow each and no trailing value. Show these as single observations. They do not support a trend.

### Scope changes that must break a line

| Issuer | Boundary |
| --- | --- |
| Dover | FY2020 continuing operations, then the scope including ESG from FY2021 Q1, then continuing operations excluding ESG from FY2024 Q3. Annual results change scope at FY2024. |
| Illinois Tool Works | FIFO inventory basis from FY2024 |
| Rockwell | Sensia transition from FY2026 |
| Hubbell, Ingersoll Rand | Scope alternates between as-reported and continuing operations. The annual and quarterly boundaries differ, so a scope can resume after a gap. |

## Older releases

| Release read | Result against `v0006` for the same selections |
| --- | --- |
| `v0001`, all period types | 1,998 of 2,088 points have the same value, status, and scope. The other 90 are annual flow metrics that `v0001` does not support. |
| `v0003`, annual only | All 216 points match. |
| `v0004`, all period types | All 4,248 points match. |

`v0002` and the quarterly and trailing selections in `v0003` were not read. The local-only `v0005` was not accessible.

## Checks

- **Published responses.** The audit read 1,140 selections containing 13,680 metric points. Every value has an `available` status, linked facts, and linked filings. Every withheld metric is null. No published value is zero.
- **Arithmetic.** Free cash flow equals operating cash flow less capex wherever it is available. Every ratio returned with a numerator and denominator equals their quotient.
- **Independent recomputation.** All 1,920 `v0006` flow and liquidity points for Flowserve, Hubbell, Ingersoll Rand, and Xylem agree with a separate calculation from the [reconciled statement evidence](peer_expansion_statement_coverage.csv), including which points are withheld. Their 960 borrowing points are all withheld. That calculation was a one-off and is not part of the committed script.
- **Evidence cases.** All 12 cases passed against the public API. They cover the Illinois Tool Works filing boundary, the Dover scope change, sparse A. O. Smith coverage, the Flowserve cash tag, borrowing-basis gaps, Rockwell's verified borrowing debt, and the archive without annual support. Each positive case has an exact value and SEC filing link.

SEC.gov was not reachable from the audit environment. Expected values come from statement evidence already reviewed in this repository. The filings were not reopened. The offline tests tie the expected values to that evidence, except the Illinois Tool Works revenue and net income, which come from the [ratio reconciliation](financial_ratios.md#reconciled-results).

## Japan annual metrics

Japan has its own API, currency, and Tokyo cutoff. Its values are consolidated IFRS amounts in JPY millions.

| Field | Type | Periods in active `jp-v0002` | Periods in `jp-v0001` |
| --- | --- | --- | --- |
| `operating_cash_flow` | Reported, 12 months | March 2025, March 2026 | March 2026 |
| `cash`, `current_assets`, `current_liabilities` | Reported, year-end | March 2025, March 2026 | March 2026 |
| `working_capital` | Derived, year-end | March 2025, March 2026 | March 2026 |
| `current_ratio` | Derived, year-end | March 2025, March 2026 | March 2026 |

Both issuers, Hitachi and Mitsubishi Heavy Industries, have every field for each listed period at the full reviewed cutoff. The derived values agree with their inputs. An earlier cutoff returns empty facts and null metrics with no status field. The API rounds `current_ratio` to two decimals. Capex, free cash flow, margins, and borrowing metrics are not qualified for Japan.

## Decisions for 14A.2 and 14A.3

14A.2 settled the first two on 26 December 2026. A filing date still applies only to the active release, and the published statuses are unchanged. Each history point carries its scope. 14A.3 settled the third by adding the missing labels, with the `unsupported_issuer` label stating that only the borrowing debt is unmapped. 14A.4 settled item 4: the Japan history calculates the ratio from exact inputs and gives every withheld point a status. [Japan history](joint_release_acceptance.md#japan-history-chart) [Metric history API](company_explorer.md#metric-history)

1. **Cutoffs on archives.** The API accepts a filing date only with the active release. A history request cannot combine an archived version with an earlier date today. The three date-boundary cases that use `filed_by` for Illinois Tool Works and Dover also need `v0006` to stay active.
2. **Status detail.** `missing_compatible_operands` does not say whether a line is missing or its scope differs. Use the scope on the point, or add a reason in a versioned change.
3. **Status wording.** The Explorer has no written label for `unsupported_issuer`, `unsupported_fiscal_period`, or the two `invalid_*` statuses. It shows the raw key with spaces. “Unsupported issuer” could suggest that the company is unsupported when only its debt mapping is.
4. **Japan precision and status.** Calculate the current ratio from the exact inputs for charts and exports, and give withheld Japan points a status.

## Separately sized work

| Gap | What it needs |
| --- | --- |
| Sampled flows and balances for A. O. Smith, IDEX, and Lincoln Electric | Statement qualification for the filings already inventoried |
| Borrowing metrics for the seven unmapped issuers | An extended debt mapping, which changes the methodology, and reviewed lease notes |
| Illinois Tool Works borrowing metrics, and quarterly ones for Dover and Rockwell | Lease evidence from the relevant filings, where disclosed |
| Flowserve quarterly cash ratio | Evidence that separates restricted cash from the reported cash line |
| Trailing gaps around scope changes for Hubbell and Ingersoll Rand | Recast comparatives from later filings |

## Repeating the audit

```sh
python -m pipelines.audit_metric_history cases
python -m pipelines.audit_metric_history collect .local/metric-history --version v0006
python -m pipelines.audit_metric_history report .local/metric-history docs/metric_history_coverage.csv
```

The report covers every version collected into the directory. Collect the same versions and period types before replacing the committed file.

**Keep the reads sequential.** The first attempt used eight parallel requests. The active `v0006` dataset then returned HTTP 503 for at least 45 seconds before recovering by 16:42:57 UTC on 26 December 2026. The hosted service had been tested with at most two requests in flight. The timing suggests the audit caused the errors, but server logs were not checked. The script now sends one request at a time, waits at least half a second between starts, and stops at the first HTTP error. A history endpoint in 14A.2 should be measured against the same connection limit.
