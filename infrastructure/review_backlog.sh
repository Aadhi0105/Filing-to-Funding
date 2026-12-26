#!/usr/bin/env bash
# Download the latest hosted source check and reconcile it with the reviewed filings.
# Reads Google Cloud Storage only. Writes under .local, which Git ignores.
set -euo pipefail

RUN=(--project filing-to-funding --region us-east4)
SNAPSHOT=23f49f719df28a0c11c6570aed12bc060c28d8fd637734623325fa5f8cf9aef1
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
stop() { echo "STOPPED. $1"; exit 1; }

command -v gcloud > /dev/null || stop "The Google Cloud CLI (gcloud) was not found in this window."
python=''
for candidate in "$ROOT/.local/phase2-python/bin/python" python3 /usr/bin/python3; do
  if "$candidate" -B -c 'import pipelines.coverage_backlog' 2> /dev/null; then python=$candidate; break; fi
done
[[ -n "$python" ]] || stop "No Python here can run the review."

bucket=$(gcloud run jobs describe filing-to-funding-refresh "${RUN[@]}" --format=json |
  "$python" -c 'import json,re,sys; print(re.search(r"\"name\": \"FILING_ARCHIVE_BUCKET\", \"value\": \"([a-z0-9-]+)\"", json.dumps(json.load(sys.stdin), sort_keys=True)).group(1))') ||
  stop "The archive bucket could not be read from the source-check job."
checks=$(gcloud storage ls -l "gs://$bucket/sources/checks/*.json" | awk '/gs:/ {print $2, $3}' | sort) ||
  stop "The archived checks could not be listed."
echo "Archived checks: $(wc -l <<< "$checks" | tr -d ' '), latest $(tail -n 1 <<< "$checks" | cut -d' ' -f1)"
latest=$(tail -n 1 <<< "$checks" | cut -d' ' -f2)
folder=.local/coverage-backlog/$(basename "$latest" .json)
mkdir -p "$folder/sources"
gcloud storage cp --quiet "$latest" "$folder/check.json" 2> /dev/null || stop "The latest check could not be downloaded."
"$python" -c 'import json,sys
d = json.load(open(sys.argv[1]))
for s in d["sec"] + d["treasury"]: print("gs://%s/%s" % (sys.argv[2], s["storage_key"]))' "$folder/check.json" "$bucket" |
  gcloud storage cp --quiet --read-paths-from-stdin "$folder/sources/" 2> /dev/null || stop "The archived sources could not be downloaded."

published=.local/datasets/snapshots/$SNAPSHOT/treasury.json
options=()
if [[ -f "$published" ]]; then options=(--treasury-manifest "$published"); else echo "Published Treasury archive not found here, so revised yields are not compared"; fi
"$python" -B -m pipelines.coverage_backlog "$folder/check.json" --archive "$folder/sources" \
  --csv "$folder/findings.csv" ${options[@]+"${options[@]}"} | tee "$folder/summary.json"
echo "Saved in $folder"
