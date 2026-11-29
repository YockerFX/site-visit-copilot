# Site Visit Copilot — Team Decision Board

Big Berlin Hack 2026 · Reonic Track · Deadline Sun 14:00 (2 min live demo: Lindenweg 7) · **includes PRD (PR #19) by @8dorik**

**Team owners:** `@YockerFX`, `@Matteomio16`, `@r00tnomade`, `@8dorik`, `AI agent (agy)`
**Interactive board:** [docs/research/decision-board.html](../research/decision-board.html)

## How to use

1. **Edit directly on GitHub** (click the pencil icon on `docs/archive/BOARD.md`) **or comment your picks on the coordination issue**.
2. For **Decisions**, check `[x]` on the chosen option, set `Owner: @handle`, and fill `Decision: ...` once locked.
3. For **Conflicts**, fill the `Pick` column (`PRD`, `Other docs`, `Team KB`, `Our docs`, or `Hybrid`).
4. For **Scope**, fill `Owner` (`@handle` or `AI agent (agy)`) and adjust `Wave` or move rows between `Must` / `Should` / `Cut` / `Proposed`.
5. **Claude syncs owners to GitHub issue assignees** and records locked choices in [docs/DECISIONS.md](../DECISIONS.md).

---

## 1. Decisions (10)

### D1 · #6 — Which mobile client powers Uwe's on-site Capture List, offline queue, and 'Before You Leave' check?

- **Why it matters:** If Xcode signing or Expo stalls on Sunday, Uwe has no live phone capture for the demo.
- **Sources:** `out/pr19-PRD.md` §1, §5; `docs/research/11-prd-delta.md` §2, §4; `docs/archive/RESEARCH_HANDOFF.md` §7.3

- [ ] **AI Vision Duo zero-install PWA (instant iPhone Safari, zero Xcode/signing risk) (Recommended)**
- [ ] Native SwiftUI iOS app (per PRD §1/§5 & CLAUDE.md — best camera/torch/offline UX if signing works)
- [ ] Hybrid SwiftUI shell + WebView for fast iteration

Owner: _
Decision: _

### D2 · Demo — Which demo length and deliverable set do we lock for Sunday's jury presentation?

- **Why it matters:** Locks one stage run-of-show while satisfying both Reonic live-demo rules and submission deck/video requirements.
- **Sources:** `docs/DEMO.md`; `out/pr19-PRD.md` §4 Stage 7; `out/10-synthesis.md` §2; `Demo Script.md`

- [ ] **2-min live Lindenweg 7 + 5-visit eval scoreboard + pitch deck & backup video (Recommended)**
- [ ] 2-min live Lindenweg 7 only, zero slides (strict DEMO.md)
- [ ] 5-min Demo Script.md walkthrough with a 2nd Reonic template

Owner: _
Decision: _

### D3 · Data — Where do we source the Reonic bundle (`schema.json`, ~40 photos, transcripts) so P-12 Capture List and #4 fill can start?

- **Why it matters:** Dynamic Capture List (P-12), show/hide fill (#4), and test fixtures (#10) all depend on real `schema.json` item IDs.
- **Sources:** `out/pr19-PRD.md` §4 Stage 2, §6; `out/pr19-research-product-design.md` §1; `out/10-synthesis.md` §3

- [ ] **Drop official Reonic bundle into gitignored `data/reonic/` before #1 starts (Recommended)**
- [ ] Pin local path or download URL in `docs/DECISIONS.md` for all agents
- [ ] Unblock #1/#4/P-12 with synthetic mock `schema.json` matching ~75 fields / 18 slots

Owner: _
Decision: _

### D4 · Owners — How do we split #1–#12 (and proposed P-12–P-14) across `@YockerFX`, `@Matteomio16`, `@r00tnomade`, and `@8dorik`?

- **Why it matters:** Clean file-ownership boundaries let up to 4 parallel AI agents build without merge conflicts.
- **Sources:** `docs/research/11-prd-delta.md` §4 #4; `CLAUDE.md` §9; `docs/WORKFLOW.md` §5.4

- [ ] **@YockerFX: #1–#5 + P-12 (Backend/Pipeline); @Matteomio16: #6 + P-14 + #7 (Mobile/Voice); @r00tnomade: #8 + P-13 + #9 (Backoffice/ClickHouse); @8dorik: #10–#12 (Eval/Aikido/Pitch) (Recommended)**
- [ ] Pair Backend (#1–#5) between two owners and split Mobile (#6) vs. Backoffice (#8)
- [ ] Keep #1–#8 split by surface and rotate #9 ClickHouse + #11 Aikido to Backend owner

Owner: _
Decision: _

### D5 · P-13 — How much of the PRD's House Record and 5-Minute House Brief (P-13) do we ship in the hackathon MVP?

- **Why it matters:** Delivers the PRD's signature "new technician understands the house in <5 min" story without overloading W2/W3.
- **Sources:** `out/pr19-PRD.md` §4 Stage 1, Stage 7, §5; `out/pr19-research-product-design.md` §4, §5

- [ ] **Lightweight House Snapshot + 1-screen 5-Min Brief card + curated best shots & timeline (Recommended)**
- [ ] Full multi-visit House Passport with cross-visit diffs and voice Q&A
- [ ] Defer House Record & 5-Minute Brief post-core (single-visit view only)

Owner: _
Decision: _

### D6 · Sync — How do we reconcile the PRD's strictly async office review with `DEMO.md`'s live phone-to-backoffice update on stage?

- **Why it matters:** Technicians must never wait on an office planner in real life, yet live SSE makes the 2-min stage demo work.
- **Sources:** `out/pr19-PRD.md` §3, §4 Stage 4–6; `out/pr19-research-product-design.md` §2; `docs/DEMO.md`

- [ ] **Pitch Layer 1/Layer 2 async split, while keeping live SSE phone+backoffice updates for the 2-min demo (Recommended)**
- [ ] Purely async handoff (phone submits only at end; no live backoffice updates during capture)
- [ ] Live office planner acts as a blocking gate before Uwe can leave the house

Owner: _
Decision: _

### D7 · #7 — How should Gradium PTT voice notes/TTS (#7) and Gemini Live video mode (`live-copilot/`) coexist?

- **Why it matters:** Dual active audio pipelines cause mic conflicts and echo, while decoupled Gradium PTT preserves the voice prize path.
- **Sources:** `out/pr19-PRD.md` §4 Stage 3, Stage 5; `docs/research/11-prd-delta.md` §4 #7; `docs/archive/RESEARCH_HANDOFF.md` §7.2

- [ ] **Gradium EU PTT (#7) for field notes, "Cannot Capture" reasons & TTS + optional Gemini Live video mode (never both mic streams active) (Recommended)**
- [ ] Gradium EU PTT + TTS only (skip Gemini Live video stream)
- [ ] Gemini Live audio/video only (drops Gradium voice side-challenge)

Owner: _
Decision: _

### D8 · Extras — Which `RESEARCH_HANDOFF.md` extras belong in MVP vs. post-core after the PRD's blind visual-first & DE rules?

- **Why it matters:** Core pipeline accuracy, clickable evidence, and DE risk recall beat half-finished visual extras in 20 hours.
- **Sources:** `out/pr19-PRD.md` §4 Stage 4, §5; `out/pr19-research-product-design.md` §3, §5; `docs/archive/RESEARCH_HANDOFF.md` §4.3, §6.2

- [ ] **Ship #1–#12 + PRD blind visual-first, speaker-split, & DE rule pack first; defer Spatial Twin, Zensus/TABULA, EgoBlur (Recommended)**
- [ ] Include Spatial Twin (`@xyflow/react` + `react-konva`) in #8 Backoffice
- [ ] Include 5-loop ClickHouse Zensus/TABULA/HNSW priors in #9

Owner: _
Decision: _

### D9 · Parking — Do we keep #13–#17 (Tavily, Vonage, Homeowner SMS link, EXIF linking, pre-visit) parked while focusing on core challenges?

- **Why it matters:** Protects Sunday's demo path from side-track overruns while keeping clean Phase 2 pitch hooks.
- **Sources:** `out/pr19-PRD.md` §4 Stage 6, §5; `out/pr19-research-product-design.md` §2, §3; `docs/DECISIONS.md`

- [ ] **Keep Gemini, ClickHouse, Aikido, Gradium core; keep #13–#17 parked until freeze-2h (Recommended)**
- [ ] Promote #15 (Homeowner SMS/QR photo request from PRD Stage 6) to Should
- [ ] Promote #13 (Tavily live grid/asbestos citations from Tier 3 rules) post-core

Owner: _
Decision: _

### D10 · Models — Which Gemini model IDs should `app/config.py` lock, and should #11 add `aikido_zen` runtime protection?

- **Why it matters:** Unverified model strings cause 404/503 crashes mid-demo, and Aikido rewards both static scans and runtime hygiene.
- **Sources:** `docs/research/11-prd-delta.md` §4 #10; `docs/archive/RESEARCH_HANDOFF.md`; `docs/DEMO.md`

- [ ] **Verify `gemini-4-neon` / `3.8-flash` & `gemini-3.1-flash-live-preview` via `scripts/gemini_check.py` and add `aikido_zen.protect()` (Recommended)**
- [ ] Static Aikido scan + pre-commit hook only (skip `aikido_zen` runtime)
- [ ] Lock `gemini-3.8-flash` everywhere without live model probing

Owner: _
Decision: _

---

## 2. Conflicts (PRD vs. Existing Docs & Team KB)

| # | Topic | Side A (PRD / Team KB) | Side B (Other docs / Our docs) | Suggested Resolution | Pick |
|---|---|---|---|---|---|
| 1 | **Mobile client** | **PRD:** Native iOS SwiftUI + offline queue + PTT (`out/pr19-PRD.md` §1, §5). | **Other docs:** `CLAUDE.md`/`DEMO.md` match SwiftUI; `RESEARCH_HANDOFF.md` §7.3 & `10-synthesis.md` §1 favor `AI Vision Duo` PWA (zero Xcode risk). | Pick one primary client in Decision D1 (`AI Vision Duo` PWA or SwiftUI); keep Gradium PTT decoupled from Gemini Live. | |
| 2 | **Pipeline steps** | **PRD:** 5 steps: quality/sort -> visual facts -> voice facts -> fill -> cross-check (`out/pr19-PRD.md` §4 Stage 4). | **Other docs:** `DEMO.md`/`docs/API.md`/`#2`–`#5`: 4 steps (`triage -> facts -> fill -> crosscheck`); `RESEARCH_HANDOFF.md` adds NLI/EVPI/6-pass compiler. | Keep 4-step `docs/API.md` progress keys externally; enforce PRD's blind visual-first vs. speaker-split transcript internally in `#2`/`#3`. | |
| 3 | **Live vs. async flow** | **PRD:** Strictly async office; homeowner photo request is Phase 2 (`out/pr19-PRD.md` §3, §5). | **Other docs:** `DEMO.md` shows live simultaneous iPhone + backoffice sync; `Demo Script.md` & `RESEARCH_HANDOFF.md` §5.3 include Vonage SMS upload. | Keep PRD async story in pitch, but retain live SSE updates in `DEMO.md` so phone + backoffice update live on stage. | |
| 4 | **5-Min Brief & addons** | **PRD:** `5-Minute House Brief` + `House Record` + `Cannot Capture` in MVP (`out/pr19-PRD.md` §5). | **Other docs:** `CLAUDE.md`/`#1`–`#12` omit 5-Min Brief; `RESEARCH_HANDOFF.md` adds ClickHouse 5-loop priors, Spatial Twin, `EgoBlur`/`Presidio`. | Add lightweight `House Snapshot` + `5-Min Brief` card + human-edit locks; defer Spatial Twin, Zensus/TABULA, and PII blur post-core. | |
| 5 | **Demo & eval matrix** | **PRD:** 4–5 test visits; single-pipeline MVP (`out/pr19-PRD.md` §4 Stage 7). | **Other docs:** `DEMO.md`: 2-min live Lindenweg 7 + 5 visits; `Demo Script.md`: 5-min + 2nd template; KB (`10-synthesis.md` §2): 6 visits A–F. | Run `DEMO.md` 2-min Lindenweg 7 live + 5-visit `eval.py` (`#10`); keep `show/hide` visibility check in `#4` and pitch deck + video (`#12`). | |
| 6 | **Side challenges** | **PRD:** Tavily Phase 2; omits ClickHouse/Gradium/Aikido wiring (`out/pr19-PRD.md` §5). | **Other docs:** `CLAUDE.md`/`DEMO.md`/`#7`,`#9`,`#11`: Gemini, ClickHouse, Aikido, Gradium core; `#13`–`#15` parked (`docs/DECISIONS.md`). | Keep Gemini + ClickHouse + Aikido + Gradium core; add PRD's `R290` + `<5 m` noise rules to `#5`; keep `#13`–`#17` parked until core green. | |
| 7 | **Backoffice UI** | **Team KB:** Simple React/Next or Streamlit (`04 Architecture/Tech Stack & Partners.md`). | **Our docs + PRD:** React + Vite + TS + shadcn/ui + PRD colored Reonic blocks/highlight boxes; `RESEARCH_HANDOFF.md` §4.3 adds `@xyflow/react`, `react-konva`, `wavesurfer.js`. | Ship Vite + React + shadcn/ui (`/visits`, `/visits/:id`) with PRD colored blocks first; defer Spatial Twin / DIN ruler / waveform. | |
| 8 | **Quality & models** | **Team KB:** CV blur/glare/dark + LLM check; Flash + stronger reconcile (`Pipeline Overview.md`, `Tech Stack & Partners.md`). | **Our docs:** `DECISIONS.md` bans OpenCV; `app/config.py` uses `gemini-4-neon` + `3.8-flash`; `05-gemini.md` uses `decision-1`/`hydrogen`/`carbon`; `RESEARCH_HANDOFF.md` uses NumPy VideoGate. | Verify live IDs via `scripts/gemini_check.py`, lock `app/config.py` once, use pure-NumPy blur gate (0 OpenCV) only if needed. | |
| 9 | **ClickHouse & data** | **Team KB:** ClickHouse optional; SQLite/JSON fine (`Tech Stack & Partners.md`). | **Our docs:** `DECISIONS.md` bans SQLite; `CLAUDE.md`/`DEMO.md` require ClickHouse `visit_events` + `eval_runs`; `RESEARCH_HANDOFF.md` §6.2 adds 5-loop Zensus/TABULA/HNSW. | JSON on disk (`#1`) + ClickHouse `visit_events` & `eval_runs` (`#9`); cut Zensus/TABULA/HNSW loops for 20h scope. | |
| 10 | **Pitch & ROI claims** | **Team KB:** "Reliable data layer under Reonic agents"; unknown visit duration/revisit rate (`Reonic Company.md`, `Business Impact.md`). | **Our docs:** White-space pitch + REST v3 export (`08-reonic.md`); modeled `4.0h -> 1.75h` ROI + Destatis/BWP baselines (`RESEARCH_HANDOFF.md` §1.3). | Pitch Consultation Checklist data layer + REST v3 export button; clearly label modeled vs. cited industry numbers. | |

---

## 3. Scope Board

### Must

| Issue | Title | PRD impact | Owner | Wave |
|---|---|---|---|---|
| [#1](../../../issues/1) | P-00 Backend walking skeleton + API contract | Add `skip_reason` (`"Cannot Capture"`), `locked_by_user` on `PATCH`, capture-list endpoint, and `house_record` stub; keep `docs/API.md` 4-step progress. | _ | W1 Sat 15-18 |
| [#11](../../../issues/11) | P-10 Security hygiene + Aikido report | No breaking scope change (keep Aikido scan, pre-commit hook & hygiene). | _ | W1 Sat 15-18 |
| [#2](../../../issues/2) | P-01 Pipeline: photo triage (Gemini vision + quality) | Enforce blind visual-first extraction (no transcript input), auto-sort extra photos, emit actionable retake hints (`glare`, `closed_cover`). | _ | W2 Sat 18-23 |
| [#3](../../../issues/3) | P-02 Pipeline: facts from voice notes / transcript | Add technician/homeowner speaker split, off-topic filtering, and latest-correction-wins (`pr19-PRD.md` §4 Stage 4). | _ | W2 Sat 18-23 |
| [#8](../../../issues/8) | P-07 Backoffice: visit list + visit page (Shopify-order layout) | Add colored Reonic block groups, Photo Quality checkmarks, 1-click `"Trust Photo"`/`"Trust Transcript"`, lock badge, `Signature` badge, and `House Snapshot`. | _ | W2 Sat 18-23 |
| [#6](../../../issues/6) | P-05 iOS: project + guided capture for Uwe | Replace static slots with schema-driven 4-zone Capture List, `5-Min Brief`, `"Add Extra Photo"`, `"Cannot Capture"`, and `"Before You Leave"` screen. | _ | W2 Sat 18-23 |
| [#4](../../../issues/4) | P-03 Pipeline: schema-driven fill + grounding check | Evaluate `schema.json` `show/hide` conditions (`hidden != missing`), block AI on `Signature` items, respect `locked_by_user`. | _ | W3 night |
| [#5](../../../issues/5) | P-04 Pipeline: cross-check + flag rules | Structure `app/rules.py` as pluggable `DE` module; add `R290` lightwell/drain, `35 A` / closed cover, `<5 m` noise, and follow-up prompts. | _ | W3 night |
| [#10](../../../issues/10) | P-09 Eval: synthetic test visits + eval.py | Add PRD metrics (photo sorting accuracy, clean-home 0 false flags, known limitations). | _ | W3 night |
| [#12](../../../issues/12) | P-11 Release: README, model docs, public repo, demo video | Document async Layer 1/2 split + `DE` rules in README and model docs. | _ | Freeze |

### Should

| Issue | Title | PRD impact | Owner | Wave |
|---|---|---|---|---|
| [#9](../../../issues/9) | P-08 ClickHouse: visit_events + eval_runs + live feed | No breaking scope change (optional: log `house_record` events). | _ | W3 night |
| [#7](../../../issues/7) | P-06 Voice: push-to-talk notes + copilot answers (Gradium) | Add spoken `"Cannot Capture"` reasons, 5 s conflict confirmation notes, and spoken missing/follow-up summary. | _ | W3 night |

### Cut

| Issue | Title | PRD impact | Owner | Wave |
|---|---|---|---|---|
| [#13](../../../issues/13) | Tavily: sources on flags (asbestos, grid operator rules) | Maps to Tier 3 local utility & company rules (`pr19-research-product-design.md` §3) — remains Phase 2 / parked. | _ | W4 Sun 06-11 |
| [#14](../../../issues/14) | Vonage: 2FA login for backoffice | Unchanged — stays parked (not in PRD MVP). | _ | Freeze |
| [#15](../../../issues/15) | Ask homeowner for missing photo via SMS | Maps to PRD Stage 6 Safe Homeowner Photo Request async escalation — remains Phase 2 / parked. | _ | W4 Sun 06-11 |
| [#16](../../../issues/16) | Time-based photo/voice linking (EXIF, capture time) | Unchanged — stays parked. | _ | W4 Sun 06-11 |
| [#17](../../../issues/17) | Homeowner sends photos before the visit (pre-visit mode) | Unchanged — stays parked. | _ | W4 Sun 06-11 |

### Proposed

| Issue | Title | PRD impact | Owner | Wave |
|---|---|---|---|---|
| P-12 | P-12 Dynamic Capture List generator from schema.json | Convert Reonic `schema.json` blocks/slots/`show-hide` rules into walking-order Capture List (`pr19-PRD.md` §4 Stage 2). | _ | W2 Sat 18-23 |
| P-13 | P-13 House Record & 5-Minute House Brief | Persist property snapshot, best shots, and timeline to render 1-screen pre-visit brief (`pr19-PRD.md` §4 Stage 1, Stage 7). | _ | W3 night |
| P-14 | P-14 On-site Follow-Up screen & incremental re-check | Surface quality retakes, risk-triggered secondary shots, and `"Cannot Capture"` skips before submit (`pr19-PRD.md` §4 Stage 5). | _ | W3 night |

---

## 4. Execution Waves & Demo Run of Show

### Waves

| Wave | Window & Focus | Issues |
|---|---|---|
| **W1 Sat 15-18** | Skeleton, contracts, security & hardware smoke tests | [#1](../../../issues/1) (Must), [#11](../../../issues/11) (Must) |
| **W2 Sat 18-23** | Parallel agents: triage, voice facts, backoffice & mobile | [#2](../../../issues/2) (Must), [#3](../../../issues/3) (Must), [#6](../../../issues/6) (Must), [#8](../../../issues/8) (Must), P-12 (Proposed) |
| **W3 night** | Schema fill, cross-check, evals + ClickHouse & Gradium | [#4](../../../issues/4) (Must), [#5](../../../issues/5) (Must), [#10](../../../issues/10) (Must), [#7](../../../issues/7) (Should), [#9](../../../issues/9) (Should), P-13 (Proposed), P-14 (Proposed) |
| **W4 Sun 06-11** | E2E integration, polish, model docs & rehearsal | [#13](../../../issues/13) (Cut), [#15](../../../issues/15) (Cut), [#16](../../../issues/16) (Cut), [#17](../../../issues/17) (Cut) |
| **Freeze** | Sun 12:30+ code freeze, Aikido final scan, demo video & submit | [#12](../../../issues/12) (Must), [#14](../../../issues/14) (Cut) |

### Demo Run of Show — "Lindenweg 7" (2 min live, no slides)

| Time | iPhone (QuickTime) | Laptop Backoffice | Spoken Cue |
|---|---|---|---|
| `0:00` | Home: today's visit 'Lindenweg 7', one big button | — | "This is Uwe, 60. One button." |
| `0:10` | Guided capture: 'Next: meter cabinet' with outline overlay, torch button; snap 2 photos (demo set) | Visit appears live, photos drop into slots | "The app knows the Reonic checklist and walks him through it." |
| `0:30` | Push-to-talk: 'Customer wants a heat pump, hot water from a small heater.' Copilot voice: 'Noted. Still missing: house connection box.' | Transcript + facts appear in the timeline | "Gradium for voice, Gemini for understanding." |
| `0:50` | — | Pipeline bar: triage -> facts -> fill -> cross-check | "Four separate steps. No answer without evidence." |
| `1:05` | — | Visit page: checklist with evidence (click -> photo / quote), flags: asbestos, meter cabinet, hot-water conflict | "Exactly what otherwise surfaces on installation day." |
| `1:30` | Uwe adds the missing house-connection-box photo | Planner clicks 'photo is right' on the conflict; both update live, flags disappear | "Correct or add: only the affected steps rerun." |
| `1:50` | — | Eval bar (from ClickHouse): 5 test visits, field accuracy, flag recall, known failures | "Our own test cases, including where it still fails." |

### Lindenweg 7 Built-in Traps

| Trap | Source | Expected Reaction |
|---|---|---|
| Garage roof of corrugated fibre cement | Photo | HIGH flag: 'possible asbestos, check before mounting' |
| Meter cabinet with wooden board + screw fuses | Photo | 'Meter cabinet replacement needed?' = yes, HIGH flag |
| Customer: 'hot water comes from a small heater', photo shows gas boiler with tank | Photo vs. Voice | Status: conflict; both pieces of evidence side by side |
| No photo of the house connection box | Missing | App asks Uwe for it by voice; backoffice shows missing |
| Blurry basement photo | Photo | Quality flag; app asks for a retake |
| Customer: 'ideally before summer' | Voice | Timeline field filled; quote attached as evidence |

---

## 5. Top 10 Risks & Side Challenges

### Risks

- [ ] **R1 (High — Backend / Mobile / Aikido):** API key accidentally pushed to public repo (Gitleaks scans Git history)
  - Impact: DeepMind disqualification & immediate critical Aikido finding.
  - Mitigation: Add `.env*` to `.gitignore` before first commit, install global Aikido Secrets pre-commit hook, keep `.env.example` strictly to placeholder strings (`your_key_here`).
- [ ] **R2 (High — Gemini / Backend):** Gemini 503 UNAVAILABLE ('high demand') mid-demo
  - Impact: Photo triage pipeline aborts live on stage (common on `3.8-flash` / free tier).
  - Mitigation: Exponential backoff with jitter (1s, 2s, 4s) + model fallback (`gemini-4-hydrogen` -> `gemini-3.8-flash` -> `gemini-3.5-flash-lite`) + `MOCK_GEMINI=1` hash cache.
- [ ] **R3 (High — Backend / Backoffice / Aikido):** Aikido SAST/SCA findings from missing lockfiles & f-string SQL
  - Impact: Loss of 'Most Secure Build' points from unlocked deps or SQL injection flags.
  - Mitigation: Commit `uv.lock` + `package-lock.json` immediately, strictly parameterize ClickHouse queries (`{id:String}`), enable `@aikidosec/mcp@latest` for agents.
- [ ] **R4 (High — Demo / Mobile):** Mobile offline upload stalls on event Wi-Fi during 2-min live demo
  - Impact: 14 photos take 60+ seconds to upload, burning the entire live demo slot.
  - Mitigation: Compress photos to max 1280px / quality 0.7, keep local demo-preload button for offline queue, and run backoffice demo against cached/preloaded photos.
- [ ] **R5 (High — Schedule, 23h left):** Time loss from scope creep & running too many side tracks at once
  - Impact: Neither core product (Mobile + Backoffice) nor side challenges finish by Sun 14:00.
  - Mitigation: Strict timeboxing: finish core first; decouple voice from upload path; keep Tavily/Vonage as isolated post-freeze extras only.
- [ ] **R6 (High — Mobile):** Unofficial audio packages break Expo Go (forces Xcode / custom Dev Build)
  - Impact: App crashes or fails to launch in Expo Go (e.g. `react-native-audio-api`).
  - Mitigation: Either pick AI Vision Duo PWA, or restrict Expo Go to SDK-58 built-ins only (`expo-audio` `useAudioStream`, `expo-camera`, `expo-sqlite`) and smoke-test in Hour 1.
- [ ] **R7 (High — Mobile):** Expo Go `--tunnel` (ngrok) blocked by event Wi-Fi
  - Impact: Phone hangs on loading screen ('Failed to download remote update').
  - Mitigation: Test Plan B immediately: USB cable to Mac + Reverse Internet Sharing (`192.168.2.1`) or dedicated phone hotspot for laptop + demo iPhone.
- [ ] **R8 (High — Mobile / Gradium):** Expo `useAudioStream` outputs 48 kHz instead of 16 kHz
  - Impact: iOS/Android hardware ignores target rate; Gradium STT hears chipmunk audio or errors.
  - Mitigation: Read `buffer.sampleRate` on first audio frame, send in WS handshake to backend, and pass explicit `input_format=f'pcm_{sr}'` (e.g. `pcm_48000`) to Gradium.
- [ ] **R9 (High — Backend / Gradium):** Gradium audio format & chunk-size mismatch (24 kHz STT / 48 kHz TTS defaults)
  - Impact: Garbled TTS playback on phone or chopped transcription.
  - Mitigation: Request TTS with `output_format='pcm_16000'` (or `'wav'`), stream STT in 80 ms frames, call `send_flush()` at turn end, and mute mic during TTS playback.
- [ ] **R10 (Medium — ClickHouse / Backend):** ClickHouse Cloud TLS/Port mismatch (9440 vs 8443) or IP access block
  - Impact: `SSL_ERROR_SYSCALL` or connection reset breaks live eval bar & event stream.
  - Mitigation: Set IP Access List to 'Allow from anywhere' in Cloud Console; always configure `clickhouse-connect` with HTTP port `8443` + `secure=True` (9440 is Native only).

### Side Challenge Strategy (Effort vs. Jury Value)

| Challenge | Jury Sees / Requirement | Effort | Recommendation |
|---|---|---|---|
| **Google DeepMind — Best use of Gemini** | Gemini 4 (Neon/Carbon/Hydrogen), Decision 1, multimodality in live core path; public repo, model docs, zero leaked keys. | ~0.5-1h on core | Core (Mandatory) |
| **Aikido — Most Secure Build** | Screenshot of final Aikido security report; fewest findings wins. | ~1-1.5h spread | Core (High ROI) |
| **ClickHouse — Best Build on ClickHouse** | Meaningful real-time/analytics use: append-only `visit_events`, `eval_runs`, `mv_visit_flag_stats` powering live UI. | ~1.5-2h | Core / Should |
| **Gradium — Best use of voice** | Real-time voice agent: Uwe speaks DE notes, app answers missing slots ('Ronja', keywords, `send_flush`). | ~2.5-3.5h | Should (Decoupled) |
| **Tavily — Best use of Tavily** | Async live rule check (KfW 458 / TRGS 519) with source links logged as `source_type='tavily'`. | ~1-1.5h | Cut (Only if time) |
| **Vonage — Lock It Down with 2FA** | Trigger -> OTP via Vonage Verify v2 -> verification. Trial whitelist & UX conflict for Uwe. | ~1.5-2.5h | Cut (Skip) |
