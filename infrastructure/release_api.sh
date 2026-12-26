#!/usr/bin/env bash
# Move the rehearsed API image through preview, a production candidate, and live traffic.
# Each stage needs the owner's approval. Run rehearse_api.sh first.
set -euo pipefail

IMAGE=us-east4-docker.pkg.dev/filing-to-funding/ftf-private/api-history@sha256:8668b5664272e1f732823151a5c3b05f1a7b782c02f618c6a413983bd6ec9857
CURRENT=g12-jp2
NEW=g14a-history
PRODUCTION=ftf-api-production
REHEARSAL=ftf-api-rehearsal
SITE=https://filing-to-funding.vercel.app
RUN=(--project filing-to-funding --region us-east4)
ROOT=$(cd "$(dirname "$0")/.." && pwd)
LOG=$HOME/g14a-release.log
: > "$LOG"

stop() { echo "STOPPED. $1"; tail -n 12 "$LOG"; exit 1; }
serving() {
  gcloud run services describe "$1" "${RUN[@]}" --format='value(status.traffic)' 2>> "$LOG" |
    tr ';' '\n' | sed -n "/'percent': 100/s/.*'revisionName': '\([^']*\)'.*/\1/p"
}
route() {
  gcloud run services update-traffic "$1" "${RUN[@]}" --to-revisions "$1-$2=100" --quiet >> "$LOG" 2>&1 ||
    stop "Traffic did not move."
  [[ "$(serving "$1")" == "$1-$2" ]] || stop "$1 is not serving $1-$2."
  echo "$1 now serves $1-$2"
}
same_image() {
  [[ "$(gcloud run revisions describe "$1-$NEW" "${RUN[@]}" --format='value(spec.containers[0].image)' 2>> "$LOG")" == "$IMAGE" ]]
}
compare() {
  local python='' candidate
  for candidate in python3 "$ROOT/.local/phase2-python/bin/python" /usr/bin/python3; do
    if "$candidate" -c "import urllib.request as u; u.urlopen('$SITE/', timeout=15)" >> "$LOG" 2>&1; then
      python=$candidate
      break
    fi
  done
  [[ -n "$python" ]] || stop "No Python here can make HTTPS requests."
  TOKEN=$(gcloud auth print-identity-token 2>> "$LOG") "$python" "$ROOT/infrastructure/release_check.py" \
    "https://$CURRENT---$1-h4ymxtkbeq-uk.a.run.app" "https://$NEW---$1-h4ymxtkbeq-uk.a.run.app"
}
public_check() {
  sleep "${SETTLE_SECONDS:-5}"
  local body
  body=$(curl -fsS -m 30 "$SITE/api/v1/companies/0000049826/analysis?fiscal_year=2026&quarter=2&history_metric=fcf_margin" 2>> "$LOG") ||
    stop "The public site did not answer. To undo: bash infrastructure/release_api.sh rollback"
  if grep -q '"history":' <<< "$body"; then echo "Public site: metric history is ON"; else echo "Public site: metric history is OFF"; fi
}

command -v gcloud > /dev/null || stop "The Google Cloud CLI (gcloud) was not found in this window."
gcloud auth print-identity-token > /dev/null 2>> "$LOG" || stop "Sign in first with: gcloud auth login"

case "${1:-}" in
  preview)
    same_image "$REHEARSAL" || stop "Run rehearse_api.sh first."
    route "$REHEARSAL" "$NEW"
    ;;
  prepare)
    if ! same_image "$PRODUCTION"; then
      echo "Adding the image to $PRODUCTION with 0% traffic"
      gcloud run deploy "$PRODUCTION" "${RUN[@]}" --image "$IMAGE" --no-traffic \
        --tag "$NEW" --revision-suffix "$NEW" --quiet >> "$LOG" 2>&1 || stop "The deployment failed."
    fi
    echo "Public traffic: $(serving "$PRODUCTION")"
    compare "$PRODUCTION"
    ;;
  live)
    same_image "$PRODUCTION" || stop "Run the prepare stage first."
    [[ "$(serving "$PRODUCTION")" == "$PRODUCTION-$CURRENT" ]] || stop "Production is not serving $PRODUCTION-$CURRENT."
    compare "$PRODUCTION" || stop "The final check failed. Traffic was not moved."
    route "$PRODUCTION" "$NEW"
    public_check
    ;;
  rollback)
    route "$PRODUCTION" "$CURRENT"
    public_check
    ;;
  *)
    echo "Usage: bash infrastructure/release_api.sh preview|prepare|live|rollback"
    exit 2
    ;;
esac
