#!/usr/bin/env bash
# Build the reviewed API commit and check it on the private rehearsal service with 0% traffic.
# This never changes the production service. Run it where Docker and a signed-in gcloud are available.
set -euo pipefail

COMMIT=74df4f42b042b989a9a25a11d3fd0d2a11ab7c17
SERVICE=ftf-api-rehearsal
CURRENT=g12-jp2
NEW=g14a-history
IMAGE=us-east4-docker.pkg.dev/filing-to-funding/ftf-private/api-history:${COMMIT:0:7}
RUN=(--project filing-to-funding --region us-east4)
ROOT=$(cd "$(dirname "$0")/.." && pwd)
LOG=$HOME/g14a-rehearsal.log
: > "$LOG"

stop() { echo "STOPPED. $1"; exit 1; }
command -v gcloud > /dev/null || stop "The Google Cloud CLI (gcloud) is not installed on this computer."
docker info >> "$LOG" 2>&1 || stop "Docker is not running."
gcloud auth print-identity-token > /dev/null 2>> "$LOG" || stop "Sign in first with: gcloud auth login"
gcloud run services describe "$SERVICE" "${RUN[@]}" --format='value(metadata.name)' >> "$LOG" 2>&1 ||
  stop "This Google account cannot read $SERVICE. Check the account with: gcloud auth list"
curl -sS -m 15 -o /dev/null https://us-east4-docker.pkg.dev/v2/ 2>> "$LOG" ||
  stop "The image registry is not reachable from this computer."
PYTHON=
for candidate in python3 "$ROOT/.local/phase2-python/bin/python" /usr/bin/python3; do
  # Some macOS Python installs lack the certificates needed for HTTPS.
  if "$candidate" -c 'import urllib.request as u; u.urlopen("https://filing-to-funding.vercel.app/", timeout=15)' >> "$LOG" 2>&1; then
    PYTHON=$candidate
    break
  fi
done
[[ -n "$PYTHON" ]] || stop "No Python here can make HTTPS requests."
echo "Ready"

trap 'echo "STOPPED. Last lines of the log:"; tail -n 15 "$LOG"' ERR

if gcloud run revisions describe "$SERVICE-$NEW" "${RUN[@]}" >> "$LOG" 2>&1; then
  echo "1/3 Image already built and deployed"
  echo "2/3 Skipped"
else
  echo "1/3 Building the image (a few minutes)"
  BUILD=$(mktemp -d)
  git -C "$ROOT" archive "$COMMIT" | tar -x -C "$BUILD"
  gcloud auth configure-docker us-east4-docker.pkg.dev --quiet >> "$LOG" 2>&1
  docker build --platform linux/amd64 -f "$BUILD/infrastructure/docker/api.Dockerfile" -t "$IMAGE" "$BUILD" >> "$LOG" 2>&1
  for attempt in 1 2 3 4 5; do
    if docker push "$IMAGE" >> "$LOG" 2>&1; then break; fi
    if [[ $attempt == 5 ]]; then
      echo "STOPPED. The upload failed five times. Last lines of the log:"
      tail -n 15 "$LOG"
      exit 1
    fi
    echo "    Upload attempt $attempt failed. Retrying."
    sleep "${RETRY_SECONDS:-10}"
  done
  DIGEST=$(gcloud artifacts docker images describe "$IMAGE" --project filing-to-funding \
    --format='value(image_summary.fully_qualified_digest)' 2>> "$LOG")
  [[ "$DIGEST" == *@sha256:* ]]
  echo "2/3 Adding it to $SERVICE with 0% traffic"
  gcloud run deploy "$SERVICE" "${RUN[@]}" --image "$DIGEST" --no-traffic \
    --tag "$NEW" --revision-suffix "$NEW" --quiet >> "$LOG" 2>&1
fi

echo "3/3 Comparing it with the current version (about three minutes)"
gcloud run revisions describe "$SERVICE-$NEW" "${RUN[@]}" --format='value(spec.containers[0].image)' 2>> "$LOG"
for name in ftf-api-production "$SERVICE"; do
  gcloud run services describe "$name" "${RUN[@]}" --format='value(status.traffic)' 2>> "$LOG" |
    tr ';' '\n' | grep "'percent'" | sed "s/^/$name serving: /"
done
TOKEN=$(gcloud auth print-identity-token 2>> "$LOG")
export TOKEN
trap - ERR
"$PYTHON" "$ROOT/infrastructure/release_check.py" \
  "https://$CURRENT---$SERVICE-h4ymxtkbeq-uk.a.run.app" "https://$NEW---$SERVICE-h4ymxtkbeq-uk.a.run.app"
