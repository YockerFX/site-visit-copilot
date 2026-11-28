# Spec 06: Backend Adapters, Teammate Contract Alignment, and Offline Sync

**Wave:** 2C (Runs in parallel with Specs 02 and 04)
**Branch:** `feat/ios-sync-adapters`
**Owned Paths:** `ios/SiteVisit/Services/API/`, `ios/SiteVisit/Services/DTO/`, `ios/SiteVisit/Services/Adapters/`, `ios/SiteVisit/Services/OfflineQueue/`, `ios/SiteVisit/Services/Mock/`, `ios/SiteVisit/Resources/DemoPhotos/`
**Dependencies:** Spec 01 (`Models/`, `Services/Protocols/`)

## 1. Goal

Implement the full data layer behind Spec 01 service protocols so the iOS app works in two seamless modes:
1. **Standalone Offline Demo Mode (Default):** Realistic local visits, job-type checklists, curated demo photos, and simulated AI verification with zero network required.
2. **Live Teammate Backend Mode:** Clean HTTP client + DTO/Adapter layer connecting to the team's FastAPI backend (`Matteo UI/UX Contracts v1.0.0` and `r00tnomade AI Layer`), with local-first disk persistence and automatic offline retry.

## 2. Teammate Endpoint Mapping (`Services/API/APIEndpoints.swift`)

Our team backend exposes two complementary route sets. Isolate all paths inside `APIEndpoints.swift` and map responses inside `Services/Adapters/`:

| iOS Domain Action | Primary Endpoint | Fallback / Paired Endpoint | Contract Owner |
|---|---|---|---|
| Fetch home visit list | `GET /api/visits` | — | Matteo v1.0.0 (`VisitSummaryView[]`) |
| Fetch object brief & existing data | `GET /api/visits/{id}/checklist-y` | `GET /api/visits/{id}` | Matteo v1.0.0 (`ChecklistYView`) |
| Fetch job-type checklist | `GET /api/visits/{id}/packet` | `GET /api/visits/{id}/checklist-y` | r00tnomade (`VisitPacket`) / Matteo (`ChecklistYView`) |
| Submit batch (photos + audio + answers + on-device drafts) | `POST /api/visits/{id}/sync` | `POST /api/visits/{id}/photos` | r00tnomade (`SyncBatch`) / Sami (`photos`) |
| Fetch verification follow-ups & risk flags | `GET /api/visits/{id}/followups` + `GET /api/visits/{id}/checklist-y` | `GET /api/visits/{id}` | r00tnomade (`FollowUp[]`) + Matteo (`FlagView[]`) |
| Confirm / dismiss risk flag | `PATCH /api/visits/{id}/flags/{flag_id}` | — | Matteo v1.0.0 (`FlagPatchRequest`) |
| Human edit / override item | `PATCH /api/visits/{id}/items/{item_id}` | — | Matteo v1.0.0 (`ItemPatchRequest`) |
| Complete visit / Force Pass | `POST /api/visits/{id}/submit` | Local queue + flag/note patch | Coordination item (Section 4) |

### Required HTTP Headers

Send these headers on every live request:
- `Content-Type: application/json` (or `multipart/form-data; boundary=...` for uploads)
- `X-Client-Surface: ios`
- `X-Request-Id: <UUIDv4>`
- `Idempotency-Key: <stable client UUID>` on every `POST` and `PATCH` write

## 3. DTO and Adapter Layer (`Services/DTO/` & `Services/Adapters/`)

Keep external snake_case JSON structs strictly inside `Services/DTO/`. Never import or reference DTO types in Views or ViewModels (`ADR-003`).

### 3.1 Matteo v1.0.0 DTOs (`MatteoContractsDTO.swift`)

Decode exact frozen `v1.0.0` payloads:
- `VisitSummaryDTO`: `visit_id`, `checklist_id`, `postal_code`, `city`, `era_bucket`, `project_scope`, `building_type`, `vnb_name`, `open_flags_count`, `post_visit_action`, `sync_state`.
- `ChecklistYDTO`: `contract_version`, `visit_id`, `checklist_id`, `visit_revision`, `intake`, `blocks`, `flags`, `d3_insights`, `summary`.
- `D3InsightDTO`: `d3_fact_id`, `tier`, `title`, `posterior`, `ci_lower_95`, `cost_delta_eur_min`, `cost_delta_eur_max`, `norm_ref`, `action_prompt`, `status`.
- `FlagDTO`: `flag_id`, `reason`, `severity`, `title`, `detail`, `item_id`, `part_id`, `status`.
- `ItemPatchDTO`: `expected_item_revision`, `actor`, `action`, `part_id`, `text_value`, `selected_part_id`, `checked`, `attachment_ids`, `note`.
- `FlagPatchDTO`: `status`, `actor`, `resolution_note`.

### 3.2 AI Layer DTOs (`AILayerContractsDTO.swift`)

Decode and encode exact `site-visit-copilot/docs/API.md` payloads:
- `VisitPacketDTO`: `visit_id`, `form` (`zones[]` -> `slots[]`), `priors`, `rules`.
- `SyncBatchDTO`: `client_batch_id`, `answers[]` (`client_id`, `slot_id`, `value` typed JSON number/bool/string, `captured_at`), `photos[]` (`client_id`, `slot_id`, `filename`, `captured_at`, `sharpness`, `quality_issues`), `audio[]` (`client_id`, `zone_id`, `filename`, `duration_s`, `captured_at`), `draft_facts[]` (`source = "on_device"`, `validated = false`).
- `SyncResponseDTO`: `accepted`, `followups`.
- `FollowUpDTO`: `id`, `item_id`, `slot_id`, `zone_id`, `kind` (`retake | photo | question | confirm`), `prompt_de`, `reason`, `why_de`, `priority`, `answer_type`, `choices`.

### 3.3 Pure Mapping Adapters (`Services/Adapters/`)

| Adapter File | Mapping Responsibility |
|---|---|
| `VisitAdapter.swift` | Maps `VisitSummaryDTO` -> `VisitSummary`, and `ChecklistYDTO` -> `ObjectBrief` (respecting silent-by-default: empty `d3_insights` maps to empty `priorRiskHints`). |
| `ChecklistAdapter.swift` | Maps `VisitPacketDTO` (preferred) OR `ChecklistYDTO` (`blocks -> segments -> items`) -> `AuditChecklist`. Maps slot IDs (`meter_cabinet_open`, `main_fuse_label`, `roof_overview_1`, `heater_nameplate`, `hak_photo`, `hp_outdoor`) to `EquipmentCategory` so Auto Mode can match live detections. |
| `VerificationAdapter.swift` | Combines `FollowUpDTO[]` and open `FlagDTO[]` into one deduplicated `VerificationResult` with clean `retakePhoto`, `missingItem`, `riskFlag`, and `conflict` buckets. |
| `SyncBatchEncoder.swift` | Encodes `AuditChecklist` + `CapturedPhoto[]` + `AudioNote[]` + `OnDeviceDraftFact[]` into `SyncBatchDTO`. Preserves exact primitive types (`Double` for numbers, `Bool` for booleans, exact label `String` for choices). |

## 4. Small Backend Coordination Items

Track these two small backend additions when connecting to the team server:
1. **Force Pass / Field Exception Submission:** `POST /api/visits/{id}/submit` accepting `{ "submission_completeness": "complete" | "exception", "exception_reason": "...", "overridden_issue_ids": [...] }` (matches `submissionCompleteness: "exception"` in `site-visit-copilot/backoffice/src/data/demoVisits.ts`). If the backend endpoint returns `404` during hackathon integration, the adapter gracefully falls back to `PATCH /api/visits/{id}/flags/{flag_id}` with `resolution_note` and marks local completion.
2. **Job-Type Checklist Fetch:** Support `?job_types=pv,heat_pump` query hint on `GET /api/visits/{id}/packet` if the server does not already pre-bind `checklist_id`.

## 5. Offline Queue and Media Hygiene (`Services/OfflineQueue/`)

### 5.1 Local Storage Layout

Store all offline data inside `Application Support/SiteVisitData/`:
- `checklists/<visitId>.json` — Persisted job-type `AuditChecklist` locked for the full visit.
- `sessions/<visitId>.json` — Persisted `CapturedPhoto[]`, `AudioNote[]`, and `OnDeviceDraftFact[]`.
- `media/<clientUUID>.jpg` and `media/<clientUUID>.m4a` — Local captured files.
- `queue/manifest.json` — Pending `PendingUploadJob[]` written atomically (`.atomic`).

### 5.2 Media Preprocessing and Security Rules

Before writing or uploading any photo:
1. Strip all EXIF / GPS / camera metadata by re-rendering the JPEG via `CGImageDestination` without EXIF/GPS dictionaries (satisfies AI layer security rule 5.1.4).
2. Cap longest image dimension to `2048 px` at JPEG quality `0.85` (stays well under the `15 MiB` backend limit).
3. Reject any filename starting with `._` (AppleDouble filter per Matteo contract).

### 5.3 Automatic Retry with `NWPathMonitor`

1. Monitor network path changes via `NWPathMonitor`.
2. When `isOnline == true` (and `Settings.simulateOffline == false`), flush pending jobs in FIFO order using each job's stable `clientUUID` as `Idempotency-Key`.
3. Retry transient failures (`URLError`, HTTP `429`, `500`, `503`) with exponential backoff (`2 s`, `4 s`, `8 s`, `16 s`, max `60 s`).
4. Never delete local media until the server returns an explicit `2xx` ACK for that `clientUUID`.

## 6. Standalone Mock and Demo Data Service (`Services/Mock/`)

Provide `MockVisitService` implementing `VisitRepository`, `ChecklistService`, and `AuditSyncService` so the iOS app demos end-to-end with zero server:

### 6.1 Seeded Demo Visits

| Visit ID | Address | Job Types | Pre-Visit State | Simulated Backend Review Trap |
|---|---|---|---|---|
| `demo-lindenweg` | `Lindenweg 7, 86150 Augsburg` | `Solar PV`, `Battery`, `Heat Pump` | Returning / pre-informed (1968 house, VDE-AR-N 4100 + asbestos D3 hints, homeowner notes) | Returns 1 blurry photo retake, 1 missing HAK photo, 1 asbestos roof flag, 1 hot-water conflict; clears items when retaken or supports Force Pass |
| `demo-sonnenallee` | `Sonnenallee 12, 80331 Munich` | `Heat Pump` | **First technical visit — zero prior site data** (`hasCollectedData == false`; only job type and short job description) | Verifies missing outdoor unit photo if skipped; passes cleanly once captured |
| `demo-neubauweg` | `Neubauweg 4, 86159 Augsburg` | `Solar PV`, `Wallbox` | Modern 2021 build (silent-by-default: zero D3 risk warnings) | Passes cleanly on first submit once required photos exist |

### 6.2 Bundled Demo Photos (`ios/SiteVisit/Resources/DemoPhotos/`)

Bundle 6 lightweight curated JPEGs copied from `data/images/` (roof overview, corrugated roof close-up, old meter cabinet, heating boiler, blurry basement, house connection box) for the Simulator and stage Demo Photo Picker.

## 7. Unit Tests (`ios/SiteVisitTests/Adapters/` & `OfflineQueue/`)

Add JSON fixture files under `ios/SiteVisitTests/Fixtures/` mirroring real payloads from Matteo v1.0.0 and `site-visit-copilot/docs/API.md`:

1. `VisitAdapterTests.swift`: Decodes `VisitSummaryDTO` and `ChecklistYDTO`; verifies silent-by-default empty `d3_insights`; verifies missing pre-visit fields map to `hasCollectedData == false`.
2. `ChecklistAdapterTests.swift`: Maps both `VisitPacketDTO` and `ChecklistYDTO` into `AuditChecklist` with accurate `EquipmentCategory` tags.
3. `VerificationAdapterTests.swift`: Combines `FollowUpDTO[]` and `FlagDTO[]` into grouped `retakeIssues`, `missingIssues`, and `riskAndConflictIssues`.
4. `SyncBatchEncoderTests.swift`: Preserves numeric, boolean, and choice value types and marks all `draft_facts` with `source = "on_device"` and `validated = false`.
5. `OfflineQueueServiceTests.swift`: Persists jobs across re-instantiation, strips EXIF metadata from test JPEG data, rejects `._*` filenames, preserves client UUID on retry, and marks jobs synced after `2xx` mock response.
6. `MockVisitServiceTests.swift`: Confirms all 3 demo visits load, persist checklists locally, and return expected verification transitions.

## 8. Verification

1. Run `./ios/cli sync && ./ios/cli check && ./ios/cli test`.
2. Verify all adapter, EXIF stripping, offline queue, and mock service unit tests pass cleanly with zero network access.
