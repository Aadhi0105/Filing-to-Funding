# G10.1 Research tools

The Filing-to-Funding research tools expose three deterministic operations for a future research agent. Each call uses one published dataset and its immutable snapshot ID. An optional Filed by date adds a New York end-of-day SEC cutoff within that snapshot. The result reports the selected version, content ID, methodology, coverage cutoff, and requested historical cutoff.

| Tool | Scope | Evidence |
|---|---|---|
| `search_filings` | One covered issuer per call. Search periodic filing metadata by form, accession, filing date, or report end. Select reviewed debt maturities or revolving credit to look up the latest eligible published annual note. | Official SEC filing links and, for reviewed notes, the amount and exact citation. The result identifies absent or superseded evidence and caps results at eight. |
| `get_metric` | One approved metric for one issuer and eligible fiscal period. Choose a quarter, fiscal year, or trailing period. An omitted period selects the latest eligible report for that view. | Calculation window, unit, reporting basis, availability status, and relevant filing facts. Unsupported values stay unavailable. |
| `calculate_funding_scenario` | The existing incremental-interest engine, using a manual principal or a published eligible debt maturity. Optional Treasury date, maturity, and spread support the illustrative coupon. | Normalized assumptions, methodology, sensitivity, Treasury observation and vintage status where applicable, and any cited debt maturity source. |

Open [Research Tools](https://filing-to-funding.vercel.app/research-tools) in the public demo to use the same three tools without an account. Each result is tied to a published snapshot and any selected filing cutoff.

The tool server uses the existing read-only snapshot identity and PostgreSQL login. It accepts only the three named calls and bounded schemas. It retrieves filing metadata and reviewed evidence from published snapshots. It has no general SQL, web-fetch, or private-workspace tools. Rates, credit terms, and maturities are returned with the same interpretation and coverage rules used by Company Explorer and Funding Scenarios.

## Local preview

Set `FILING_RESEARCH_TOOLS=1` when starting both the local API and web app. Configure the [local analyst workspace](analyst_workspace.md), start the [read-only research API](company_explorer.md#start-locally) on loopback, and sign in to the private workspace. Select **Research tools** to run a tool and inspect its JSON response.

## Agent integration contract

On the enabled local API, `GET /internal/research-tools` returns the allowlisted names, descriptions, and input JSON Schemas. `POST /internal/research-tools` accepts a single call. The caller pins scope with the required `dataset_version` and `snapshot_id` query fields. Resolve those fields from `GET /api/v1/datasets`, and supply an optional `filed_by` date if the user chose a historical cutoff. Keep these fields outside the model's tool arguments. A mismatched snapshot identity is rejected.

```json
{
  "tool": "get_metric",
  "arguments": {
    "cik": "0000091142",
    "metric": "free_cash_flow",
    "duration": "quarter",
    "fiscal_year": 2026,
    "quarter": 3
  }
}
```

Tool outputs use the `g10.1` contract and carry structured evidence for later synthesis. The [research brief pilot and release review](research_brief_pilot.md) document how these tools are composed and evaluated.

## Verify

```sh
FILING_TEST_RESEARCH_TOOLS=1 FILING_API_ORIGIN=http://127.0.0.1:8000 \
  python -m unittest apps.api.tests.test_research_tools

FILING_TEST_RESEARCH_TOOLS=1 FILING_BROWSER_CHANNEL=chrome \
  npm --prefix apps/web run test:e2e -- tests/research-tools.spec.ts
```

The API tests cover local access, validation and size bounds, snapshot identity, New York filing acceptance, citation scope, missing values, and funding calculator parity. The browser tests also confirm workspace sign-in and render cited results.
