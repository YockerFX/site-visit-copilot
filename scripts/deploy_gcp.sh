#!/usr/bin/env bash
# Deploy backend and backoffice to Cloud Run. Project and region come from the environment
# (never committed). Run from the repo root with gcloud signed in:
#   GCP_PROJECT=<project-id> GCP_REGION=<region> bash scripts/deploy_gcp.sh setup|backend|backoffice|accounts|all
# setup      once: enable APIs, Artifact Registry repo, visits bucket, Secret Manager secrets
#            (values are read from the environment or ./.env and never printed)
# backend    build (Cloud Build) and deploy the API
# backoffice build (Cloud Build) and deploy the planner UI, then allow its origin on the backend
# accounts   re-upload AUTH_USERS (.env or data/auth/users.json) as a new secret version and roll the backend
# all        backend, then backoffice
# CI hooks: SKIP_BUILD=1 deploys IMAGE_TAG as already pushed to Artifact Registry (no Cloud Build).
set -euo pipefail

: "${GCP_PROJECT:?set GCP_PROJECT}"
: "${GCP_REGION:?set GCP_REGION}"
REGION="$GCP_REGION"
BACKEND=svc-backend
BACKOFFICE=svc-backoffice
REPO=svc
BUCKET="${VISITS_BUCKET:-${GCP_PROJECT}-svc-visits}"
SKIP_BUILD="${SKIP_BUILD:-0}"
SECRETS=(GEMINI_API_KEY API_TOKEN CACHE_KEY GRADIUM_API_KEY CLICKHOUSE_PASSWORD
  SESSION_SECRET AUTH_USERS)
# non-secret settings forwarded from the environment or .env when set
PLAIN_VARS=(CLICKHOUSE_MODE CLICKHOUSE_HOST CLICKHOUSE_HTTP_PORT CLICKHOUSE_USER CLICKHOUSE_DATABASE CLICKHOUSE_SECURE
  GRADIUM_REGION GRADIUM_VOICE_ID VISIT_RETENTION_DAYS MAX_UPLOAD_MB MAX_PHOTOS_PER_VISIT SESSION_HOURS)
G=(gcloud "--project=$GCP_PROJECT" --quiet)

# Value of one key: environment first, then the last matching line of .env. Never echoed by callers.
env_value() {
  if [ -n "${!1:-}" ]; then printf '%s' "${!1}"; return; fi
  { grep -E "^$1=" .env 2>/dev/null || true; } | tail -1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//'
}

# AUTH_USERS as compact JSON: environment/.env first, else data/auth/users.json. Prints nothing if absent or invalid.
auth_users_value() {
  local val
  val="$(env_value AUTH_USERS)"
  if [ -z "$val" ] && [ -f data/auth/users.json ]; then
    val="$(python3 -c 'import json,sys;print(json.dumps(json.load(sys.stdin),separators=(",",":")))' \
      < data/auth/users.json 2>/dev/null || true)"
  fi
  if [ "$val" = "[]" ]; then val=""; fi
  printf '%s' "$val"
}

# New secret version from stdin-fed value; the value never appears in process arguments.
put_secret() {
  local name="$1" val="$2" sa="$3"
  "${G[@]}" secrets describe "$name" >/dev/null 2>&1 \
    || "${G[@]}" secrets create "$name" --replication-policy=automatic >/dev/null
  printf '%s' "$val" | "${G[@]}" secrets versions add "$name" --data-file=- >/dev/null
  "${G[@]}" secrets add-iam-policy-binding "$name" --member="serviceAccount:$sa" \
    --role=roles/secretmanager.secretAccessor >/dev/null
  echo "secret $name: new version added"
}

runtime_sa() {
  if [ -n "${RUNTIME_SA:-}" ]; then printf '%s' "$RUNTIME_SA"; return; fi
  printf '%s-compute@developer.gserviceaccount.com' \
    "$("${G[@]}" projects describe "$GCP_PROJECT" --format='value(projectNumber)')"
}

service_url() {
  "${G[@]}" run services describe "$1" --region="$REGION" --format='value(status.url)' 2>/dev/null || true
}

# Cloud Run serves every service under two hostnames (hash form and project-number form).
# CORS must list both, otherwise the backoffice breaks when opened via the other URL.
service_origins() {
  local url num
  url="$(service_url "$1")"
  [ -n "$url" ] || return 0
  num="$("${G[@]}" projects describe "$GCP_PROJECT" --format='value(projectNumber)' 2>/dev/null || true)"
  if [ -n "$num" ]; then
    printf '%s,https://%s-%s.%s.run.app' "$url" "$1" "$num" "$REGION"
  else
    printf '%s' "$url"
  fi
}

image_ref() {
  local tag="${IMAGE_TAG:-$(git rev-parse --short HEAD)}"
  printf '%s-docker.pkg.dev/%s/%s/%s:%s' "$REGION" "$GCP_PROJECT" "$REPO" "$1" "$tag"
}

setup() {
  "${G[@]}" services enable run.googleapis.com cloudbuild.googleapis.com \
    artifactregistry.googleapis.com secretmanager.googleapis.com storage.googleapis.com
  "${G[@]}" artifacts repositories describe "$REPO" --location="$REGION" >/dev/null 2>&1 \
    || "${G[@]}" artifacts repositories create "$REPO" --repository-format=docker --location="$REGION"
  "${G[@]}" storage buckets describe "gs://$BUCKET" >/dev/null 2>&1 \
    || "${G[@]}" storage buckets create "gs://$BUCKET" --location="$REGION" \
         --uniform-bucket-level-access --public-access-prevention

  local name val sa
  sa="$(runtime_sa)"
  for name in "${SECRETS[@]}"; do
    if [ "$name" = AUTH_USERS ]; then
      val="$(auth_users_value)"
      if [ -z "$val" ]; then
        echo "No accounts configured: run 'uv run python -m app.auth_admin add <user> --role planner' then re-run setup"
        continue
      fi
    else
      val="$(env_value "$name")"
    fi
    if [ "$name" = CACHE_KEY ] && [ -z "$val" ]; then val="$(openssl rand -hex 32)"; fi
    if [ "$name" = SESSION_SECRET ] && [ -z "$val" ]; then
      val="$(python3 -c 'import secrets;print(secrets.token_hex(32))')"
      # persisted so a re-run of setup does not log every user out
      printf 'SESSION_SECRET=%s\n' "$val" >> .env
      echo "SESSION_SECRET generated and appended to .env"
    fi
    if [ -z "$val" ]; then echo "skip secret $name (empty)"; continue; fi
    put_secret "$name" "$val" "$sa"
  done
  "${G[@]}" storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$sa" \
    --role=roles/storage.objectAdmin >/dev/null
  echo "setup done"
}

secret_flags() {
  local out="" name
  for name in "${SECRETS[@]}"; do
    if "${G[@]}" secrets describe "$name" >/dev/null 2>&1; then out+="${name}=${name}:latest,"; fi
  done
  printf '%s' "${out%,}"
}

backend() {
  local image origins vars="" name val secrets
  secrets="$(secret_flags)"
  image="$(image_ref "$BACKEND")"
  if [ "$SKIP_BUILD" != 1 ]; then "${G[@]}" builds submit --tag "$image" .; fi

  origins="$(service_origins "$BACKOFFICE")"
  origins="${origins:-${ALLOWED_ORIGINS:-http://localhost:5173}}"
  for name in "${PLAIN_VARS[@]}"; do
    val="$(env_value "$name")"
    if [ -n "$val" ]; then vars+="@${name}=${val}"; fi
  done
  # first deploy defaults to the offline ClickHouse fallback; later deploys keep what is set
  local volume=()
  if [ -z "$(service_url "$BACKEND")" ]; then
    # the volume is only added on creation; re-adding an existing volume name is rejected
    volume=(--add-volume="name=visits,type=cloud-storage,bucket=$BUCKET"
            --add-volume-mount="volume=visits,mount-path=/app/data/visits")
    if [ -z "$(env_value CLICKHOUSE_MODE)" ]; then vars+="@CLICKHOUSE_MODE=fallback"; fi
  fi
  # ^@^ = custom separator; --update-* merges, so settings made elsewhere survive a CI deploy
  local envs="^@^FACT_SOURCE=ai_layer@MOCK_GEMINI=0@MOCK_GRADIUM=${MOCK_GRADIUM:-0}@SEED_DEMO_VISIT=${SEED_DEMO_VISIT:-1}@TRUST_FORWARDED_FOR=1"
  envs+="@VISITS_STORAGE_DIR=/app/data/visits/checklist_visits@CHECKLIST_TEMPLATES_DIR=/app/data/visits/checklist_templates"
  envs+="@ALLOWED_ORIGINS=${origins}${vars}"

  # exactly one instance: visit state and locks live in process memory
  "${G[@]}" run deploy "$BACKEND" --image="$image" --region="$REGION" \
    --min-instances=1 --max-instances=1 --cpu=2 --memory=2Gi --timeout=300 --concurrency=40 \
    --execution-environment=gen2 --allow-unauthenticated --port=8080 \
    ${RUNTIME_SA:+--service-account="$RUNTIME_SA"} \
    ${volume[@]+"${volume[@]}"} \
    ${secrets:+--update-secrets="$secrets"} \
    --update-env-vars="$envs"
  echo "backend: $(service_url "$BACKEND")"
}

backoffice() {
  local api_url image bo_url tmp
  api_url="$(service_url "$BACKEND")"
  [ -n "$api_url" ] || { echo "deploy the backend first" >&2; exit 1; }
  image="$(image_ref "$BACKOFFICE")"
  if [ "$SKIP_BUILD" != 1 ]; then
    tmp="$(mktemp)"
    cat > "$tmp" <<YAML
steps:
- name: gcr.io/cloud-builders/docker
  args: ["build", "--build-arg", "VITE_API_URL=$api_url", "-t", "$image", "."]
images: ["$image"]
YAML
    "${G[@]}" builds submit backoffice --config="$tmp"
    rm -f "$tmp"
  fi
  "${G[@]}" run deploy "$BACKOFFICE" --image="$image" --region="$REGION" \
    --min-instances=0 --max-instances=2 --port=8080 --allow-unauthenticated
  bo_url="$(service_url "$BACKOFFICE")"
  # CORS: the backend must allow exactly the backoffice origins (both Cloud Run hostnames)
  "${G[@]}" run services update "$BACKEND" --region="$REGION" \
    --update-env-vars="^@^ALLOWED_ORIGINS=$(service_origins "$BACKOFFICE")" >/dev/null
  echo "backoffice: $bo_url"
}

accounts() {
  local val
  val="$(auth_users_value)"
  [ -n "$val" ] || { echo "No accounts configured: run 'uv run python -m app.auth_admin add <user> --role planner' first" >&2; exit 1; }
  put_secret AUTH_USERS "$val" "$(runtime_sa)"
  "${G[@]}" run services update "$BACKEND" --region="$REGION" \
    --update-secrets="AUTH_USERS=AUTH_USERS:latest" >/dev/null
  echo "backend revision rolled; new accounts are live"
}

urls() {
  echo "backend:    $(service_url "$BACKEND")"
  echo "backoffice: $(service_url "$BACKOFFICE")"
}

case "${1:-}" in
  setup) setup ;;
  backend) backend ;;
  backoffice) backoffice ;;
  accounts) accounts ;;
  all) backend; backoffice; urls ;;
  *) echo "usage: GCP_PROJECT=... GCP_REGION=... $0 setup|backend|backoffice|accounts|all" >&2; exit 2 ;;
esac
