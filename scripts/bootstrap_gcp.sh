#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="${PROJECT_ID:?set PROJECT_ID}"
REGION="${REGION:-northamerica-northeast2}"
BUCKET_NAME="${BUCKET_NAME:-${PROJECT_ID}-pdf2epub}"
QUEUE_NAME="${QUEUE_NAME:-pdf2epub-jobs}"
AR_REPOSITORY="${AR_REPOSITORY:-pdf2epub}"
API_SERVICE_ACCOUNT="${API_SERVICE_ACCOUNT:-pdf2epub-api}"
WORKER_SERVICE_ACCOUNT="${WORKER_SERVICE_ACCOUNT:-pdf2epub-worker}"
TASKS_INVOKER_SERVICE_ACCOUNT="${TASKS_INVOKER_SERVICE_ACCOUNT:-pdf2epub-tasks-invoker}"
SECRET_NAME="${SECRET_NAME:-MISTRAL_API_KEY}"

gcloud services enable \
  artifactregistry.googleapis.com \
  cloudbuild.googleapis.com \
  cloudtasks.googleapis.com \
  run.googleapis.com \
  secretmanager.googleapis.com \
  storage.googleapis.com \
  --project "${PROJECT_ID}"

if ! gcloud artifacts repositories describe "${AR_REPOSITORY}" --location "${REGION}" --project "${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud artifacts repositories create "${AR_REPOSITORY}" \
    --repository-format docker \
    --location "${REGION}" \
    --description "Docker images for PDF to EPUB" \
    --project "${PROJECT_ID}"
fi

if ! gcloud storage buckets describe "gs://${BUCKET_NAME}" --project "${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud storage buckets create "gs://${BUCKET_NAME}" \
    --location "${REGION}" \
    --uniform-bucket-level-access \
    --project "${PROJECT_ID}"
fi

if ! gcloud tasks queues describe "${QUEUE_NAME}" --location "${REGION}" --project "${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud tasks queues create "${QUEUE_NAME}" --location "${REGION}" --project "${PROJECT_ID}"
fi

for account in "${API_SERVICE_ACCOUNT}" "${WORKER_SERVICE_ACCOUNT}" "${TASKS_INVOKER_SERVICE_ACCOUNT}"; do
  if ! gcloud iam service-accounts describe "${account}@${PROJECT_ID}.iam.gserviceaccount.com" --project "${PROJECT_ID}" >/dev/null 2>&1; then
    gcloud iam service-accounts create "${account}" --project "${PROJECT_ID}"
  fi
done

for binding in \
  "serviceAccount:${API_SERVICE_ACCOUNT}@${PROJECT_ID}.iam.gserviceaccount.com roles/storage.objectAdmin" \
  "serviceAccount:${API_SERVICE_ACCOUNT}@${PROJECT_ID}.iam.gserviceaccount.com roles/cloudtasks.enqueuer" \
  "serviceAccount:${WORKER_SERVICE_ACCOUNT}@${PROJECT_ID}.iam.gserviceaccount.com roles/storage.objectAdmin" \
  "serviceAccount:${WORKER_SERVICE_ACCOUNT}@${PROJECT_ID}.iam.gserviceaccount.com roles/secretmanager.secretAccessor"; do
  member="${binding%% *}"
  role="${binding##* }"
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member "${member}" \
    --role "${role}" \
    --quiet >/dev/null
done

if ! gcloud secrets describe "${SECRET_NAME}" --project "${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud secrets create "${SECRET_NAME}" \
    --replication-policy automatic \
    --project "${PROJECT_ID}"
fi

if [[ -n "${MISTRAL_API_KEY:-}" ]]; then
  printf '%s' "${MISTRAL_API_KEY}" | gcloud secrets versions add "${SECRET_NAME}" \
    --data-file=- \
    --project "${PROJECT_ID}" >/dev/null
fi

echo "Bootstrap complete for project ${PROJECT_ID}."

