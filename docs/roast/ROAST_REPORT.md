# 52-Agent Net-New Codebase Roast & Submission Readiness Audit

**Repository:** `YockerFX/site-visit-copilot` (`origin/main` @ `d176b59`) + companion `live-copilot/`  
**Cross-Checked Against:** All **38 open GitHub issues (`#1`–`#51`)**, **open PR #35** (`feat/ios-site-visit-app`), **PR #29**, and active remote branches (`origin/p-06-gradium-voice`, `origin/p-15-i25`, `origin/p-28-i32`).  
**Companion Full Catalog:** [ROAST_FULL_CATALOG.md](./ROAST_FULL_CATALOG.md) (**484 net-new findings** retained; **22 findings removed** because existing open issues or open PRs already cover them).

> [!IMPORTANT]
> **Overall Verdict:** You built a genuinely strong Python backend (`reonic_h360_offer_en.json` 8.5/10, parameterized ClickHouse CTEs, real `v1beta` `gemini-decision-1` integration, 0 `ruff` Bandit SAST findings) and a real native SwiftUI iOS app in **open PR #35** (`feat/ios-site-visit-app`, 77 Swift files + Gemma 4 E2B + Gradium STT).
>
> **Why you're not at 9.5/10 yet (Net-New Gaps NOT Covered by Existing Open Issues `#1`–`#51`):**
> 1. **Backoffice React UI is disconnected from 18/19 FastAPI routes** (broken Windows `vite.config.ts` alias, static `demoVisits.ts` + `setTimeout` pipeline theater, fake 5-visit ClickHouse eval scorecard, hijacked `slot_basement` upload, shared `draftText` edit corruption, non-Reonic JSON export).
> 2. **Core backend runtime stage-killers** (15s SSE heartbeat self-destruct + `Last-Event-ID` poisoning, permanently sticky photo-retake locks, cross-visit singleton `D2Ingestor` contamination, inverted `VDE4100-OPENDOOR` polarity, Pass 2 conflicts unable to resolve to `FILLED`, global `RLock` held across Gemini/ClickHouse calls, `ReonicStrictExport` leaking `HIDDEN`/`NEEDS_HUMAN` items, `eval --mock` CLI crash).
> 3. **ClickHouse partner-prize gaps** (`mv_regional_risk_posterior` dead at runtime, `mv_decision_calibration` frozen on 3 seed rows ignoring live adjudicator calls, `ch_bootstrap.py` skips table creation/seeding, missing double-checked circuit lock).
> 4. **German PV/HP regulatory accuracy bugs** (`Wellblech` sheet metal flagged as asbestos, bare `R290`/`propane` firing permanent critical lock, zero negation guards on VDE-AR-N 4100, §14a EnWG `"2" in str` matching Module 1 UUIDs, wrong Solarspitzengesetz threshold, TA Lärm ignoring its own margin math).
> 5. **`live-copilot/` orphaned outside the GitHub repo** with all `REONIC_GROUND_TRUTH.md §5` schema bugs still unfixed (0/20 Radio options, 18 ImageParts collapsed, 21 Title/Description/Signature items marked REQUIRED text, Checkbox flattened to boolean), startup crash on committed SQLite DB, and client DOM XSS.

---

## What Was Removed (Already Tracked in Open Issues / Open PRs)

We intentionally stripped **22 findings** already covered by existing GitHub issues or open PRs so this report stays 100% net-new:
- **Security review issues `#36`–`#51` & `#25`:** Missing `/api/*` bearer auth (`#36`, `#25`), `POST /api/checklists` template overwrite (`#37`), unbounded upload/Gemini billing (`#38`), Pillow decompression bomb (`#39`), dead Fernet cache encryption & plaintext cache files (`#40`), HEIC/PDF EXIF fail-open (`#41`), `ch_bootstrap.py` `0.0.0.0/0` ClickHouse ingress (`#42`), transcript safety keys/line forging (`#43`), D2 LLM weak quotes (`#44`), silent failed photo/transcript analysis (`#45`), `/sync` client vision trust (`#46`), world-readable/non-deleted visit data (`#47`), PII in logs (`#48`), server path/error leak (`#49`), agent script permissions (`#50`), and `#51`'s 17 low-severity bullets (including Pass 1 `include_photo_bytes`, `visit_id='.'`, global `Idempotency-Key`, `state.json` fsync, inline PDFs, `adjudicator` control chars, asbestos `"Eternit, kein Asbest"`, Gemini cache key delimiters, ignored backoffice sync toasts, order-number upload link, Google Fonts, `data/*` `.gitignore`, `core.hooksPath`, organiser PDF in repo).
- **Open PR #35 (`feat/ios-site-visit-app`) & PR #29:** Claims that the native SwiftUI iOS app (`ios/SiteVisit`) did not exist were dropped — **it is built and green in PR #35** (just unmerged onto `main`). Similarly, the Gradium realtime voice backend exists on unmerged branch `origin/p-06-gradium-voice`.
- **Release & parked scope (`#12`, `#13`–`#17`):** Missing README `Known Limitations` / pitch deck / demo recording deliverables are tracked in `#12`; real Tavily (`#13`), Vonage (`#14`), homeowner SMS (`#15`), EXIF linking (`#16`), and pre-visit homeowner upload (`#17`) are explicitly parked.

*(See the full 22-row exclusion table at the top of [ROAST_FULL_CATALOG.md](./ROAST_FULL_CATALOG.md), plus per-finding `GitHub Context / Partial Overlap` notes where a broader net-new defect partially touches an open issue.)*

---

## Baseline Empirical Checks (Read-Only on Local Checkout)
| Check | Result | Root Cause |
| :--- | :--- | :--- |
| `uv run ruff check .` | **PASS (0 findings)** | Bandit `S` rules clean. |
| `uv run pytest` | **13/16 test files pass fast; 3 files hang >15s offline** | `ClickHouseStore.__init__` eagerly connects for 5–20s when `.env` sets `CLICKHOUSE_HOST` without `CLICKHOUSE_MODE`, compounded by Windows `ProactorEventLoop` `_fallback_socketpair()` deadlock in network-restricted sandboxes. |
| `backoffice/` build | **Broken out-of-the-box on Windows** | `vite.config.ts:9` uses `new URL('./src', import.meta.url).pathname` → `/C:/...` leading slash breaks every `@/*` import on Windows. |
| `live-copilot/` boot & tests | **Boot crashes on committed DB; pytest hangs on Windows** | Committed `live-copilot/data/reonic_copilot.db` raises `OperationalError` on startup; manual `asyncio.new_event_loop()` deadlocks on Windows Python 3.13. |

---

## Tier 0: Net-New Submission-Blocking P0 Clusters

### 1. Disconnected Backoffice UI & Broken Interactive Flows
*Agents: R06, R26–R35, R47, R50*

1. **18 of 19 FastAPI routes unwired; Backoffice runs static mock state + `setTimeout` timers** — `backoffice/src/App.tsx:41-123`, `backoffice/src/lib/api.ts:5-37`
   - `App.tsx` doesn't import `useEffect`; zero calls to `GET /api/visits`, `GET /checklist-y`, `GET /events` (`EventSource` appears 0 times), `POST /photos`, `PATCH /flags/{id}`, `GET /export/reonic`, or `GET /eval`.
   - *"KI-Pipeline neu ausführen"* only runs `setTimeout(..., 450 / 1050)`.
2. **Total DTO & ID mismatch (`ChecklistYView` vs `VisitRecord`) causes 404/400 on every edit** — `app/contracts/ui_views.py:340-478`, `backoffice/src/types/visit.ts:1-216`, `backoffice/src/data/demoVisits.ts:49-331`
   - Backend serves a 4-level snake_case Reonic UUID tree (`blocks -> segments -> items -> parts`); frontend expects flat camelCase arrays (`visit.items`) with slug IDs (`demo-lindenweg`, `hot_water_supply`).
   - Missing `FieldStatus` (`not_applicable`, `hidden`), `ReviewReason` (8 values), 6 display-only item types, and `409 REVISION_CONFLICT` optimistic locking UI (`expected_item_revision`). *(Note: `#51` tracks the ignored sync failure toast at `App.tsx:302,342`, not the underlying schema/UUID incompatibility or missing 18 routes.)*
3. **Windows-breaking Vite `@` alias** — `backoffice/vite.config.ts:7-11`
   - `decodeURIComponent(new URL('./src', import.meta.url).pathname)` yields `/C:/...` on Windows. Replace with `fileURLToPath(new URL('./src', import.meta.url))`.
4. **UI Export bypasses `GET /api/visits/{id}/export/reonic` and leaks AI internals** — `backoffice/src/lib/api.ts:39-74`, `backoffice/src/App.tsx:718-730`
   - Downloads proprietary mock JSON with slug IDs and leaked `confidence`/`evidence`/`flags` instead of the backend's zero-leakage `ReonicStrictExport`.
5. **"ClickHouse `eval_runs`" Scorecard fabricates 3 non-existent test visits** — `backoffice/src/components/BackofficeModals.tsx:315-434`, `backoffice/src/data/demoVisits.ts:1409-1456`
   - Renders hardcoded static metrics for 5 visits (only 2 exist in `fixtures/visits/` and `eval/visits/`) instead of fetching live `GET /api/eval`.
6. **Broken interactive controls & Potemkin UI** — `PhotoSlotsCard.tsx:65-164`, `ChecklistCard.tsx:109-365`, `StatusAndFlagsCard.tsx:362-370`, `BackofficeModals.tsx:291-300`, `CopilotBar.tsx:36-58`
   - Clicking *"Manuell hochladen"* on any missing slot hardcodes `slotId: 'slot_basement'`, never calls `POST /photos`, never updates checklist items, and falsely claims EXIF/GPS stripping.
   - Global edit mode binds every Freetext field to one shared `draftText` state (`ChecklistCard.tsx:109-110, 320-335`); `Checkbox` items cannot be edited at all.
   - Flag resolve toggles never call `PATCH /api/visits/{id}/flags/{flag_id}` (ClickHouse flywheel disconnected); follow-up SMS modal pretends to dispatch SMS/Push with zero network calls; `CopilotBar` hallucinates Visit-1 asbestos/HAK text on clean Visit-3.

---

### 2. Core Pipeline Stage-Killers (Not Covered by Open Issues)
*Agents: R02, R04, R05, R10–R16, R18, R20, R22, R46, R51, R52*

1. **SSE stream self-destructs after 15 seconds & poisons `Last-Event-ID` replay** — `app/api/routes.py:493-530`, `app/adapters/stub_ui_sse.py:133-218`
   - `await asyncio.wait_for(subscription.__anext__(), timeout=heartbeat_seconds)` cancels the async generator on the first 15s idle heartbeat, closing the subscription permanently.
   - Emitting `id: hb-1` clobbers the browser's `Last-Event-ID` (`int("hb-1")` raises `ValueError` in replay). Heartbeats must be SSE comments (`: keepalive

`) and timeout must wrap `queue.get()`, not `__anext__()`.
2. **Photo retakes NEVER clear `DOOR_CLOSED`, `RETAKE_RECOMMENDED`, or failed photo quality checks** — `app/pipeline/d2_ingest.py:871-1043`, `app/pipeline/rules_dag.py:822-893`, `app/pipeline/projector.py:914-974`, `app/pipeline/orchestrator.py:1206-1225`
   - Retaken clear open-door shots are appended without superseding prior closed-door/blurry observations, permanently trapping the visit in safety-locked retake errors (directly breaking `CONTEXT.md` Goal 4).
3. **Shared singleton `D2Ingestor` cross-contaminates visits** — `app/pipeline/orchestrator.py:434`, `app/pipeline/d2_ingest.py:714-720`
   - One `D2Ingestor` instance is shared across all visits; running an old-house visit before a clean modern visit permanently poisons the clean visit's photo quality checkboxes and idempotency state.
4. **`VDE4100-OPENDOOR` `noul` polarity is INVERTED** — `app/pipeline/d3_engine.py:423-443`, `scripts/seed_d3_clickhouse.py:227-254`, `app/pipeline/adjudicator.py:938-959`
   - Criterion asks whether the cabinet door is **open & interior clearly visible** (`TRUE` = safe), yet `adjudicator.py` triggers `ReviewReason.DOOR_CLOSED` when `noul >= 0.85` — flagging valid open cabinets and ignoring closed doors!
5. **`Decision1Adjudicator` Pass 2 can never resolve conflicts to `FILLED` & has zero API fallback** — `app/pipeline/adjudicator.py:534-959, 1227-1311`
   - Pass 2 `mc_` conflict overrides never clear `ReviewReason.CONFLICT`, so resolved conflicts remain stuck in `NEEDS_HUMAN`.
   - Zero `try/except` around `decide()`/`decide_async()`: any transient Gemini 429/503 returns HTTP 500 under the global lock and leaves half-mutated in-memory state with poisoned idempotency maps (`orchestrator.py:1141-1255`).
6. **Global `VisitPipeline._lock` held across network I/O + eager ClickHouse connect on import** — `app/pipeline/orchestrator.py:438-1355`, `app/adapters/clickhouse_store.py:1402-1492`, `app/main.py:53`
   - Holding process-global `self._lock` during synchronous `decide()` retries freezes every route (even `/api/health`) for minutes.
   - `ClickHouseStore.__init__` eagerly blocks 5–20s when `.env` omits `CLICKHOUSE_MODE`, and `app/main.py:53` calls `create_app()` at import time.
7. **`ReonicStrictExport` leaks `HIDDEN` and unverified `NEEDS_HUMAN` items** — `app/pipeline/projector.py:1871-1961`
   - Never gates Radio/Freetext/Checkbox/Image export on `iv.visible` (`FieldStatus.HIDDEN`) or `iv.status == FieldStatus.FILLED`, violating `checklist.types.ts:60-62` and zero-hallucination guarantees.
8. **Fact fusion, streaming diarization & 24k-char transcript truncation bugs** — `app/pipeline/facts.py:641-823`, `app/pipeline/d2_ingest.py:502-2051`, `app/contracts/d2_ingest.py:107-130`
   - `_collapse_same_source_updates` lets later hedged remarks overwrite verified earlier facts; blurry/empty `vision_observation` beats verified `consultant` facts.
   - `_augment_with_llm` hard-slices transcripts at `[:24000]`, amputating the last 15–20% of ALL 3 real Reonic transcripts (where DOBs and final timelines occur).
   - Stateless per-chunk diarization loses 5/25 facts when streamed; `transcript-3` drops `"Instantaneous water heater"` and fills wrong passage height (`198 cm` instead of `185 cm` beam).
   - Untagged `D2EventEnvelope` union silently drops mismatched `event_kind`/`payload` pairs with HTTP `200 OK`.
9. **Parallel "Babel Tower" Legacy AI Layer (`ai_layer_bridge.py`, `validate.py`, `transcript.py`, `app/models.py`)** — `app/pipeline/validate.py:123-138`, `app/pipeline/transcript.py:126-158`, `app/pipeline/ai_layer_bridge.py:59-633`
   - `validate.py:133-138` silently drops **all** observations if an unguided photo classifies as `"other"`.
   - `transcript.py` local window indexing desyncs from global `segment_index`; `ai_layer_bridge.py:385-399` discards 13 Gemini-extracted keys (`UNMAPPED_KEYS`), orphans `"house_front"` photos, and desyncs `retake_recommended` from `door_closed_detected`.

---

### 3. ClickHouse & Eval Harness Credibility Gaps
*Agents: R08, R17, R19, R20, R23, R24, R49*

1. **`mv_regional_risk_posterior` is dead code at runtime and drops vote flips** — `app/adapters/clickhouse_store.py:240-269`, `scripts/seed_d3_clickhouse.py:1960-1983`
   - Zero queries SELECT from `regional_risk_posterior` (runtime scans `visit_events` via `argMax`), and the MV's `WHERE` clause ignores `flag_confirmation_override`.
2. **`mv_decision_calibration` ignores live adjudicator traffic; cost-saved frozen on 3 seed rows** — `app/adapters/clickhouse_store.py:2164-2235`, `app/pipeline/adjudicator.py:465-482`
   - Live adjudicator omits `is_correct` so `decision_outcomes` is never populated; `eval.py` hardcodes `cost_usd=0.0`; `Float32` drift mis-bins `0.7` and `0.9`.
3. **ClickHouse bootstrap, circuit-breaker lock & event-loop blocking** — `scripts/ch_bootstrap.py:274-389`, `app/adapters/clickhouse_store.py:1551-1931`, `app/pipeline/adjudicator.py:835-840`, `scripts/seed_d3_clickhouse.py:1606-1664`
   - `ch_bootstrap.py` never creates tables or seeds data (first query trips fallback).
   - Missing double-checked locking after `_query_lock` causes N × 20s cascading stalls when the circuit trips; `adjudicate_async` runs synchronous ClickHouse HTTP POSTs in a loop directly on FastAPI's event loop.
   - `download_zensus_1km` skips 100% of new cells when run alone and hardcodes uniform heating shares (`share_gas: 0.48`).
4. **Eval Harness CLI crash, clean-clone mock crash & 0-photo overfitting** — `app/pipeline/eval.py:338-1296`, `app/clients/gemini.py:871-876`, `README.md:180`
   - `uv run python -m app.pipeline.eval --mock` from README Quickstart **crashes immediately** (`unrecognized arguments: --mock`) and always exits `0`.
   - `MOCK_GEMINI=1` on a clean git clone crashes with `RuntimeError` in `generate_json()` because `cache/` is gitignored.
   - Headline `96.7%` benchmark runs **0 real photos / 0 vision models** (injects pre-canned `vision_observations.json` over 2 fixtures with 28 cherry-picked assertions) and computes ECE over hardcoded constants instead of real `gemini-decision-1` probabilities.

---

### 4. German PV / Heat-Pump Regulatory Landmines
*Agents: R13, R48*

1. **`Wellblech` (corrugated sheet metal!) triggers critical TRGS 519 asbestos stop-work** (`rules_dag.py:123-127`), and `Berliner Welle` is misclassified as flat slate (`seed_d3_clickhouse.py:153-154`).
2. **DIN EN 378 R290 fires permanent critical lock on ANY benign mention of `"R290"`, `"propane"`, or `"DIN 378"`** (`rules_dag.py:158-168, 1235-1299`).
3. **Zero negation guards on VDE-AR-N 4100 regexes** — `"No screw fuses"`, `"TN-S, not TN-C"`, and `f"{key}={False}"` fire critical alarms on modern houses (`rules_dag.py:128-157, 832-902`).
4. **High-visibility P1 regulatory inaccuracies:**
   - **§14a EnWG `"2" in str` bug** matches Reonic's Module 1 UUIDs as Module 2 (`rules_dag.py:1073-1075`).
   - **Solarspitzengesetz (§9 EEG 2025)** cites `>= 7 kWp` instead of actual `> 2 kWp` (`seed_d3_clickhouse.py:403-417`).
   - **Rule NA-5** marks HAK photo N/A on HP + Wallbox visits without PV (`rules_dag.py:670-677`).
   - **TA Lärm** ignores its own `compute_ta_laerm_margin()` result & `WR 35 dB(A)` limit and overwrites exact `3.6 m` with `3.0 m` midpoint (`rules_dag.py:1149-1218`).
   - **9 major German cities** mapped to wrong VNB grid operators with fabricated MaStR IDs (`seed_d3_clickhouse.py:1262-1420`).

---

### 5. Orphaned `live-copilot/` Field App (Outside Repo & Broken on Real Reonic Checklists)
*Agents: R36–R42, R47, R50*

1. **Outside `YockerFX/site-visit-copilot` git repo & unwired** — `live-copilot/` has 0 files on GitHub; export is copy-to-clipboard (`app.js:352`); `live-copilot` photo bundles omit `image_base64` (causing 100% 404 on `GET /photos/{id}`); `DEFAULT_REONIC_SCHEMA` slug IDs mismatch `LiveCopilotBridge`. *(Note: if PR #35's native SwiftUI iOS app is your primary mobile client for the demo, clarify `live-copilot/`'s role in README or merge/archive it cleanly.)*
2. **All 4 `REONIC_GROUND_TRUTH.md §5` bugs still unfixed in `schema_prompt.py:188-270`:** 0/20 Radio options extracted, 18 `Image.parts[]` collapsed to 16 parent UUIDs, 21 Title/Description/Signature items marked REQUIRED fillable text, Checkbox flattened to single boolean.
3. **Startup crash, XSS & mobile HTTPS:** Default boot crashes (`OperationalError`) on pre-committed `reonic_copilot.db`; `app.js:105-162` has stored/DOM XSS via `innerHTML`; missing HTTPS/`isSecureContext` guard breaks mobile `getUserMedia` over LAN; `session.py:172` leaks handles on crash; `openai_backend.py` drops all tools.

---

### 6. Documentation & Local Workspace Hygiene
*Agents: R03, R08, R25, R49, R50*

1. **Local plaintext secrets outside gitignore:** While git history is clean (verified in `#51`), workspace-root `local.env` and `site-visit-copilot/.env` hold live Gemini and ClickHouse Control Plane admin credentials — rotate exposed keys and remove admin keys from runtime `.env`.
2. **Broken/contradictory docs & scripts:** `dependabot.yml:7` uses unsupported `package-ecosystem: "uv"`; `docs/API.md` documents dead `app/models.py` instead of the real FastAPI routes; `CLAUDE.md:46` cites nonexistent `eval/eval.py`; `scripts/agy-issue.sh` defaults to `gemini-4-hydrogen-high`; `README.md` omits `ALLOWED_ORIGINS` entry for Vite's `127.0.0.1:5173`, crashes on `eval --mock`, and needs PR #35 (iOS) / `p-06-gradium-voice` merged or accurately documented.

---

## Net-New Finding Counts by Wave (Full Details in [ROAST_FULL_CATALOG.md](./ROAST_FULL_CATALOG.md))

| Wave | Scope | Net-New P0 | Net-New P1 | Net-New P2 | Net-New P3 | Removed (Tracked/PR) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **W1 (R01–R08)** | Core, API, Contracts, Security & Hygiene | 11 | 22 | 26 | 5 | 10 |
| **W2 (R09–R18)** | 9-Stage Pipeline, Eval & Gemini Client | 18 | 51 | 24 | 1 | 2 |
| **W3 (R19–R25)** | ClickHouse, VisitStore, Bridges & Scripts | 9 | 28 | 26 | 3 | 2 |
| **W4 (R26–R35)** | Backoffice React/Vite/TS Frontend | 14 | 37 | 36 | 9 | 3 |
| **W5 (R36–R42)** | `live-copilot` Field App & Mobile Client | 12 | 31 | 19 | 2 | 0 |
| **W6 (R43–R50)** | Tests, Real Transcripts, Seams, Domain & Judge | 15 | 33 | 21 | 4 | 5 |
| **W7 (R51–R52)** | Parallel Legacy AI Layer & Offline Hang | 3 | 13 | 10 | 1 | 0 |
| **Total** | **52 Read-Only Agents** | **82** | **215** | **162** | **25** | **22** |

---

## Recommended Fix Order (Net-New + Existing PRs)

1. **Merge & Align What Already Exists (30 min):** Review/merge **PR #35** (`feat/ios-site-visit-app`) and reconcile `origin/p-06-gradium-voice` + local uncommitted edits so `main` actually contains the demo stack; fix `dependabot.yml` (`"pip"`), `README.md` (`eval --mock` + `ALLOWED_ORIGINS` `127.0.0.1:5173`), and rotate local keys.
2. **Wire Backoffice to Live Backend + Fix Windows Vite (90 min):** Fix `vite.config.ts:9` (`fileURLToPath`), connect `api.ts`/`App.tsx` to `GET /visits`, `GET /checklist-y`, `POST /photos` (real slot ID), `PATCH /items/{id}` (Reonic UUID + `item_revision`), `PATCH /flags/{id}`, `GET /export/reonic`, `GET /eval`, and `EventSource /events`; fix shared `draftText` & Checkbox editing in `ChecklistCard.tsx`.
3. **Patch Top 6 Backend Stage-Killers (90 min):** (a) Fix 15s SSE heartbeat cancellation + `: keepalive`, (b) supersede retaken photos to clear `DOOR_CLOSED`/`RETAKE_RECOMMENDED`, (c) scope `D2Ingestor` per visit, (d) invert `VDE4100-OPENDOOR` polarity + add `try/except` fallback + clear `ReviewReason.CONFLICT` on Pass 2 resolution, (e) filter `HIDDEN`/`NEEDS_HUMAN` out of `ReonicStrictExport`, (f) release `self._lock` around Gemini/ClickHouse calls & stop eager ClickHouse connect on import.
4. **Fix ClickHouse MVs & German Domain Bugs (45 min):** Query/fix `mv_regional_risk_posterior`, route live adjudicator cost into `mv_decision_calibration`, add table seeding to `ch_bootstrap.py`, and fix `Wellblech`, bare `R290`, VDE negation guards, §14a `"2" in str` UUID match, and TA Lärm margin check.
5. **Eval Honesty & `live-copilot` Cleanup (45 min):** Add `--mock` to `eval.py`, wire real photos through `store_photo()` in `run_fixture_case()`, and either fix `live-copilot/reonic_copilot/schema_prompt.py` + vendor it in or explicitly position PR #35's iOS app as the sole field client.
