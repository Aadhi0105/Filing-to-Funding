# UK history corrections (`uk-v0003`)

Status: live since 29 December 2026. The owner reviewed the private preview and approved publication. The live site serves `uk-v0003`.

## What changes

- **Costain FY2023.** The FY2024 report, received on 28 May 2025, restates three FY2023 figures. They are added as dated later figures. The original figures stay in the tables and charts.
- **Line breaks.** A chart line breaks only for a reviewed reason about the charted metric. Each reason has its own field, `basis_changes`, and appears under the chart and in its hover text.
- **One note.** The Travis Perkins FY2024 note described the 2025 report. It was visible from 3 June 2025, a year before that report was received. It now reads "Operating cash flow deducts interest paid."

The 60 reports keep their original values, dates and links. `uk-v0001` and `uk-v0002` are unchanged and stay selectable.

## Costain FY2023, GBP millions

| Metric | Filed for FY2023 | Shown in the FY2024 report | Cause, from note 26 |
| --- | --- | --- | --- |
| Current assets | 324.5 | 398.1 | £15.7m of receivables and £57.9m of contract assets had been wrongly offset against liabilities |
| Current liabilities | 233.0 | 306.6 | The same £73.6m |
| Operating cash flow | 55.7 | 69.8 | The statement now includes customer cash held in trust |

The filed figures were read from the page images of the Companies House copy, whose SHA-256 begins `795b2f73de2881c9` and matches the published dataset. The later figures were found in both the Companies House copy and Costain's own PDF.

## When a line breaks

1. A later report changes the prior-year figure by 5% or more.
2. A business that made up 5% or more of the figure left the group. Balances break in the first year without it. Operating cash flow breaks in the first full year without it.
3. Interest paid moves between operating and financing cash flows.

Working capital and the current ratio are tested separately, because a change can cancel out in one and not the other. Costain's correction added the same amount to both sides, so its working capital line stays joined. The 5% level is a review choice, not an accounting rule.

| Company | Year | Metrics | Reason |
| --- | --- | --- | --- |
| Costain | FY2024 | Current assets, current liabilities, current ratio, operating cash flow | Restated FY2023 figures |
| Essentra | FY2021 | Operating cash flow | FY2020 restated from 103.3 to 92.8 |
| Essentra | FY2022 | Cash and all balance-sheet metrics | Packaging and Filters sold. £45.7m of cash left with them. |
| Essentra | FY2023 | Operating cash flow | First full year without those businesses |
| Keller | FY2021, FY2022 | Working capital | Prior-year balances changed. Working capital moved by 7.9% and 5.8%. |
| Travis Perkins | FY2021 | Cash and all balance-sheet metrics | Wickes and Plumbing & Heating left the group. Wickes took £130m of cash. |
| Travis Perkins | FY2022 | Operating cash flow | First full year without those businesses |
| Travis Perkins | FY2025 | Operating cash flow | Interest paid moved to financing |
| Weir | FY2021 | Current assets, current liabilities, working capital, current ratio | Oil & Gas had been held for sale inside the FY2020 totals |
| Weir | FY2022 | Operating cash flow | First full year without Oil & Gas |

That is 25 breaks in 300 year-to-year joins across six metrics. Operating cash flow has six in 50.

Checked and left joined: Morgan's 2025 sale of Molten Metal Systems removed 3.9% of current assets and 4.0% of current liabilities. Travis Perkins' new cash label in FY2022 shows the same FY2021 amount. The other IMI, Weir, Keller and Costain restatements are below 5%. Their later figures still appear in the notes. Marshalls' purchase of Marley is an acquisition, not a disposal, so it is not a break under these rules.

## Files

| File | Role |
| --- | --- |
| `pipelines/uk_historical_review.json` | Reviewed inputs for the 40 FY2020–FY2023 reports, SHA-256 begins `e6622ec8b2e87449` |
| `pipelines/uk_corrections.json` | The three later figures, 25 breaks and one note |
| `pipelines/uk_corrected_candidate.json` | The successor, identity `18ede6c6605803f1…`, pinned in `pipelines/qualify_uk.py` |

Source reports, page transcripts and the API key stay outside Git. Rebuild with the FY2024–FY2025 evidence folder:

```bash
python -m pipelines.qualify_uk <evidence-folder> <new-output-file> --corrections pipelines/uk_corrections.json
```

All three versions are pinned in code, so `FILING_UK_HISTORY_CANDIDATE` and `FILING_UK_HISTORY_SNAPSHOT_ID` no longer have any effect. `FILING_UK_ACTIVE_VERSION` alone selects the active version. Versions after the active one answer 404.

## Checks

| Check | Result |
| --- | --- |
| Published versions | 1,025 answers from `uk-v0001` and `uk-v0002`, including the day before and the day of each receipt, match the code on `main`. The history answer gains one empty field, `basis_change`. |
| API tests | 101 run, 29 skipped, none failed |
| Pipeline tests | 140 run, 17 skipped, none failed. The UK evidence tests ran against the private evidence. |
| Browser tests | 19 passed, 1 skipped. Ten company charts, hover text, the Costain dates, phone layout and the existing UK Overview tests. |
| Release script | All four stages were simulated, including rejection of an incorrect value. `preview`, `prepare`, and `live` passed on Google Cloud. The rollback check ran in simulation. [Production release record](../Roadmap.md#156a-correct-the-uk-history) |

U.S. and Japan data in the browser tests came from the live public API through a slow, caching relay.

## Private preview

`ftf-api-rehearsal-g156-uk` was built from `82bff54` on 29 December 2026, with no default traffic. Default traffic stayed on `ftf-api-rehearsal-g14-review`, and public traffic stayed on `ftf-api-production-g155-uk-history`.

- All 60 reports were withheld the day before receipt and matched on the receipt day. Costain's later figures were absent on 27 May 2025 and present on 28 May. The reviewed breaks matched, and anonymous access was blocked. Median answer 0.15 seconds.
- The 18 archived UK answers matched both the public version and the previous private version.
- The first run reported six U.S. differences. The script had compared the private service with the public one, but the private service holds a rehearsal copy of `v0007` (`a443040f`, where the public one is `c17de104`). Against the previous private version, all 16 U.S. and Japan answers matched. `release_uk.py` now uses that baseline for `preview`. `prepare` still compares with the public version.
- **Owner review, 29 December 2026.** On the [protected preview](https://filing-to-funding-84h5d7lpz-psat0501-5187.vercel.app/overview?market=uk), the owner supplied screenshots of the Costain and Travis Perkins operating cash flow charts. They match the reviewed breaks and reasons. The owner also reported that Keller has no breaks, the hover text works, and the U.S. and Japan load. The owner did not mention the 27 and 28 May 2025 view, which the API and local browser tests cover.

## Known gaps

- The same assistant made the original review and these corrections. No second person has checked the reasons.
- Essentra's FY2021 report states that FY2020 was restated. The cause was not read.
- The 40 older reports were not rebuilt from their source files here. The committed review produces the same 40 published reports.
