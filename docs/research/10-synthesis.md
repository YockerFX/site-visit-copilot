# Synthesis: Team KB vs. Research & Repo Docs

## 1. Conflicts (Team KB vs. Our Docs)
| Topic | Team KB says | Our docs say | Recommendation |
|---|---|---|---|
| **Mobile stack** | Mobile pre-departure check (`06 Pitch/UX Concept.md`); framework unspecified | 3-way split: SwiftUI (`CLAUDE.md`, `DECISIONS.md`), Expo Go SDK 58 (`02-mobile-stack.md`), `AI Vision Duo` PWA (`RESEARCH_HANDOFF.md` §7.3) | Pick **1** client in hour 1: **`AI Vision Duo` PWA** or **Expo Go** (zero Xcode/signing risk); drop SwiftUI unless already compiling. |
| **Backoffice UI** | Simple React/Next or Streamlit (`04 Architecture/Tech Stack & Partners.md`) | React + Vite + TS + shadcn/ui (`DECISIONS.md`, `07-backoffice-ux.md`); `RESEARCH_HANDOFF.md` §4.3 adds `@xyflow/react`, `react-konva`, `wavesurfer.js` | Ship **Vite + React + shadcn/ui** (`/visits`, `/visits/:id`) first; defer Spatial Twin / DIN ruler / waveform to post-core. |
| **Pipeline & state** | Shared domain-keyed **Fact Layer** + **Source Priority Rules** + `needs human` (`04 Architecture/Fact Layer.md`, `Status Logic.md`) | `item_ids`-tagged facts + segment fill (`docs/API.md`, `#2`–`#4`); `RESEARCH_HANDOFF.md` adds 6-pass compiler, 4-way NLI, EVPI | Keep `docs/API.md` (`fact_id` grounding) for parallel agents; implement KB's **Source Priority Rules** & `needs_human` in `#5`. |
| **Quality & models** | CV blur/glare/dark + LLM check; Flash + stronger reconcile (`Pipeline Overview.md`, `Tech Stack & Partners.md`) | `DECISIONS.md` bans OpenCV; `app/config.py` uses `gemini-4-neon` + `3.8-flash`; `05-gemini.md` uses `decision-1`/`hydrogen`/`carbon`; `RESEARCH_HANDOFF.md` uses NumPy `VideoGate` | Verify live IDs via `scripts/gemini_check.py`, lock `app/config.py` once, use pure-NumPy blur gate (`0` OpenCV) only if needed. |
| **ClickHouse & data** | ClickHouse optional; SQLite/JSON fine (`Tech Stack & Partners.md`) | `DECISIONS.md` bans SQLite; `CLAUDE.md`/`DEMO.md` require ClickHouse `visit_events` + `eval_runs`; `RESEARCH_HANDOFF.md` §6.2 adds 5-loop Zensus/TABULA/HNSW | JSON on disk (`#1`) + ClickHouse `visit_events` & `eval_runs` (`#9`); cut Zensus/TABULA/HNSW loops for 20h scope. |
| **Demo format** | **5-min** demo, Visit B (1972) + C + 2nd template (`Demo Script.md`); pitch deck required (`CONTEXT.md`) | **2-min** live demo, no slides, single "Lindenweg 7" (1968, 6 traps) + 5-visit eval bar (`DEMO.md`, `CLAUDE.md`) | Run `DEMO.md` **2-min Lindenweg 7** flow live; still deliver a short **pitch deck** + backup video per `Timeline & Submission.md`. |
| **Side challenges & security** | Voice, photo quality, Vonage, any-checklist are stretch; Tavily optional (`Challenge Brief.md`) | Core: Gemini, ClickHouse, Aikido, Gradium (`DEMO.md`); `09-stolpersteine` cuts Vonage; `RESEARCH_HANDOFF.md` adds `aikido_zen` RASP, `EgoBlur`/`Presidio`, Vonage | Keep **Gemini, ClickHouse, Aikido (scan/hygiene), Gradium (decoupled)** core; cut Vonage/Tavily/PII-blurring unless core finishes early. |
| **Pitch & ROI claims** | "Reliable data layer under Reonic agents"; unknown visit duration/revisit rate (`Reonic Company.md`, `Business Impact.md`) | White-space pitch + REST v3 export (`08-reonic.md`); modeled `4.0h -> 1.75h` ROI + Destatis/BWP baselines (`RESEARCH_HANDOFF.md` §1.3) | Pitch **Consultation Checklist data layer** + REST v3 export button; clearly label modeled vs. cited industry numbers. |

## 2. New Info Only in Team KB
- **Official challenge specs & item types** (`docs/knowledge-base/01 Challenge/Raw/CONTEXT.md`, the Reonic one-pager (local only), `01 Challenge/Checklist Format.md`): `reonic-challenge/` structure (`checklist/schema.json`, `examples/`, ~40 unlinked English photos, transcripts); 7 item types (`Title`, `Description`, `Radio`, `Checkbox`, `Freetext`, `Image`, `Signature`); exact options for tile types & HP neighbour distances.
- **Prize, judging & submission deliverables** (`00 Home/Home.md`, `01 Challenge/Judging Criteria.md`, `Timeline & Submission.md`): **EUR 2,500** track prize; Sun 29 Nov **14:00** submit / **15:30** finalist pitches; mandatory **short pitch deck**, README w/ image sources, and fallback recording.
- **Any-Checklist & conditional visibility** (`04 Architecture/Any-Checklist Support.md`, `Status Logic.md`): Keep `Title`/`Description` as context, evaluate visibility before marking `missing` (`hidden` != `missing`), cache `item -> fact key` mapping, demo on a 2nd template.
- **6-visit test matrix A–F & eval metrics** (`05 Testing/Synthetic Visits.md`, `Metrics.md`, `Test Strategy.md`): Adds Visit `E` (PV-only conditional hiding) and Visit `F` (hedges, consultant questions, unmentioned solar thermal), plus `Abstention recall`, `Wrong-empty rate`, `Photo slot P/R`, `Evidence validity`.
- **Additional German domain rules & costs** (`02 Domain/*.md`): Scaffolding (`2 m` drop, EUR 720–1,350/90 m², `Scaffolding & Access.md`); beaver tail/slate `+10–25%` (`Roof Coverings.md`); HP indoor `2×2 m` & steep-stair blocker (`Heating & Hot Water.md`); HAK `3×63 A` vs `<=3×35 A` & `NAV § 13` (`House Connection & Main Fuse.md`); **TA Lärm** `50/35`, `55/40`, `60/45 dB(A)` & `13 m`/`32 m` examples (`Heat Pump Location & Noise.md`); unmentioned existing PV/solar-thermal/wallbox (`Roof Obstacles & Existing Systems.md`).
- **Source priority & partial-recompute rules** (`04 Architecture/Fact Layer.md`, `Source Priority Rules.md`, `Refinement Loop.md`, `Failure Modes.md`): Typed starter ontology (`roof.*`, `meter_cabinet.*`, etc.), 3-tier trust order (human > photo > consultant > homeowner), hedges lower confidence, latest-intent-wins, dependency-graph partial reruns.
- **10 expert questions log** (`07 Open Questions/Questions for Reonic Experts.md`): Tracks `schema.json` condition syntax, required vs. optional items, and DE vs. EN in production.

## 3. Reonic Challenge Data Location
- `schema.json` (`checklist/schema.json`): **not found** in repo or `docs/knowledge-base/` (`data/` directory does not exist).
- `images/` (~40 example photos): **not found**.
- `transcripts/`: **not found**.
- Only the challenge brief (`docs/knowledge-base/01 Challenge/Raw/CONTEXT.md`) and flyer (`docs/knowledge-base/01 Challenge/Raw/Reonic One-Pager.pdf`) exist in the repo.

## 4. Open Questions for Humans (Max 8)
1. Where is the Reonic challenge bundle (`schema.json`, `images/`, `transcripts/`) to place in `data/reonic/` and lock item IDs?
2. Which mobile client do we build for `#6`: SwiftUI (`CLAUDE.md`), Expo Go (`02-mobile-stack.md`), or `AI Vision Duo` PWA (`RESEARCH_HANDOFF.md`)?
3. What did Reonic mentors answer on `schema.json` conditional syntax, DE vs. EN transcripts, and blank-vs-prefill policy (`Questions for Reonic Experts.md`)?
4. Are live API keys/credits in `.env` ready for ClickHouse Cloud, Gradium EU, Aikido (`app.aikido.dev`), and (if used) Vonage?
5. Do we integrate Matteo's `live-copilot/` (`AI Vision Duo`) or build `#2`–`#7` from scratch against `docs/API.md`?
6. Which Gemini model IDs should `app/config.py` lock (`gemini-4-neon`/`3.8-flash` vs. `gemini-decision-1`/`4-hydrogen`/`4-carbon`)?
7. Do `#13`–`#17` stay in `parking`, or do we promote `#15` (Homeowner SMS photo link) if time allows after core freeze?
8. Which physical phone/hotspot setup will run on stage Sunday, and who owns the fallback video + submission pitch deck?

## 5. Proposed Scope for Next 20 h (Antigravity Parallel Execution)
- **Must-Have (Core Demo Path & Mandatory Submission):**
  - `#1` *P-00 Backend walking skeleton + API contract* (Wave 1, lead/first: lock `app/models.py`, `docs/API.md`, `schema.json` IDs, JSON store, `smoke.sh`).
  - `#11` *P-10 Security hygiene + Aikido report* (Wave 1 setup + final scan at freeze: lockfiles, `.gitignore`, headers, parameterized SQL).
  - `#2` *P-01 Pipeline: photo triage (Gemini vision + quality)* (Wave 2, parallel: per-photo triage, blur/dark/glare/finger, slot routing, fact IDs).
  - `#3` *P-02 Pipeline: facts from voice notes / transcript* (Wave 2, parallel: speaker-split facts with quotes & `item_ids`).
  - `#8` *P-07 Backoffice: visit list + visit page (Shopify-order layout)* (Wave 2, parallel against `#1` stub: 2/3+1/3 grid, inline evidence, flags, conflict fix, upload dropzone, eval bar).
  - `#6` *P-05 iOS: project + guided capture for Uwe* (Wave 2, parallel: 1-tap start, guided slots, bundled demo photos, upload queue — use chosen single stack).
  - `#4` *P-03 Pipeline: schema-driven fill + grounding check* (Wave 3, after `#1`–`#3`: dynamic schema walk, code-enforced `fact_id` check).
  - `#5` *P-04 Pipeline: cross-check + flag rules* (Wave 3, after `#4`: deterministic rules + conflict detection + partial rerun).
  - `#10` *P-09 Eval: synthetic test visits + eval.py* (Wave 3, after `#4`: `demo-lindenweg` + 4–5 visits, `eval.py --fast`, `MOCK_GEMINI=1` cache).
  - `#12` *P-11 Release: README, model docs, public repo, demo video* (Wave 4, post-freeze: README, pitch deck, fallback video, public repo).
- **Should (High-ROI Side Challenges, Decoupled From Core Path):**
  - `#9` *P-08 ClickHouse: visit_events + eval_runs + live feed* (Wave 3, after `#1`: Cloud setup, append-only `visit_events` + `eval_runs` powering eval bar; skip 5-loop extras).
  - `#7` *P-06 Voice: push-to-talk notes + copilot answers (Gradium)* (Wave 3: decoupled WS proxy `eu.api.gradium.ai` STT/TTS `Ronja`, max 2-sentence missing-slot reply).
- **Cut (Keep in Parking Unless Core + Should Green Before Freeze):**
  - `#13` *Tavily: sources on flags*, `#14` *Vonage: 2FA login for backoffice*, `#15` *Ask homeowner for missing photo via SMS*, `#16` *Time-based photo/voice linking (EXIF, capture time)*, `#17` *Homeowner sends photos before the visit (pre-visit mode)*.
