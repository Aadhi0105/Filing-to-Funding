# G7.2 versioned debt note publication

The first debt-enabled local publication builds on the verified six-issuer `v0004` data. It adds eight reviewed disclosures: one annual note per current issuer, plus the earlier FY2024 notes for Dover and Illinois Tool Works. The filing and Treasury coverage dates carry forward from `v0004`. [G7.1 review](debt_note_qualification.md) · [G6.1 pilot](debt_note_pilot.md)

The local publisher checks the original EDGAR captures, then restores the exact reference database to a clean candidate. Each reviewed note must match its accession, company, period end, filing date, acceptance timestamp, filing URL and source hash. The candidate stores the notes beside the filings. Its archive contains `debt-notes.json` with the same payload. The evidence contributes to the immutable snapshot ID. Before activation and on restore, the publisher compares the full database evidence with that archived payload.

## Publish and replay locally

Run these commands from the existing checkout with the local database and archived captures available. The command uses the existing catalog lock and prepares the read-only API copy before activating the new version.

```sh
.local/phase2-python/bin/python -B -m pipelines.refresh_dataset refresh --reviewed-debt-notes
.local/phase2-python/bin/python -B -m pipelines.publish_dataset status
.local/phase2-python/bin/python -B -m pipelines.publish_dataset restore --version v0005 --database ftf_replay_v0005
```

An identical retry returns `already_active`. Use the existing [backup and activation workflow](refresh_and_recovery.md) to verify archives or return to an older published version. Future source refreshes must preserve published debt evidence. A candidate that drops it fails validation.

## Read the published evidence

Use the existing local API. The response carries the selected dataset context, note accession, fiscal year-end, filing date and time, scope, and filing links at the individual amount level.

| Example | Expected result |
| --- | --- |
| [ITW in archived v0004](http://127.0.0.1:8000/api/v1/companies/0000049826/debt-notes?mode=platform_snapshot&dataset_version=v0004) | Snapshot predates debt-note publication. |
| [ITW in v0005](http://127.0.0.1:8000/api/v1/companies/0000049826/debt-notes?mode=platform_snapshot&dataset_version=v0005) | FY2025 note and citations. |
| [ITW filed by 12 February 2026](http://127.0.0.1:8000/api/v1/companies/0000049826/debt-notes?mode=filed_by&filed_by=2026-02-12&expected_dataset_version=v0005) | FY2024 note. The next day exposes FY2025. |
| [Rockwell in v0005](http://127.0.0.1:8000/api/v1/companies/0001024478/debt-notes?mode=platform_snapshot&dataset_version=v0005) | Three named maturities, month-precision credit expiry, and an unknown draw balance. |

**Filed by date** uses the active publication and the existing New York end-of-day SEC filing and acceptance cutoff. If a selected note has been superseded by an eligible unreviewed amendment, the API withholds it. **Platform snapshot** uses the original contents of the selected publication. Earlier snapshots remain available without the debt notes. The Filing Assistant keeps its two-issuer question scope and uses the frozen debt evidence when the selected snapshot includes it.

Run `FILING_TEST_DEBT_API=1` with the API suite against a catalog where `v0005` is active to exercise historical replay.

Company Explorer presents these disclosures under [Debt & revolvers](company_explorer.md#debt-and-revolving-credit).
