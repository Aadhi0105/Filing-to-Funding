#!/usr/bin/env bash
# Build and check the private Treasury coverage candidate from the latest reviewed evidence.
# Uses temporary local databases. Does not publish or contact any hosted service.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
stop() { echo "STOPPED. $1"; exit 1; }

folder=$(ls -td .local/coverage-backlog/*/ 2> /dev/null | head -n 1)
folder=${folder%/}
[[ -f "$folder/check.json" ]] || stop "Run infrastructure/review_backlog.sh first."
docker info > /dev/null 2>&1 || stop "Open Docker Desktop, wait until it is running, then try again."
docker compose --env-file .env -f infrastructure/docker/compose.yaml exec -T postgres pg_isready -q ||
  stop "The project database is not running."
python=''
for candidate in "$ROOT/.local/phase2-python/bin/python" python3 /usr/bin/python3; do
  if "$candidate" -B -c 'import pipelines.prepare_coverage_candidate' 2> /dev/null; then python=$candidate; break; fi
done
[[ -n "$python" ]] || stop "No Python here can build the candidate."

echo "Building from $folder"
"$python" -B -m pipelines.prepare_coverage_candidate "$folder"
echo "RESULT: CANDIDATE READY. Nothing was published."
