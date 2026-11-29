# Reonic Site Visit Copilot — Field-to-Offer Data & Decision Pipeline

An AI-native site-visit copilot and backoffice data pipeline built for **Big Berlin Hack 2026 (Reonic Track)**. Turns unstructured German residential PV & heat-pump site visits (photos, visual observations, and transcripts) into a verified, evidence-backed **Checklist Y** and a **zero-leakage Reonic Strict Export** using real Reonic UUIDs.

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Best Build on ClickHouse Showcase](#2-best-build-on-clickhouse-showcase)
3. [Best Use of Gemini (`gemini-decision-1`) Showcase](#3-best-use-of-gemini-gemini-decision-1-showcase)
4. [Aikido Security & Privacy Hardening](#4-aikido-security--privacy-hardening)
5. [Open-Data Provenance & Licensing](#5-open-data-provenance--licensing)
6. [FastAPI Server Architecture & Route Reference](#6-fastapi-server-architecture--route-reference)
7. [Quickstart (Backend, Backoffice & Eval Harness)](#7-quickstart-backend-backoffice--eval-harness)
8. [Team & Repository Layout](#8-team--repository-layout)
9. [Known Limitations](#9-known-limitations)
10. [Image Sources](#10-image-sources)

---

## 1. Architecture Overview

```mermaid
flowchart LR
    D1["D1 Intake\n(PLZ + Build Year + Scope)"] --> D3["ClickHouse D3 Engine\n(<5 ms local / <100 ms Cloud CTE)\n4 Open Datasets + 22 DE Rules"]
    D3 --> Batch["CompiledDecisionBatch\n(8-25 Targeted Questions +\nSilent-by-Default Risk Cards)"]
    D2["iOS Field App + Uploads\n(Photos, VisionObservations,\nTranscripts)"] --> Facts["Canonical Fact Layer\n(Source-Priority Fusion +\nB2<->B3 Deduplication)"]
    Batch --> Adj["gemini-decision-1 (v1beta)\nZero-Output-Token Adjudicator\n(1 Batched Prefill Pass)"]
    Facts --> Rules["Deterministic German Rules\n& ConditionalAction DAG\n(VDE-AR-N 4100 / TA Laerm / TRGS 519)"]
    Rules --> Adj
    Adj --> Proj["Checklist Y Projector\n(Backoffice Read Model +\n18 ImagePart Slots + SSE)"]
    Proj --> Strict["Zero-Leakage ReonicStrictExport\n(Verbatim Checklist X UUIDs Only)"]
    Proj -->|"Human Confirm/Dismiss"| Flywheel["ClickHouse Live Flywheel\n(Empirical-Bayes Posterior +\n10-Bin ECE Calibration)"]
    Flywheel -.-> D3
```

**Core Design Guarantees:**
- **Real Reonic Schema Fidelity:** Compiles all 4 Blocks, 9 Segments, 76 Items, **18 `ImagePart` upload slots**, 7 human-only `Signature` items (never auto-signed), backward-scoped `ConditionalAction` visibility DAG, and **8 exact Block 2 ↔ Block 3 duplicate pairs** automatically mirrored across distinct UUIDs.
- **Zero-Hallucination & Human-Lock Authority:** Missing or uncertain facts remain `MISSING` or `NEEDS_HUMAN` with explicit `ReviewReason` tags (`CONFLICT`, `HAZARD`, `LOW_CONFIDENCE`, `SIGNATURE_REQUIRED`, `PHOTO_QUALITY`). Human edits (`PATCH /items/{id}`) enforce optimistic concurrency (`409 REVISION_CONFLICT`) and lock against pipeline overwrites.
- **Silent-by-Default Calibration:** Modern compliant builds (e.g., 2019 PV-only) emit **0 noisy hazard flags**, while pre-1979 homes surface targeted statutory alerts (asbestos TRGS 519, VDE-AR-N 4100 meter cabinet, TA Lärm acoustic margins).

### Pipeline Stages in Code

The four judged pipeline steps are separate modules under `app/pipeline/`, coordinated by `VisitPipeline` in [`orchestrator.py`](app/pipeline/orchestrator.py):

| Stage | Code | What it does |
| :--- | :--- | :--- |
| Photo triage | [`ai_layer_bridge.py`](app/pipeline/ai_layer_bridge.py) (`analyze_photo`, using [`validate.py`](app/pipeline/validate.py)) | Gemini vision per photo: slot, quality/retake hint, visual facts with bounding box |
| Fact extraction | [`transcript.py`](app/pipeline/transcript.py) (`extract_transcript`), [`d2_ingest.py`](app/pipeline/d2_ingest.py) (`D2Ingestor`), [`facts.py`](app/pipeline/facts.py) (`CanonicalFactStore`) | Transcript and vision observations become fact candidates with source quotes; the fact store fuses them by source priority and records conflicts |
| Grounded fill | [`projector.py`](app/pipeline/projector.py) (`ChecklistProjector`) | Projects facts onto the Reonic checklist; an item is `FILLED` only with non-prior evidence (a ClickHouse D3 prior alone never fills it) |
| Cross-check | [`rules_dag.py`](app/pipeline/rules_dag.py) (`DeterministicRulesEngine`), [`adjudicator.py`](app/pipeline/adjudicator.py) (`Decision1Adjudicator`) | Deterministic German rules (asbestos, meter cabinet, TA Lärm, ...) raise flags; `gemini-decision-1` adjudicates open questions |

---

## 2. Best Build on ClickHouse Showcase

ClickHouse is not a passive log sink here — it is the **active runtime decision engine** driving pre-visit risk priors, live Bayesian learning, and model calibration.

### Schema: 7 Primary-Key Sorted `MergeTree` Tables + 3 Live Materialized Views

| Table / Materialized View | Role | Key Structure |
| :--- | :--- | :--- |
| `ref_plz_de` | German 5-digit PLZ centroids + INSPIRE 1 km `gitter_id_1km` | `ORDER BY plz` |
| `ref_zensus2022_1km` | Destatis Zensus 2022 1 km² building era & heating-fuel shares | `ORDER BY (gitter_id_1km, plz)` |
| `ref_plz_mastr_context` | BNetzA MaStR PV/battery density + regional VNB mapping | `ORDER BY plz` |
| `ref_vnb_tab_profiles` | 19 German DSO/VNB TAB-2023 profiles (APZ strictness, §14a Modul 1/2) | `ORDER BY vnb_mastr_id` |
| `ref_era_building_priors` | IWU TABULA/EPISCOPE German residential era priors (10 buckets) | `ORDER BY era_bucket` |
| `ref_statutory_rules_de` | 22 German statutory & technical rules (VDE-AR-N 4100, §14a EnWG, TRGS 519, TA Lärm, DIN EN 378) | `ORDER BY rule_code` |
| `ref_hp_acoustic_archetypes` | Heat-pump sound power archetypes (`L_WA`) for dual-zone TA Lärm calculation | `ORDER BY archetype_id` |
| `visit_events` → **`mv_regional_risk_posterior`** | **Live Empirical-Bayes Flywheel:** `SummingMergeTree` updates PLZ × era × rule posteriors on every planner confirm/dismiss (`PATCH /api/visits/{id}/flags/{flag_id}`) | `ORDER BY (plz, era_bucket, rule_code)` |
| `decision_events` + `decision_outcomes` → **`mv_decision_calibration`** | **Live 10-Bin ECE & Cost-Saved Telemetry:** tracks predicted probability vs. ground-truth accuracy across 10 confidence bins + USD saved vs. generative baseline | `ORDER BY (model_name, confidence_bin)` |
| `eval_runs` → **`mv_eval_leaderboard`** | **Eval Run Leaderboard:** compares field accuracy, critical flag recall, false flags, hallucinations, and latency across model/prompt versions | `ORDER BY (suite_id, model_version)` |

### Measured Performance & Resilience
- **Single-CTE Pre-Visit Query (`query_d3_context`):** Reduced from 5 round-trips (`441.8 ms`) to **1 parameterized CTE query (`94–98 ms` WAN to ClickHouse Cloud `eu-central-1`; `<5 ms` local/fallback)**.
- **Zero-Downtime Circuit Breaker:** Automatic 15-second half-open circuit breaker + write-through `InMemorySeedFallback` (`data_seed/fallback_demo_plzs.json`, 53 KB) guarantees 100% demo uptime even if venue Wi-Fi drops.
- **Bootstrap & Seed Scripts:** [`scripts/ch_bootstrap.py`](scripts/ch_bootstrap.py) provisions/wakes ClickHouse Cloud and [`scripts/seed_d3_clickhouse.py`](scripts/seed_d3_clickhouse.py) idempotently seeds all tables and MVs.

---

## 3. Best Use of Gemini (`gemini-decision-1`) Showcase

Instead of spending hundreds of output tokens asking a generative LLM to hallucinate JSON rubrics, we compile every visit's statutory & checklist rubric into a **single batched `v1beta` `decisions.create` call** on **`gemini-decision-1`** (`google-genai >= 3.6.1`).

### Why `gemini-decision-1` Fits Site-Visit Auditing
- **Zero Output Tokens (`output_tokens = 0`):** Single multimodal/text prefill pass returns calibrated probabilities (`noul`, `choice`, `score`) directly for up to 1,000 parallel questions billed once.
- **Dynamic Question Compilation:** ClickHouse `D3` compiles 8–25 site-specific questions per visit (`q_id <= 64` chars, UTF-8 sorted choice options, `"other"` catch-all) instead of running a bloated static prompt.
- **Calibrated Confidence Fusion:** Fuses `gemini-decision-1` probabilities with deterministic German physics/rules (TA Lärm distance attenuation `L_p = L_WA - 10·log10(4πr²) + 3 dB`, VDE-AR-N 4100 checks) and logs every call to ClickHouse `mv_decision_calibration`.

### `gemini-decision-1` Call Measurements (live runs during the hackathon)

These were measured against the live API with our key and are not reproducible offline. Accuracy results are in [Known Limitations](#9-known-limitations), produced by a command shown there.

| Metric | Measured | Target |
| :--- | :---: | :---: |
| **`gemini-decision-1` Output Tokens** | **0 tokens** across 20 compiled questions/photo | 0 |
| **`gemini-decision-1` Multimodal Latency** | **848–959 ms / photo** (20 questions scored in parallel) | < 1.5 s |
| **`gemini-decision-1` Text Batch Latency** | **298 ms** (20/20 questions answered in one call) | < 500 ms |
| **Estimated Inference Cost** | **~\$0.00033 / photo** (~3,260 input tokens, 0 output tokens) | < \$0.005 |

---

## 4. Aikido Security & Privacy Hardening

All backend code passes `ruff check .` with Bandit security rules (`extend-select = ["S"]`) at **0 findings** and `uv lock --check` with **0 AGPL dependencies**:

- **Encrypted Local LLM Cache ([`app/clients/gemini.py`](app/clients/gemini.py)):** Optional Fernet (`cryptography`) encryption with `0o600` POSIX permissions for cached responses.
- **Strict Upload & EXIF Guards ([`app/security.py`](app/security.py), [`app/pipeline/orchestrator.py`](app/pipeline/orchestrator.py)):** Extension allowlist, magic-byte MIME sniffing (rejects spoofed HTML/scripts & AppleDouble `._*` sidecars with HTTP `415`), path-traversal blocking, size caps (`413`), and Pillow EXIF GPS stripping on all uploaded site photos.
- **Explicit CORS & Security Headers ([`app/security.py`](app/security.py)):** Explicit localhost/127.0.0.1 origins (wildcards `*` rejected at startup, `allow_credentials=False`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, CSP (with Swagger UI `/docs` exemption), and HSTS behind HTTPS proxies.
- **PII-Redacted Write-Ahead Audit Log ([`app/adapters/visit_store.py`](app/adapters/visit_store.py)):** Crash-safe `events.jsonl` (flushed & fsynced) + atomic `snapshot.json` writes with automatic PII redaction (`customer_name`, `customer_dob`, `street_address`, `email`, `phone`) and per-visit `asyncio.Lock` serialization.
- **100% Parameterized ClickHouse SQL:** Every ClickHouse query uses typed `{param:Type}` bindings — zero string interpolation.
- **Aikido Zen Hook:** Automatic runtime instrumentation via `maybe_enable_aikido_zen()` in FastAPI lifespan when `AIKIDO_TOKEN` is configured.

---

## 5. Open-Data Provenance & Licensing

Full source citations and license audits live in [`data_seed/PROVENANCE.md`](data_seed/PROVENANCE.md):
- **Destatis Zensus 2022 (1 km INSPIRE Grid):** Data Licence Germany – Attribution 2.0 (`dl-de/by-2-0`).
- **Bundesnetzagentur Marktstammdatenregister (MaStR):** `dl-de/by-2-0` (ingested directly without AGPL third-party wrappers).
- **IWU TABULA / EPISCOPE German Residential Typology:** `CC BY 4.0`.
- **German Technical & Statutory Rules:** VDE-AR-N 4100:2019, §14a EnWG / BK6-22-300, §9 EEG / Solarspitzengesetz, TRGS 519 (Asbestos), TA Lärm, DIN EN 378 (R290).

---

## 6. FastAPI Server Architecture & Route Reference

### Where the Server Lives
- **ASGI Entrypoint:** [`app/main.py`](app/main.py) — defines `create_app()` and exports `app = create_app()`. On startup (`lifespan`), it initializes `Aikido Zen` (if configured), boots `VisitPipeline` (loading persisted visits from `data/visits/`), and runs a non-blocking ClickHouse warmup ping.
- **HTTP & SSE Router:** [`app/api/routes.py`](app/api/routes.py) — thin `/api` router with uniform `ApiErrorResponse` exception handlers (`400`, `404`, `409`, `413`, `415`, `422`), per-visit `asyncio.Lock` concurrency protection, and SSE streaming with `Last-Event-ID` replay.
- **Orchestrator & Persistence:** [`app/pipeline/orchestrator.py`](app/pipeline/orchestrator.py) + [`app/adapters/visit_store.py`](app/adapters/visit_store.py) — coordinates `D3Engine`, `D2Ingestor`, `CanonicalFactStore`, `DeterministicRulesEngine`, `Decision1Adjudicator`, `ChecklistProjector`, and `InMemoryEventBus`.

### Endpoints (`/api`)

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Liveness + active ClickHouse mode (`cloud` / `local` / `fallback_json`) & Gemini models |
| `GET` | `/api/visits` | List all visits (`VisitSummaryView[]`) for backoffice inbox |
| `POST` | `/api/visits` | Create visit from `D1Intake`, run `<5 ms` ClickHouse `D3`, persist (`Idempotency-Key` supported) |
| `POST` | `/api/visits/batch` | Batch-create up to 50 visits with `D3` compilation |
| `POST` | `/api/visits/{id}/photos` | Upload site photo / PDF (`multipart/form-data`, `defer_recompute=true` supported, magic-byte check, EXIF GPS strip) |
| `GET` | `/api/visits/{id}/photos/{photo_id}` | Serve stored photo/PDF evidence for click-to-evidence lightbox |
| `POST` | `/api/visits/{id}/voice-note` | Upload walkthrough WAV/audio note -> Gradium STT -> pipeline facts + persisted audio asset |
| `GET` | `/api/visits/{id}/audio/{audio_id}` | Stream persisted walkthrough audio note (`audio/wav`) |
| `POST` | `/api/visits/{id}/sync` | Idempotent `D2EventEnvelope` or `IOSSyncBatchIn` batch ingest (drops observations referencing unstored `photo_id`s) |
| `POST` | `/api/visits/{id}/process` | Run parallel Gemini Vision on deferred photos + single coalesced pipeline recompute + readiness report |
| `GET` | `/api/visits/{id}/readiness` | Structured `VisitReadinessReport` (blocking hazards, conflicts, missing required fields/photos) before leaving site |
| `GET` | `/api/visits/{id}/followups` | Prioritized follow-up questions & missing photo slots for the field technician |
| `POST` | `/api/visits/{id}/submit` | Persist visit submission (`submitted` or `exception` with reason) and emit SSE update |
| `DELETE` | `/api/visits/{id}` | GDPR visit erasure across memory, local SQLite DB, `VisitStore`, SSE replay buffer, and on-disk media (204) |
| `GET` | `/api/visits/{id}/checklist-y` | Full projected `ChecklistYView` read model (blocks, items, flags, D3 cards, traces) |
| `PATCH` | `/api/visits/{id}/items/{item_id}` | Optimistic-locked human edit (supports both canonical `ItemPatchRequest` & backoffice `{value, resolved_by}`) |
| `PATCH` | `/api/visits/{id}/flags/{flag_id}` | Confirm/dismiss/resolve flag → triggers live ClickHouse Bayesian flywheel + SSE `d3_update` |
| `GET` | `/api/visits/{id}/events` | Server-Sent Events (SSE) stream (`y_delta`, `d3_update`, `flag_update`, `photo_processed`, `sync_ack`, `heartbeat`) |
| `GET` | `/api/visits/{id}/export/reonic` | Zero-leakage `ReonicStrictExport` (verbatim Checklist X UUIDs only) |
| `POST` | `/api/d3/preview` | Stateless instant ClickHouse `D3` pre-visit preview |
| `GET` | `/api/visits/{id}/sync-pack` | Compact (`<150 KB`) offline basement sync pack |
| `GET` | `/api/visits/{id}/audit-events` | PII-redacted write-ahead `VisitEvent` log from `VisitStore` |
| `POST` | `/api/checklists` | Dynamically compile & register a new Reonic Checklist JSON template |
| `GET` | `/api/eval` | Live ClickHouse 10-bin ECE calibration, leaderboard & cost-saved dashboard JSON |

---

## 7. Quickstart (Backend, Backoffice & Eval Harness)

### 1. Backend (FastAPI + Uvicorn)
```bash
# Sync dependencies (Python 3.13 + uv)
uv sync --dev

# Copy and configure environment (.env is gitignored — NEVER commit secrets)
cp .env.example .env
# Every /api route except GET /api/health needs a bearer token; generate one locally:
grep -q '^API_TOKEN=.' .env || echo "API_TOKEN=$(openssl rand -hex 24)" >> .env

# Run the FastAPI server with local SQLite persistence + 6 weekly seeded demo visits
SEED_DEMO_VISIT=1 uv run --env-file .env uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Call it with the token, e.g.
curl -H "Authorization: Bearer $API_TOKEN" http://127.0.0.1:8000/api/visits
```

### 2. Backoffice UI (React + Vite)
```bash
cd backoffice
npm install
# Point at the live FastAPI server (or omit for standalone demo mode)
VITE_API_URL=http://127.0.0.1:8000 npm run dev
```

### 3. Tests, Linting, E2E & Eval Harness
```bash
# Lint + Bandit SAST security checks
uv run ruff check .

# Full test suite (380+ tests)
uv run pytest -q

# Eval over our 5 test visits (eval/visits/): offline, deterministic, no Gemini
uv run python eval/eval.py --fast
# Same eval live against Gemini (needs GEMINI_API_KEY in .env)
uv run --env-file .env python eval/eval.py

# Calibration tool on the synthetic fixtures (fixtures/visits/): field/flag scores per case,
# strict-export validity, optional 10-bin ECE with --gold-file and ClickHouse write-back
MOCK_GEMINI=1 CLICKHOUSE_MODE=fallback uv run python -m app.pipeline.eval --fixtures-dir fixtures/visits

# Live Gemini Vision evaluation on real test visits (demo-lindenweg & new-build-clean)
uv run --env-file .env python eval/eval.py --live

# Full 18-step live HTTP E2E verification (health, auth, seeded visits, batch photos, Gradium STT,
# Gemini Vision /process, readiness, Backoffice contracts, strict Reonic export, submit, GDPR DELETE)
uv run --env-file .env python scripts/e2e_full.py --base-url http://127.0.0.1:8000

# Legacy pipeline eval harness & A/B fact source benchmark
MOCK_GEMINI=1 CLICKHOUSE_MODE=fallback uv run python -m app.pipeline.eval
CLICKHOUSE_MODE=fallback MOCK_GEMINI=0 uv run --env-file .env python -m eval.ab_fact_source
```

---

## 8. Team & Repository Layout

- **`app/contracts/`** — Frozen v1.0 Pydantic v2 contracts (`reonic_schema`, `ui_views`, `d2_ingest`, `canonical_keys`, `eval_fixture`)
- **`app/pipeline/`** — `checklist_compiler`, `d3_engine`, `ai_layer_bridge`, `validate`, `transcript`, `d2_ingest`, `facts`, `rules_dag`, `adjudicator`, `projector`, `orchestrator`, `eval` (calibration tool)
- **`app/adapters/`** — `clickhouse_store`, `visit_store`, `event_bus` (in-memory SSE bus), `protocols`
- **`app/checklists/`, `app/voice.py`, `app/clients/gradium.py`** — modular checklist registry and the live voice copilot (Gradium STT/TTS)
- **`eval/`** — `eval.py` (gate eval over `eval/visits/`), `ab_fact_source.py` (fact-source A/B), shared helpers in `common.py`
- **`app/api/` & `app/main.py`** — FastAPI router, SSE streaming, exception mapping & ASGI entrypoint
- **`app/clients/gemini.py`** — `gemini-decision-1` (`v1beta`) & `gemini-3.8-flash` client with encrypted cache
- **`backoffice/`** — React/Vite/Tailwind/shadcn Backoffice Review UI
- **`data_seed/` & `fixtures/`** — Open-data fallback seeds, provenance docs, golden visits & 32-fact gold calibration
- **`docs/`** — [index](docs/README.md), [`DECISIONS.md`](docs/DECISIONS.md), [`WORKFLOW.md`](docs/WORKFLOW.md); superseded handoff notes in [`docs/archive/`](docs/archive/)

---

## 9. Known Limitations

### Eval results

Measured on our own 5 fictional test visits (`eval/visits/`); small sample, not a general accuracy claim. Run on 2026-11-29 in **offline mock mode (`MOCK_GEMINI=1`, no Gemini)** with:

```bash
uv run python eval/eval.py --fast
```

| Visit | Fields correct | Flags found | False critical flags | Invented answers |
| :--- | :---: | :---: | :---: | :---: |
| dark-basement | 8/13 | 0/1 | 0 | 0 |
| demo-lindenweg | 11/26 | 1/6 | 0 | 0 |
| listed-neighbour | 9/13 | 0/3 | 0 | 0 |
| missing-photos | 16/19 | 3/4 | 1 | 0 |
| new-build-clean | 4/14 | 0/0 | 0 | 0 |
| **Total** | **48/85 (56 %)** | **4/14** | **1** | **0** |

Of the 85 scored items, 13/46 expected filled/conflict items and 35/39 expected empty (missing/needs_human) items are correct. Offline mode runs no photo triage and no LLM extraction (only the offline transcript parser, rules and D3 priors), so empty items score well and filled items poorly by construction. Each visit lists its expected failures under `known_failures` in its `expected.json`; the eval prints them. Live numbers depend on the Gemini models and are not stated here.

### Limitations

- **Two visit stores.** The backoffice and the iOS audit flow use `VisitPipeline` ([`app/pipeline/orchestrator.py`](app/pipeline/orchestrator.py), routes under `/api/visits`); the iOS voice copilot tab uses the checklist registry ([`app/checklists/registry.py`](app/checklists/registry.py), routes under `/api/checklists`). They keep separate state: live voice utterances are also forwarded into `VisitPipeline` when the visit id exists there, but a registry visit does not appear in the backoffice list. Voice-note upload, Reonic export and item `PATCH` exist on both routers with separate implementations.
- **Test set is small.** 5 fictional visits in `eval/visits/` plus 3 synthetic fixtures in `fixtures/visits/` (used by `app/pipeline/eval.py`); some fixtures were used to tune the extractors.
- **Latency.** Cold cloud calls take about 6-14 s per photo and about 27 s for a 77-segment transcript (Lindenweg: 132 s end to end). Analysis runs per upload, so in the field it overlaps with capture; numbers with a warm cache are not representative.
- **Vague answers.** Relative or seasonal phrases ("before summer") are converted with the visit date and can land on the boundary between two timeline options.
- **Flags.** A deterministic transcript rule can raise a listed-building conflict against the model's value. Both are visible to the planner, nothing is cleared automatically.
- **Safety keys are photo-only.** Asbestos, meter board, fuses, cover and main fuse are never taken from speech; without a photo they stay missing on purpose.
- **Auth is one shared token** (`API_TOKEN`). Fine for a demo device, not for several users; there is no per-device rotation yet.
- **Not deployed.** The backend runs locally (laptop or hotspot); there is no HTTPS hosting, CI, backup or monitoring yet.
- **Data retention.** `DELETE /api/visits/{id}` erases a pipeline visit (memory, local SQLite, VisitStore, SSE replay, and disk) and `VISIT_RETENTION_DAYS` erases old visits on startup; ClickHouse flag-vote rows (pseudonymous visit id, rule code, PLZ) and voice copilot registry visits are not erased.
- **On-device vision (optional).** Local on-device vision (Gemma 4 E2B via LiteRT-LM / Apple Vision OCR) is OFF by default in iOS Settings; backend Gemini Vision models perform primary photo analysis and checklist verification. Gemma 4 E2B runs only on a real iPhone (2.6 GB model file).

Security findings from the review are tracked in issues #45, #46, #47 and #51 (all closed).

## 10. Image Sources

- **Eval and demo visit photos** (`eval/visits/*/photos/`, `backoffice/public/demo-photos/`): synthetic images generated for this project (generator: to be confirmed by the team). They show no real property, person or customer. EXIF/GPS is not present in the committed files.
- **Pitch assets** (`docs/pitch-assets/`): created for this project.
- **No real customer data** is in the repository. The organiser's challenge material under `docs/knowledge-base/01 Challenge/Raw/` is theirs; check redistribution before publishing it.
- **Open data** used for priors (census, grid operators) is listed with licences in [`data_seed/PROVENANCE.md`](data_seed/PROVENANCE.md).
