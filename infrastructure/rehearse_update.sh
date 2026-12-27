#!/usr/bin/env bash
# Rehearse publishing and rolling back the latest candidate in a private copy of the local catalog.
# Uses temporary local databases. Does not publish, send alerts, or contact any hosted service.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
stop() { echo "STOPPED. $1"; exit 1; }

candidate=$(ls -td .local/coverage-backlog/*/update .local/coverage-backlog/*/candidate 2> /dev/null | head -n 1) || true
[[ -f "$candidate/candidate.json" ]] || stop "Build a candidate first."
docker info > /dev/null 2>&1 || stop "Open Docker Desktop, wait until it is running, then try again."
docker compose --env-file .env -f infrastructure/docker/compose.yaml exec -T postgres pg_isready -q ||
  stop "The project database is not running."
python="$ROOT/.local/phase2-python/bin/python"
"$python" -B -W ignore -c 'import pipelines.rehearse_update' 2> /dev/null || stop "The project's Python environment is not ready."

echo "Rehearsing $candidate. This can take a few minutes."
"$python" -B -W ignore -m pipelines.rehearse_update "$candidate" 2> .local/update-rehearsal.log ||
  { tail -n 5 .local/update-rehearsal.log; stop "The rehearsal did not finish. Nothing was published."; }
echo "RESULT: REHEARSAL PASSED. Nothing was published."
