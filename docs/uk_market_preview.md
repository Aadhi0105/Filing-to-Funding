# Phase 15.4 UK market preview

Status: local checks passed on 28 December 2026. The hosted preview and publication have not started. Each needs the owner's approval.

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

Turn on the API first and the website second. To roll back, turn the website off first. `uk-v0001` is the only UK version, so a rollback removes the UK market and restores no earlier one. U.S. and Japan versions do not change.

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

## Still needed before a release decision

- Hosted preview signoff, using `infrastructure/preview_uk.py` for the private API.
- A fresh listing, corporate-event and amended-report check, with the source and date of each.
- Durable private storage of the evidence and transcripts, and an isolated restore from it.
- Cost evidence and a hosted rollback rehearsal.
