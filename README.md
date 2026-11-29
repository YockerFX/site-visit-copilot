<p align="center">
  <img src="docs/pitch-assets/readme-hero.jpg" alt="Site Visit Copilot - your copilot for every site visit" width="100%">
</p>

<p align="center">
  <a href="https://www.youtube.com/watch?v=-whqgMPX3xs"><img src="https://img.youtube.com/vi/-whqgMPX3xs/maxresdefault.jpg" alt="Watch the 2-minute demo video" width="70%"></a>
  <br>
  <b><a href="https://www.youtube.com/watch?v=DskG-PH8pS8&feature=youtu.be">Watch the 2-minute demo video</a></b>
</p>

<table align="center">
  <tr>
    <td align="center" width="260"><img src="docs/pitch-assets/logos/aikido.png" alt="Aikido" height="48"><br><b>1st place</b><br><sub>Aikido side challenge</sub></td>
    <td align="center" width="260"><img src="docs/pitch-assets/logos/google-deepmind.png" alt="Google DeepMind" height="48"><br><b>3rd place</b><br><sub>Google DeepMind side challenge</sub></td>
    <td align="center" width="260"><img src="docs/pitch-assets/logos/reonic.png" alt="Reonic" height="48"><br><b>Top ranked</b><br><sub>Reonic track, per Reonic</sub></td>
  </tr>
</table>
<p align="center"><sub>Big Berlin Hack 2026 · rankings as reported by the organizers</sub></p>

# Reonic Site Visit Copilot — Field-to-Offer Data & Decision Pipeline

An AI-native site-visit copilot and backoffice data pipeline built for **Big Berlin Hack 2026 (Reonic Track)**. Turns unstructured German residential PV & heat-pump site visits (photos, visual observations, and transcripts) into a verified, evidence-backed **Checklist Y** and a **zero-leakage Reonic Strict Export** using real Reonic UUIDs.

**Run it in 3 commands** (details in [section 7](#7-quickstart-backend-backoffice--eval-harness); no API keys needed in mock mode):
```bash
uv sync --dev && cp .env.example .env
SEED_DEMO_VISIT=1 MOCK_GEMINI=1 MOCK_GRADIUM=1 CLICKHOUSE_MODE=fallback uv run --env-file .env uvicorn app.main:app --port 8000
cd backoffice && npm install && npm run dev   # standalone demo mode, no login
```
Docs: [docs index](docs/README.md) and the [Documentation](#documentation) table below.

---

## Sponsor Usage & Side-Challenge Index

| Partner / Side Track | How It Is Used (Load-Bearing Architecture) | Verified Highlights & Metrics | Deep Dive & Code Anchors |
| :--- | :--- | :--- | :--- |
| **Google DeepMind**<br>*(Best Use of Gemini)* | 4-tier Edge-to-Cloud cascade: optional on-device **`Gemma 4 E2B`** (LiteRT-LM on iOS, untrusted drafts capped `<= 0.6`) → **`gemini-decision-1`** (`v1beta` `decisions.create`, 0-output-token batched rubric prefill) → **`gemini-4-hydrogen`** (slot-aware `media_resolution` + spatial evidence bboxes) → **`gemini-4-neon`** (conformal ambiguity escalation on hazards/OCR), plus **`gemini-3.8-flash`** quote-verified transcript extraction & **`gemini-3.5-flash-lite`** fast voice autofill | **82/85 (96%)** live field accuracy & **13/15** flags on 5 test visits · **0** output tokens (`~$0.00033`/photo, `298 ms` text / `848–959 ms` photo) · **5** hard safety invariants | [§3 DeepMind Showcase](#3-best-use-of-google-deepmind--gemini-showcase) · [`gemini.py`](app/clients/gemini.py) · [`adjudicator.py`](app/pipeline/adjudicator.py) · [`validate.py`](app/pipeline/validate.py) · [`GemmaLiteRTVisionEngine.swift`](ios/SiteVisit/Services/OnDeviceAI/GemmaLiteRTVisionEngine.swift) |
| **ClickHouse**<br>*(Best Build on ClickHouse)* | Active runtime decision engine (not a passive log sink): 7 PK-sorted `MergeTree` open-data tables (Zensus 2022 1 km INSPIRE grid, MaStR, 19 VNB TAB profiles, IWU TABULA, 22 DE statutory rules) + `verified_house_twins` (`geoDistance <= 500 m`, k-anon `>= 3`) + 3 live Materialized Views (Empirical-Bayes `SummingMergeTree` flywheel, 10-bin Float64 ECE & conformal `tau_fill` auto-tuner, `AggregatingMergeTree` eval leaderboard) | **1 single CTE** (`94–98 ms` Cloud WAN / `<5 ms` local, down from `441.8 ms`) · **3 live MVs** · **30d/90d GDPR TTLs** · **250k-row** benchmark harness · **15 s** circuit breaker | [§2 ClickHouse Showcase](#2-best-build-on-clickhouse-showcase) · [`clickhouse_store.py`](app/adapters/clickhouse_store.py) · [`seed_d3_clickhouse.py`](scripts/seed_d3_clickhouse.py) |
| **Aikido**<br>*(Most Secure Build)* | Shift-left + runtime AppSec & GDPR defense-in-depth: `.githooks/pre-commit` (`aikido-local-scanner`), opt-in `aikido_zen` runtime protection (`maybe_enable_aikido_zen()`), SHA-pinned GitHub Actions security CI (`ruff S`, `pip-audit`, `npm audit`), zero-PII ClickHouse telemetry gate & redacted Gemini logs, `DELETE /api/visits/{id}` right-to-erasure, Fernet-encrypted AI cache, and fail-closed EXIF/magic-byte upload validation | **0** `ruff` Bandit `S` findings · **0** f-string SQL (AST-tested) · **0** AGPL deps · locked `uv.lock` & `package-lock.json` *(pre-commit scanner and security workflow are in the repo; the final Aikido cloud report is linked in the submission)* | [§4 Aikido Hardening](#4-aikido-security--privacy-hardening) · [`security.py`](app/security.py) · [`.github/workflows/security.yml`](.github/workflows/security.yml) · [`.githooks/pre-commit`](.githooks/pre-commit) |
| **Gradium**<br>*(Best Use of Voice)* | EU-resident bidirectional real-time voice copilot (`gradium>=0.6.5` `stt_realtime` + `tts` over `WS /api/voice/live`, `POST /api/voice/transcribe`, `POST /api/voice/speak`, and `POST /api/visits/{id}/voice-note`): sub-ms NumPy 24 kHz / 80 ms PCM framing, `SemanticVadTracker` (`inactivity_prob` end-of-turn + `send_flush()`), DE/EN HVAC keyword boosting (`boost: 3`), speculative parallel Gemini+TTS execution (`asyncio.gather`), dual live sync to iOS & Backoffice SSE, and native iOS 24 kHz PCM16 recorder | **EU residency** (`eu.api.gradium.ai`, SSRF-allowlisted) · **80 ms** (`1,920`-sample) framing · **24** DE/EN HVAC keywords · **Ronja (DE) / Everly (EN)** · `<3 s` parallel turn-around | [`gradium.py`](app/clients/gradium.py) · [`voice.py`](app/voice.py) · [`LiveAudioRecorderService.swift`](ios/SiteVisit/Services/Audio/LiveAudioRecorderService.swift) · [`test_gradium.py`](tests/test_gradium.py) |

Full tool and framework list: [docs/TECH_STACK.md](docs/TECH_STACK.md).

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Best Build on ClickHouse Showcase](#2-best-build-on-clickhouse-showcase)
3. [Best Use of Google DeepMind & Gemini Showcase](#3-best-use-of-google-deepmind--gemini-showcase)
4. [Aikido Security & Privacy Hardening](#4-aikido-security--privacy-hardening)
5. [Open-Data Provenance & Licensing](#5-open-data-provenance--licensing)
6. [FastAPI Server Architecture & Route Reference](#6-fastapi-server-architecture--route-reference)
7. [Quickstart (Backend, Backoffice & Eval Harness)](#7-quickstart-backend-backoffice--eval-harness)
   - [Accounts (backoffice login)](#accounts-backoffice-login)
   - [iOS app (optional, macOS only)](#ios-app-optional-macos-only)
   - [Deploy to Cloud Run (optional)](#deploy-to-cloud-run-optional)
8. [Team & Repository Layout](#8-team--repository-layout)
9. [Known Limitations](#9-known-limitations)
10. [Image Sources](#10-image-sources)
11. [Documentation](#documentation)
12. [Agent-assisted workflow](#agent-assisted-workflow)
13. [License](#license)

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

Complete route list with minimum role: [docs/API.md](docs/API.md); machine-readable at `/docs` when `ENABLE_DOCS=1` is set (`enable_docs` in `app/main.py`).

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Liveness + active ClickHouse mode (`cloud` / `local` / `fallback_json`) & Gemini models |
| `GET` | `/api/visits` | List all visits (`VisitSummaryView[]`) for backoffice inbox |
| `POST` | `/api/visits` | Create visit from `D1Intake`, run `<5 ms` ClickHouse `D3`, persist (`Idempotency-Key` supported) |
| `POST` | `/api/visits/batch` | Batch-create up to 50 visits with `D3` compilation |
| `POST` | `/api/visits/{id}/photos` | Upload site photo / PDF (`multipart/form-data`, `defer_recompute=true` supported, magic-byte check, EXIF GPS strip) |
| `POST` | `/api/visits/{id}/photos/batch` | Upload and analyze multiple site photos in a single parallel batch request |
| `POST` | `/api/visits/{id}/live-bundle` | Ingest a combined live capture bundle (photos + transcript/observations) in one round-trip |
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

### 0. Prerequisites

| Tool | Version | Needed for |
| :--- | :--- | :--- |
| Python + [uv](https://docs.astral.sh/uv/) | Python 3.12+ (`requires-python = ">=3.12"`) | Backend, tests, eval |
| Node.js + npm | 22 LTS (CI uses 22) | Backoffice |
| Git | any recent | Cloning |
| macOS + Xcode | Xcode 16+, iOS 17+ target (optional) | iOS app |
| `gcloud` CLI | optional | Cloud Run deploy |

### 1. Backend (FastAPI + Uvicorn)
```bash
# Sync dependencies (Python 3.12+ and uv)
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

#### Mock mode (no API keys)
For judges without Gemini, Gradium or ClickHouse credentials, set these in `.env` (edit the existing lines; do not append duplicates):
```bash
sed -i.bak -e 's/^MOCK_GEMINI=.*/MOCK_GEMINI=1/' -e 's/^MOCK_GRADIUM=.*/MOCK_GRADIUM=1/' -e 's/^CLICKHOUSE_MODE=.*/CLICKHOUSE_MODE=fallback/' .env && rm .env.bak
```
`fallback` uses the JSON open-data seeds instead of ClickHouse. Be aware that mock fills are partial: they are deterministic stand-ins, not model output, so field accuracy is lower than the live numbers in [section 9](#9-known-limitations) (see the Eval results there).

### 2. Backoffice UI (React + Vite)
```bash
cd backoffice
npm install
# Point at the live FastAPI server (or omit for standalone demo mode)
VITE_API_URL=http://127.0.0.1:8000 npm run dev
```
Login: without `VITE_API_URL` (demo mode) there is no login. In live mode, either open `http://localhost:5173/#token=<API_TOKEN>` once (the fragment is kept in `sessionStorage`, never sent to a server), or create a named user with `uv run python -m app.auth_admin add planner --role planner` (see Accounts below) and sign in on the login screen.

### Accounts (backoffice login)
`API_TOKEN` keeps working as the service/admin token. Named users (roles `consultant` < `planner` < `admin`) log in with `POST /api/auth/login` and get a stateless HMAC token (`v1.<payload>.<sig>`, 12 h by default). Logout is client-side (`POST /api/auth/logout` returns 204); revoke a user by `disable` or `reset-password` (bumps the epoch), everyone by rotating `SESSION_SECRET`.
```bash
# one-time: SESSION_SECRET (>= 32 chars) in .env, then create users (prompts twice, min 12 chars)
uv run python -m app.auth_admin gen-secret
uv run python -m app.auth_admin add planner --role planner --display-name "Planner"
uv run python -m app.auth_admin list            # also: disable | enable | reset-password <user>
uv run python -m app.auth_admin export          # AUTH_USERS JSON for Secret Manager (stdout only)
```
Users live in `AUTH_USERS` (JSON, wins) or `AUTH_USERS_FILE` (default `data/auth/users.json`, gitignored, mode 0600). Without `SESSION_SECRET` login answers 503 and only `API_TOKEN` works. Login is limited to 5 failures per user and 20 per client IP in 5 minutes (in memory, single instance). The role table is `ROLE_RULES` in `app/accounts.py`.

### iOS app (optional, macOS only)
Requires macOS with Xcode 16+. All commands run from the repo root through the zero-Xcode wrapper:
```bash
./ios/cli doctor            # check Xcode, simulator runtimes, project health
./ios/cli run               # sync, build, boot the simulator, install and launch SiteVisit
./ios/cli device list       # connected physical iPhones
./ios/cli device run        # build, install and launch on a physical iPhone
./ios/cli check             # fast offline checks (sync, lint, Swift parse, CLI unit tests); works without Xcode
```
Backend settings live in the app under Settings (test panel): "Backend URL" and "API Token" (saved in the Keychain; paste your `API_TOKEN`), plus a "use mock backend" switch. The app only accepts HTTPS backend URLs (no local-network exception for plain http), so for a local backend use an HTTPS tunnel or the deployed Cloud Run URL. Without a Mac, the backoffice alone shows the full flow: start the backend with `SEED_DEMO_VISIT=1` (see `app/main.py`) and open the seeded visit `demo-lindenweg`.

### Deploy to Cloud Run (optional)
Backend and backoffice deploy to Cloud Run with [`scripts/deploy_gcp.sh`](scripts/deploy_gcp.sh). The project id and region come only from the environment and are never committed:
```bash
export GCP_PROJECT=<project-id> GCP_REGION=<region>
bash scripts/deploy_gcp.sh setup    # once: APIs, Artifact Registry, bucket, secrets
bash scripts/deploy_gcp.sh all      # backend, then backoffice
```
Details in [docs/DEPLOY.md](docs/DEPLOY.md); the GitHub Actions pipeline is described in [docs/CICD.md](docs/CICD.md).

### 3. Tests, Linting, E2E & Eval Harness
```bash
# Lint + Bandit SAST security checks
uv run ruff check .

# Full test suite (525 tests collected)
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

Measured on our own 5 fictional test visits (`eval/visits/`); small sample, not a general accuracy claim, and some visits were used to tune the extractors.

**Live run** (2026-11-29, real Gemini models, default thinking):

```bash
uv run --env-file .env python eval/eval.py
```

| Visit | Fields correct | Flags found | False critical flags | Invented answers |
| :--- | :---: | :---: | :---: | :---: |
| dark-basement | 12/13 | 1/1 | 0 | 1 |
| demo-lindenweg | 25/26 | 7/7 | 0 | 0 |
| listed-neighbour | 13/13 | 1/3 | 0 | 0 |
| missing-photos | 19/19 | 4/4 | 1 | 0 |
| new-build-clean | 13/14 | 0/0 | 0 | 0 |
| **Total** | **82/85 (96 %)** | **13/15** | **1** | **1** |

Misses in this run, unedited:
- Invented answer: `hot_water.tank_present` on dark-basement, read as "Hot water storage tank" where the expected answer is needs_human.
- Wrong: timeline "In 6-12 months" instead of "In 4-6 months", and meter type `digital_mme` instead of `smart_imsys`.
- Missed flags: the listed building and the missing heat pump spot photo (listed-neighbour).
- False critical flag: `EEG9-SOLARSPITZEN` (missing-photos).
- After the domain check we corrected two expectations on demo-lindenweg instead of the pipeline: the TA Laerm flag is right (59 dB(A) + 6 dB wall reflection at 3 m gives 44.5 dB(A) at night against the 40 dB(A) WA limit, still 42 dB(A) at 4 m), and the photo-proven Diazed screw fuses are a critical cabinet upgrade under VDE-AR-N 4100, not a medium hint. Before the correction the run counted 12/14 flags and 3 false critical flags.

Same live run with `GEMINI_THINKING_LEVEL=low` (scored before the correction): 80/85 (94 %), 12/14 flags, 4 false critical flags, 3 invented answers. That is worse, so the switch stays off.

**Offline run** (2026-11-29, mock mode `MOCK_GEMINI=1`, no Gemini):

```bash
uv run python eval/eval.py --fast
```

| Visit | Fields correct | Flags found | False critical flags | Invented answers |
| :--- | :---: | :---: | :---: | :---: |
| dark-basement | 9/13 | 0/1 | 0 | 0 |
| demo-lindenweg | 12/26 | 2/7 | 0 | 0 |
| listed-neighbour | 9/13 | 0/3 | 0 | 0 |
| missing-photos | 17/19 | 4/4 | 1 | 0 |
| new-build-clean | 5/14 | 0/0 | 0 | 0 |
| **Total** | **52/85 (61 %)** | **6/15** | **1** | **0** |

Of the 85 scored items, 17/46 expected filled/conflict items and 35/39 expected empty (missing/needs_human) items are correct. Offline mode runs no photo triage and no LLM extraction (only the offline transcript parser, rules and D3 priors), so empty items score well and filled items poorly by construction. Each visit lists its expected failures under `known_failures` in its `expected.json`; the eval prints them. Live numbers depend on the Gemini models; see the live run above.

### Limitations

- **Two visit stores.** The backoffice and the iOS audit flow use `VisitPipeline` ([`app/pipeline/orchestrator.py`](app/pipeline/orchestrator.py), routes under `/api/visits`); the iOS voice copilot tab uses the checklist registry ([`app/checklists/registry.py`](app/checklists/registry.py), routes under `/api/checklists`). They keep separate state: live voice utterances are also forwarded into `VisitPipeline` when the visit id exists there, but a registry visit does not appear in the backoffice list. Voice-note upload, Reonic export and item `PATCH` exist on both routers with separate implementations.
- **Test set is small.** 5 fictional visits in `eval/visits/` plus 3 synthetic fixtures in `fixtures/visits/` (used by `app/pipeline/eval.py`); some fixtures were used to tune the extractors.
- **Latency.** Cold cloud calls take about 6-14 s per photo and about 27 s for a 77-segment transcript (Lindenweg: 132 s end to end). Analysis runs per upload, so in the field it overlaps with capture; numbers with a warm cache are not representative.
- **Vague answers.** Relative or seasonal phrases ("before summer") are converted with the visit date and can land on the boundary between two timeline options.
- **Flags.** A deterministic transcript rule can raise a listed-building conflict against the model's value. Both are visible to the planner, nothing is cleared automatically.
- **Safety keys are photo-only.** Asbestos, meter board, fuses, cover and main fuse are never taken from speech; without a photo they stay missing on purpose.
- **Auth is one shared token** (`API_TOKEN`). Fine for a demo device, not for several users; there is no per-device rotation yet.
- **Deployment is optional and minimal.** The backend can run locally or on Cloud Run ([docs/DEPLOY.md](docs/DEPLOY.md)); CI and security workflows exist ([docs/CICD.md](docs/CICD.md), `.github/workflows/`), but there is no backup or monitoring setup.
- **Data retention.** `DELETE /api/visits/{id}` erases a pipeline visit (memory, local SQLite, VisitStore, SSE replay, and disk) and `VISIT_RETENTION_DAYS` erases old visits on startup; ClickHouse flag-vote rows (pseudonymous visit id, rule code, PLZ) and voice copilot registry visits are not erased.
- **On-device vision (optional).** Local on-device vision (Gemma 4 E2B via LiteRT-LM / Apple Vision OCR) is OFF by default in iOS Settings; backend Gemini Vision models perform primary photo analysis and checklist verification. Gemma 4 E2B runs only on a real iPhone (2.6 GB model file).

Security findings from the review are tracked in issues #45, #46, #47 and #51 (all closed).

## 10. Image Sources

- **Eval and demo visit photos** (`eval/visits/*/photos/`, `backoffice/public/demo-photos/`): illustrative images generated for this project with Google Gemini image generation. They show no real property, person or customer. EXIF/GPS is not present in the committed files.
- **Pitch assets** (`docs/pitch-assets/`, including the hero banner): created for this project, illustrative images generated with Google Gemini image generation.
- **No real customer data** is in the repository. The organiser's challenge material under `docs/knowledge-base/01 Challenge/Raw/` is theirs; check redistribution before publishing it.
- **Open data** used for priors (census, grid operators) is listed with licences in [`data_seed/PROVENANCE.md`](data_seed/PROVENANCE.md).

## Documentation

| Topic | Where |
| :--- | :--- |
| Architecture and pipeline | [Section 1](#1-architecture-overview), [Pipeline Overview](docs/knowledge-base/04%20Architecture/Pipeline%20Overview.md) |
| Fact layer and status logic | [Fact Layer](docs/knowledge-base/04%20Architecture/Fact%20Layer.md), [Status Logic](docs/knowledge-base/04%20Architecture/Status%20Logic.md), [Source Priority Rules](docs/knowledge-base/04%20Architecture/Source%20Priority%20Rules.md), [Output Format](docs/knowledge-base/04%20Architecture/Output%20Format.md) |
| iOS design | [docs/ios-hld.md](docs/ios-hld.md), [docs/specs/README.md](docs/specs/README.md) |
| API | [docs/API.md](docs/API.md) |
| Tech stack | [docs/TECH_STACK.md](docs/TECH_STACK.md) |
| Evaluation | [Section 9](#9-known-limitations), [eval/README.md](eval/README.md) |
| Security | [Section 4](#4-aikido-security--privacy-hardening), [docs/CICD.md](docs/CICD.md) |
| Decisions | [docs/DECISIONS.md](docs/DECISIONS.md) |
| Demo | [docs/DEMO.md](docs/DEMO.md) |
| Deploy | [docs/DEPLOY.md](docs/DEPLOY.md) |
| Business impact | [Business Impact](docs/knowledge-base/06%20Pitch/Business%20Impact.md) |
| Process | [docs/WORKFLOW.md](docs/WORKFLOW.md) |

Full index: [docs/README.md](docs/README.md).

## Agent-assisted workflow

`CLAUDE.md`, `AGENTS.md`, `GEMINI.md` and [docs/WORKFLOW.md](docs/WORKFLOW.md) are the team's guidelines for agent-assisted development (gates, commit rules, security checklist, demo-path discipline). They are kept in the repository deliberately so the way the project was built is transparent and reproducible.

## License

MIT, see [LICENSE](LICENSE). Open data keeps its own licences, see [data_seed/PROVENANCE.md](data_seed/PROVENANCE.md).
