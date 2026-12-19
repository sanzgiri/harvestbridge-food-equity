#!/usr/bin/env bash
set -euo pipefail

# Deploy HarvestBridge AI (BigQuery GIS + Google Cloud Run + Vertex AI / Gemini)
# Usage:
#   ./scripts/deploy_cloud_run.sh YOUR_GCP_PROJECT_ID [REGION] [GEMINI_API_KEY]
#
# If GEMINI_API_KEY is omitted, the service uses Vertex AI IAM auth on Cloud Run
# (GOOGLE_GENAI_USE_VERTEXAI=TRUE) automatically.

PROJECT_ID="${1:-${GOOGLE_CLOUD_PROJECT:-}}"
REGION="${2:-us-west1}"
GEMINI_API_KEY="${3:-${GOOGLE_API_KEY:-}}"
SERVICE_NAME="harvestbridge-food-equity"
DATASET="food_equity"

if [[ -z "${PROJECT_ID}" ]]; then
  echo "Usage: $0 <GCP_PROJECT_ID> [REGION=us-west1] [GEMINI_API_KEY]"
  exit 1
fi

echo "==> Setting active GCP project: ${PROJECT_ID}"
gcloud config set project "${PROJECT_ID}"

echo "==> Enabling required Google Cloud APIs (BigQuery, Vertex AI, Cloud Run, Cloud Build)..."
gcloud services enable \
  bigquery.googleapis.com \
  aiplatform.googleapis.com \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com

echo "==> Loading HarvestBridge geospatial tables into BigQuery GIS (${PROJECT_ID}.${DATASET})..."
if [[ -f "$HOME/.local/bin/env" ]]; then
  # shellcheck disable=SC1091
  source "$HOME/.local/bin/env"
fi
uv run python scripts/load_bigquery.py --project "${PROJECT_ID}" --dataset "${DATASET}"

ENV_VARS="DATA_BACKEND=bigquery,BIGQUERY_PROJECT=${PROJECT_ID},BIGQUERY_DATASET=${DATASET},GEMINI_MODEL=gemini-3.5-flash-lite"
if [[ -n "${GEMINI_API_KEY}" ]]; then
  ENV_VARS="${ENV_VARS},GOOGLE_GENAI_USE_VERTEXAI=FALSE,GOOGLE_API_KEY=${GEMINI_API_KEY}"
else
  ENV_VARS="${ENV_VARS},GOOGLE_GENAI_USE_VERTEXAI=TRUE,GOOGLE_CLOUD_PROJECT=${PROJECT_ID},GOOGLE_CLOUD_LOCATION=${REGION}"
fi

echo "==> Deploying ${SERVICE_NAME} to Cloud Run (${REGION})..."
gcloud run deploy "${SERVICE_NAME}" \
  --source . \
  --region "${REGION}" \
  --allow-unauthenticated \
  --memory 1Gi \
  --cpu 1 \
  --set-env-vars "${ENV_VARS}"

SERVICE_URL="$(gcloud run services describe "${SERVICE_NAME}" --region "${REGION}" --format 'value(status.url)')"
echo ""
echo "==> Deployment complete!"
echo "    Live URL: ${SERVICE_URL}"
echo "    Health:   ${SERVICE_URL}/api/health"
