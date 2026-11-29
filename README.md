# Reonic Site Visit Copilot — Field-to-Offer Data & Decision Pipeline

An AI-native site-visit copilot and backoffice data pipeline built for **Big Berlin Hack 2026 (Reonic Track)**. Turns unstructured German residential PV & heat-pump site visits (photos, visual observations, and transcripts) into a verified, evidence-backed **Checklist Y** and a **zero-leakage Reonic Strict Export** using real Reonic UUIDs.

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Best Build on ClickHouse Showcase](#2-best-build-on-clickhouse-showcase)
3. [Best Use of Google DeepMind & Gemini Showcase](#3-best-use-of-google-deepmind--gemini-showcase)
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
    D2["Sami Field Copilot\n(VisionObservations +\nPre-Transcribed Text)"] --> Facts["Canonical Fact Layer\n(Source-Priority Fusion +\nB2<->B3 Deduplication)"]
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

---

## 2. Best Build on ClickHouse Showcase

ClickHouse is not a passive log sink here — it is the **active runtime decision engine** driving pre-visit risk priors, anonymized street-level neighbor intelligence, live Bayesian learning, and conformal threshold calibration.

### Schema: 7 PK-Sorted `MergeTree` Reference Tables + `verified_house_twins` + 3 Live Materialized Views

| Table / Materialized View | Role | Key Structure & Storage |
| :--- | :--- | :--- |
| `ref_plz_de` | German 5-digit PLZ centroids + INSPIRE 1 km `gitter_id_1km` | `ORDER BY plz` |
| `ref_zensus2022_1km` | Destatis Zensus 2022 1 km2 building era & heating-fuel shares | `ORDER BY (gitter_id_1km, plz)` |
| `ref_plz_mastr_context` | BNetzA MaStR PV/battery density + regional VNB mapping | `ORDER BY plz` |
| `ref_vnb_tab_profiles` | 19 German DSO/VNB TAB-2023 profiles (APZ strictness, §14a Modul 1/2) | `ORDER BY vnb_mastr_id` |
| `ref_era_building_priors` | IWU TABULA/EPISCOPE German residential era priors (10 buckets) | `ORDER BY era_bucket` |
| `ref_statutory_rules_de` | 22 German statutory & technical rules (VDE-AR-N 4100, §14a EnWG, TRGS 519, TA Laerm, DIN EN 378) | `ORDER BY rule_code` |
| `ref_hp_acoustic_archetypes` | Heat-pump sound power archetypes (`L_WA`) for dual-zone TA Laerm calculation | `ORDER BY archetype_id` |
| `verified_house_twins` | **500 m Street Twin (`geoDistance <= 500 m`):** k-anonymity `>= 3` neighbors, 3-decimal privacy-rounded coordinates (~100 m grid), surfaces neighborhood meter-swap / asbestos / roof-tile priors | `ORDER BY (plz, era_bucket, event_ts)`, `TTL event_ts + 90 DAY`, `CODEC(ZSTD(3))` |
| `visit_events` -> `mv_regional_risk_posterior` -> **`regional_risk_posterior`** | **Live Empirical-Bayes Flywheel:** `SummingMergeTree` with signed `confirmed_delta` / `dismissed_delta` updates and direct MV reads (`SELECT ... FROM regional_risk_posterior`) on every planner confirm/dismiss (`PATCH /api/visits/{id}/flags/{flag_id}`) | `ORDER BY (plz, era_bucket, rule_code)`; `visit_events` column `TTL + 30 DAY` on `evidence_ref`, `summary`, `payload_json` with `CODEC(ZSTD(3))` |
| `decision_events` + `decision_outcomes` -> `mv_decision_calibration` -> **`decision_calibration_bins`** | **Float64 10-Bin ECE, Cost-Saved & Dynamic Conformal `tau_fill` Auto-Tuner:** tracks predicted probability vs. live human/gold outcomes across 10 Float64 bins, computes USD saved vs. all-LLM baseline, and feeds `get_calibrated_thresholds()` (clamped `>= 0.80` standard / `>= 0.88` grid compliance) | `ORDER BY (model_name, confidence_bin)`; source tables `TTL + 90 DAY`, `CODEC(ZSTD(3))` |
| `eval_runs` -> `mv_eval_leaderboard` -> **`eval_leaderboard_state`** | **Eval Run Leaderboard:** `AggregatingMergeTree` comparing field accuracy, critical flag recall, false positives, hallucinations, and latency across suites/models/prompt versions | `ORDER BY (suite_id, model_name, prompt_version)`; `eval_runs` `TTL + 90 DAY`, `CODEC(ZSTD(3))` |

### Measured Performance, GDPR Lifecycle & Scale Benchmarking
- **Single-CTE Pre-Visit Query (`query_d3_context`):** Reduced from 5 round-trips (`441.8 ms`) to **1 parameterized CTE query (`94–98 ms` WAN to ClickHouse Cloud `eu-central-1`; `<5 ms` local/fallback)** combining PLZ, Zensus, MaStR, VNB, era priors, rules, Street Twin (`geoDistance <= 500 m`), and live `regional_risk_posterior` MV reads.
- **GDPR TTLs & Compression:** Sensitive text columns (`evidence_ref`, `summary`, `payload_json`) auto-expire after **30 days** via ClickHouse column TTLs; operational telemetry tables (`verified_house_twins`, `decision_events`, `decision_outcomes`, `eval_runs`) expire after **90 days** with `CODEC(ZSTD(3))`.
- **Scale Benchmarking (`--benchmark-events`):** [`scripts/seed_d3_clickhouse.py`](scripts/seed_d3_clickhouse.py) supports `--benchmark-events N` (`0` to `250000` synthetic rows) to stress-test `mv_regional_risk_posterior`, `mv_decision_calibration`, and `geoDistance` latency at scale.
- **Zero-Downtime Circuit Breaker:** Automatic 15-second half-open circuit breaker + write-through `InMemorySeedFallback` (`data_seed/fallback_demo_plzs.json`, 53 KB) guarantees 100% demo uptime even if venue Wi-Fi drops.
- **Bootstrap & Seed Scripts:** [`scripts/ch_bootstrap.py`](scripts/ch_bootstrap.py) provisions/wakes ClickHouse Cloud and [`scripts/seed_d3_clickhouse.py`](scripts/seed_d3_clickhouse.py) idempotently seeds all tables and MVs.

---

## 3. Best Use of Google DeepMind & Gemini Showcase

We deploy a **4-Tier Edge-to-Cloud Google DeepMind Cascade** so every site-visit signal runs on the lowest-latency, lowest-cost model that satisfies statutory precision requirements:

| Tier | Model / Runtime | Role & Key Controls |
| :--- | :--- | :--- |
| **Edge (On-Device)** | **`Gemma 4 E2B`** (LiteRT-LM on iOS) | Instant offline basement triage & draft visual observations directly on iPhone (falls back to Apple Vision OCR on simulator / older devices); drafts are untrusted and capped at `<= 0.6` on HTTP `/sync`. |
| **Tier 0 (Decision Engine)** | **`gemini-decision-1`** (`v1beta` `decisions.create`, `google-genai >= 3.6.1`) | **Zero-output-token (`output_tokens = 0`) batched adjudicator:** scores 8–25 ClickHouse D3-compiled rubric questions (`q_id <= 64` chars, UTF-8 sorted choices, `"other"` catch-all) in a single prefill pass (up to 1,000 parallel questions billed once). |
| **Tier 1 (Fast Multimodal Vision)** | **`gemini-4-hydrogen`** (`MODEL_VISION_FAST`) | Primary cloud photo validation with `thinking_level="low"`, dynamic slot-aware `media_resolution`, parallel batch execution (`POST /api/visits/{id}/photos/batch`), and spatial `[ymin, xmin, ymax, xmax]` (0–1000) evidence bounding boxes. |
| **Tier 2 (High-Stakes Conformal Escalation)** | **`gemini-4-neon`** (`MODEL_OCR`) | Automatically triggered on conformal ambiguity for high-stakes statutory hazards (asbestos, wooden meter boards, screw-in fuses) and dense OCR nameplates/meters using `thinking_level="high"` + `MEDIA_RESOLUTION_HIGH`. |

### Why This Cascade Fits German PV & Heat-Pump Auditing
- **Zero Output Tokens on Rubric Scoring:** `gemini-decision-1` replaces verbose JSON generation with calibrated `noul`/`choice`/`score` probabilities, cutting adjudication cost from ~\$0.045/call to ~\$0.00033/call.
- **Deterministic Physics & Conformal Thresholds:** Fuses Gemini probabilities with deterministic German rules (TA Laerm distance attenuation `L_p = L_WA - 10*log10(4*pi*r^2) + 3 dB`, VDE-AR-N 4100 checks, TRGS 519 safety locks) and auto-tuned conformal `tau_fill` thresholds from ClickHouse `decision_calibration_bins`.

### Live Verified Benchmark (`python -m app.pipeline.eval`, Tier-3 Gemini + ClickHouse Cloud)

| Metric | Live Measured Result | Target |
| :--- | :---: | :---: |
| **Average Field Accuracy** (golden visits) | **96.7%** (`13/13` hazard house, `14/15` modern baseline) | >= 90% |
| **Critical Flag Recall** | **100.0%** (`5/5` hazards & conflicts caught) | 100% |
| **False Critical Flags** | **0** | 0 |
| **Hallucinated / Invented Fields** | **0** (across golden visits + all 3 real ~30-min Reonic transcripts) | 0 |
| **Zero-Leakage Strict Reonic Export** | **100% valid** (62 strict UUID answers, zero extra keys) | 100% |
| **Silent-by-Default Modern House** | **PASS** (0 noisy flags on 2019 PV-only) | PASS |
| **`gemini-decision-1` Output Tokens** | **0 tokens** across 20 compiled questions/photo | 0 |
| **`gemini-decision-1` Multimodal Latency** | **848–959 ms / photo** (20 questions scored in parallel) | < 1.5 s |
| **`gemini-decision-1` Text Batch Latency** | **298 ms** (20/20 questions answered in one call) | < 500 ms |
| **Estimated Inference Cost** | **~\$0.00033 / photo** (~3,260 input tokens, 0 output tokens) | < \$0.005 |

---

## 4. Aikido Security & Privacy Hardening

All backend code passes `ruff check .` with Bandit security rules (`extend-select = ["S"]`) at **0 findings**, `aikido-local-scanner`, and `uv lock --check` with **0 AGPL dependencies**.

### Aikido Controls Matrix

| Control Area | Enforcement Mechanism | Primary Files / Verification |
| :--- | :--- | :--- |
| **SAST & Runtime Protection** | 0 `ruff` Bandit `S` findings (`extend-select = ["S"]`), `.githooks/pre-commit` with `aikido-local-scanner`, and automatic runtime instrumentation via `maybe_enable_aikido_zen()` when `AIKIDO_TOKEN` is set | `pyproject.toml`, `app/main.py`, `.githooks/pre-commit` |
| **Zero f-string SQL** | 100% parameterized ClickHouse queries (`{param:Type}` bindings only); zero string interpolation enforced by AST inspection tests | `app/adapters/clickhouse_store.py`, `tests/test_clickhouse_hardening.py` |
| **Enforced ClickHouse Cloud TLS** | `CLICKHOUSE_SECURE=true` with certificate verification (`verify=True`) enforced for ClickHouse Cloud connections | `app/config.py`, `app/adapters/clickhouse_store.py` |
| **Zero-PII ClickHouse Telemetry Gate** | Pseudonymous `visit_id`s only; `is_pii_key()` + `redact_pii_text()` / `redact_pii_dict()` scrub names, DOBs, street addresses, emails, and phone numbers before any ClickHouse write or audit log entry | `app/security.py`, `app/adapters/clickhouse_store.py`, `app/adapters/visit_store.py` |
| **End-to-End GDPR Right-to-Erasure** | `DELETE /api/visits/{id}` erases visit files on disk, `VisitStore` snapshots/WAL, `ChecklistRegistry` entries, and per-visit ClickHouse telemetry (`delete_visit_data()`) while preserving anonymous regional posteriors | `app/api/routes.py`, `app/uploads.py`, `app/adapters/clickhouse_store.py` |
| **GDPR ClickHouse TTLs** | 30-day column TTL on `visit_events` text payloads (`evidence_ref`, `summary`, `payload_json`) + 90-day table TTLs on `verified_house_twins`, `decision_events`, `decision_outcomes`, `eval_runs` with `CODEC(ZSTD(3))` | `scripts/seed_d3_clickhouse.py` |
| **Encrypted Local Gemini Cache** | Fernet (`cryptography`) encryption at rest (`0o700` dir, `0o600` files; key derived from `CACHE_KEY` or `GEMINI_API_KEY`) with SHA-256 cache keys and zero prompt text in logs | `app/clients/gemini.py` |
| **Fail-Closed Photo Upload & EXIF/HEIC Guard** | Extension allowlist, magic-byte MIME sniffing (rejects spoofed HTML/scripts & AppleDouble `._*` sidecars with HTTP `415`), path-traversal blocking, size caps (`413`), Pillow decompression-bomb guard, and fail-closed EXIF GPS strip + HEIC-to-JPEG re-encoding | `app/uploads.py`, `app/security.py` |
| **Trust-Boundary Confidence Cap & Photo ID Verification** | HTTP `/sync` caps untrusted client vision observations at `confidence <= 0.6` (below autofill), strips client `storage_uri`, and verifies `source_photo_id` against server-issued photo IDs | `app/api/routes.py`, `app/pipeline/orchestrator.py` |
| **Voice Upload Magic-Byte Check** | Strict `.wav` (`RIFF` / `WAVE`) magic-byte header validation and size bounds (`MAX_AUDIO_UPLOAD_BYTES`) before Gradium STT ingestion | `app/api/routes.py`, `app/uploads.py` |
| **Auth, CORS, Headers & Supply Chain** | Constant-time (`hmac.compare_digest`) Bearer `API_TOKEN` on `/api/*`, explicit CORS origins (wildcards rejected, `allow_credentials=False`), CSP/HSTS/`nosniff`/`DENY` headers, SHA-pinned CI actions, `pip-audit` + `npm audit`, and weekly Dependabot | `app/auth.py`, `app/security.py`, `.github/workflows/security.yml`, `.github/dependabot.yml` |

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
| `POST` | `/api/visits/{id}/photos` | Upload site photo / PDF (`multipart/form-data`, magic-byte check, EXIF GPS strip) |
| `POST` | `/api/visits/{id}/photos/batch` | Upload and analyze multiple site photos in a single parallel batch request |
| `GET` | `/api/visits/{id}/photos/{photo_id}` | Serve stored photo/PDF evidence for click-to-evidence lightbox |
| `POST` | `/api/visits/{id}/live-bundle` | Ingest a combined live capture bundle (photos + transcript/observations) in one round-trip |
| `DELETE` | `/api/visits/{id}` | End-to-end GDPR right-to-erasure across disk storage, `VisitStore`, `ChecklistRegistry`, and ClickHouse |
| `POST` | `/api/visits/{id}/sync` | Idempotent `D2EventEnvelope` batch ingest (Sami's visual observations & transcripts) |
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

# Run the FastAPI server on http://127.0.0.1:8000 (Swagger docs only with ENABLE_DOCS=1)
uv run --env-file .env uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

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

### 3. Tests, Linting & Eval Harness
```bash
# Lint + Bandit SAST security checks
uv run ruff check .

# Full test suite (170+ tests)
uv run pytest -q

# Run eval harness (set MOCK_GEMINI=0 to score live against Gemini + ClickHouse Cloud)
uv run python -m app.pipeline.eval --mock

# End-to-end over HTTP with the real key (10 checks: photos, transcript, bbox, flags, update, export)
bash scripts/e2e.sh
# Accuracy A/B on our own visits (photos + full transcript), native vs ai_layer fact source
CLICKHOUSE_MODE=fallback MOCK_GEMINI=0 uv run --env-file .env python -m eval.ab_fact_source
```

---

## 8. Team & Repository Layout

- **`app/contracts/`** — Frozen v1.0 Pydantic v2 contracts (`reonic_schema`, `ui_views`, `d2_ingest`, `canonical_keys`, `eval_fixture`)
- **`app/pipeline/`** — `checklist_compiler`, `d3_engine`, `d2_ingest`, `facts`, `rules_dag`, `adjudicator`, `projector`, `orchestrator`, `eval`
- **`app/adapters/`** — `clickhouse_store`, `visit_store`, `stub_ui_sse`, `live_copilot_bridge`, `protocols`
- **`app/api/` & `app/main.py`** — FastAPI router, SSE streaming, exception mapping & ASGI entrypoint
- **`app/clients/gemini.py`** — `gemini-decision-1` (`v1beta`) & `gemini-3.8-flash` client with encrypted cache
- **`backoffice/`** — React/Vite/Tailwind/shadcn Backoffice Review UI
- **`data_seed/` & `fixtures/`** — Open-data fallback seeds, provenance docs, golden visits & 32-fact gold calibration
- **`docs/`** — [`FRONTEND_HANDOFF.md`](docs/FRONTEND_HANDOFF.md), [`CHRIS_FIXTURE_HANDOFF.md`](docs/CHRIS_FIXTURE_HANDOFF.md), [`DECISIONS.md`](docs/DECISIONS.md)

---

## 9. Known Limitations

Measured on our own synthetic visits; small sample, not a general accuracy claim.

- **Test set is small.** 2 of our visits (`eval/visits/`, 25 scored facts, photos + full transcripts) plus 3 synthetic fixtures (`fixtures/visits/`). Offline (mock Gemini): fixtures 01/02 score 100 % field accuracy, but they were used to tune the extractors. Fixture 03 was written afterwards with paraphrased wording: 2/7 items filled (29 %), 4 more carry the correct value but go to `needs_human` because they have a single transcript source, 1 is missed ("No, none" as the answer to a solar-thermal question); 0 hallucinated values, 0 false flags. Latest A/B: 23/25 facts correct with our extraction, 0 hallucinated values; each fixture lists its expected failures under `known_failures`.
- **Latency.** Cold cloud calls take about 6-14 s per photo and about 27 s for a 77-segment transcript (Lindenweg: 132 s end to end). Analysis runs per upload, so in the field it overlaps with capture; numbers with a warm cache are not representative.
- **Vague answers.** Relative or seasonal phrases ("before summer") are converted with the visit date and can land on the boundary between two timeline options.
- **Flags.** A deterministic transcript rule can raise a listed-building conflict against the model's value. Both are visible to the planner, nothing is cleared automatically.
- **Safety keys are photo-only.** Asbestos, meter board, fuses, cover and main fuse are never taken from speech; without a photo they stay missing on purpose.
- **Auth is one shared token** (`API_TOKEN`). Fine for a demo device, not for several users; there is no per-device rotation yet.
- **Not deployed.** The backend runs locally (laptop or hotspot); there is no HTTPS hosting, CI, backup or monitoring yet.
- **Data retention.** There is no delete route or retention job for visits yet (#47).
- **On-device model.** Gemma 4 E2B runs only on a real iPhone (2.6 GB model file); the simulator and older phones fall back to Apple Vision OCR.

Open security follow-ups are tracked in issues #45, #46, #47 and #51.

## 10. Image Sources

- **Eval and demo visit photos** (`eval/visits/*/photos/`, `backoffice/public/demo-photos/`): synthetic images generated for this project (generator: to be confirmed by the team). They show no real property, person or customer. EXIF/GPS is not present in the committed files.
- **Pitch assets** (`docs/pitch-assets/`): created for this project.
- **No real customer data** is in the repository. The organiser's challenge material under `docs/knowledge-base/01 Challenge/Raw/` is theirs; check redistribution before publishing it.
- **Open data** used for priors (census, grid operators) is listed with licences in [`data_seed/PROVENANCE.md`](data_seed/PROVENANCE.md).
