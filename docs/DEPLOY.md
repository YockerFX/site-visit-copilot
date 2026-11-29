# Deploy to Google Cloud (Cloud Run)

Two Cloud Run services in one region. Pick a European region (for example Frankfurt) to keep homeowner data in the EU.

| Service | Image | Notes |
|---|---|---|
| `svc-backend` | `Dockerfile` (FastAPI, uv from `uv.lock`, Python 3.12, non-root, `$PORT`) | exactly 1 instance; visits on a Cloud Storage volume; secrets from Secret Manager |
| `svc-backoffice` | `backoffice/Dockerfile` (Vite build + nginx-unprivileged) | static SPA; only `VITE_API_URL` is baked in; no token in the bundle |

Project id and region are never committed (CLAUDE.md 5.1). They are passed as `GCP_PROJECT` and `GCP_REGION`; the script has no defaults for them.

CI/CD with GitHub Actions: see [CICD.md](CICD.md).

## Prerequisites (once, on your Mac)

```bash
brew install --cask gcloud-cli        # or: https://cloud.google.com/sdk/docs/install
gcloud auth login
gcloud config set project <PROJECT_ID>
```

The project needs billing enabled. Your `.env` must contain `GEMINI_API_KEY`, `API_TOKEN` and, if used, `GRADIUM_API_KEY`, `CACHE_KEY`, the `CLICKHOUSE_*` values.

## Commands

```bash
export GCP_PROJECT=<PROJECT_ID> GCP_REGION=<REGION>
bash scripts/deploy_gcp.sh setup      # once: APIs, Artifact Registry, bucket, secrets (values never printed)
bash scripts/deploy_gcp.sh all        # Cloud Build for both images, deploy, print both URLs
```

Single services: `bash scripts/deploy_gcp.sh backend` or `backoffice`. The backoffice build bakes in the current backend URL, so deploy the backend first. After the backoffice is up, the script sets the backend `ALLOWED_ORIGINS` to the backoffice URL (a later `backend` run keeps it).

Rotate a secret: change `.env`, re-run `setup` (adds a new version), then `backend`.

## Using it

1. Backoffice: open `https://<backoffice-url>/#token=<API_TOKEN>` once. The fragment never reaches a server; the app moves it into `sessionStorage` and strips it from the URL. This is how main's backoffice (`backoffice/src/lib/api.ts`) takes its token, so nothing secret is built into the bundle.
2. iPhone app: backend URL = the backend HTTPS URL, token = `API_TOKEN`.
3. Smoke test: `curl -s <backend-url>/health` returns 200; `curl -s -o /dev/null -w '%{http_code}' <backend-url>/api/visits` returns `401`.

`SEED_DEMO_VISIT=1` is set on the backend, so the demo visits from `data_seed/` exist after the first start (idempotent).

## Accounts

Planners and consultants log in to the backoffice with a username and password. Hashes live in the `AUTH_USERS` secret, the signing key in `SESSION_SECRET`; both are managed by `scripts/deploy_gcp.sh`.

1. Create users locally: `uv run python -m app.auth_admin add <user> --role planner` (writes `data/auth/users.json`, gitignored; `AUTH_USERS` in `.env` wins if set).
2. Upload: `bash scripts/deploy_gcp.sh accounts` (new secret version, backend revision rolled). `setup` also uploads both and generates `SESSION_SECRET` into `.env` if missing.
3. Open the backoffice and log in. `SESSION_HOURS` (default 12, max 24) is forwarded when set.

Log everyone out: remove `SESSION_SECRET` from `.env`, re-run `setup` (new random value), then `backend`. `API_TOKEN` keeps working as a service token (iPhone app, `#token=` fallback).

## Rollback

```bash
gcloud run revisions list --service=svc-backend --region=$GCP_REGION
gcloud run services update-traffic svc-backend --region=$GCP_REGION --to-revisions=<REVISION>=100
```

Same for `svc-backoffice`. Images are tagged with the git short SHA (or `IMAGE_TAG`), so any older revision stays deployable.

## Costs

Backend with `--min-instances=1`, 2 vCPU, 2 GiB runs around the clock, roughly tens of EUR per month. Backoffice scales to zero. Artifact Registry, Secret Manager and the bucket are cents at this size. Delete everything after the event: `gcloud run services delete svc-backend|svc-backoffice`, then the bucket and the Artifact Registry repo.

## Why these settings

- One instance (`--min-instances=1 --max-instances=1`): visit state and locks live in process memory.
- `--allow-unauthenticated`: Cloud Run does not check identity; every `/api/*` route checks the bearer token itself (only `GET /api/health` and `GET /health` are open).
- ClickHouse defaults to `CLICKHOUSE_MODE=fallback`; set `CLICKHOUSE_*` plus `CLICKHOUSE_MODE=cloud` in `.env` to use ClickHouse Cloud. Cloud Run has no fixed egress IP, so an IP allow list on ClickHouse needs extra networking (not set up).
- Uploads: Cloud Run accepts 32 MB per request; the app caps at `MAX_UPLOAD_MB`.

## HACKs and unverified

- HACK: SQLite (`site_visit.db`) and photos sit on a Cloud Storage FUSE mount. FUSE has no atomic rename and weak file locking. This is acceptable with one instance and low write rates; if the DB misbehaves, drop the volume (data is then lost on restart) or move to a managed database.
- HACK: the runtime identity is the default compute service account unless `RUNTIME_SA` is set.
- HACK: `--allow-unauthenticated` with one shared `API_TOKEN` and no per-device tokens.
- The Gemini cache and the in-memory state vanish on restart.
- The scripts and Dockerfiles were validated by local simulation only (see docs/DECISIONS.md); the first real `docker build` and `gcloud run deploy` have not been run.
