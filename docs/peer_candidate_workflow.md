# G8.3 peer candidate preparation and review

Prepare the four qualified peers as a single local candidate. The command verifies the exact six-company `v0005` archive, rebuilds from the pinned SEC capture receipts, and checks that the existing Treasury series and eight reviewed debt notes carry through. It reruns the filing-date, financial metric, conflict and amendment checks, then restores the candidate backup into a second temporary database and verifies that copy. [Issuer qualification](peer_expansion_qualification.md) · [Database checks](../database/tests/peer_expansion.sql)

## Prepare

Run from the checkout with Python 3.11+ and the project database running locally. The capture directory is the one saved by G8.2. The default base catalog is `.local/datasets`. Use `--base-datasets` to point at a verified local backup catalog when needed.

```sh
python3 -B -m pipelines.prepare_peer_candidate prepare \
  --captures .local/g82.nosync \
  --output .local/g83.nosync/candidate
```

The default database tools use the existing Docker Compose project. For native PostgreSQL, set `PGHOST` to the local socket directory and set `PGPORT` and `PGUSER` for that instance. Add `--pg-bin /absolute/path/to/postgres/bin` to the command.

Each successful packet contains a review summary, coverage per accession, exact statement values and filing locators, capture receipts, and a verified database backup. Its ID binds those file checksums to the base snapshot and preparation methodology. Running preparation again with the same inputs and output path verifies and returns the existing packet. Choose a new output directory when the evidence or methodology changes. A failed build leaves no candidate at the requested path.

## Review

Open the packet's `review.md` and `coverage.csv`, then use `qualified-facts.jsonl` to check individual statement values against the original reports. The cohort uses the 19 November 2026 filing cutoff and the issuer-specific accounting rules documented in G8.2. To qualify more issuers or a later cutoff with this workflow, first update the filing inventory, statement rules and database checks for that cohort. [Filing inventory](peer_expansion_filing_inventory.csv) · [Accounting exceptions](peer_expansion_qualification.md#accounting-exceptions-and-comparability)

Generate a decision file beside the packet and fill in the reviewer name, a decision and notes for each of the four issuers, and the limits the reviewer accepts.

```sh
python3 -B -m pipelines.prepare_peer_candidate review .local/g83.nosync/candidate \
  --template > .local/g83.nosync/review-decision.json

python3 -B -m pipelines.prepare_peer_candidate review .local/g83.nosync/candidate \
  --decision .local/g83.nosync/review-decision.json
```

| Status | Meaning |
| --- | --- |
| `awaiting_review` | One or more issuer decisions are pending. Inspect a packet's unreviewed status by running `review` without a decision file. |
| `held` | A reviewer put at least one issuer on hold and supplied a reason. |
| `approved_for_release_review` | A reviewer approved every issuer with notes and accepted the documented limits on cash, reporting basis and debt scope. |

The review command verifies packet hashes before reading a decision and rejects a decision for another candidate ID. The JSON status is the handoff to G8.4. The local G8.4 workflow publishes the approved candidate and retains the previous versions. [G8.4 publication](peer_release.md) [Preparation and review command](../pipelines/prepare_peer_candidate.py)
