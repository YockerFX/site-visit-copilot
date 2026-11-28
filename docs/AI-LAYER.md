# AI Layer Handoff

What the AI layer does, what you call, what you send, and what is not proven yet.
Branch: `ai-layer/pipeline` (not merged into `main`). Owner: r00tnomade. Status as of Sat 28.11, 20:00.

## 1. In one paragraph

The AI layer turns a visit (photos, meeting transcript, the consultant's on-site answers, optional on-device draft facts)
into the filled Reonic checklist: per item a value, a status (`filled | missing | conflict | needs_human`), evidence and
confidence, plus flags (asbestos, old meter cabinet, conflicts, missing photos) and up to 5 follow-ups for Uwe.
Gemini is used in exactly two places (photo validation, transcript fact extraction). Everything after that is
deterministic Python: filling, conflict detection, grounding, flags, Reonic mapping. Model output is treated as untrusted
data and validated against a fixed vocabulary before it becomes a fact.

## 2. Pipeline

```
photos ──> validate_photo (Gemini vision, sees the photo alone) ──┐
transcript ──> extract_transcript (Gemini, quote must be in segment) ──┤
on-site answers ──> answers_to_facts (no LLM) ──────────────────────┤──> facts ──> fill ──> crosscheck ──> to_reonic ──> Result
on-device drafts (phone) ───────────────────────────────────────────┘          (items)   (flags)      (Reonic ids)
                                                                                  └──> gaps ──> follow-ups for the phone
```

| Step | Function | File | LLM | Tested |
|---|---|---|---|---|
| Photo validation + triage | `validate_photo(photo, filename, slot_id, drafts)` -> `ValidationResult` | `app/pipeline/validate.py` | Gemini `MODEL_VISION` | yes, fake model |
| Transcript facts | `extract_transcript(transcript)` -> `TranscriptResult` | `app/pipeline/transcript.py` | Gemini `MODEL_FAST` | yes, fake model |
| On-site answers | `answers_to_facts(answers)` -> `list[Fact]` | `app/pipeline/answers.py` | no | yes |
| Fill | `fill(facts, photos)` -> `(items, all_facts)` | `app/pipeline/fill.py` | no | yes |
| Cross-check | `crosscheck(items)` -> `list[Flag]` | `app/pipeline/crosscheck.py` | no | yes |
| Reonic mapping | `to_reonic(items, checklist)` -> `dict[reonic_item_id, Item]` | `app/reonic.py` | no | yes, incl. real checklist |
| Follow-ups | `gaps(items, flags)` -> `list[FollowUp]` | `app/pipeline/gaps.py` | no | yes |
| One entry point | `run_visit(...)` -> `VisitRun` (result, internal items, disagreements, follow-ups) | `app/pipeline/run.py` | via the above | yes, fake model |

Shapes are in `app/models.py` (single source of truth; `docs/API.md` mirrors it).

## 3. Rules the pipeline enforces

- **Grounding:** an item is `filled` only if its evidence points to an existing fact id (`enforce_grounding`,
  `app/grounding.py`). No evidence, no answer.
- **Source priority:** user > cloud (Gemini on the photo) > transcript > on-device > prior.
  A user answer the planner validated is final.
- **Numbers need two sources:** a measured number (e.g. main fuse amperage) is only trusted if two independent sources
  agree, or the user stated it.
- **Conflict:** two observed sources disagree -> `conflict` with both sides as evidence (e.g. photo shows a hot-water tank,
  homeowner says there is none). Free-text keys are joined instead of conflicting.
- **Unusable photo** (blur, dark, glare) -> the slot is `needs_human`, not guessed.
- **Gemini never sees the phone's draft:** validation looks at the photo independently; agreement and disagreement are
  computed in code.
- **Transcript quotes are checked:** a transcript fact is kept only if its quote actually appears in the cited segment;
  otherwise it is dropped.
- **Vocabulary:** model output must match `app/forms/fact_keys_v1.json` (enum values, ranges, units); anything else is dropped
  and counted.

## 4. Configuration files (`app/forms/`)

| File | What it is | Who uses it |
|---|---|---|
| `standard_v1.json` | The phone form: 6 zones in walking order, 26 slots (15 photo), German prompts, choices | app, AI layer |
| `fact_keys_v1.json` | Vocabulary: 46 fact keys (11 only from the conversation), types, allowed values, `choice_map` from German choice labels to fact values | AI layer |
| `trigger_rules_v1.json` | Rules evaluated on the phone and in the backend: asbestos suspicion, unreadable main fuse, old meter cabinet | app, AI layer |
| `flag_rules_v1.json` | Backend-only flags: old meter board, screw fuses, no hot-water tank, main fuse unknown | AI layer |
| `reonic_map_v1.json` | Reonic checklist item id -> title, kind, which fact keys or photo slots fill it (30 items in PV + heat pump blocks) | AI layer, backoffice |

Derived item: "Meter cabinet replacement" is computed (old age class, wooden/pertinax board, or screw fuses -> Yes).
Grid-registration blocks are office paperwork and stay empty on purpose.

## 5. What each teammate needs

**Data pipeline / backend routes (whoever owns `app/main.py`):**
- Call one function per visit: `run_visit(photos, transcript, answers, drafts, checklist)` -> `VisitRun`
  with `result` (Reonic-keyed `Result`, ready for `GET /api/visits/{id}`), `internal` items, and `disagreements`.
  `VisitRun.followups` is what `GET /api/visits/{id}/followups` and the sync response return.
- `load_checklist()` in `app/reonic.py` reads the Reonic checklist (env `REONIC_CHECKLIST`, default
  `data/reonic/checklist.example.en.json`, gitignored).
- Planner correction (`PATCH .../items/{id}`): add a `Fact` with `source="user"`, `validated=True`, then re-run fill +
  crosscheck. It wins over everything.
- Strip EXIF before photos reach `validate_photo` (security rule 5.1.4); the AI layer does not do this.

**iOS app:**
- Two choice lists in `standard_v1.json` changed to the Reonic options: `customer_owner`, `customer_timeline`.
  If choices are hard-coded in Swift, update them (better: read them from `GET /packet`).
- Send real types in `SyncAnswer.value`: numbers as numbers, booleans as booleans, choices as the exact German label.
  Comparison is strict.
- Draft facts from the phone go in `SyncBatch.draft_facts` with `source="on_device"`; the cloud checks them, never trusts them.

**Backoffice:**
- Item titles and kinds: `app/forms/reonic_map_v1.json`. Section order: from the checklist JSON itself.
- Every item has `status`, `evidence[]` (photo file + bbox 0-1000, or transcript segment + quote) and `note`
  (why empty / why conflict). Show the evidence; that is the trust story for the jury.
- Flags are sorted high first; `item_id` points at the Reonic item where one maps (else the internal key).

**Eval (#10):**
- The pipeline is deterministic after the two Gemini calls, and Gemini calls are hash-cached, so eval runs are repeatable and
  cheap. `MOCK_GEMINI=1` runs from cache only (demo fallback).

## 6. Models

Set in `app/config.py`, overridable in `.env`:
- `MODEL_VISION=gemini-4-neon` (photo validation)
- `MODEL_FAST=gemini-4-hydrogen` (transcript facts). Changed from `gemini-3.8-flash`, which Google's builder guide does not list.

Verified with real calls (#32): both models listed and answering; structured output works unchanged; the meter-cabinet photo gave
wood board + screw fuses at 0.97-0.98 confidence, 0 facts dropped, 12-16 s; transcript 3 (292 segments, 5 chunks) gave 68 facts over
31 keys, 0 quote mismatches, 81 s. `THINKING_LEVEL=low` in `.env` cut photo latency from 15.6 s to 12.4 s with identical output. The client
(`app/clients/gemini.py`) retries 429/500/503, times out after 60 s, caches every response encrypted, and never logs prompts
or outputs (they can contain customer data).

## 7. Honest status

Works and is tested (167 tests, no network): every deterministic step; the Lindenweg demo traps (asbestos, old meter cabinet,
hot-water conflict, blurry heating photo -> needs human) come out as expected on the real Reonic checklist.

Not proven yet:
- Only one photo and one transcript have been run for real; accuracy over the test visits is not measured yet (`eval/eval.py`).
- Transcripts have no consultant label; the model guesses speaker roles. Hypotheticals ("if you ever wanted...") may be
  extracted as facts; the prompt says not to, unmeasured.
- Eval fixtures with transcripts and expected answers do not exist yet (#10).
- Swift code (on-device viewfinder package, Gemma spike) has never been compiled.

## 8. How to run

```bash
uv run ruff check . && uv run pytest -q                       # gate, no key needed
uv run --env-file .env python -m scripts.gemini_check         # key valid, models available
uv run --env-file .env python -m scripts.validate_one eval/visits/demo-lindenweg/photos/05_meter_cabinet_old.jpg meter_cabinet_open
uv run --env-file .env python -m scripts.extract_transcript data/reonic/transcript-3.json
```

## 9. How AI-layer work gets done now

Plans are GitHub issues; Gemini build agents (Antigravity) implement them; a second Gemini agent does the security review;
the orchestrator reviews evidence and merges into `ai-layer/pipeline`.
- On the Mac, leave `scripts/agy-watch.sh` running: it starts every open issue labeled `plan` + `status:ready` + `agent:auto`
  (max 4 at once) and reviews new PRs into `ai-layer/pipeline`.
- A manual single run: `BASE=ai-layer/pipeline scripts/agy-issue.sh <issue> [model]`.

Open AI-layer issues: #30 Decisions API spike for photo triage (runs on the Mac, needs the key).
