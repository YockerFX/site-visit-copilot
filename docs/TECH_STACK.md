# Tech stack

Versions come from `uv.lock` (backend), `backoffice/package-lock.json` (frontend, installed versions) and `ios/SiteVisit.xcodeproj/.../Package.resolved`. Where only a range is pinned it is shown as such.

## Backend

| Name | Version | Purpose | Where used |
|---|---|---|---|
| Python | >=3.12 (image: `python:3.12-slim`) | Runtime | `pyproject.toml`, `Dockerfile` |
| FastAPI | 0.165.0 | HTTP API, SSE, WebSocket | `app/main.py`, `app/api/routes.py`, `app/voice.py` |
| Uvicorn | 0.54.0 | ASGI server | `Dockerfile`, `pyproject.toml` |
| Pydantic | 2.14.4 | Request/response contracts | `app/contracts/`, `app/checklists/models.py` |
| python-multipart | 0.0.34 | Photo and audio uploads | `app/api/routes.py`, `app/voice.py` |
| httpx | 0.29.0 | HTTP client | `pyproject.toml` |
| cryptography | 50.0.2 | Crypto dependency | `pyproject.toml` |
| Pillow / pillow-heif | 13.0.0 / 1.9.0 | Image decoding, HEIC support | `pyproject.toml` |
| NumPy | 2.5.5 | Audio and numeric processing | `pyproject.toml` |
| SQLite (stdlib `sqlite3`) | stdlib | Local visit persistence (WAL, 0600) | `app/adapters/sqlite_store.py` |
| Accounts / sessions | stdlib (scrypt, HMAC) | Username/password login, stateless session tokens, roles | `app/accounts.py`, `app/auth.py` |

## AI and data

| Name | Version | Purpose | Where used |
|---|---|---|---|
| google-genai (Gemini SDK) | 3.6.1 | Vision, extraction, fill, cross-check | `app/clients/gemini.py` |
| Gemini `MODEL_DECISION` (default `gemini-decision-1`) | env override | Decision/adjudication calls | `app/config.py`, `app/pipeline/adjudicator.py` |
| Gemini `MODEL_VISION_FAST` / `MODEL_VISION` (default `gemini-4-hydrogen`) | env override | Photo analysis | `app/config.py`, `app/pipeline/validate.py` |
| Gemini `MODEL_OCR` (default `gemini-4-neon`) | env override | Escalation for dense or high-stakes photos | `app/config.py`, `app/pipeline/validate.py` |
| Gemini `MODEL_FAST` (default `gemini-3.8-flash`) | env override | Transcript fact extraction | `app/config.py`, `app/pipeline/d2_ingest.py` |
| Gemini `MODEL_CHECKLIST_FAST` (default `gemini-3.5-flash-lite`) | env override | Live voice-to-checklist extraction | `app/checklists/autofill.py` |
| Gemma 4 E2B via LiteRT-LM | LiteRT-LM 0.20.0 (model file `gemma-4-E2B-it.litertlm`) | On-device photo analysis on iOS | `ios/SiteVisit/Services/OnDeviceAI/GemmaLiteRTVisionEngine.swift`, `ios/SiteVisit/App/AppContainer.swift` |
| ClickHouse (clickhouse-connect) | 1.13.0 | D3 decision data, evidence, eval and flywheel store | `app/adapters/clickhouse_store.py`, `scripts/seed_d3_clickhouse.py`, `scripts/ch_bootstrap.py` |
| Gradium SDK | 0.6.5 | Speech-to-text, text-to-speech, realtime voice | `app/clients/gradium.py`, `app/voice.py` |
| Aikido (SAST scan; optional Zen runtime hook) | n/a | Security scanning and opt-in runtime protection | `app/security.py` (`maybe_enable_aikido_zen`), `app/main.py`, `pyproject.toml` (Ruff `S` rules) |

## Frontend (backoffice)

| Name | Version | Purpose | Where used |
|---|---|---|---|
| React / React DOM | 19.3.1 (range ^19.1.0) | UI | `backoffice/src/` |
| Vite | 6.4.6 (range ^6.3.5) | Dev server and bundler | `backoffice/vite.config.ts` |
| TypeScript | 5.8.3 | Typing, `tsc -b` in build | `backoffice/tsconfig*.json` |
| Tailwind CSS (+ `@tailwindcss/vite`) | 4.3.5 (range ^4.1.7) | Styling | `backoffice/package.json` |
| lucide-react | 0.511.0 | Icons | `backoffice/package.json` |
| clsx, tailwind-merge | ^2.1.1, ^3.3.0 | Class name utilities | `backoffice/package.json` |
| nginx-unprivileged | 1.27-alpine | Serves the built bundle | `backoffice/Dockerfile`, `backoffice/nginx.conf` |

shadcn/ui is not a dependency in `backoffice/package.json`.

## iOS

| Name | Version | Purpose | Where used |
|---|---|---|---|
| SwiftUI | iOS deployment target 18.0 | App UI | `ios/SiteVisit/Features/`, `ios/SiteVisit.xcodeproj/project.pbxproj` |
| AVFoundation | system | Camera and audio recording | `ios/SiteVisit/Services/Audio/LiveAudioRecorderService.swift`, `ios/SiteVisit/Services/VoiceAudioService.swift` |
| LiteRT-LM (SPM, `google-ai-edge/LiteRT-LM`) | 0.20.0 | On-device Gemma inference | `ios/SiteVisit.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved` |

## Infra and CI

| Name | Version | Purpose | Where used |
|---|---|---|---|
| Docker | uv image `ghcr.io/astral-sh/uv:0.9` on `python:3.12-slim`; `node:22-alpine` build | Backend and backoffice images | `Dockerfile`, `backoffice/Dockerfile` |
| Google Cloud Run, Artifact Registry, Secret Manager, Cloud Storage | n/a | Hosting, image registry, secrets, visits volume | `scripts/deploy_gcp.sh`, `.github/workflows/deploy.yml` |
| GitHub Actions: CI | n/a | `ruff`, `pytest`, backoffice lint/build, Docker build | `.github/workflows/ci.yml` |
| GitHub Actions: Deploy | n/a | Build and deploy to Cloud Run | `.github/workflows/deploy.yml` |
| GitHub Actions: Security & Quality Gate | n/a | Lockfile check, lint, tests, `npm audit` | `.github/workflows/security.yml` |
| Dependabot | n/a | Updates for `github-actions`, `uv` and `npm` (`/backoffice`) | `.github/dependabot.yml` |

## Dev tooling

| Name | Version | Purpose | Where used |
|---|---|---|---|
| uv | 0.9 (Docker image) | Python dependency and run tool, lockfile | `pyproject.toml`, `uv.lock` |
| Ruff | 0.17.6 | Lint, with Bandit `S` rules | `pyproject.toml` |
| pytest | 9.2.0 | Backend tests | `tests/`, `pyproject.toml` |
| ESLint (+ typescript-eslint, react-hooks, react-refresh) | 9.39.5 | Frontend lint | `backoffice/eslint.config.js` |
| Xcode / xcodebuild | n/a | iOS build | `ios/SiteVisit.xcodeproj` |

## Partner technologies

**Gemini.** All model calls go through one client module, `app/clients/gemini.py`, built on the `google-genai` SDK, with a mock switch (`MOCK_GEMINI`, `app/config.py`). Model names are environment-configurable defaults in `app/config.py` (decision, vision, OCR escalation, fast); photo analysis and the OCR escalation for dense or high-stakes photos live in `app/pipeline/validate.py`, transcript fact extraction (with verbatim quote checks) in `app/pipeline/d2_ingest.py`, and live voice-to-checklist extraction in `app/checklists/autofill.py`.

**ClickHouse.** `app/adapters/clickhouse_store.py` connects with `clickhouse-connect` and backs the D3 decision data used at visit creation, evidence and flywheel confirmations, and the eval and calibration data returned by `GET /api/eval`. `scripts/ch_bootstrap.py` and `scripts/seed_d3_clickhouse.py` prepare and seed it.

**Gradium.** `app/clients/gradium.py` wraps the official `gradium` SDK for speech-to-text (`client.stt`) and text-to-speech (`client.tts`), with a mock engine. `app/voice.py` exposes it as `POST /api/voice/transcribe`, `POST /api/voice/speak` and the realtime `WS /api/voice/live`; the iOS app uses `GradiumTranscriptionClient` (`ios/SiteVisit/App/AppContainer.swift`).

**Aikido.** Static analysis is aligned with Aikido by enabling Ruff's Bandit `S` rules (`pyproject.toml`), and `maybe_enable_aikido_zen()` in `app/security.py` turns on Aikido Zen runtime protection only when `AIKIDO_TOKEN` is configured (called from `app/main.py`). The repo scan uses `aikido-local-scanner` (pre-commit) and the final Aikido report.
