# Decisions & HACKs

One line per decision. HACKs with file.

- 2026-11-28 Stack Python/FastAPI + single static HTML page: google-genai + Pydantic schemas, no frontend build.
- 2026-11-28 No OpenCV: photo quality (blur, reflection, finger, dark) comes from Gemini's triage call. Retrofit Laplacian check only if Gemini misses blur in eval.
- 2026-11-28 Model: Gemini at the core (Side Challenge "Best use of Gemini" requires Gemini in the live path).
- 2026-11-28 Storage: JSON on disk for the demo path, ClickHouse for evidence + eval runs. No additional SQLite.
- 2026-11-28 Side Challenges: Gemini, Aikido, Gradium (voice copilot), Vonage (2FA); include ClickHouse, park Tavily.
- 2026-11-28 Grounding: answer without an existing fact ID is set to `missing` in code, not left to the model.
- 2026-11-28 Repo goes public (Gemini condition): Reonic data under `data/reonic/` gitignored, hackathon-only.

- 2026-11-28 Photo and voice/transcript are linked by topic (every fact carries item_ids), not by timestamp: Reonic data has no link, AI images likely have no EXIF.

## HACKs

(none yet)
- 2026-11-28 Pivot: native iOS app (SwiftUI, dev build on own iPhone, free Apple ID) for the consultant + web backoffice for the planner. Expo dropped: Expo Go audio/tunnel limits; Xcode needed for any dev build anyway.
- 2026-11-28 Backoffice: React + Vite + TypeScript + Tailwind + shadcn/ui (agents are fast with it; lockfile for Aikido).
- 2026-11-28 Plans live in GitHub Issues (label `plan`, status via labels), not in files.
- 2026-11-28 Repo language English (code, docs, commits, issues). Team chat German.
- 2026-11-28 Side challenges: Gemini, ClickHouse, Aikido, Gradium in; Tavily and Vonage parked.
- 2026-11-28 Research (Gemini-generated, unverified) lives outside the repo in ~/Downloads/research/out; verify model names/SDK versions against the real API before building.
- 2026-11-28 Security baseline (Issue #11 / Aikido): repo-tracked `.githooks/pre-commit` with `aikido-local-scanner`, ruff Bandit (`S`) rules in `pyproject.toml`, `app/security.py` (CORS/headers/safe upload paths), and GitHub Actions security gate.
- 2026-11-28 Security hardening (Issue #11): skip CSP on `/docs` and `/redoc`, set `allow_credentials=False` (keeping wildcard rejection), SHA-pin CI actions and `pip-audit==2.10.1`, add weekly Dependabot, and add `SECURITY` rule to `scripts/agy-issue.sh`.
- 2026-11-28 Aikido findings: agent scripts validate issue/PR numbers, accept only team-authored issues (prompt-injection guard), no .env copies into worktrees, GCP project from .env; curl|bash installer removed; Gemini cache Fernet-encrypted (key derived from GEMINI_API_KEY, 0600) and logs carry no prompt text. Accepted risk: `--dangerously-skip-permissions` for local headless agents (no CI, team-only issues, worktree-scoped). Not applicable: GitHub IP allow list (needs Enterprise Cloud).
- 2026-11-28 AI layer bridge (`app/pipeline/ai_layer_bridge.py`, env `FACT_SOURCE=ai_layer|native`, default ai_layer): verified photo validation (`validate.py`) and quote-grounded transcript extraction (`transcript.py`) feed FactCandidates (ids prefixed `ai:`, with optional `bbox`), Reonic ImagePart slot routing, Laplacian sharpness, and `VisionObservationPayload` into the unified `VisitPipeline` (`CanonicalFactStore` -> `DeterministicRulesEngine` -> `Decision1Adjudicator` -> `ChecklistProjector`).
- 2026-11-28 With ai_layer the D2 deterministic transcript rules still run (DOB, meter numbers, self-corrections that our catalog lacks) but the D2 LLM augmentation is switched off, because our extraction replaces it and would duplicate it; `native` restores the old behaviour. Model calls run outside the pipeline lock, skip cleanly when `MOCK_GEMINI=1` (unless test-injected) or `defer_recompute=True`, and any error in our step is logged by type so the request continues (`# noqa: BLE001` on those two handlers).
- 2026-11-28 Single validation/confidence/export authority: removed unused duplicate AI-layer fill/crosscheck/gaps/reonic/rules modules from `app/` so `VisitPipeline` + ClickHouse D3 + `gemini-decision-1` remain the sole decision and export engine.
- 2026-11-28 gemini-decision-1 is callable with our key via the v1beta Decisions API (live decide() call: 1.8 s, calibrated noul answer) although models.list() does not list it.
- 2026-11-28 Photo evidence bbox ([ymin, xmin, ymax, xmax], 0-1000) is carried from validate_photo through ai_layer_bridge into FactCandidate.bbox and ProvenanceBadge.bbox (optional, default None); backoffice still has to draw it.
- 2026-11-28 A/B through VisitPipeline with real Gemini + decision-1 (eval/ab_fact_source.py, our 2 visits, 25 scored facts): FACT_SOURCE=ai_layer 23/25 correct vs native 9/25, 0 hallucinations each, Lindenweg flags 4/6 vs 1/6; ai_layer is ~3x slower per visit (99 s vs 32 s for 9 photos). Keep ai_layer as default.
- 2026-11-28 ClickHouse privacy & query rule (Issue #25 / #9): store only pseudonymous `visit_id`s in ClickHouse (no homeowner names, addresses, phones, emails, or raw PII); parameterized `clickhouse-connect` queries (`{param:Type}`) only, never string interpolation.
- 2026-11-28 Upload & API auth hardening (Issue #25): `app/uploads.py` validates magic bytes + `MAX_UPLOAD_MB` (default 15), strips EXIF/GPS and re-encodes images (incl. HEIC via `pillow-heif`) to JPEG, and provides `erase_visit_data`; `app/auth.py` enforces `hmac.compare_digest` Bearer `API_TOKEN` on `/api/*`.
- 2026-11-29 Unified Gradium real-time Voice Copilot (`app/clients/gradium.py`, `app/voice.py`), modular checklist registry (`app/checklists/`), and the merged native SwiftUI iOS app (`ios/`, combining PR #35 on-device Gemma 4 E2B + offline queue + Gradium STT with the live Voice AI tab and Keychain bearer auth) onto the single `VisitPipeline` on `main`. Added `MODEL_FAST` fallback on preview vision 504s and asbestos roof routing to the non-coverable roof slot (`c917b002-...`).
- 2026-11-29 Eval gate (#56): "existing system" and "neighbouring building" mapping fixed in `checklist_compiler.py` (removes the hallucinated PV size, restores the TA Laerm flag on its item). Case 02 threshold was briefly 0.85; restored to 0.90 in #64 after the real causes were fixed.
- 2026-11-29 Aikido pre-commit false positives (#55): `app/mappings/reonic_h360_offer_en.json` excluded from the secrets scan (generated mapping; `canonical_key` values such as `sig.hp_indoor_1` trip the generic-key entropy rule). Code hits fixed instead of suppressed.
- 2026-11-29 iOS gate (#57): LiteRT-LM needs git-lfs and ships arm64 only, so the simulator gate builds with `ARCHS=arm64`. Every build Mac needs `git lfs install`.
- 2026-11-29 ClickHouse adapter loads only `CLICKHOUSE_*` keys from `.env` (it re-imported every key, e.g. resurrecting a removed `API_TOKEN`).
- 2026-11-29 Backoffice live mode (#60, #61): live checklist-y adapter from the unified branch brought to main; token via one-time `#token=<API_TOKEN>` URL fragment -> sessionStorage (never bundled); conflict resolve uses the awaited patch path with Checkbox `part_id`+`checked`; late HAK photo is a real upload in live mode. HACKs: standalone mode still simulates the HAK photo and animates pipeline steps locally (`backoffice/src/App.tsx`).
- 2026-11-29 Eval (#64): mock `decide()` is seeded on the question only (not the whole decision input), so unrelated changes no longer reroll offline answers. Real case-02 misses fixed: "tile type" mapping and the negation "no meter change is needed" (was extracted as Yes). New untuned fixture `03_paraphrased_gaps` documents the honest offline number (29 % filled, 0 hallucinations, 0 false flags). `/api/eval` without ClickHouse is labelled "Backend Seed-Daten" in the backoffice. Eval gate command in CLAUDE.md corrected.
- 2026-11-29 iOS (#63): sanitized JPEG bytes are uploaded to `POST /api/visits/{id}/photos` (slot id as `hint_part_id`, photo id as idempotency key) before `/sync`; EXIF strip fails closed; missing token shows an error. Not changed: the Copilot tab keeps its own `/api/checklists` visit store (id `lindenweg-7`), and the app defaults to mock backend + localhost. Before the demo: Settings -> Mock off, URL `http://<Mac IP>:8000`, paste token, Test.
- 2026-11-29: Backend seeds fictional demo visit `demo-lindenweg` on startup when `SEED_DEMO_VISIT=1`; iOS copilot uses the same id (was `lindenweg-7`).
