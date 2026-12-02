# G6.2 Filing Assistant

The local Filing Assistant answers questions about reported annual debt maturities and revolving credit for Illinois Tool Works and Dover. It uses four reconciled FY2024 and FY2025 SEC 10-Ks. Each financial answer identifies the fiscal year-end and filing date, then links each amount to its exact filing anchor. [Reviewed note scope and sources](debt_note_pilot.md)

## Ask a question

Start the local API and Next.js development server with the usual [Company Explorer setup](company_explorer.md#start-locally), then open [Filing Assistant](http://127.0.0.1:3000/filing-assistant).

- Select ITW or DOV and choose an example about the debt maturity schedule, the first two annual maturity buckets, nominal undrawn commitments, or net availability.
- **Latest reported** checks the latest eligible reviewed annual note in the active dataset. **Filed by date** also applies the selected New York end-of-day cutoff to SEC acceptance. The first two maturity buckets are measured from the filing’s fiscal year-end. Revolver figures are reported year-end amounts. Net availability is unavailable where the note provides no explicit amount.
- **Platform snapshot** replays frozen notes when the selected dataset contains them. Versions through v0004 predate debt-note publication. The response identifies both the selected dataset version and the reviewed evidence version. [Versioned publication](debt_note_publication.md)
- The assistant requires an exact filing accession, date, period, and source URL in the selected dataset. An eligible unreviewed amendment for the selected report period withholds that answer. Coverage is limited to the two reviewed annual periods per issuer.

## Optional model-assisted question matching

The assistant runs locally using built-in question matching without a model key. To try model-assisted matching, set `AI_GATEWAY_API_KEY` and `FILING_ASSISTANT_MODEL` in the API environment. Use a Chat Completions-compatible model ID from the [Gateway model catalog](https://ai-gateway.vercel.sh/v1/models). Keep the key in the API environment. Set `NEXT_PUBLIC_FILING_ASSISTANT_MODEL_ENABLED=1` in the web environment to show the opt-in checkbox.

When enabled and selected, an unfamiliar question may be sent to Vercel AI Gateway. The request includes the question and the supported topic labels. The selected dataset, filing content, and financial data stay in the app. The model can suggest a supported example. Confirming the example runs the same citation and calculation checks as a built-in question. The app does not store question histories. Configure an appropriate model privacy policy and spending limit before enabling the external service. [Gateway compatibility](https://vercel.com/docs/ai-gateway/openai-compat)

In a production build, the feature defaults to off. A future hosted pilot requires `FILING_ASSISTANT_ENABLED=1` on the API and `NEXT_PUBLIC_FILING_ASSISTANT_ENABLED=1` at web build time. The model option has its own separate configuration.

## Verify

Run the filing assistant API checks against a prepared local dataset and the browser tests against a local development server.

```sh
FILING_TEST_LOCAL_API=1 .local/phase2-python/bin/python -m unittest apps.api.tests.test_filing_assistant
FILING_BROWSER_CHANNEL=chrome npm --prefix apps/web run test:e2e -- tests/filing-assistant.spec.ts
```

The checks cover the cutoff before and on the filing date, actual SEC citation anchors, missing net availability, unsupported questions, archive replay, and model responses that fail validation. The default suite simulates the optional model response.
