# G7.1 six-issuer debt disclosure qualification

The review uses the latest eligible annual SEC filing for each issuer in the six-company `v0004` cohort, as of **19 November 2026, New York end of day**. Each amount refers to the issuer’s fiscal year-end. The five December issuers use FY2025. Rockwell Automation uses its September FY2026 filing. The [reviewed evidence](../testdata/reconciled/debt_note_qualification.json) records USD amounts, reported precision where tagged, filing accessions, acceptance timestamps, source hashes, and citations. ITW and Dover’s earlier FY2024 review is available in the [G6.1 pilot](debt_note_pilot.md).

## Debt maturities

Amounts are USD millions. “First two buckets” means the first two fiscal-year buckets after the period end. Schedule totals are shown only where the issuer reported a total for the schedule.

| Issuer | Year ended | SEC filing date | First two buckets | Reported schedule total | Qualification and evidence |
| --- | --- | --- | ---: | ---: | --- |
| A. O. Smith (AOS) | 31 Dec 2025 | 10 Feb 2026 | 82.2 | — | Five annual buckets, 2026–2030. The note gives neither a thereafter amount nor a schedule total. [Debt maturity table](https://www.sec.gov/Archives/edgar/data/91142/000009114226000008/aos-20251231.htm#f-747) |
| Dover (DOV) | 31 Dec 2025 | 13 Feb 2026 | 1,297.476 | 3,346.214 | Complete schedule with a thereafter bucket. The reported zero for 2030 is retained. [Debt maturity table](https://www.sec.gov/Archives/edgar/data/29905/000002990526000009/dov-20251231.htm#f-1225) |
| IDEX (IEX) | 31 Dec 2025 | 19 Feb 2026 | 229.8 | 1,829.8 | Complete schedule for total borrowings. The note shows the total before unamortized debt issuance costs and discount. [Maturity of borrowings](https://www.sec.gov/Archives/edgar/data/832101/000083210126000003/iex-20251231.htm#f-1014) · [Borrowings table](https://www.sec.gov/Archives/edgar/data/832101/000083210126000003/iex-20251231.htm#f-950) |
| Illinois Tool Works (ITW) | 31 Dec 2025 | 13 Feb 2026 | 2,466 | 7,682 | Complete long-term debt schedule. Commercial paper belongs to a separate short-term debt line. The reported zero for 2029 is retained. [Debt maturity table](https://www.sec.gov/Archives/edgar/data/49826/000004982626000008/itw-20251231.htm#f-1130) |
| Lincoln Electric (LECO) | 31 Dec 2025 | 25 Feb 2026 | 143.786 | — | The note gives five years and thereafter, including amounts due to banks. Keep the six reported buckets with the reconciliation exception below. [Note 9 maturities](https://www.sec.gov/Archives/edgar/data/59527/000005952726000006/leco-20251231x10k.htm#Narr_0gjUy0Auukqw9N5IViSCVQ) |
| Rockwell Automation (ROK) | 30 Sep 2026 | 12 Nov 2026 | — | — | Note 7 names $250M in FY2028, $425M in FY2029, and $450M in FY2031. The broader schedule includes interest. Retain the named instruments as partial coverage and leave the undisclosed years unknown. [Note 7](https://www.sec.gov/Archives/edgar/data/1024478/000102447826000048/rok-20260930.htm#f-818-1) · [Contractual obligations](https://www.sec.gov/Archives/edgar/data/1024478/000102447826000048/rok-20260930.htm#i4b8653dc64ee49a889ecee0cb1e5eee6_52) |

Lincoln Electric’s buckets sum to **$1,293.786M**. The note separately shows **$1,150.010M** of long-term debt before carrying-value adjustments and **$143.780M** of short-term amounts due to banks. Those gross components total **$1,293.790M**, leaving **$0.004M unresolved** at filing precision. The **$1,294.008M** carrying amount includes a **$2.678M** swap adjustment and **$2.460M** of debt issuance costs. Keep the gross-basis residual visible and withhold a reconciled schedule total. The 2026 bucket includes the short-term bank balance. The main revolver’s stated facility expiry is in 2029. [Lincoln Electric Note 9 debt table](https://www.sec.gov/Archives/edgar/data/59527/000005952726000006/leco-20251231x10k.htm#Tc_GQpC62d9bUOkKFIBnS-nFg_26_6)

## Revolving credit

Amounts are USD millions and cover the selected facility or group as of the filing’s fiscal year-end. The nominal undrawn column is commitment less reported draws. The reported availability column uses the amount disclosed by the issuer for the same scope.

| Issuer | Commitment | Year-end draws | Nominal undrawn | Reported availability | Stated expiry and exceptions |
| --- | ---: | ---: | ---: | ---: | --- |
| AOS | 500.0 | 0 | 500.0 | **500.0** | 23 Aug 2029. The facility supports commercial paper and bank lines. Conditional increases are excluded. [Facility note](https://www.sec.gov/Archives/edgar/data/91142/000009114226000008/aos-20251231.htm#f-742) · [MD&A availability](https://www.sec.gov/Archives/edgar/data/91142/000009114226000008/aos-20251231.htm#i1de722994910418ea076e2893b84ba6c_52) |
| DOV | 1,500.0 | 0 | 1,500.0 | Unquantified | $1B through 6 Apr 2028 and $500M through 2 Apr 2026 as originally disclosed. A conditional extension of loans does not extend the commitment. The 364-day facility’s stated expiry has passed by the review cutoff. [Credit agreements](https://www.sec.gov/Archives/edgar/data/29905/000002990526000009/dov-20251231.htm#f-1210) |
| IEX | 800.0 | 228.8 | 571.2 | **568.6** | 1 Nov 2027. $2.6M of letters of credit reduced capacity. The separate term facility, conditional increases, and subsequent net draws are outside the year-end result. [Revolver terms](https://www.sec.gov/Archives/edgar/data/832101/000083210126000003/iex-20251231.htm#f-984) · [Net available capacity](https://www.sec.gov/Archives/edgar/data/832101/000083210126000003/iex-20251231.htm#f-1000) |
| ITW | 3,000 | 0 | 3,000 | Unquantified | 21 Oct 2027. The facility supports commercial paper. The filing’s $210M of unused international facility capacity belongs to a separate scope. [Revolver terms](https://www.sec.gov/Archives/edgar/data/49826/000004982626000008/itw-20251231.htm#f-1006) |
| LECO | 1,000.0 | 142.0 | 858.0 | **858.0** | 20 Jun 2029. The $25.074M disclosed under other lines and the conditional accordion are outside the main facility. [Facility and draws](https://www.sec.gov/Archives/edgar/data/59527/000005952726000006/leco-20251231x10k.htm#Narr_N3ewnFk5FkqUBh2HkAM-CQ) · [MD&A availability](https://www.sec.gov/Archives/edgar/data/59527/000005952726000006/leco-20251231x10k.htm#ITEM7MANAGEMENTSDISCUSSIONANDANALYSISOFF) |
| ROK | 1,500 | Unquantified | — | Unquantified | Nov 2030, with month precision. The replacement facility supports commercial paper. The statement that Rockwell did not borrow during the quarter describes activity. The reviewed text supplies no explicit year-end draw balance for this facility. [Facility and policy](https://www.sec.gov/Archives/edgar/data/1024478/000102447826000048/rok-20260930.htm#f-867) |

## Verification and publication boundary

G7.1 qualifies these six annual filings. Later interim filings, credit agreements, amendments, and facility renewals require separate review before being used to update a displayed balance or expiry. Historical replay needs to retain the original release contents and apply both the SEC filing date and acceptance timestamp cutoff. G7.2 will add this evidence to the versioned publication workflow.

From the repository root, run:

```sh
python3 -B -m pipelines.debt_note_qualification check
python3 -B -m pipelines.debt_note_qualification verify
```

`check` validates the cutoff, coverage, and arithmetic. `verify` also checks the local original filing archives using the core SEC and cohort capture manifests. It verifies the source hashes and matches the reviewed units, amounts, reported precision, dates, and locators where applicable.
