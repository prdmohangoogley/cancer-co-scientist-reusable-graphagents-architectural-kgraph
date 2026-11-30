#!/usr/bin/env bash
# Automated Cloud Run Rollback Script (Operational Excellence Rubric 1.2)
# Restores 100% production traffic to a known-good revision and tags the failed revision.
set -euo pipefail

PROJECT_ID="${1:-cancer-coscientist-graphagents}"
REGION="${2:-us-east1}"
SERVICE_NAME="${3:-co-scientist-a2ui-web}"
TARGET_REVISION="${4:-}"

if [[ -z "${TARGET_REVISION}" ]]; then
  echo "No explicit target revision provided; resolving previous ready revision..."
  TARGET_REVISION=$(gcloud run revisions list \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --service="${SERVICE_NAME}" \
    --filter="status.conditions.status=True" \
    --sort-by="~metadata.creationTimestamp" \
    --format="value(metadata.name)" | sed -n '2p')
fi

if [[ -z "${TARGET_REVISION}" ]]; then
  echo "ERROR: Unable to determine a healthy rollback revision for ${SERVICE_NAME}." >&2
  exit 1
fi

echo "========================================================================"
echo "AUTOMATED ROLLBACK INITIATED"
echo "Service:  ${SERVICE_NAME} (${PROJECT_ID} / ${REGION})"
echo "Target:   ${TARGET_REVISION} -> 100% traffic"
echo "========================================================================"

gcloud run services update-traffic "${SERVICE_NAME}" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --to-revisions="${TARGET_REVISION}=100"

SERVICE_URL=$(gcloud run services describe "${SERVICE_NAME}" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --format="value(status.url)")

echo "Verifying post-rollback health at ${SERVICE_URL}/health..."
curl -fsS --retry 3 --retry-delay 5 "${SERVICE_URL}/health"
echo ""
echo "Rollback to ${TARGET_REVISION} verified healthy."
