# G10 research brief pilot and release readiness

## G10.2 · Cited research briefs

In the local private workspace, open **Research briefs**. Choose a published snapshot, two or three issuers, and one metric. Optionally choose a fiscal period and two New York filing cutoffs. The brief displays each issuer's reporting period, unit, basis, and SEC filing evidence. It presents the issuers side by side without assigning a rank.

A change compares the same issuer, fiscal period, unit, reporting window, basis, and accounting scope. Both values require complete eligible evidence. The brief shows the earlier value, later value, delta, and newly cited filings when present. First availability, missing evidence, and incompatible reporting scopes have distinct outcomes. The archived snapshot supplies the issuer label while the cutoff controls its filing evidence.

The brief uses only the existing metric and filing tools in a bounded plan of up to nine calls. Rule-based synthesis selects headlines from those results. The optional configured model can order verified highlight IDs. Application code renders the figures, words, and citations from the checked results. Model output that fails validation falls back to rule-based synthesis.

## G10.3 · Local evaluation

Start the reviewed local API with `FILING_RESEARCH_TOOLS=1`. Run from the repository root.

```sh
python -m pipelines.evaluate_research_briefs \
  --origin http://127.0.0.1:8000 \
  --report .local/research-brief-evaluation.json
```

The runner exercises eight cases over three repetitions. They cover a two-issuer brief, the A. O. Smith filing-day cutoff, Rockwell's published annual comparative, Flowserve restricted-cash coverage, archived membership, and rejected snapshot and date inputs. The underlying Rockwell evidence is recorded in [historical accounting qualification](historical_correctness.md). The AOS, ITW, and coverage checks use the [ten-company release](peer_public_release.md) and existing reconciliation tests.

The local gate requires every expectation to pass, eligible SEC citations for published values, a nearest-rank p95 at or below 3 seconds for successful API calls, and zero provider calls. The 6 December 2026 local pilot passed all 24 runs. The 15 successful API samples had p95 below 0.2 seconds. The pilot used `v0006` for current and historical views and `v0003` for archive replay. Model validation and fallback are exercised with simulated responses.

## G10.4 · Local release review

- **Enable the pilot.** Start the API on loopback with `FILING_RESEARCH_TOOLS=1`. Enable the same flag in the web process alongside the [local analyst workspace configuration](analyst_workspace.md). Sign in with a local pilot account and generate the cited Rockwell and Illinois Tool Works brief. Use FY2024 cash capital expenditure, 1 December 2025 as the later cutoff, and 1 October 2025 as the earlier cutoff.
- **Turn it off.** Set `FILING_RESEARCH_TOOLS=0` on the API and web process and restart them. The brief page and direct brief API return 404 when the feature is off. Existing research and workspace data does not need to be migrated or restored.
- **Live provider and hosted gate.** The local approval evidence covers deterministic briefs and simulated model responses. Live model use needs an approved model and budget, measured billed usage, and verification with authorized pilot participants. Proposed targets for that review are 100% verified highlight IDs, zero unsupported claims, p95 at or below 6 seconds, and average provider charges at or below $0.01 per completed brief. A hosted release also needs a verified rollback and monitoring for errors, usage and spend.
- **Optional local model configuration.** Set `FILING_BRIEF_MODEL_ENABLED=1` on the local API and web process, and set `FILING_BRIEF_MODEL` and `AI_GATEWAY_API_KEY` on the API process only. The signed-in analyst opts in per brief. One bounded model request sends only the candidate highlight IDs and published metric figures and labels. The provider receives no account, saved workspace, or funding scenario data.

## Public demo release

Open [Research Briefs](https://filing-to-funding.vercel.app/research-briefs) without signing in. Public briefs use deterministic synthesis over published snapshots and link directly to SEC evidence. The public API rejects model requests. The hosted web proxy forwards only the two allowlisted research routes using its existing Cloud Run identity. Research requests have a separate concurrency and rate budget.

Enable the API with `FILING_PUBLIC_RESEARCH_ENABLED=1`. To remove the public research pages and proxy routes, set `NEXT_PUBLIC_FILING_PUBLIC_RESEARCH_ENABLED=0` and rebuild the web app. To stop public API calls immediately, route to the previous verified Cloud Run revision or disable `FILING_PUBLIC_RESEARCH_ENABLED` on the current revision. Rollback needs no dataset or database changes.
