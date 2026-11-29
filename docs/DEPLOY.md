# Deploy to Google Cloud (Cloud Run)

Two Cloud Run services in one region (default `europe-west3`, Frankfurt, keeps homeowner data in Germany):

| Service | Image | Notes |
|---|---|---|
| `svc-backend` | `Dockerfile` (FastAPI, uv, non-root, port 8080) | exactly 1 instance; visits on a Cloud Storage volume; secrets from Secret Manager |
| `svc-backoffice` | `backoffice/Dockerfile` (Vite build + nginx) | static; `VITE_API_URL` baked in at build time; no secrets in the bundle |

Project id and region are never committed (CLAUDE.md 5.1). Pass them as environment variables.

## Why these settings

- **One instance** (`--min-instances=1 --max-instances=1`): visit state and locks live in process memory. A second instance would see different state. Fine for a demo and a pilot; scaling needs a shared store first.
- **Cloud Storage volume** at `/app/data`: the container disk is lost on every restart; the bucket keeps visits and photos (`data/visits`) and user accounts and sessions (`data/auth`). Writes go through Cloud Storage FUSE (rename is copy + delete, not atomic), acceptable at one instance.
- **Secrets**: `GEMINI_API_KEY`, `API_TOKEN`, `CACHE_KEY`, `GRADIUM_API_KEY` are Secret Manager secrets mounted as env vars. The Gemini response cache lives in the container (encrypted, rebuilt after a restart).
- **`--allow-unauthenticated`**: Cloud Run does not check identity; every `/api` route checks the bearer token itself. `/api/health` and `/health` stay open and return no internals.
- **CORS**: `ALLOWED_ORIGINS` is set to the backoffice URL after it is deployed.
- **ClickHouse**: `CLICKHOUSE_MODE=fallback` by default. Cloud Run has no fixed egress IP; a narrow ClickHouse IP allow list needs a VPC connector + Cloud NAT with a static IP (not set up here).
- **Upload limit**: Cloud Run accepts up to 32 MB per request; the app caps photos at `MAX_UPLOAD_MB` (15).

## Steps (from the repo root, gcloud signed in)

```bash
export GCP_PROJECT=<project-id> GCP_REGION=europe-west3
gcloud auth login && gcloud config set project "$GCP_PROJECT"

# once: APIs, Artifact Registry, bucket, secrets (values read from your .env, never printed)
bash scripts/deploy_gcp.sh setup

# build both images with Cloud Build and deploy
bash scripts/deploy_gcp.sh all
```

The script prints both URLs. Then:

0. Create the first accounts (no default accounts exist). The CLI works on the same storage, so run it where `/app/data` is mounted, e.g. as a Cloud Run job with the same bucket volume, or locally against a copy of the bucket via `AUTH_DIR`:
   `uv run python -m app.auth_admin add lisa --role planner --display-name "Lisa Meier"` (password prompt, twice); also `list`, `disable`, `enable`, `reset-password`. Roles: `consultant` (iPhone), `planner` (backoffice), `admin`. Changes apply to the running server without restart.
1. Backoffice: open its URL and sign in with a planner account.
2. iPhone app: Settings -> backend URL = backend URL (HTTPS), API token = the same token.
3. Smoke test: `curl -s <backend-url>/api/health` -> `{"ok":true}`; `curl -s -o /dev/null -w '%{http_code}' <backend-url>/api/visits` -> `401`.

Redeploy after code changes: `bash scripts/deploy_gcp.sh backend` (or `backoffice`, or `all`).
Rotate a secret: re-run `setup` after changing `.env` (adds a new version), then `backend`.

## Not covered yet

- `API_TOKEN` stays as a service/admin token for scripts; user sessions live 12 h (`SESSION_HOURS`).
- Visit deletion / retention (#47) and bucket lifecycle rules.
- Monitoring and alerts beyond Cloud Run's default logs and metrics.
- More than one backend instance.
