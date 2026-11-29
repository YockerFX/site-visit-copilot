#!/bin/bash
# Deploy backend + backoffice to Cloud Run. Run from the repo root on a machine with gcloud
# signed in. Project and region come from the environment (never committed):
#   GCP_PROJECT=<project-id> GCP_REGION=europe-west3 bash scripts/deploy_gcp.sh [setup|backend|backoffice|all]
# `setup` once: enables APIs, creates the bucket and the secrets (values read from your .env,
# never printed). Then `all` builds and deploys both services.
set -euo pipefail

: "${GCP_PROJECT:?set GCP_PROJECT}"
REGION="${GCP_REGION:-europe-west3}"
BACKEND=svc-backend
BACKOFFICE=svc-backoffice
BUCKET="${GCP_PROJECT}-svc-visits"
REPO=svc
SECRETS=(GEMINI_API_KEY API_TOKEN CACHE_KEY GRADIUM_API_KEY)
G="gcloud --project=$GCP_PROJECT --quiet"

secret_value() {  # read one key from .env without printing it
  grep -E "^$1=" .env 2>/dev/null | tail -1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//'
}

setup() {
  $G services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
    secretmanager.googleapis.com storage.googleapis.com
  $G artifacts repositories describe "$REPO" --location="$REGION" >/dev/null 2>&1 \
    || $G artifacts repositories create "$REPO" --repository-format=docker --location="$REGION"
  $G storage buckets describe "gs://$BUCKET" >/dev/null 2>&1 \
    || $G storage buckets create "gs://$BUCKET" --location="$REGION" \
         --uniform-bucket-level-access --public-access-prevention
  for name in "${SECRETS[@]}"; do
    val="$(secret_value "$name")"
    if [ "$name" = CACHE_KEY ] && [ -z "$val" ]; then val="$(openssl rand -hex 32)"; fi
    if [ -z "$val" ]; then echo "skip secret $name (empty in .env)"; continue; fi
    $G secrets describe "$name" >/dev/null 2>&1 || $G secrets create "$name" --replication-policy=automatic
    printf '%s' "$val" | $G secrets versions add "$name" --data-file=- >/dev/null
    echo "secret $name: new version added"
  done
  sa="$($G projects describe "$GCP_PROJECT" --format='value(projectNumber)')-compute@developer.gserviceaccount.com"
  for name in "${SECRETS[@]}"; do
    $G secrets add-iam-policy-binding "$name" --member="serviceAccount:$sa" \
      --role=roles/secretmanager.secretAccessor >/dev/null 2>&1 || true
  done
  $G storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$sa" \
    --role=roles/storage.objectAdmin >/dev/null
}

secret_flags() {
  local out="" name
  for name in "${SECRETS[@]}"; do
    $G secrets describe "$name" >/dev/null 2>&1 && out+="${name}=${name}:latest,"
  done
  echo "${out%,}"
}

backend() {
  local image="$REGION-docker.pkg.dev/$GCP_PROJECT/$REPO/$BACKEND:$(git rev-parse --short HEAD)"
  $G builds submit --tag "$image" .
  local origins="${ALLOWED_ORIGINS:-}"
  if [ -z "$origins" ]; then
    origins="$($G run services describe "$BACKOFFICE" --region="$REGION" --format='value(status.url)' 2>/dev/null || true)"
  fi
  # exactly one instance: visit state and locks live in process memory
  $G run deploy "$BACKEND" --image="$image" --region="$REGION" \
    --min-instances=1 --max-instances=1 --cpu=2 --memory=2Gi --timeout=300 --concurrency=40 \
    --allow-unauthenticated \
    --execution-environment=gen2 \
    --add-volume=name=visits,type=cloud-storage,bucket="$BUCKET" \
    --add-volume-mount=volume=visits,mount-path=/app/data/visits \
    --set-secrets="$(secret_flags)" \
    --set-env-vars="^@^CLICKHOUSE_MODE=${CLICKHOUSE_MODE:-fallback}@FACT_SOURCE=ai_layer@MOCK_GEMINI=0@MOCK_GRADIUM=${MOCK_GRADIUM:-0}@ALLOWED_ORIGINS=${origins:-http://localhost:5173}"
  echo "backend: $($G run services describe "$BACKEND" --region="$REGION" --format='value(status.url)')"
}

backoffice() {
  local api_url
  api_url="$($G run services describe "$BACKEND" --region="$REGION" --format='value(status.url)')"
  local image="$REGION-docker.pkg.dev/$GCP_PROJECT/$REPO/$BACKOFFICE:$(git rev-parse --short HEAD)"
  cat > /tmp/svc-backoffice-build.yaml <<EOF
steps:
- name: gcr.io/cloud-builders/docker
  args: ["build", "--build-arg", "VITE_API_URL=$api_url", "-t", "$image", "."]
images: ["$image"]
EOF
  $G builds submit backoffice --config=/tmp/svc-backoffice-build.yaml
  $G run deploy "$BACKOFFICE" --image="$image" --region="$REGION" \
    --min-instances=0 --max-instances=2 --allow-unauthenticated
  local bo_url
  bo_url="$($G run services describe "$BACKOFFICE" --region="$REGION" --format='value(status.url)')"
  # allow the backoffice origin on the backend
  $G run services update "$BACKEND" --region="$REGION" \
    --update-env-vars="^@^ALLOWED_ORIGINS=$bo_url,http://localhost:5173" >/dev/null
  echo "backoffice: $bo_url"
}

case "${1:-all}" in
  setup) setup ;;
  backend) backend ;;
  backoffice) backoffice ;;
  all) backend; backoffice ;;
  *) echo "usage: $0 [setup|backend|backoffice|all]"; exit 2 ;;
esac
