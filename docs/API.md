# HTTP API

Reference for every route registered by the backend (`app/main.py` includes the routers from `app/accounts.py`, `app/api/routes.py`, `app/checklists/router.py` and `app/voice.py`).

- **Base URL:** `http://localhost:8000` locally (`uv run --env-file .env uvicorn app.main:app --host 0.0.0.0 --reload`). Cloud Run listens on `$PORT` (8080 in the container).
- **Authentication:** `Authorization: Bearer <session token or API_TOKEN>`. Session tokens come from `POST /api/auth/login`; `API_TOKEN` is the service token (full access, used by scripts and the iOS app). Unauthenticated: `GET /health`, `GET /api/health`, `POST /api/auth/login` and `POST /api/auth/logout` (logout is stateless, so an expired token may still call it). Everything else under `/api/` answers 401 without a valid token (`app/auth.py`). The `WS /api/voice/live` handshake is not covered by the HTTP middleware; it checks the `Authorization` header against `API_TOKEN` itself and closes with code 4401 otherwise.
- **Roles:** `consultant` < `planner` < `admin`. A session user needs at least the "Min role" below; the service token counts as admin. Rules live in `ROLE_RULES` in `app/accounts.py`: a route listed there needs the listed role, an unlisted `GET` needs `consultant`, an unlisted non-`GET` needs `planner`, and `HEAD` is treated as `GET`. Insufficient role returns 403 `{"detail": "Forbidden"}`.
- **Interactive docs:** `/docs`, `/redoc` and `/openapi.json` exist only when `ENABLE_DOCS=1` (`enable_docs` in `app/main.py`); otherwise they are not served.
- **Errors:** auth errors are `{"detail": ...}`; handler errors are FastAPI `HTTPException` bodies. Create and upload routes accept an optional `Idempotency-Key` header (max 128 chars).

## Visits and pipeline

| Method | Path | Min role | Purpose | Request / response shape |
|---|---|---|---|---|
| GET | `/api/visits` | consultant | List visits for the backoffice inbox | `-> VisitSummaryView[]` |
| POST | `/api/visits` | consultant | Create a visit from the pre-visit intake, compile the D3 batch, initialise Checklist Y | JSON `D1Intake` (`postal_code` or `plz`, `project_scope[]` required; optional `building_type`, `construction_year`, `street_address`, `city`, `homeowner_name`, `checklist_id`, ...), header `Idempotency-Key` `-> 201 ChecklistYView` |
| POST | `/api/visits/batch` | consultant | Create up to 50 visits at once | `{"visits": D1Intake[1..50]}` `-> 201 ChecklistYView[]` |
| POST | `/api/d3/preview` | consultant | Run the D3 pre-visit compile without persisting a visit | `D1Intake -> CompiledDecisionBatch` |
| POST | `/api/visits/{visit_id}/process` | consultant | Run deferred Gemini photo analysis and one recompute | `-> ProcessVisitResponse` |
| POST | `/api/visits/{visit_id}/sync` | consultant | Ingest event batches (D2 envelopes or native iOS sync payload) | JSON object body `-> object` |
| POST | `/api/visits/{visit_id}/live-bundle` | consultant | Ingest a live-copilot session bundle | `LiveBundleRequest {session, photos[<=30], observations[<=200], transcript[<=2000], flags[<=200], defer_recompute, run_photo_ai} -> SyncBatchResponse` |
| POST | `/api/visits/{visit_id}/submit` | consultant | Complete the visit, or submit with field exceptions | `IOSSubmitVisitIn {submission_completeness: complete\|exception, exception_reason, exception_note, overridden_issue_ids[]} -> object` |
| GET | `/api/visits/{visit_id}/readiness` | consultant | Pre-departure readiness report | `-> VisitReadinessReport` |
| GET | `/api/visits/{visit_id}/followups` | consultant | Actionable pre-departure follow-ups for the iOS app | `-> object[]` |
| GET | `/api/visits/{visit_id}/copilot-feed` | consultant | Ranked copilot actions, conflicts, photo slot coverage | `-> CopilotFeedView` |
| GET | `/api/visits/{visit_id}/sync-pack` | consultant | Compact offline sync pack for the field app | `-> SyncPackResponse` |
| GET | `/api/visits/{visit_id}/events` | consultant | Server-sent event stream of visit updates | resume via header `Last-Event-ID`; query `heartbeat_seconds` (5-120, default 15), `max_events` (1-1000); `text/event-stream`, frames `event: <type>`, `id`, `data` |
| GET | `/api/visits/{visit_id}/audit-events` | planner | PII-redacted audit log | query `since_seq` (default 0) `-> VisitEvent[]` |
| DELETE | `/api/visits/{visit_id}` | admin | Erase a visit and all stored data | `-> 204` |

## Photos and audio

| Method | Path | Min role | Purpose | Request / response shape |
|---|---|---|---|---|
| POST | `/api/visits/{visit_id}/photos` | consultant | Upload one photo or PDF (magic-byte checked, per-visit cap) | multipart `file`, optional form `hint_part_id` (or `part_id`), query `defer_recompute`, header `Idempotency-Key` `-> 202 PhotoCapturePayload` |
| POST | `/api/visits/{visit_id}/photos/batch` | consultant | Upload up to 30 photos with one recompute | multipart `files[]`, optional form `hint_part_ids[]`, query `defer_recompute` `-> 202 PhotoCapturePayload[]` |
| GET | `/api/visits/{visit_id}/photos/{photo_id}` | consultant | Serve stored photo or PDF bytes | `-> binary (stored MIME type)` |
| POST | `/api/visits/{visit_id}/voice-note` | consultant | Transcribe a voice note and feed it into the visit | multipart `audio`, form `language` (de), `speaker` (consultant), `sample_rate` (24000), query `defer_recompute` `-> JSON` |
| GET | `/api/visits/{visit_id}/audio/{audio_id}` | consultant | Serve a stored voice note recording | `-> binary audio` |

## Checklist Y and flags

| Method | Path | Min role | Purpose | Request / response shape |
|---|---|---|---|---|
| GET | `/api/visits/{visit_id}/checklist-y` | consultant | Full projected checklist read model (values, status, evidence, flags) | `-> ChecklistYView` |
| PATCH | `/api/visits/{visit_id}/items/{item_id}` | planner | Manual correction of an item | JSON object body, header `Idempotency-Key` `-> ItemView` |
| PATCH | `/api/visits/{visit_id}/flags/{flag_id}` | planner | Confirm, dismiss or resolve a review flag | `FlagPatchRequest {status: confirmed\|dismissed\|resolved, resolution_note, override_item_id, override_part_id, override_value} -> FlagView` |
| POST | `/api/visits/{visit_id}/photo-requests` | planner | Ask the consultant for a missing photo (201 new, 200 if already open) | `{"item_id": "<id>"}` (extra fields forbidden) `-> PhotoRequestView` |
| GET | `/api/visits/{visit_id}/photo-requests` | consultant | List open photo requests | `-> PhotoRequestView[]` |

## Export and eval

| Method | Path | Min role | Purpose | Request / response shape |
|---|---|---|---|---|
| GET | `/api/visits/{visit_id}/export/reonic` | planner | Strict Reonic export with checklist UUIDs only | `-> ReonicStrictExport {checklistType, templateName, answers}` |
| GET | `/api/eval` | planner | Calibration, leaderboard and latest eval run | query `suite_id` `-> object` |

## Voice

| Method | Path | Min role | Purpose | Request / response shape |
|---|---|---|---|---|
| POST | `/api/voice/transcribe` | consultant | Speech-to-text for a WAV or raw s16le PCM upload (Gradium) | multipart `audio`, form `language`, `speaker`, `sample_rate`, `channels`, `trim_silence` `-> TranscribeResponse` |
| POST | `/api/voice/speak` | consultant | Text-to-speech copilot reply | `{"text": str(<=MAX_TTS_CHARS), "voice_id"?: str, "language": "de"} -> audio/wav` with headers `X-Voice-Engine`, `X-Gradium-Residency` |
| WS | `/api/voice/live` | service token only | Realtime voice copilot session | first message JSON `{"type":"start","language","sample_rate","visit_id","speaker","missing_slots","speak_replies"}`, then binary PCM16/WAV chunks or `{"type":"audio","audio":"<base64>"}`; close codes 4401 (auth), 4400 (bad input), 4404 |

## Auth

| Method | Path | Min role | Purpose | Request / response shape |
|---|---|---|---|---|
| POST | `/api/auth/login` | none | Exchange credentials for a session token (rate limited, 429 on lockout, 503 if accounts are not configured) | `{"username","password"} -> {"token","expires_at","user":{username,display_name,role}}` |
| POST | `/api/auth/logout` | none | Revoke the presented session token | `-> 204` |
| GET | `/api/auth/me` | consultant | Current principal | `-> {"user":{username,display_name,role},"expires_at"}` |

## Checklists (templates and visit store under /api/checklists)

All routes in this router also require a valid bearer token (`require_api_token`). `POST /api/checklists` is registered in `app/api/routes.py`.

| Method | Path | Min role | Purpose | Request / response shape |
|---|---|---|---|---|
| POST | `/api/checklists` | admin | Register a checklist definition | query `checklist_id`; JSON `Checklist` body |
| GET | `/api/checklists/templates` | consultant | List templates | `-> TemplateSummary[]` |
| GET | `/api/checklists/templates/{template_id}` | consultant | Fetch one template | `-> ChecklistTemplate` |
| POST | `/api/checklists/templates` | admin | Register a template | `-> 201 ChecklistTemplate` |
| POST | `/api/checklists/templates/{template_id}/blocks` | admin | Append a block | `-> 201 ChecklistTemplate` |
| POST | `/api/checklists/templates/{template_id}/blocks/{block_index}/segments` | admin | Append a segment to a block | `AddSegmentRequest {name, textColor, backgroundColor, items[]} -> 201 ChecklistTemplate` |
| POST | `/api/checklists/templates/{template_id}/blocks/{block_index}/segments/{segment_index}/items` | admin | Append an item to a segment | `AddItemRequest {type, title, description, required, parts[], tags[], ...} -> 201 ChecklistTemplate` |
| POST | `/api/checklists/visits` | consultant | Create a visit checklist instance | `CreateVisitRequest {visit_id?, template_id (default reonic_h360_offer_en), blocks?[]} -> 201 ChecklistVisit` |
| GET | `/api/checklists/visits` | consultant | List stored visit checklists with completion stats | `-> VisitListEntry[]` |
| GET | `/api/checklists/visits/{visit_id}` | consultant | Full checklist state, evidence and flags | `-> ChecklistVisit` |
| POST | `/api/checklists/visits/{visit_id}/autofill-transcript` | consultant | Fill items from transcript text or segments | `AutofillTranscriptRequest {transcript_text?, segments[], speaker, block_names?} -> AutofillResponse` |
| POST | `/api/checklists/visits/{visit_id}/voice-note` | consultant | Transcribe audio and autofill | multipart `audio`, form `language`, `speaker`, `sample_rate` `-> VoiceNoteAutofillResponse` |
| PATCH | `/api/checklists/visits/{visit_id}/items/{item_id}` | planner | Manual edit (locks the item against AI overwrite) | `ItemUpdateRequest {selected_part_id(s), text_value, attachment_ids, status, note, unlock} -> ChecklistVisit` |
| GET | `/api/checklists/visits/{visit_id}/export/reonic` | planner | Strict Reonic export for this store | `-> ReonicStrictExport` |

## Health

| Method | Path | Min role | Purpose | Request / response shape |
|---|---|---|---|---|
| GET | `/health` | none | Liveness probe (outside `/api`) | `-> {"status":"ok","ok":true}` |
| GET | `/api/health` | none | Liveness probe, no runtime internals | `-> {"ok": true}` |

`app/voice.py` also defines a standalone voice-only app (`create_voice_app`) with its own `GET /health`; it is not mounted by `app.main`.

## Examples

Placeholders only; replace `<...>` values.

```bash
# 1. Login and keep the session token
curl -s -X POST http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"<username>","password":"<password>"}'
# -> {"token":"<session-token>","expires_at":"...","user":{"username":"...","display_name":"...","role":"planner"}}

# 2. Create a visit (D1Intake)
curl -s -X POST http://localhost:8000/api/visits \
  -H 'Authorization: Bearer <session-token>' \
  -H 'Idempotency-Key: <unique-key>' \
  -H 'Content-Type: application/json' \
  -d '{"postal_code":"<5-digit PLZ>","project_scope":["pv","heat_pump"],"building_type":"sfh","street_address":"<street>","city":"<city>"}'

# 3. Fetch the checklist read model
curl -s http://localhost:8000/api/visits/<visit_id>/checklist-y \
  -H 'Authorization: Bearer <session-token>'
```

`project_scope` values: `pv`, `heat_pump`, `battery`, `wallbox`. `building_type` values: `sfh`, `mfh`, `semi_detached`, `terraced`, `commercial` (`app/contracts/common.py`).
