#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

PROJECT_ID="${PROJECT_ID:?set PROJECT_ID}"
REGION="${REGION:-northamerica-northeast2}"
BUCKET_NAME="${BUCKET_NAME:-${PROJECT_ID}-pdf2epub}"
QUEUE_NAME="${QUEUE_NAME:-pdf2epub-jobs}"
AR_REPOSITORY="${AR_REPOSITORY:-pdf2epub}"
IMAGE_NAME="${IMAGE_NAME:-pdf2epub}"
IMAGE_TAG="${IMAGE_TAG:-$(date +%Y%m%d-%H%M%S)}"
API_SERVICE_NAME="${API_SERVICE_NAME:-pdf2epub-api}"
WORKER_SERVICE_NAME="${WORKER_SERVICE_NAME:-pdf2epub-worker}"
API_SERVICE_ACCOUNT="${API_SERVICE_ACCOUNT:-pdf2epub-api@${PROJECT_ID}.iam.gserviceaccount.com}"
WORKER_SERVICE_ACCOUNT="${WORKER_SERVICE_ACCOUNT:-pdf2epub-worker@${PROJECT_ID}.iam.gserviceaccount.com}"
TASKS_INVOKER_SERVICE_ACCOUNT="${TASKS_INVOKER_SERVICE_ACCOUNT:-pdf2epub-tasks-invoker@${PROJECT_ID}.iam.gserviceaccount.com}"
SECRET_NAME="${SECRET_NAME:-MISTRAL_API_KEY}"
IMAGE_URI="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPOSITORY}/${IMAGE_NAME}:${IMAGE_TAG}"

PROJECT_ID="${PROJECT_ID}" \
REGION="${REGION}" \
BUCKET_NAME="${BUCKET_NAME}" \
QUEUE_NAME="${QUEUE_NAME}" \
AR_REPOSITORY="${AR_REPOSITORY}" \
TASKS_INVOKER_SERVICE_ACCOUNT="${TASKS_INVOKER_SERVICE_ACCOUNT%@*}" \
"${ROOT_DIR}/scripts/bootstrap_gcp.sh"

gcloud builds submit "${ROOT_DIR}" \
  --tag "${IMAGE_URI}" \
  --project "${PROJECT_ID}"

gcloud run deploy "${WORKER_SERVICE_NAME}" \
  --image "${IMAGE_URI}" \
  --region "${REGION}" \
  --service-account "${WORKER_SERVICE_ACCOUNT}" \
  --set-env-vars "APP_COMPONENT=worker,GOOGLE_CLOUD_PROJECT=${PROJECT_ID},GCP_REGION=${REGION},PDF2EPUB_BUCKET=${BUCKET_NAME}" \
  --set-secrets "MISTRAL_API_KEY=${SECRET_NAME}:latest" \
  --no-allow-unauthenticated \
  --project "${PROJECT_ID}"

WORKER_URL="$(gcloud run services describe "${WORKER_SERVICE_NAME}" --region "${REGION}" --project "${PROJECT_ID}" --format='value(status.url)')"

gcloud run services add-iam-policy-binding "${WORKER_SERVICE_NAME}" \
  --region "${REGION}" \
  --member "serviceAccount:${TASKS_INVOKER_SERVICE_ACCOUNT}" \
  --role "roles/run.invoker" \
  --project "${PROJECT_ID}" >/dev/null

gcloud run deploy "${API_SERVICE_NAME}" \
  --image "${IMAGE_URI}" \
  --region "${REGION}" \
  --service-account "${API_SERVICE_ACCOUNT}" \
  --set-env-vars "APP_COMPONENT=api,GOOGLE_CLOUD_PROJECT=${PROJECT_ID},GCP_REGION=${REGION},PDF2EPUB_BUCKET=${BUCKET_NAME},PDF2EPUB_QUEUE=${QUEUE_NAME},PDF2EPUB_WORKER_URL=${WORKER_URL},PDF2EPUB_TASKS_INVOKER_SERVICE_ACCOUNT=${TASKS_INVOKER_SERVICE_ACCOUNT}" \
  --no-allow-unauthenticated \
  --project "${PROJECT_ID}"

API_URL="$(gcloud run services describe "${API_SERVICE_NAME}" --region "${REGION}" --project "${PROJECT_ID}" --format='value(status.url)')"
CURRENT_ACCOUNT="$(gcloud config get-value account 2>/dev/null || true)"

if [[ -n "${CURRENT_ACCOUNT}" ]]; then
  gcloud run services add-iam-policy-binding "${API_SERVICE_NAME}" \
    --region "${REGION}" \
    --member "user:${CURRENT_ACCOUNT}" \
    --role "roles/run.invoker" \
    --project "${PROJECT_ID}" >/dev/null || true
fi

echo "Worker URL: ${WORKER_URL}"
echo "API URL: ${API_URL}"
echo "Export PDF2EPUB_API_URL=${API_URL}"

