# G6.1 debt maturities and revolver pilot

This local pilot covers **Illinois Tool Works (ITW)** and **Dover (DOV)** using their FY2024 and FY2025 annual reports. Both issuers publish a structured long-term debt maturity table and identify their revolving facilities. The report uses the existing New York end-of-day **Filed by date** convention. It selects the most recent reviewed year-end filing eligible by the requested date. [ITW FY2024 10-K](https://www.sec.gov/Archives/edgar/data/49826/000004982625000007/itw-20241231.htm#f-1137) · [ITW FY2025 10-K](https://www.sec.gov/Archives/edgar/data/49826/000004982626000008/itw-20251231.htm#f-1130) · [Dover FY2024 10-K](https://www.sec.gov/Archives/edgar/data/29905/000002990525000006/dov-20241231.htm#f-1258) · [Dover FY2025 10-K](https://www.sec.gov/Archives/edgar/data/29905/000002990526000009/dov-20251231.htm#f-1225)

## Findings from the FY2025 filings

Both reports have a period end of 31 December 2025 and an SEC filing date of 13 February 2026. Amounts in the table are USD millions, shown at each filing’s precision.

| Issuer | 2026 maturity bucket | 2027 maturity bucket | Total across disclosed buckets | Nominal undrawn at year-end | Net revolver availability |
| --- | ---: | ---: | ---: | ---: | --- |
| Illinois Tool Works | 999 | 1,467 | 7,682 | 3,000 | Unquantified for the reviewed facility |
| Dover | 707.714 | 589.762 | 3,346.214 | 1,500 | Unquantified for the reviewed facilities |

- **Maturities.** Each amount comes from the issuer’s long-term debt maturity table. The first two annual buckets can be summed from the reporting date. The year labels and the open-ended **thereafter** bucket stay visible. The pilot leaves commercial paper, leases, and other obligations outside this schedule. [ITW maturity table](https://www.sec.gov/Archives/edgar/data/49826/000004982626000008/itw-20251231.htm#f-1130) · [Dover maturity table](https://www.sec.gov/Archives/edgar/data/29905/000002990526000009/dov-20251231.htm#f-1225)
- **Revolvers.** Nominal undrawn commitment is the stated commitment minus draws disclosed at that year-end. Both issuers disclosed zero draws and described the facilities as supporting their commercial paper programs. The report stores the stated facility expiries and flags when a cutoff reaches one of those dates. Confirming renewal, restrictions, or the amount available to draw would require newer or more specific evidence. [ITW revolving facility](https://www.sec.gov/Archives/edgar/data/49826/000004982626000008/itw-20251231.htm#f-1006) · [Dover credit agreements](https://www.sec.gov/Archives/edgar/data/29905/000002990526000009/dov-20251231.htm#f-1210)
- **Historical boundaries.** A 12 February 2026 cutoff returns the FY2024 filings. The FY2025 disclosures become eligible on 13 February. The pilot has no reviewed filing before 14 February 2025. Annual fixtures preserve their original dates and scopes. Interim changes would require qualified quarterly or event filings. [Filing inventory](sec_filing_inventory.csv) · [Historical accounting methodology](historical_correctness.md)

## Run the pilot

Use Python 3.11 or later from the repository root. The reviewed report and tests can run from checked-in data.

```sh
python3 -B -m pipelines.debt_note_pilot report --filed-by 2026-02-12
python3 -B -m pipelines.debt_note_pilot report --filed-by 2026-02-13
python3 -B -m pipelines.debt_note_pilot report --ticker DOV --filed-by 2026-04-02
python3 -B -m unittest pipelines.tests.test_debt_note_pilot -v
```

The report includes the filing accession and links each reported bucket and commitment to the original inline XBRL anchor. It reads the reviewed fixture and keeps an unquantified net availability as JSON `null`. [Reviewed pilot fixture](../testdata/reconciled/debt_note_pilot.json)

In a checkout with the captured annual filings and the existing SEC statement manifest under `.local`, use the archive to recheck the source hash, consolidated USD maturity table, commitments, explicit zero draws, and stated expiries. [SEC capture and qualification](historical_correctness.md)

```sh
python3 -B -m pipelines.debt_note_pilot verify
python3 -B -m pipelines.debt_note_pilot candidates 0000029905-26-000009
```

The candidate output contains the tagged maturity values and short filing excerpts containing revolving credit commitments. It is marked `unreviewed_candidates`. The report and proposal scoring read the reviewed fixture. They perform no writes to the fixture.

## Evaluate a model proposal

Use the candidate output as evidence for an offline extraction evaluation. Ask the model to return a single JSON object using only the supplied accession and filing evidence. Ask for the year, amount, and exact source anchor for each maturity bucket, plus each active facility’s commitment and stated expiry. For net availability, use `null` when the reviewed facility has no explicit dollar amount available to draw. Preserve the distinction between an expiring commitment and a conditional loan-extension option.

The scorer expects these exact top-level fields.

| Field | Shape |
| --- | --- |
| `accession` and `currency` | Filing accession and `USD`. |
| `maturity_rows` | Ordered objects with `from_year`, `thereafter` (boolean), `amount_usd` (integer), and `anchor`. |
| `maturity_total` and `drawn` | Each is an object with `amount_usd` and `anchor`. The draw amount is a facility-group figure if the note provides one. |
| `facilities` | Ordered objects with `name`, `expires_on` (ISO date), and `commitment` containing `amount_usd` and `anchor`. Use the displayed facility type as its name, such as `Five-year revolving credit facility` or `364-day revolving credit facility`. |
| `net_availability_usd` | `null` for the reviewed facilities. |

```sh
python3 -B -m pipelines.debt_note_pilot score-proposal 0000029905-26-000009 .local/debt-proposal.json
```

A proposal with an incorrect unit, amount, citation, facility, or availability fails with the mismatched fields and a nonzero exit status. This reviewed four-filing set provides a baseline for comparing extraction methods. Held-out filings and missing-disclosure cases are needed to measure model accuracy. The pilot runs locally on the command line. [Technical evidence](technical_evidence.md)
