#!/usr/bin/env bash
# Build the site and run every browser test against the full local release, including the Japan pages.
# Uses this computer only. Does not deploy or contact any hosted service.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
LOG=$ROOT/.local/web-check.log
stop() { echo "STOPPED. $1"; exit 1; }

python="$ROOT/.local/phase2-python/bin/python"
[[ -x "$python" ]] || stop "The project's Python environment is not ready."
[[ -d apps/web/node_modules ]] || stop "Run npm ci in apps/web first."
docker compose --env-file .env -f infrastructure/docker/compose.yaml exec -T postgres pg_isready -q ||
  stop "Open Docker Desktop and start the project database, then try again."
for port in 3000 8000; do
  if curl -s -m 3 -o /dev/null "http://127.0.0.1:$port/"; then stop "Port $port is in use. Close the other local server first."; fi
done
: > "$LOG"
children=()
trap 'for child in ${children[@]+"${children[@]}"}; do kill "$child" 2> /dev/null || true; done' EXIT

export NEXT_TELEMETRY_DISABLED=1 NEXT_PUBLIC_FILING_JAPAN_PILOT_ENABLED=1 NEXT_PUBLIC_FILING_JAPAN_DATASETS=1
# The filing assistant is off in the live site. It is built here so its tests can run.
export NEXT_PUBLIC_FILING_ASSISTANT_ENABLED=1
echo "1/2 Building the site"
(cd apps/web && npx next build) >> "$LOG" 2>&1 || { tail -n 15 "$LOG"; stop "The build failed."; }
FILING_PUBLIC_RESEARCH_ENABLED=1 FILING_JAPAN_DATASETS=1 FILING_JAPAN_CANDIDATE="$ROOT/apps/api/data/japan/march-2025.json" FILING_JAPAN_ACTIVE_VERSION=jp-v0002 \
  "$python" -B -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --log-level warning >> "$LOG" 2>&1 &
children+=($!)
(cd apps/web && exec node node_modules/next/dist/bin/next start -H 127.0.0.1 -p 3000) >> "$LOG" 2>&1 &
children+=($!)
for _ in $(seq 60); do
  if curl -fs -m 5 -o /dev/null http://127.0.0.1:3000/api/v1/datasets; then ready=1; break; fi
  sleep 1
done
[[ "${ready:-}" == 1 ]] || { tail -n 15 "$LOG"; stop "The local site did not start."; }

echo "2/2 Running the browser tests (a few minutes)"
cd apps/web
FILING_BROWSER_CHANNEL=${FILING_BROWSER_CHANNEL-chrome} FILING_TEST_JAPAN_PILOT=1 FILING_TEST_JAPAN_DATASETS=1 \
  FILING_TEST_DEBT_UI=1 FILING_TEST_PUBLIC_RESEARCH=1 \
  npx playwright test --trace off --reporter=line --workers=1 "$@" 2>&1 | tee -a "$LOG" | tail -n 40 ||
  stop "Some browser tests failed."
echo "RESULT: BROWSER TESTS PASSED"
