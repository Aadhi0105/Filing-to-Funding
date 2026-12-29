# Phase 15.4 UK market preview

Status: the owner signed off the protected preview and approved the release request below on 28 December 2026. The UK is public. The live result is at the end.

## What it adds

- `/api/v1/uk/datasets` and `/api/v1/uk/liquidity` serve `uk-v0001`, the [reviewed UK dataset](uk_dataset_qualification.md). Its snapshot ID is `1b10503b5bcfabb399dcfd67dc5c4febb819a5686b6814bf1980558345184965`.
- The Overview gains **United Kingdom** (region Europe) with ten company cards per year, in GBP millions. `/international/uk` shows the evidence for every figure.
- A figure appears from the end of the London day Companies House received the report. Pages call this the registry receipt date.
- Each card says whether interest paid is deducted from operating cash flow. Companies are listed alphabetically and are not ranked.
- Travis Perkins keeps its original 2024 operating cash flow. The later restated figure appears in its notes from the day that report was received.
- Evidence links go only to Companies House. Three tagged reports download as ZIP files and are labelled.

## Switches

| Setting | Where | Effect when unset |
| --- | --- | --- |
| `FILING_UK_DATASETS=1` | API | UK routes answer 404 |
| `FILING_UK_MARKET=1` | Website, with the shared Overview enabled | No UK market, evidence page or public UK proxy route |

Turn on the API first and the website second. To roll back, turn the website off first. When this was written `uk-v0001` was the only UK version, so a rollback removed the UK market. See [Undo a UK release](#undo-a-uk-release) for the current steps. U.S. and Japan versions do not change.

## Local checks

| Check | Result |
| --- | --- |
| API tests | 95 run, 29 skipped, none failed. All 20 reports are withheld the day before receipt and match the dataset on the day. |
| Pipeline tests | 132 run, 22 skipped, none failed. |
| Browser tests, UK on | 12 passed, 2 skipped. All 80 figures and their links match the dataset. Three-market switching, invalid selections and the phone layout pass. |
| Browser tests, UK off | 7 passed, 7 skipped. The UK selector and pages are absent. |
| Japan API | 27 responses were byte-identical on `main`, with the UK on, and with the UK off. |
| UK switched off in the API only | The UK page reports the data as unavailable. Japan showed four cards and the U.S. ten. |

U.S. pages in these tests used the live read-only API through a slow, caching relay, because the test machine has no U.S. database. The container image was not built. Its file list was copied and imported instead. The website's hosted proxy rule for UK routes still needs a hosted check.

## Private API checks

The owner ran `infrastructure/preview_uk.py` on 28 December 2026. It built the API from commit `d9fa6e9` and added revision `ftf-api-rehearsal-g154-uk` with no default traffic. Default traffic stayed on `ftf-api-rehearsal-g14-review`.

- 16 U.S. and Japan responses matched the Phase 15.1 preview revision, `g151-preview`. That revision answers 404 for UK data.
- All 20 UK reports were withheld the day before receipt and matched the dataset on the day.
- Malformed, unavailable and changed requests returned 422, 404 and 409. Anonymous requests were refused.
- The median UK answer took 0.15 seconds and the slowest 0.23 seconds.

## Hosted preview signoff

The owner reviewed the [protected preview](https://filing-to-funding-bacper72i-psat0501-5187.vercel.app/overview?market=uk) on 28 December 2026 and reported that it looks right. It is Vercel deployment `dpl_6WDEwMP4j8Wm8jkdQnqv6hGVrQx6`, built from commit `ee6bcf5` and connected to `ftf-api-rehearsal-g154-uk`. The review list covered both years, the 8 and 9 June 2026 cutoffs, evidence links, switching between the three markets, and the sign-in prompt in a private window. The owner gave one overall answer, so there is no separate result for each item.

On the same day the public site returned 404 for the UK Overview, evidence page and API route. The U.S. and Japan Overviews loaded without a UK option.

## Release checks completed

| Check | Source and date | Result |
| --- | --- | --- |
| Amended annual accounts | Companies House filing histories, 28 December 2026 | Each history was read back past the earlier report. All 20 reports are listed, and each is the only set of annual accounts for its year. |
| Company status | Companies House company pages, 28 December 2026 | All ten companies are active. Weir changed its registered name to Weir PLC on 12 August 2026. |
| Evidence restore | Archived page transcripts (SHA-256 begins `7dcc4fa2c867669f`) and the source files, 28 December 2026 | Copied into an empty folder, they rebuilt `pipelines/uk_candidate.json` byte for byte. |
| Stock-market listing, takeover or delisting notices, replaced annual reports | London Stock Exchange website, checked by the owner on 28 December 2026 | The owner reported all ten companies clear. |

Companies House does not show stock-market listing status, so the owner's check covers that. IMI also filed two sets of interim accounts in 2026. They are not annual reports and do not affect this dataset.

## Hosted switch-off rehearsal

On 28 December 2026 `FILING_UK_MARKET` was set to `0` for this branch only. Vercel deployment `dpl_ATpBTQNdBhZEqg3Tg5rgjjkihKHT` was built with that setting. The owner was asked to confirm that the Overview offered only United States (`v0007`) and Japan (`jp-v0003`), that both loaded, and that the UK address was not found. The owner confirmed that the switch-off works. The setting was then returned to `1`.

This rehearsed the website step. The API step has separate evidence. The earlier revision `g151-preview` has no UK data and gave the same 16 U.S. and Japan responses. In a local test, turning off `FILING_UK_DATASETS` removed the UK routes and left Japan unchanged. After a UK rollback the active versions are U.S. `v0007` and Japan `jp-v0003`.

## Cost

The UK adds no database, stored source file, scheduled job or paid service. The figures are read from a 31 KB file inside the API image. At the [Cloud Run list prices recorded for the joint release](../infrastructure/measure_joint_cost.py), and the measured median of 0.15 seconds, one API request costs about $0.000004. A UK page view makes two, so 1,000 views cost about $0.01 before included usage. This is an estimate. The billing report was not read again, and the extra API image adds a small storage charge.

## Release request

Prepared and approved by the owner on 28 December 2026.

- **Roster, ten companies:** Costain (COST), Essentra (ESNT), Genuit (GEN), IMI (IMI), Keller (KLR), Marshalls (MSLH), Morgan Advanced Materials (MGAM), Spirax (SPX), Travis Perkins (TPK) and Weir (WEIR).
- **Scope:** `uk-v0001`, years ended 31 December 2024 and 2025. Cash, current assets, current liabilities and operating cash flow as first reported, with derived working capital and current ratio. Reports were reviewed through 28 December 2026.
- **Evidence copy:** the owner's Mac holds all 66 source files and transcripts, checked against their fingerprints on 28 December 2026. The folder is ignored by Git. A second copy on separate storage has not been confirmed.

Known gaps:

- Registry receipt dates are later than the companies' own publication, often by weeks.
- Cash definitions and the treatment of interest paid differ between companies. The pages say so and do not rank operating cash flow.
- Both readings of the figures were made by the same assistant, using different methods. No second person has checked them.
- New or replaced UK reports are not detected automatically. Coverage stays at 28 December 2026 until another review.
- The roster was chosen from companies with suitable reports. It is not a market sample.
- There are no UK history charts, sterling interest rates, research tools, briefs or peer comparisons.

Release order used on 28 December 2026, with each step stopping on a failed check:

1. `infrastructure/release_uk.py prepare` adds `ftf-api-production-g154-uk` with no public traffic and compares it with the current version.
2. `infrastructure/release_uk.py live` repeats the comparison and moves API traffic. The website still shows no UK option.
3. Merge the module to `main`. The public site redeploys with the UK still off, and the U.S. and Japan pages are checked.
4. Set `FILING_UK_MARKET=1` for Production, redeploy, and check the selector, both years, the date boundaries, evidence links and the U.S. and Japan archives.

The rollback target at that time was `ftf-api-production-g151-live`, with no UK market. **Do not use it now.** It would remove all UK data.

## Undo a UK release

Run `python3 infrastructure/release_uk.py rollback`. It steps back one UK release from whichever version is serving, and leaves the website and the UK market on. Phase 15.6A changed this script. It no longer targets `g151-live`.

| Serving now | Steps back to | Active UK version afterwards |
| --- | --- | --- |
| `ftf-api-production-g156-uk`, once 15.6A is released | `ftf-api-production-g155-uk-history` | `uk-v0002` |
| `ftf-api-production-g155-uk-history` | `ftf-api-production-g155-uk-compat` | `uk-v0001`, with its two-year charts |

From any other version the script stops and changes nothing. To hide the UK entirely, turn off `FILING_UK_MARKET` on the website and redeploy.

## Live result

Released on 28 December 2026.

| Step | Result |
| --- | --- |
| New API version, no public traffic | 16 U.S. and Japan answers and 5 research answers unchanged. All 20 UK reports correct, with a median answer of 0.15 seconds. |
| Public API traffic | Moved to `ftf-api-production-g154-uk` after the same comparison passed again. |
| Website with the UK off | [PR 53](https://github.com/Aadhi0105/Filing-to-Funding/pull/53), merge `e6c5d5f`. Six U.S. and Japan answers were identical, and UK addresses returned 404. |
| Website with the UK on | `FILING_UK_MARKET=1` for Production, then a new deployment of the same commit. |
| Public data | All 20 reports are withheld the day before registry receipt and shown on the day, with the reviewed values. All 20 Companies House links open. |
| Public errors | Impossible date, date outside the window and unknown year return 422. Unknown version returns 404. Changed snapshot returns 409. |
| Public browser tests | 12 passed, 2 skipped. They cover the three-market selector, both UK years, mobile, and the U.S. and Japan archives. |

One UK request failed in the first public check, just after the switch, and its status was not captured. The full repeat had no unexpected errors.
