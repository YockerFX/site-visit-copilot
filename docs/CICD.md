# CI/CD (GitHub Actions)

## What runs when

| Workflow | Trigger | What it does |
|---|---|---|
| `security.yml` | PR, push to main | secret/lockfile checks, ruff (incl. Bandit), pytest, pip-audit |
| `ci.yml` | PR, push to main | backend (`ruff`, `pytest` with mocks), backoffice (`lint`, `build`), docker build of both images without pushing |
| `deploy.yml` | manual (`workflow_dispatch`, input `service`: all/backend/backoffice) | auth via Workload Identity Federation, build and push images tagged with the commit SHA, `scripts/deploy_gcp.sh`, smoke test |
| `deploy.yml` | after `CI` succeeded on a push to main | same as manual with `all`, only if the repository variable `AUTO_DEPLOY` is `true` |

Deploys run in the GitHub environment `production` (add required reviewers there) and share one concurrency group, so only one deploy runs at a time. The smoke test expects `GET /health` = 200 and `GET /api/visits` without token = 401.

## GitHub configuration

Repository variables: `GCP_PROJECT`, `GCP_REGION`, optional `AUTO_DEPLOY` (`true` to deploy after green CI on main).
Repository (or `production` environment) secrets: `WIF_PROVIDER` (full provider resource name), `WIF_SERVICE_ACCOUNT` (deployer service account email).
No JSON keys, no API keys in GitHub: runtime secrets stay in Secret Manager (created by `scripts/deploy_gcp.sh setup`). This includes `SESSION_SECRET` and `AUTH_USERS` (login accounts): the script manages them (`setup`, `accounts`), Actions never sees them and the deploy only references `:latest`.

## One-time GCP setup

Run `bash scripts/deploy_gcp.sh setup` first (APIs, Artifact Registry repo `svc`, bucket, secrets). Then:

```bash
export PROJECT=<PROJECT_ID> REGION=<REGION> REPO=<GITHUB_OWNER>/<GITHUB_REPO>
export PROJECT_NUMBER=$(gcloud projects describe $PROJECT --format='value(projectNumber)')
export RUNTIME_SA=$PROJECT_NUMBER-compute@developer.gserviceaccount.com   # or your own runtime SA

gcloud services enable iamcredentials.googleapis.com sts.googleapis.com --project=$PROJECT

# deployer service account used by GitHub Actions
gcloud iam service-accounts create gh-deployer --project=$PROJECT
export DEPLOYER=gh-deployer@$PROJECT.iam.gserviceaccount.com

# Workload Identity pool and provider, restricted to this repository
gcloud iam workload-identity-pools create github --project=$PROJECT --location=global
gcloud iam workload-identity-pools providers create-oidc github-actions --project=$PROJECT \
  --location=global --workload-identity-pool=github \
  --issuer-uri=https://token.actions.githubusercontent.com \
  --attribute-mapping='google.subject=assertion.sub,attribute.repository=assertion.repository' \
  --attribute-condition="assertion.repository=='$REPO'"

# only this repository may impersonate the deployer
gcloud iam service-accounts add-iam-policy-binding $DEPLOYER --project=$PROJECT \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github/attribute.repository/$REPO"

# minimal roles for the deployer
gcloud projects add-iam-policy-binding $PROJECT --member=serviceAccount:$DEPLOYER --role=roles/run.admin
gcloud artifacts repositories add-iam-policy-binding svc --project=$PROJECT --location=$REGION \
  --member=serviceAccount:$DEPLOYER --role=roles/artifactregistry.writer
gcloud iam service-accounts add-iam-policy-binding $RUNTIME_SA --project=$PROJECT \
  --member=serviceAccount:$DEPLOYER --role=roles/iam.serviceAccountUser
# the deployer reads secret metadata when wiring secrets (script calls `secrets describe`)
gcloud projects add-iam-policy-binding $PROJECT --member=serviceAccount:$DEPLOYER --role=roles/secretmanager.viewer
```

The runtime service account needs `roles/secretmanager.secretAccessor` on each secret and `roles/storage.objectAdmin` on the visits bucket; `deploy_gcp.sh setup` grants both.

Print the two values for GitHub:

```bash
echo "WIF_PROVIDER=projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github/providers/github-actions"
echo "WIF_SERVICE_ACCOUNT=$DEPLOYER"
```

Set them as secrets, plus the variables, with `gh secret set` / `gh variable set`.

## Roll back

```bash
gcloud run revisions list --service=svc-backend --region=<REGION>
gcloud run services update-traffic svc-backend --region=<REGION> --to-revisions=<REVISION>=100
```

Same for `svc-backoffice`. Set `AUTO_DEPLOY` to `false` first so the next merge does not redeploy.

## Branch protection

Settings -> Branches -> rule for `main` -> require status checks: `backend`, `backoffice`, `docker-build` (from CI) and `backend-security` (from Security). Require branches to be up to date. Under Environments -> `production`, add required reviewers and restrict deployment branches to `main`.

## Notes

- Third-party actions other than checkout and setup-uv are pinned to major tags (marked `# pin to SHA`); Dependabot already watches `github-actions`.
- Not exercised yet: a real Actions run, WIF login, docker build in CI.
