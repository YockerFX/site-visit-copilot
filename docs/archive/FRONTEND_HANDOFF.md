# Frontend & Co-pilot Engineering Handoff (Frozen Contract v1.0.0)

> **Owner:** Matteo Mio (`app/contracts/` + `app/pipeline/` + ClickHouse `D3` Engine)
> **Consumers:** **Vlad** (Part 1 — Backoffice & Mobile UI/UX) · **Sami** (Part 2 — Co-pilot, Vision, Photos, Voice, Chat, Transcripts)
> **Source of Truth in Python:** [`app/contracts/common.py`](../../app/contracts/common.py), [`app/contracts/reonic_schema.py`](../../app/contracts/reonic_schema.py), [`app/contracts/ui_views.py`](../../app/contracts/ui_views.py), [`app/contracts/d2_ingest.py`](../../app/contracts/d2_ingest.py)
> **Reonic UUID Map:** [`app/mappings/reonic_h360_offer_en.json`](../../app/mappings/reonic_h360_offer_en.json) (76 items, 18 `ImagePart` slots, 8 exact Block 2 <-> Block 3 deduplicated canonical keys)

Every TypeScript interface and JSON example below is mirrored **1-to-1** from the frozen v1.0.0 Pydantic v2 models. You can build and mock your entire UI and Co-pilot independently today with zero backend blocking.

---

## Global Transport, CORS & Security Rules (Applies to Both Vlad & Sami)

- **Default Dev Origins (`ALLOWED_ORIGINS`):** `http://localhost:5173`, `http://localhost:3000` (credentials enabled, wildcard `*` forbidden for Aikido compliance).
- **Allowed Request Headers:** `Authorization`, `Content-Type`, `Idempotency-Key`, `Last-Event-ID`, `X-Request-Id`, `X-Client-Surface`.
- **Server Security Headers:** `Permissions-Policy: camera=(self), microphone=(self), geolocation=()` (camera & mic explicitly allowed on same-origin PWA), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`.
- **Upload Magic-Byte Validation (`app/security.py`):**
  - **Images / PDFs (`<= 15 MiB`):** `.jpg`/`.jpeg` (`image/jpeg`), `.png` (`image/png`), `.webp` (`image/webp`), `.heic` (`image/heic`), `.pdf` (`application/pdf`).
  - **Audio (`<= 25 MiB`):** `.ogg` (`audio/ogg`), `.webm` (`audio/webm`), `.wav` (`audio/wav`), `.mp3` (`audio/mpeg`), `.m4a` (`audio/mp4`).
  - Files starting with `._` (macOS AppleDouble sidecars), empty payloads, or spoofed MIME/extension mismatches are rejected with `400`/`415` `ApiErrorResponse`.
- **PII Hygiene:** Never log or send raw `customer_dob`, `street_address`, `customer_name`, `phone`, or `email` into analytics or URL query params. The backend redacts these keys automatically in logs.

---

# Part 1 — For Vlad (UI/UX — Backoffice & Mobile Screens)

## 1.1 Copy-Paste TypeScript Interfaces (`types/reonic-pipeline.ts`)

Mirrors `app/contracts/common.py`, `app/contracts/reonic_schema.py`, and `app/contracts/ui_views.py` 1-to-1:

```ts
export const CONTRACT_VERSION = "1.0.0" as const;

// --- Shared Enums (app/contracts/common.py) ---

export type FieldStatus =
  | "filled"
  | "needs_human"
  | "missing"
  | "not_applicable"
  | "hidden";

export type ReviewReason =
  | "conflict"
  | "post_edit_evidence_conflict"
  | "hazard"
  | "low_confidence"
  | "signature_required"
  | "door_closed"
  | "d3_supposition"
  | "retake_recommended";

export type SyncState = "captured_offline" | "syncing" | "synced";

export type ItemOrigin = "reonic_template" | "d3_injected";

export type EraBucket =
  | "pre_1919"
  | "1919_1948"
  | "1949_1957"
  | "1958_1968"
  | "1969_1978"
  | "1979_1983"
  | "1984_1994"
  | "1995_2001"
  | "2002_2009"
  | "2010_plus";

export type ProjectScope = "pv" | "heat_pump" | "battery" | "wallbox";

export type BuildingType =
  | "sfh"
  | "mfh"
  | "semi_detached"
  | "terraced"
  | "commercial";

export type D3InsightTier =
  | "RISK_PRIOR"
  | "SUPPOSITION_CHECK"
  | "VNB_TAB_PROFILE"
  | "ACOUSTIC_CHECK";

export type PostVisitAction =
  | "auto_approve"
  | "planner_review"
  | "homeowner_magic_link"
  | "revisit";

// --- Reonic Schema Literals (app/contracts/reonic_schema.py) ---

export type ChecklistParentType =
  | "h360Request"
  | "h360Offer"
  | "h360Installation"
  | "b360Request"
  | "b360Offer"
  | "b360Installation"
  | "electricalRequest"
  | "electricalOffer"
  | "electricalInstallation";

export type ChecklistItemType =
  | "Checkbox"
  | "Radio"
  | "Image"
  | "Freetext"
  | "Signature"
  | "Title"
  | "Description"
  | "PlannedLayout"
  | "Datasheets"
  | "ComponentList"
  | "CircuitPlan";

// --- D1 Intake (POST /api/visits, POST /api/d3/preview) ---

export interface D1Intake {
  /** Strict 5-digit German postal code (/^\d{5}$/). Alias "plz" also accepted. */
  postal_code: string;
  /** Integer 1850..2026. Required unless era_bucket is provided. */
  construction_year?: number | null;
  /** Required unless construction_year is provided; if both sent, they MUST agree. */
  era_bucket?: EraBucket | null;
  /** Non-empty array of technologies. Duplicates are deduped server-side. */
  project_scope: ProjectScope[];
  /** Defaults to "sfh". */
  building_type?: BuildingType;
  street_address?: string | null;
  city?: string | null;
  lat?: number | null;
  lon?: number | null;
  /** Distance to nearest neighbour window in meters (>0, <=500) for SQL TA Laerm check. */
  hp_neighbour_distance_m?: number | null;
  /** Defaults to "single_wall". */
  hp_placement?: "free_field" | "single_wall" | "corner";
  hp_archetype_id?: string | null;
  /** Defaults to "reonic_h360_offer_en". */
  checklist_id?: string;
  visit_label?: string | null;
}

// --- Provenance, D3 Insights & Pipeline Traces (app/contracts/ui_views.py) ---

export interface ProvenanceBadge {
  source_type:
    | "photo"
    | "transcript"
    | "voice_note"
    | "chat"
    | "d1_intake"
    | "d3_prior"
    | "human_edit"
    | "rule_engine";
  source_id: string;
  label: string;
  quote?: string | null;
  time_seconds?: number | null;
  speaker?: string | null;
  photo_id?: string | null;
  confidence?: number | null;
  captured_at?: string | null; // ISO-8601 UTC
}

export interface FlywheelProvenance {
  alpha_prior: number;
  live_verified_count: number;
  posterior_before: number; // 0..1
  posterior_after: number; // 0..1
}

export interface D3InsightCard {
  d3_fact_id: string;
  tier: D3InsightTier;
  title: string;
  gitter_id_1km?: string | null;
  vnb_mastr_id?: string | null;
  vnb_name?: string | null;
  posterior: number; // 0..1
  ci_lower_95: number; // 0..1
  sample_n: number;
  prior_source: string;
  compiled_decision_q_ids: string[];
  cost_delta_eur_min: number;
  cost_delta_eur_max: number;
  delay_weeks_max: number;
  norm_ref?: string | null;
  action_prompt: string;
  linked_item_ids: string[];
  flywheel_provenance?: FlywheelProvenance | null;
  status: "active" | "confirmed" | "dismissed" | "suppressed_silent_default";
  acoustic_db_a_margin?: number | null;
}

export interface CompiledDecisionQuestion {
  q_id: string; // 1..64 chars
  q_type: "noul" | "choice" | "score";
  instructions: string;
  criteria: string | string[] | Record<string, string>;
  rule_code: string;
  always_on_safety: boolean;
  target_item_ids: string[];
  target_part_ids: string[];
  canonical_key?: string | null;
}

export interface CompiledDecisionBatch {
  visit_id: string;
  plz: string;
  gitter_id_1km?: string | null;
  era_bucket: EraBucket;
  vnb_mastr_id?: string | null;
  vnb_name?: string | null;
  silent_by_default: boolean;
  questions: CompiledDecisionQuestion[];
  insights: D3InsightCard[];
  server_elapsed_ms: number;
  engine_mode: string; // "cloud" | "local" | "fallback_json" | "in_memory_fallback"
}

export interface PipelineStageTrace {
  stage: string;
  status: "ok" | "skipped" | "fallback" | "error";
  elapsed_ms: number;
  model_used?: string | null;
  detail?: string | null;
  timestamp: string; // ISO-8601 UTC
}

// --- Checklist Y Hierarchy ---

export interface CanonicalFactView {
  fact_id: string;
  canonical_key: string;
  value: unknown;
  normalized_value?: string | null;
  confidence: number;
  source_priority: number; // 1..5
  locked_by_user: boolean;
  provenance: ProvenanceBadge[];
  linked_item_ids: string[];
  conflict_fact_ids: string[];
  updated_at: string;
}

export interface PartStateView {
  part_id: string;
  label: string;
  required: boolean;
  status: FieldStatus;
  checked?: boolean | null;
  attachment_ids: string[];
  max_attachments?: number | null;
  allowed_attachment_type?: string | null;
  fact_id?: string | null;
  confidence?: number | null;
  provenance: ProvenanceBadge[];
  review_reasons: ReviewReason[];
}

export interface ItemView {
  item_id: string;
  item_type: ChecklistItemType;
  title: string;
  description: string;
  origin: ItemOrigin;
  canonical_key?: string | null;
  required: boolean;
  visible: boolean;
  status: FieldStatus;
  item_revision: number; // >= 1
  locked_by_user: boolean;
  selected_part_id?: string | null;
  text_value?: string | null;
  parts: PartStateView[];
  fact_id?: string | null;
  confidence?: number | null;
  review_reasons: ReviewReason[];
  provenance: ProvenanceBadge[];
  d3_insight_ids: string[];
  locks_segment: boolean;
  signing_person_type?: "User" | "Customer" | "Other" | null;
  sync_state: SyncState;
}

export interface SegmentView {
  segment_index: number;
  name: string;
  text_color: string;
  background_color: string;
  visible: boolean;
  completed: boolean;
  locked: boolean;
  filled_count: number;
  required_count: number;
  needs_human_count: number;
  missing_required_count: number;
  items: ItemView[];
}

export interface BlockView {
  block_index: number;
  name: string;
  text_color: string;
  background_color: string;
  visible: boolean;
  filled_count: number;
  required_count: number;
  needs_human_count: number;
  missing_required_count: number;
  segments: SegmentView[];
}

export interface FlagView {
  flag_id: string;
  visit_id: string;
  reason: ReviewReason;
  severity: "info" | "warning" | "critical";
  title: string;
  detail: string;
  item_id?: string | null;
  part_id?: string | null;
  d3_fact_id?: string | null;
  rule_code?: string | null;
  status: "open" | "confirmed" | "dismissed" | "resolved";
  resolved_by?: string | null;
  resolved_at?: string | null;
  resolution_note?: string | null;
  provenance: ProvenanceBadge[];
  flywheel_provenance?: FlywheelProvenance | null;
}

export interface VisitSummaryView {
  visit_id: string;
  checklist_id: string;
  postal_code: string;
  city?: string | null;
  era_bucket: EraBucket;
  project_scope: ProjectScope[];
  building_type: BuildingType;
  vnb_name?: string | null;
  created_at: string;
  updated_at: string;
  total_items: number;
  filled_items: number;
  needs_human_items: number;
  missing_required_items: number;
  open_flags_count: number;
  post_visit_action: PostVisitAction;
  sync_state: SyncState;
}

export interface ChecklistYView {
  contract_version: string; // "1.0.0"
  visit_id: string;
  checklist_id: string;
  checklist_type: ChecklistParentType;
  visit_revision: number;
  intake: D1Intake;
  blocks: BlockView[];
  canonical_facts: CanonicalFactView[];
  flags: FlagView[];
  d3_insights: D3InsightCard[];
  compiled_batch?: CompiledDecisionBatch | null;
  pipeline_traces: PipelineStageTrace[];
  post_visit_action: PostVisitAction;
  homeowner_followup_draft?: string | null;
  summary: VisitSummaryView;
  generated_at: string;
}

// --- Write Contracts (PATCH) ---

export interface ItemPatchRequest {
  expected_item_revision: number; // Optimistic lock (>= 1)
  actor?: "consultant" | "planner" | "homeowner";
  action: "set_value" | "mark_not_applicable" | "clear" | "unlock" | "sign";
  /** Target CheckboxPart or ImagePart UUID (required when patching multi-part items). */
  part_id?: string | null;
  /** Freetext value (Markdown). */
  text_value?: string | null;
  /** RadioPart UUID (NEVER send display label text for Radio!). */
  selected_part_id?: string | null;
  /** CheckboxPart boolean value. */
  checked?: boolean | null;
  /** Uploaded photo/PDF IDs for ImagePart. */
  attachment_ids?: string[] | null;
  /** Required when action === "sign" on SignatureItem. */
  signer_name?: string | null;
  note?: string | null;
}

export interface FlagPatchRequest {
  status: "confirmed" | "dismissed" | "resolved";
  actor?: "consultant" | "planner";
  resolution_note?: string | null;
  override_item_id?: string | null;
  override_part_id?: string | null;
  override_value?: string | null;
}

// --- SSE & Error Contracts ---

export interface SSEEventPayload {
  event_type:
    | "y_delta"
    | "d3_update"
    | "flag_update"
    | "photo_processed"
    | "sync_ack"
    | "heartbeat";
  visit_id: string;
  visit_revision: number;
  changed_item_ids: string[];
  changed_flag_ids: string[];
  d3_insights: D3InsightCard[];
  flywheel_provenance?: FlywheelProvenance | null;
  message?: string | null;
  emitted_at: string;
}

export interface ApiErrorResponse {
  error_code: string;
  message: string;
  detail?: Record<string, unknown> | null;
  request_id?: string | null;
}

// --- Zero-Leakage Reonic Export (GET /api/visits/{id}/export/reonic) ---

export type ReonicExportAnswer =
  | { type: "Radio"; selectedPartId: string | null; notApplicable: boolean }
  | { type: "Freetext"; text: string | null; notApplicable: boolean }
  | {
      type: "Checkbox";
      parts: Record<string, { checked: boolean; notApplicable: boolean }>;
    }
  | {
      type: "Image";
      parts: Record<string, { attachmentIds: string[]; notApplicable: boolean }>;
    }
  | { type: "Signature"; signed: boolean; signerName: string | null };

export interface ReonicStrictExport {
  checklistType: ChecklistParentType;
  templateName?: string | null;
  /** Keys are strictly verbatim Reonic Checklist X item UUIDs. Zero D3 leakage. */
  answers: Record<string, ReonicExportAnswer>;
}
```

---

## 1.2 What Vlad MUST Send Us (Input Precision Guardrails)

| Guardrail | Exact Rule | What Happens If Violated |
|---|---|---|
| **5-Digit PLZ** | `postal_code` must match `/^\d{5}$/` (e.g., `"86150"`, `"86316"`, `"10115"`). Keep leading zeros (`"01067"`). | HTTP `422` validation error; VNB lookup (`swa Netze` vs `LEW` vs `Stromnetz Berlin`) fails without 5 digits. |
| **Era Resolution** | Send `construction_year` (`1850..2026`) **OR** one of the 10 canonical `EraBucket` enums (`pre_1919`, `1919_1948`, `1949_1957`, `1958_1968`, `1969_1978`, `1979_1983`, `1984_1994`, `1995_2001`, `2002_2009`, `2010_plus`). If sending **both**, they MUST agree (e.g., `1968` -> `1958_1968`). | HTTP `422` (`era_bucket conflicts with construction_year`). |
| **Project Scope** | `project_scope` must contain at least 1 value from `["pv", "heat_pump", "battery", "wallbox"]`. | HTTP `422`. |
| **Optimistic Locking & Idempotency** | Every `PATCH /api/visits/{id}/items/{item_id}` MUST include `expected_item_revision` (from `ItemView.item_revision`) AND an `Idempotency-Key: <uuid>` HTTP header. | HTTP `409 Conflict` if stale revision (UI should refetch `ChecklistYView` and show diff). |
| **Exact Reonic Part UUIDs** | For `Radio`: send `selected_part_id` UUID (e.g. `"60547455-9b00-432e-81f4-38548958e783"` for *Frankfurt pan tile*), NEVER the display text. For `Checkbox` and `Image`: send `part_id` UUID + `checked` / `attachment_ids`. | HTTP `400` unknown part UUID; breaks zero-leakage Reonic export. |
| **Signature Guard** | **NEVER** auto-fill or AI-confirm `SignatureItem`. Only send `action: "sign"` with `signer_name` after an explicit human tap/signature stroke on device. | Pipeline rejects automated signatures; `SignatureItem` stays `needs_human` (`signature_required`). |
| **Offline Overlay Separation** | **NEVER** overwrite server `ItemView.status` (`filled \| needs_human \| missing \| not_applicable \| hidden`) with client offline state. Track local dirty/queued status exclusively via `sync_state: "captured_offline" \| "syncing" \| "synced"`. | Prevents stale offline UI state from clobbering server conflict/hazard flags. |

---

## 1.3 What WE Send Vlad (Ready-to-Paste Mock JSON Payloads)

### (a) `POST /api/visits` Response (Instant `<5 ms` ClickHouse `D3` Compilation)

```json
{
  "contract_version": "1.0.0",
  "visit_id": "vis_86150_demo_01",
  "checklist_id": "reonic_h360_offer_en",
  "checklist_type": "h360Offer",
  "visit_revision": 1,
  "intake": {
    "postal_code": "86150",
    "construction_year": 1968,
    "era_bucket": "1958_1968",
    "project_scope": ["pv", "heat_pump"],
    "building_type": "sfh",
    "city": "Augsburg",
    "hp_neighbour_distance_m": 4.2,
    "hp_placement": "single_wall",
    "checklist_id": "reonic_h360_offer_en",
    "visit_label": "Augsburg 1968 SFH — PV + Heat Pump"
  },
  "compiled_batch": {
    "visit_id": "vis_86150_demo_01",
    "plz": "86150",
    "gitter_id_1km": "CRS3035RES1000mN2807000E4387000",
    "era_bucket": "1958_1968",
    "vnb_mastr_id": "SNB935578300972",
    "vnb_name": "swa Netze",
    "silent_by_default": false,
    "questions": [
      {
        "q_id": "q_vde4100_apz_rfz",
        "q_type": "noul",
        "instructions": "Inspect the open meter cabinet photo for a dedicated APZ field and SLS switch.",
        "criteria": "Cabinet lacks APZ/RfZ compartment or has pre-2019 wiring under swa Netze strict TAB.",
        "rule_code": "VDE4100-APZ-RFZ",
        "always_on_safety": false,
        "target_item_ids": ["9e18fc3f-02f8-4064-bc94-9179ee9393de"],
        "target_part_ids": ["fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5"],
        "canonical_key": "electrical.meter_cabinet_replacement"
      },
      {
        "q_id": "q_trgs519_corrugated",
        "q_type": "noul",
        "instructions": "Inspect roof photos for grey corrugated fiber-cement sheets (Eternit).",
        "criteria": "Corrugated fiber-cement roofing visible (pre-1993 asbestos risk, TRGS 519).",
        "rule_code": "TRGS519-CORRUGATED",
        "always_on_safety": true,
        "target_item_ids": ["d9a11fbf-48f0-41ce-a06a-4ff3ad12a64b"],
        "target_part_ids": ["842e9534-7f80-452a-b4af-4f8159b44e9a"],
        "canonical_key": "pv.roof_tile_type"
      }
    ],
    "insights": [
      {
        "d3_fact_id": "d3_86150_vde4100_apz",
        "tier": "SUPPOSITION_CHECK",
        "title": "Meter cabinet APZ/RfZ upgrade likely (swa Netze strict TAB)",
        "gitter_id_1km": "CRS3035RES1000mN2807000E4387000",
        "vnb_mastr_id": "SNB935578300972",
        "vnb_name": "swa Netze",
        "posterior": 0.75,
        "ci_lower_95": 0.46,
        "sample_n": 10,
        "prior_source": "zensus_prior_bootstrap",
        "compiled_decision_q_ids": ["q_vde4100_apz_rfz"],
        "cost_delta_eur_min": 2500,
        "cost_delta_eur_max": 4500,
        "delay_weeks_max": 6,
        "norm_ref": "VDE-AR-N 4100 / swa Netze TAB",
        "action_prompt": "Open meter cabinet door and capture full interior + SLS switch.",
        "linked_item_ids": [
          "9b1143a1-f60c-4c6a-8344-c20a9f6817ee",
          "9e18fc3f-02f8-4064-bc94-9179ee9393de"
        ],
        "flywheel_provenance": {
          "alpha_prior": 10.0,
          "live_verified_count": 0,
          "posterior_before": 0.75,
          "posterior_after": 0.75
        },
        "status": "active",
        "acoustic_db_a_margin": null
      }
    ],
    "server_elapsed_ms": 2.4,
    "engine_mode": "cloud"
  },
  "summary": {
    "visit_id": "vis_86150_demo_01",
    "checklist_id": "reonic_h360_offer_en",
    "postal_code": "86150",
    "city": "Augsburg",
    "era_bucket": "1958_1968",
    "project_scope": ["pv", "heat_pump"],
    "building_type": "sfh",
    "vnb_name": "swa Netze",
    "created_at": "2026-11-28T18:10:00Z",
    "updated_at": "2026-11-28T18:10:00Z",
    "total_items": 76,
    "filled_items": 0,
    "needs_human_items": 8,
    "missing_required_items": 29,
    "open_flags_count": 1,
    "post_visit_action": "planner_review",
    "sync_state": "synced"
  },
  "generated_at": "2026-11-28T18:10:00Z"
}
```

### (b) `GET /api/visits/{id}/checklist-y` Response (Filled, Conflict, `d3_injected`, Signature, Multi-Part Checkbox/Image)

```json
{
  "contract_version": "1.0.0",
  "visit_id": "vis_86150_demo_01",
  "checklist_id": "reonic_h360_offer_en",
  "checklist_type": "h360Offer",
  "visit_revision": 4,
  "intake": {
    "postal_code": "86150",
    "construction_year": 1968,
    "era_bucket": "1958_1968",
    "project_scope": ["pv", "heat_pump"],
    "building_type": "sfh",
    "city": "Augsburg",
    "hp_neighbour_distance_m": 4.2,
    "hp_placement": "single_wall",
    "checklist_id": "reonic_h360_offer_en"
  },
  "blocks": [
    {
      "block_index": 0,
      "name": "PV",
      "text_color": "#000000",
      "background_color": "#FFF6D6",
      "visible": true,
      "filled_count": 11,
      "required_count": 16,
      "needs_human_count": 3,
      "missing_required_count": 2,
      "segments": [
        {
          "segment_index": 2,
          "name": "PV: Roof planning",
          "text_color": "#000000",
          "background_color": "#FFFFFF",
          "visible": true,
          "completed": false,
          "locked": false,
          "filled_count": 3,
          "required_count": 5,
          "needs_human_count": 1,
          "missing_required_count": 1,
          "items": [
            {
              "item_id": "d9a11fbf-48f0-41ce-a06a-4ff3ad12a64b",
              "item_type": "Radio",
              "title": "Tile type",
              "description": "",
              "origin": "reonic_template",
              "canonical_key": "pv.roof_tile_type",
              "required": true,
              "visible": true,
              "status": "filled",
              "item_revision": 2,
              "locked_by_user": false,
              "selected_part_id": "60547455-9b00-432e-81f4-38548958e783",
              "text_value": null,
              "parts": [
                {
                  "part_id": "60547455-9b00-432e-81f4-38548958e783",
                  "label": "Frankfurt pan tile",
                  "required": false,
                  "status": "filled",
                  "checked": true,
                  "attachment_ids": [],
                  "fact_id": "fact_roof_tile_01",
                  "confidence": 0.94,
                  "provenance": [
                    {
                      "source_type": "photo",
                      "source_id": "pho_roof_03",
                      "label": "Roof close-up (photo_03)",
                      "photo_id": "pho_roof_03",
                      "confidence": 0.94
                    }
                  ],
                  "review_reasons": []
                }
              ],
              "fact_id": "fact_roof_tile_01",
              "confidence": 0.94,
              "review_reasons": [],
              "provenance": [
                {
                  "source_type": "photo",
                  "source_id": "pho_roof_03",
                  "label": "Roof tile close-up",
                  "photo_id": "pho_roof_03",
                  "confidence": 0.94
                },
                {
                  "source_type": "transcript",
                  "source_id": "seg_42",
                  "label": "Transcript 04:12",
                  "quote": "That is concrete Frankfurt pan tile from the 90s re-roofing.",
                  "time_seconds": 252.0,
                  "speaker": "Speaker 1",
                  "confidence": 0.91
                }
              ],
              "d3_insight_ids": [],
              "locks_segment": false,
              "signing_person_type": null,
              "sync_state": "synced"
            }
          ]
        },
        {
          "segment_index": 3,
          "name": "PV: Meter cabinet",
          "text_color": "#000000",
          "background_color": "#FFFFFF",
          "visible": true,
          "completed": false,
          "locked": false,
          "filled_count": 1,
          "required_count": 3,
          "needs_human_count": 3,
          "missing_required_count": 0,
          "items": [
            {
              "item_id": "9b1143a1-f60c-4c6a-8344-c20a9f6817ee",
              "item_type": "Image",
              "title": "Photos of the meter cabinet",
              "description": "",
              "origin": "reonic_template",
              "canonical_key": "electrical.meter_cabinet_open_photo",
              "required": true,
              "visible": true,
              "status": "filled",
              "item_revision": 2,
              "locked_by_user": false,
              "selected_part_id": null,
              "text_value": null,
              "parts": [
                {
                  "part_id": "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5",
                  "label": "Open meter cabinet",
                  "required": true,
                  "status": "filled",
                  "checked": null,
                  "attachment_ids": ["pho_meter_07"],
                  "max_attachments": 10,
                  "allowed_attachment_type": "Image",
                  "fact_id": "fact_meter_photo_01",
                  "confidence": 0.97,
                  "provenance": [
                    {
                      "source_type": "photo",
                      "source_id": "pho_meter_07",
                      "label": "Open meter cabinet (sharp)",
                      "photo_id": "pho_meter_07",
                      "confidence": 0.97
                    }
                  ],
                  "review_reasons": []
                }
              ],
              "fact_id": "fact_meter_photo_01",
              "confidence": 0.97,
              "review_reasons": [],
              "provenance": [],
              "d3_insight_ids": ["d3_86150_vde4100_apz"],
              "locks_segment": false,
              "signing_person_type": null,
              "sync_state": "synced"
            },
            {
              "item_id": "9e18fc3f-02f8-4064-bc94-9179ee9393de",
              "item_type": "Radio",
              "title": "Meter cabinet replacement",
              "description": "",
              "origin": "reonic_template",
              "canonical_key": "electrical.meter_cabinet_replacement",
              "required": true,
              "visible": true,
              "status": "needs_human",
              "item_revision": 3,
              "locked_by_user": false,
              "selected_part_id": "b174a574-ffc1-40ec-9b8d-82e9fa590dd1",
              "text_value": null,
              "parts": [
                {
                  "part_id": "b174a574-ffc1-40ec-9b8d-82e9fa590dd1",
                  "label": "Yes",
                  "required": false,
                  "status": "needs_human",
                  "checked": true,
                  "attachment_ids": [],
                  "fact_id": "fact_meter_repl_photo",
                  "confidence": 0.89,
                  "provenance": [],
                  "review_reasons": ["conflict"]
                },
                {
                  "part_id": "bdde3552-a080-4c8b-a9b9-3a5f892b9e06",
                  "label": "No",
                  "required": false,
                  "status": "missing",
                  "checked": false,
                  "attachment_ids": [],
                  "provenance": [],
                  "review_reasons": []
                },
                {
                  "part_id": "d9a266f2-2f5e-451f-abf5-cf68bcb8cda5",
                  "label": "Not sure",
                  "required": false,
                  "status": "missing",
                  "checked": false,
                  "attachment_ids": [],
                  "provenance": [],
                  "review_reasons": []
                }
              ],
              "fact_id": "fact_meter_repl_photo",
              "confidence": 0.89,
              "review_reasons": ["conflict"],
              "provenance": [
                {
                  "source_type": "photo",
                  "source_id": "pho_meter_07",
                  "label": "No APZ field / old Ferraris meter",
                  "photo_id": "pho_meter_07",
                  "confidence": 0.89
                },
                {
                  "source_type": "transcript",
                  "source_id": "seg_118",
                  "label": "Homeowner quote 11:05",
                  "quote": "The electrician said our cabinet is fine.",
                  "time_seconds": 665.0,
                  "speaker": "Speaker 2",
                  "confidence": 0.72
                }
              ],
              "d3_insight_ids": ["d3_86150_vde4100_apz"],
              "locks_segment": false,
              "signing_person_type": null,
              "sync_state": "synced"
            },
            {
              "item_id": "d3_check_vde4100_apz_rfz",
              "item_type": "Description",
              "title": "D3 Check: Verify swa Netze APZ/RfZ compartment (VDE-AR-N 4100)",
              "description": "Never exported to Reonic. Confirms EUR 2,500-4,500 cabinet upgrade scope.",
              "origin": "d3_injected",
              "canonical_key": null,
              "required": false,
              "visible": true,
              "status": "needs_human",
              "item_revision": 1,
              "locked_by_user": false,
              "selected_part_id": null,
              "text_value": null,
              "parts": [],
              "fact_id": null,
              "confidence": null,
              "review_reasons": ["d3_supposition"],
              "provenance": [
                {
                  "source_type": "d3_prior",
                  "source_id": "d3_86150_vde4100_apz",
                  "label": "ClickHouse D3 prior (75.0%, n=10)"
                }
              ],
              "d3_insight_ids": ["d3_86150_vde4100_apz"],
              "locks_segment": false,
              "signing_person_type": null,
              "sync_state": "synced"
            },
            {
              "item_id": "68c09b71-848e-4ce9-aa6e-0ef8574accba",
              "item_type": "Signature",
              "title": "Consultant's signature",
              "description": "",
              "origin": "reonic_template",
              "canonical_key": "sig.pv_meter_cabinet_consultant",
              "required": true,
              "visible": true,
              "status": "needs_human",
              "item_revision": 1,
              "locked_by_user": false,
              "selected_part_id": null,
              "text_value": null,
              "parts": [],
              "fact_id": null,
              "confidence": null,
              "review_reasons": ["signature_required"],
              "provenance": [],
              "d3_insight_ids": [],
              "locks_segment": true,
              "signing_person_type": "User",
              "sync_state": "synced"
            }
          ]
        }
      ]
    }
  ],
  "canonical_facts": [
    {
      "fact_id": "fact_enwg_14a_01",
      "canonical_key": "grid.enwg_14a_module",
      "value": "Module 1",
      "normalized_value": "module_1",
      "confidence": 0.92,
      "source_priority": 2,
      "locked_by_user": false,
      "provenance": [
        {
          "source_type": "transcript",
          "source_id": "seg_214",
          "label": "Transcript 19:40",
          "quote": "Let us register Module 1 flat reduction with swa Netze.",
          "time_seconds": 1180.0,
          "speaker": "Speaker 1"
        }
      ],
      "linked_item_ids": [
        "5b22bc4f-0c46-4db2-acca-80a4c1ad48a5",
        "493519fa-c6eb-463f-bc3b-1585317f8716"
      ],
      "conflict_fact_ids": [],
      "updated_at": "2026-11-28T18:14:22Z"
    }
  ],
  "flags": [
    {
      "flag_id": "flg_apz_01",
      "visit_id": "vis_86150_demo_01",
      "reason": "conflict",
      "severity": "critical",
      "title": "Meter cabinet replacement: photo vs homeowner conflict",
      "detail": "Open cabinet photo shows pre-2019 wiring without APZ field (swa Netze strict TAB); homeowner stated cabinet is fine.",
      "item_id": "9e18fc3f-02f8-4064-bc94-9179ee9393de",
      "part_id": "b174a574-ffc1-40ec-9b8d-82e9fa590dd1",
      "d3_fact_id": "d3_86150_vde4100_apz",
      "rule_code": "VDE4100-APZ-RFZ",
      "status": "open",
      "resolved_by": null,
      "resolved_at": null,
      "resolution_note": null,
      "provenance": [
        {
          "source_type": "photo",
          "source_id": "pho_meter_07",
          "label": "Open meter cabinet",
          "photo_id": "pho_meter_07",
          "confidence": 0.89
        }
      ],
      "flywheel_provenance": {
        "alpha_prior": 10.0,
        "live_verified_count": 0,
        "posterior_before": 0.75,
        "posterior_after": 0.75
      }
    }
  ],
  "d3_insights": [
    {
      "d3_fact_id": "d3_86150_vde4100_apz",
      "tier": "SUPPOSITION_CHECK",
      "title": "Meter cabinet APZ/RfZ upgrade likely (swa Netze strict TAB)",
      "gitter_id_1km": "CRS3035RES1000mN2807000E4387000",
      "vnb_mastr_id": "SNB935578300972",
      "vnb_name": "swa Netze",
      "posterior": 0.75,
      "ci_lower_95": 0.46,
      "sample_n": 10,
      "prior_source": "zensus_prior_bootstrap",
      "compiled_decision_q_ids": ["q_vde4100_apz_rfz"],
      "cost_delta_eur_min": 2500,
      "cost_delta_eur_max": 4500,
      "delay_weeks_max": 6,
      "norm_ref": "VDE-AR-N 4100 / swa Netze TAB",
      "action_prompt": "Confirm whether full cabinet swap is quoted in offer.",
      "linked_item_ids": ["9e18fc3f-02f8-4064-bc94-9179ee9393de"],
      "flywheel_provenance": {
        "alpha_prior": 10.0,
        "live_verified_count": 0,
        "posterior_before": 0.75,
        "posterior_after": 0.75
      },
      "status": "active",
      "acoustic_db_a_margin": null
    },
    {
      "d3_fact_id": "d3_86150_talaerm_wr",
      "tier": "ACOUSTIC_CHECK",
      "title": "TA Laerm night limit tight at 4.2 m (single_wall)",
      "gitter_id_1km": "CRS3035RES1000mN2807000E4387000",
      "vnb_mastr_id": "SNB935578300972",
      "vnb_name": "swa Netze",
      "posterior": 0.88,
      "ci_lower_95": 0.71,
      "sample_n": 8,
      "prior_source": "ref_hp_acoustic_archetypes",
      "compiled_decision_q_ids": ["q_talaerm_wr_35db"],
      "cost_delta_eur_min": 600,
      "cost_delta_eur_max": 1800,
      "delay_weeks_max": 2,
      "norm_ref": "TA Laerm WR 35 dB(A) night",
      "action_prompt": "Verify silent-mode HP archetype or relocate >= 6 m from neighbour window.",
      "linked_item_ids": ["a2aa5384-bca5-49f5-8528-3055955fa440"],
      "flywheel_provenance": null,
      "status": "active",
      "acoustic_db_a_margin": -1.8
    }
  ],
  "pipeline_traces": [
    {
      "stage": "d3_clickhouse_compile",
      "status": "ok",
      "elapsed_ms": 2.4,
      "model_used": null,
      "detail": "PLZ 86150 -> swa Netze + 1km cell CRS3035RES1000mN2807000E4387000",
      "timestamp": "2026-11-28T18:10:00Z"
    },
    {
      "stage": "d2_ingest_sami_observations",
      "status": "ok",
      "elapsed_ms": 18.4,
      "model_used": null,
      "detail": "Ingested 12 pre-extracted VisionObservationPayloads + transcript chunks into Canonical Fact Layer",
      "timestamp": "2026-11-28T18:14:18Z"
    },
    {
      "stage": "rules_dag_and_adjudicate",
      "status": "ok",
      "elapsed_ms": 412.0,
      "model_used": "gemini-decision-1",
      "detail": "CompiledDecisionBatch scored (0 output tokens); 8 B2<->B3 canonical duplicates projected cleanly",
      "timestamp": "2026-11-28T18:14:22Z"
    }
  ],
  "post_visit_action": "planner_review",
  "homeowner_followup_draft": "Hello! Quick follow-up from our site visit in Augsburg: could you please send (1) a clear photo of the service connection box (HAK) and (2) the signed power of attorney PDF? Thank you!",
  "summary": {
    "visit_id": "vis_86150_demo_01",
    "checklist_id": "reonic_h360_offer_en",
    "postal_code": "86150",
    "city": "Augsburg",
    "era_bucket": "1958_1968",
    "project_scope": ["pv", "heat_pump"],
    "building_type": "sfh",
    "vnb_name": "swa Netze",
    "created_at": "2026-11-28T18:10:00Z",
    "updated_at": "2026-11-28T18:14:22Z",
    "total_items": 76,
    "filled_items": 38,
    "needs_human_items": 5,
    "missing_required_items": 4,
    "open_flags_count": 2,
    "post_visit_action": "planner_review",
    "sync_state": "synced"
  },
  "generated_at": "2026-11-28T18:14:22Z"
}
```

### (c) SSE `GET /api/visits/{id}/events` (`y_delta` + Live ClickHouse Flywheel `d3_update` `75.0% -> 77.3%` + Stage Progress)

Open a single `EventSource("/api/visits/vis_86150_demo_01/events")`. Every SSE `data:` payload matches `SSEEventPayload`:

```text
id: 41
event: photo_processed
data: {"event_type":"photo_processed","visit_id":"vis_86150_demo_01","visit_revision":4,"changed_item_ids":["9b1143a1-f60c-4c6a-8344-c20a9f6817ee"],"changed_flag_ids":[],"d3_insights":[],"flywheel_provenance":null,"message":"d2_vision_pass_a ok (640.2 ms, gemini-decision-1)","emitted_at":"2026-11-28T18:14:18Z"}

id: 42
event: y_delta
data: {"event_type":"y_delta","visit_id":"vis_86150_demo_01","visit_revision":5,"changed_item_ids":["9e18fc3f-02f8-4064-bc94-9179ee9393de","5b22bc4f-0c46-4db2-acca-80a4c1ad48a5","493519fa-c6eb-463f-bc3b-1585317f8716"],"changed_flag_ids":["flg_apz_01"],"d3_insights":[],"flywheel_provenance":null,"message":"rules_dag_and_adjudicate ok (412.0 ms)","emitted_at":"2026-11-28T18:14:22Z"}

id: 43
event: d3_update
data: {"event_type":"d3_update","visit_id":"vis_86150_demo_01","visit_revision":6,"changed_item_ids":[],"changed_flag_ids":["flg_apz_01"],"d3_insights":[{"d3_fact_id":"d3_86150_vde4100_apz","tier":"SUPPOSITION_CHECK","title":"Meter cabinet APZ/RfZ upgrade likely (swa Netze strict TAB)","gitter_id_1km":"CRS3035RES1000mN2807000E4387000","vnb_mastr_id":"SNB935578300972","vnb_name":"swa Netze","posterior":0.7727,"ci_lower_95":0.49,"sample_n":11,"prior_source":"zensus_prior_bootstrap+live_verified_visit","compiled_decision_q_ids":["q_vde4100_apz_rfz"],"cost_delta_eur_min":2500,"cost_delta_eur_max":4500,"delay_weeks_max":6,"norm_ref":"VDE-AR-N 4100 / swa Netze TAB","action_prompt":"Confirmed on site — cabinet replacement scoped.","linked_item_ids":["9e18fc3f-02f8-4064-bc94-9179ee9393de"],"flywheel_provenance":{"alpha_prior":10.0,"live_verified_count":1,"posterior_before":0.75,"posterior_after":0.7727},"status":"confirmed","acoustic_db_a_margin":null}],"flywheel_provenance":{"alpha_prior":10.0,"live_verified_count":1,"posterior_before":0.75,"posterior_after":0.7727},"message":"ClickHouse flywheel updated VDE4100-APZ-RFZ posterior 75.0% -> 77.3% in 1.8 ms","emitted_at":"2026-11-28T18:15:02Z"}
```

> **Tip for `PipelineStageTrace`:** Full per-stage timings (`elapsed_ms`, `model_used`, `status`) live in `ChecklistYView.pipeline_traces[]`. When `y_delta` or `photo_processed` arrives with a newer `visit_revision`, refetch `GET /api/visits/{id}/checklist-y` to update the stage trace pills cleanly.

### (d) `GET /api/visits/{id}/export/reonic` (Zero-Leakage Reonic Strict Export)

Contains **ONLY** verbatim Reonic `Checklist X` item/part UUIDs. Notice `d3_check_vde4100_apz_rfz` is completely absent, and Block 2 (`5b22bc4f-...`) & Block 3 (`493519fa-...`) carry their own distinct Reonic part UUIDs from the same canonical fact:

```json
{
  "checklistType": "h360Offer",
  "templateName": "H360 Offer Site Visit (EN)",
  "answers": {
    "d9a11fbf-48f0-41ce-a06a-4ff3ad12a64b": {
      "type": "Radio",
      "selectedPartId": "60547455-9b00-432e-81f4-38548958e783",
      "notApplicable": false
    },
    "9b1143a1-f60c-4c6a-8344-c20a9f6817ee": {
      "type": "Image",
      "parts": {
        "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5": {
          "attachmentIds": ["pho_meter_07"],
          "notApplicable": false
        }
      }
    },
    "02312763-1094-45f4-89a8-7df62a843f2e": {
      "type": "Freetext",
      "text": "1EMH0012345678",
      "notApplicable": false
    },
    "5b22bc4f-0c46-4db2-acca-80a4c1ad48a5": {
      "type": "Radio",
      "selectedPartId": "38985898-169d-44b2-8b58-20e571e8765e",
      "notApplicable": false
    },
    "493519fa-c6eb-463f-bc3b-1585317f8716": {
      "type": "Radio",
      "selectedPartId": "9e12a18f-4a87-439c-832d-68523f0de05f",
      "notApplicable": false
    },
    "148134d0-069e-402e-8098-3799af32c279": {
      "type": "Checkbox",
      "parts": {
        "9fa05e6f-ab61-4f8f-9e70-1aede7b1439a": { "checked": true, "notApplicable": false },
        "35835be6-be60-4433-9ec5-3ddcecf98151": { "checked": true, "notApplicable": false },
        "3e7dea0b-fe56-4e28-ade2-544ad842e264": { "checked": true, "notApplicable": false },
        "5285d876-f281-4c9c-b3be-25b1d48851c6": { "checked": false, "notApplicable": false }
      }
    },
    "68c09b71-848e-4ce9-aa6e-0ef8574accba": {
      "type": "Signature",
      "signed": false,
      "signerName": null
    }
  }
}
```

---

## 1.4 UI State & Visual Rendering Guide for Vlad

1. **`D3InsightCard` & `Silent-by-Default`:**
   - Render `d3_insights` grouped or badged by `tier`: `RISK_PRIOR` (amber/red), `SUPPOSITION_CHECK` (blue), `VNB_TAB_PROFILE` (indigo), `ACOUSTIC_CHECK` (teal/amber when `acoustic_db_a_margin < 0`).
   - **Silent-by-Default (`compiled_batch.silent_by_default === true`):** On modern houses (`2010_plus`, e.g., `10115` Berlin 2019 build), hide cards where `status === "suppressed_silent_default"` and render a calm single-line pill: *"Modern building profile — no pre-visit risk priors (always-on safety photo checks active)"*.
   - **Zero False Prefills:** `d3_injected` items and `D3InsightCard`s NEVER show a green checkmark until observed `D2` evidence or human confirmation exists.
2. **`ProvenanceBadge` Click-to-Evidence Drawer:**
   - Clicking a `photo` badge opens the lightbox fetching `GET /api/visits/{visit_id}/photos/{photo_id}`.
   - Clicking a `transcript` / `voice_note` badge opens the transcript drawer scrolled to `time_seconds`, highlighting verbatim `quote` and `speaker`.
3. **Conflict 1-Click Picker:**
   - When `ItemView.status === "needs_human"` and `review_reasons` includes `"conflict"` or `"post_edit_evidence_conflict"`, display the competing `provenance[]` sources side-by-side with 1-click option buttons that send `PATCH /api/visits/{id}/items/{item_id}` (`action: "set_value"`, `expected_item_revision`, `selected_part_id` or `text_value`).
4. **`locked_by_user` Padlock:**
   - Human edits automatically set `locked_by_user: true` so subsequent pipeline reruns never overwrite consultant decisions (instead, conflicting new photos raise `post_edit_evidence_conflict`). Show a padlock badge; clicking unlock sends `PATCH` with `action: "unlock"`.
5. **Live ClickHouse Flywheel (`75.0% -> 77.3%`) + 10-Bin ECE Eval Bar:**
   - Confirming a flag via `PATCH /api/visits/{id}/flags/{flag_id}` (`{ "status": "confirmed", "actor": "consultant" }`) immediately fires SSE `d3_update` carrying `flywheel_provenance`. Animate the posterior pill from `(posterior_before * 100).toFixed(1)%` to `(posterior_after * 100).toFixed(1)%` (`75.0% -> 77.3%`) with badge `ClickHouse <2 ms · n={sample_n}`.
   - In the Backoffice header/Eval drawer, poll `GET /api/eval` (Wave 3) to render the **10-bin ECE Calibration Bar** (target `ECE <= 0.08`) + **Cost Saved vs All-LLM** (`gemini-decision-1` zero-output-token triage).
6. **Hidden Conditional Items (`ConditionalAction`):**
   - Never render items/segments/blocks with `visible: false` or `status: "hidden"` as missing or incomplete. Exclude them from required progress denominators.

---

# Part 2 — For Sami (Co-pilot & App Input Features — Vision, Photos, Voice, Chat, Transcripts)

## 2.1 Copy-Paste TypeScript Interfaces (`types/d2-copilot.ts`) + Python Import

Mirrors `app/contracts/d2_ingest.py` 1-to-1:

```ts
import type {
  CompiledDecisionBatch,
  D3InsightCard,
  EraBucket,
  FieldStatus,
  ProvenanceBadge,
  ReviewReason,
  SyncState,
} from "./reonic-pipeline";

export type AudioOwner =
  | "gemini_live"
  | "gradium_ptt"
  | "silent_cards"
  | "offline_local_tts";

// --- D2 Event Payloads (app/contracts/d2_ingest.py) ---

export interface PhotoCapturePayload {
  photo_id: string;
  filename: string;
  mime_type?: "image/jpeg" | "image/png" | "image/webp" | "image/heic" | "application/pdf";
  sha256?: string | null;
  byte_size?: number | null;
  /** Optional Reonic ImagePart UUID hint (e.g. "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5"). */
  hint_part_id?: string | null;
  captured_at?: string;
  storage_uri?: string | null;
}

export interface VisionObservationPayload {
  photo_id: string;
  model_used: string;
  detected_slot_part_ids: string[];
  extracted_facts: Record<string, unknown>;
  /** Client/edge quality metrics (e.g. { laplacian_sharpness: 84.2, brightness: 0.62, glare_ratio: 0.04 }). */
  quality_scores: Record<string, number>;
  hazards_detected: string[];
  door_closed_detected: boolean;
  retake_recommended: boolean;
  confidence: number; // 0..1
}

export interface TranscriptSegmentIn {
  segment_index?: number | null;
  /** Accepts both snake_case "time_seconds" and Reonic camelCase "timeSeconds". */
  time_seconds: number;
  speaker: string;
  text: string;
  speaker_role?: "consultant" | "homeowner" | "other" | "unknown";
}

export interface TranscriptChunkPayload {
  /** Accepts both "meeting_name" and Reonic camelCase "meetingName". */
  meeting_name?: string | null;
  source?: "external_stt" | "gradium_stt" | "reonic_transcript" | "gemini_live" | "manual";
  segments: TranscriptSegmentIn[]; // minLength: 1
  is_final?: boolean;
}

export interface VoiceNotePayload {
  voice_note_id: string;
  mime_type?: "audio/ogg" | "audio/webm" | "audio/wav" | "audio/mpeg" | "audio/mp4";
  duration_seconds?: number | null;
  transcript_text?: string | null;
  audio_b64?: string | null;
  captured_at?: string;
}

export interface ChatMessagePayload {
  message_id: string;
  sender?: "consultant" | "copilot" | "homeowner" | "planner";
  text: string; // minLength: 1
  linked_item_id?: string | null;
  sent_at?: string;
}

export type D2EventKind =
  | "photo_capture"
  | "vision_observation"
  | "transcript_chunk"
  | "voice_note"
  | "chat_message";

export interface D2EventEnvelope {
  event_id: string;
  visit_id: string;
  idempotency_key: string;
  client_seq: number; // >= 0 monotonic per client_id
  sync_state: SyncState;
  captured_at: string; // ISO-8601 UTC
  event_kind: D2EventKind;
  payload:
    | PhotoCapturePayload
    | VisionObservationPayload
    | TranscriptChunkPayload
    | VoiceNotePayload
    | ChatMessagePayload;
}

// --- Co-pilot Feed & Offline Sync Contracts ---

export interface CopilotNextAction {
  action_id: string;
  priority: number; // 1 (urgent) .. 5 (nice-to-have)
  kind:
    | "capture_photo"
    | "ask_question"
    | "inspect_hazard"
    | "resolve_conflict"
    | "collect_signature"
    | "retake_photo";
  /** Keep concise (<= 18 words) when speak_aloud === true. */
  prompt: string;
  target_item_id?: string | null;
  target_part_id?: string | null;
  rule_code?: string | null;
  speak_aloud: boolean;
}

export interface ConflictCard {
  conflict_id: string;
  canonical_key: string;
  item_id: string;
  title: string;
  existing_value: unknown;
  incoming_value: unknown;
  reason: ReviewReason;
  provenance: ProvenanceBadge[];
}

export interface PhotoSlotCoverage {
  item_id: string;
  part_id: string;
  slot_title: string;
  required: boolean;
  captured_count: number;
  max_attachments: number;
  status: FieldStatus;
  retake_recommended: boolean;
}

export interface CopilotFeedView {
  visit_id: string;
  visit_revision: number;
  audio_owner: AudioOwner;
  next_actions: CopilotNextAction[];
  conflicts: ConflictCard[];
  photo_coverage: PhotoSlotCoverage[];
  active_d3_insights: D3InsightCard[];
  completion_ratio: number; // 0..1
  generated_at: string;
}

export interface SyncBatchRequest {
  client_id: string;
  events: D2EventEnvelope[];
  defer_recompute: boolean;
}

export interface SyncBatchResponse {
  visit_id: string;
  accepted_event_ids: string[];
  deduped_event_ids: string[];
  rejected_event_ids: string[];
  visit_revision: number;
  recomputed: boolean;
  copilot_feed?: CopilotFeedView | null;
}

export interface SyncPackResponse {
  visit_id: string;
  plz: string;
  era_bucket: EraBucket;
  vnb_name?: string | null;
  compiled_batch: CompiledDecisionBatch;
  photo_slots: PhotoSlotCoverage[];
  offline_checklist_version: string;
  estimated_bytes: number;
  generated_at: string;
}
```

**Python direct import (for Sami's Python services / `live-copilot/`):**

```python
from app.contracts.common import AudioOwner, SyncState
from app.contracts.d2_ingest import (
    ChatMessagePayload,
    ConflictCard,
    CopilotFeedView,
    CopilotNextAction,
    D2EventEnvelope,
    PhotoCapturePayload,
    SyncBatchRequest,
    SyncBatchResponse,
    SyncPackResponse,
    TranscriptChunkPayload,
    TranscriptSegmentIn,
    VisionObservationPayload,
    VoiceNotePayload,
)
```

---

## 2.2 Clean Ownership Boundary & How Sami Pushes `D2` Data into Matteo's Pipeline

> **Strict Separation of Responsibilities (Zero Overlap):**
> - **Vlad** owns **UI/UX** (Backoffice & Mobile screens).
> - **Sami** owns **all capture-side perception & conversation I/O**: **picture-to-text / image description / OCR extraction**, **speech-to-text (STT)**, and **text-to-speech (TTS)** / live co-pilot interaction. Sami's layer extracts visual observations into `VisionObservationPayload` (+ optional `photo_id` refs) and transcribes speech into `TranscriptChunkPayload` / `VoiceNotePayload` / `ChatMessagePayload`, then pushes them to `POST /api/visits/{id}/sync` and reads short text prompts back from `CopilotFeedView.next_actions[]`.
> - **Matteo's backend** strictly owns the **data & decision pipeline**: `D1` validation -> ClickHouse `D3` open-data/rules engine -> `D2` structured ingestion of Sami's `VisionObservationPayload` & pre-transcribed text -> Canonical Fact Layer -> deterministic German statutory rules & `ConditionalAction` DAG -> `gemini-decision-1` confidence & adjudication (`CompiledDecisionBatch`) -> `Checklist Y` projection & strict Reonic export + ClickHouse live flywheel / 10-bin ECE calibration. Matteo's backend does **NOT** duplicate Sami's picture-to-text OCR or STT/TTS runtime layers.

1. **Evidence Photo / PDF Storage (`POST /api/visits/{id}/photos`):**
   - Stores magic-byte-validated photo/PDF evidence bytes (`<= 15 MiB`) and returns a `photo_id` + URL for Vlad's click-to-evidence lightbox and optional `gemini-decision-1` `CompiledDecisionBatch` scoring.
   - Always pass `Idempotency-Key: <uuid>` header so retries never duplicate attachments, and `?defer_recompute=true` during burst captures or basement reconnects.
   - **Picture -> Text stays in Sami's layer:** Sami runs image-to-text / visual extraction / OCR / quality metrics on Sami's side and sends structured `event_kind: "vision_observation"` (`VisionObservationPayload`, referencing `photo_id`, `detected_slot_part_ids`, `extracted_facts`, `quality_scores`, `hazards_detected`, `door_closed_detected`, `confidence`) in `POST /api/visits/{id}/sync`. Matteo's pipeline fuses those observations into the Canonical Fact Layer, maps quality scores into Reonic's 4-part `Photo quality check` Checkbox (`148134d0-...` / `025b3032-...`), and runs `gemini-decision-1` adjudication & confidence calibration.
2. **Transcribed Speech, Voice Notes, Chat & Visual Observations (`POST /api/visits/{id}/sync`):**
   - Wrap events in `SyncBatchRequest` (`events: D2EventEnvelope[]`).
   - **Speech -> Text stays in Sami's layer:** Push already-transcribed turns as `event_kind: "transcript_chunk"` (`TranscriptChunkPayload` with `segments: TranscriptSegmentIn[]`) or `event_kind: "chat_message"` (`ChatMessagePayload`). If using `event_kind: "voice_note"` (`VoiceNotePayload`), populate `transcript_text` on Sami's side — Matteo's backend ingests the text directly without performing server-side STT.
   - Reonic-native `timeSeconds` and `meetingName` camelCase keys are accepted natively via Pydantic `AliasChoices`.
   - Server deduplicates strictly by `idempotency_key` and returns `accepted_event_ids`, `deduped_event_ids`, `rejected_event_ids`, plus an updated `copilot_feed`.
3. **Bridging `live-copilot/` (`LiveCopilotBridgeAdapter`):**
   - If Sami builds on `live-copilot/` (`reonic_copilot`), `app/adapters/live_copilot_bridge.py` implements `D2InputAdapter` (`app/adapters/protocols.py`) to translate Sami's session outputs (`photos[]`, `observations[]` -> `VisionObservationPayload`, `transcript` -> `TranscriptChunkPayload`) directly into `D2EventEnvelope` records. Sami does **not** need to fork `reonic_copilot/schema_prompt.py` or re-implement Reonic UUID projection.

---

## 2.3 How Sami Consumes `Checklist Y` for the Final 5–10 Min Co-pilot Pass

1. **Consume `CopilotFeedView` (from `SyncBatchResponse.copilot_feed` or SSE-triggered refresh):**
   - **`next_actions[]`:** Sorted by `priority` (`1` = urgent hazard/retake/missing required photo, `5` = optional). When `speak_aloud === true`, `prompt` is a concise, TTS-ready short text prompt (`<= 18 words`, conceptually `spoken_prompt_short`) that Sami's speech layer can feed straight to its own TTS engine — Matteo's backend returns text only, never synthesized audio bytes.
   - **1-Tap Quick-Confirm Patch:** Every actionable card carries `target_item_id` and `target_part_id`. To confirm a card on tap or voice confirmation, construct an `ItemPatchRequest` directly:
     ```json
     {
       "expected_item_revision": 3,
       "actor": "consultant",
       "action": "set_value",
       "selected_part_id": "b174a574-ffc1-40ec-9b8d-82e9fa590dd1",
       "note": "Confirmed via field co-pilot"
     }
     ```
     and send `PATCH /api/visits/{id}/items/{target_item_id}` with `Idempotency-Key`.
   - **`conflicts[]` (`ConflictCard[]`):** Surface immediately so Uwe resolves photo-vs-transcript contradictions while still standing in the basement.
   - **`photo_coverage[]` (`PhotoSlotCoverage[]`):** Tracks all 18 Reonic `ImagePart` slots (`captured_count`, `required`, `retake_recommended`).
2. **`visit_revision` Fencing (Zero Stale Prompts):**
   - Track the latest `visit_revision` from `SSEEventPayload` and `SyncBatchResponse`. Discard or cancel any queued TTS prompt whose `visit_revision < latest_visit_revision` so the co-pilot never asks for a photo the consultant just snapped 2 seconds ago.
3. **4-State `AudioOwner` Lease (`gemini_live | gradium_ptt | silent_cards | offline_local_tts`):**
   - Only **one** component may hold audio output at a time:
     - `gemini_live`: Continuous WebRTC camera+voice walkthrough active; Gradium PTT stays muted.
     - `gradium_ptt`: Consultant holds Push-to-Talk button -> Gemini Live mic pauses; Gradium STT/TTS owns the speaker.
     - `silent_cards`: Homeowner conversation or noisy room -> render `next_actions[]` & `conflicts[]` visually only (`speak_aloud` ignored).
     - `offline_local_tts`: Zero connectivity in basement -> fallback to on-device Web Speech / OS TTS reading cached `SyncPackResponse` slots.
4. **Offline Basement (`Keller-Modus`) 2-Phase Reconnect Flush:**
   - **Before entering basement:** Fetch `GET /api/visits/{id}/sync-pack` (`SyncPackResponse`, `<150 KB`, holds `compiled_batch` + all 18 `photo_slots`).
   - **Offline in basement:** Queue photos and `D2EventEnvelope`s in IndexedDB with `sync_state: "captured_offline"`, monotonic `client_seq`, and stable `idempotency_key`.
   - **Reconnect Phase 1 (Binary Flush):** Upload queued photos/PDFs to `POST /api/visits/{id}/photos?defer_recompute=true` with each photo's `Idempotency-Key`.
   - **Reconnect Phase 2 (Event Flush + Single Recompute):** Send one `POST /api/visits/{id}/sync` with `defer_recompute: false` containing all `photo_capture`, `vision_observation`, `voice_note`, `transcript_chunk`, and `chat_message` envelopes -> backend runs **one** batched adjudication and returns fresh `SyncBatchResponse.copilot_feed` + broadcasts SSE `y_delta`.

---

# Part 3 — API Routes Quick Reference & Copy-Paste `curl` Examples

## 3.1 Wave 1–2 MVP Core Routes (11 Routes)

| # | Method & Path | Consumer | Purpose |
|---|---|---|---|
| 1 | `GET /api/health` | Both | Liveness + ClickHouse tier (`cloud \| local \| fallback_json`) + Gemini pipeline mode |
| 2 | `GET /api/visits` | Vlad | List `VisitSummaryView[]` for backoffice inbox |
| 3 | `POST /api/visits` | Vlad | Validate `D1Intake`, run `<5 ms` ClickHouse `D3` compiler, create visit |
| 4 | `POST /api/visits/{id}/photos` | Vlad, Sami | Magic-byte validated JPEG/PNG/WebP/HEIC/PDF upload (`?defer_recompute=true`, `Idempotency-Key`) |
| 5 | `GET /api/visits/{id}/photos/{photo_id}` | Vlad | Serve stored photo/PDF bytes for click-to-evidence lightbox |
| 6 | `POST /api/visits/{id}/sync` | Sami | Ingest `SyncBatchRequest` (`D2EventEnvelope[]`), dedupe, return `SyncBatchResponse` + `CopilotFeedView` |
| 7 | `GET /api/visits/{id}/checklist-y` | Vlad, Sami | Full `ChecklistYView` read model (blocks, facts, flags, D3 cards, stage traces, summary) |
| 8 | `PATCH /api/visits/{id}/items/{item_id}` | Vlad, Sami | `ItemPatchRequest` with `expected_item_revision`, sets `locked_by_user: true`, emits SSE `y_delta` |
| 9 | `PATCH /api/visits/{id}/flags/{flag_id}` | Vlad, Sami | `FlagPatchRequest` -> live ClickHouse flywheel update (`75.0% -> 77.3%`) + SSE `d3_update` |
| 10 | `GET /api/visits/{id}/events` | Vlad, Sami | Single SSE stream (`y_delta`, `d3_update`, `flag_update`, `photo_processed`, `sync_ack`, `heartbeat`) |
| 11 | `GET /api/visits/{id}/export/reonic` | Vlad | Zero-leakage `ReonicStrictExport` JSON (verbatim `Checklist X` UUIDs only) |

## 3.2 Wave 3 Polish Routes (5 Routes — STT/TTS Stays in Sami's Layer)

| # | Method & Path | Consumer | Purpose |
|---|---|---|---|
| 12 | `POST /api/d3/preview` | Vlad | Instant `<5 ms` ClickHouse `D3` preview on D1 form typing (no visit created) |
| 13 | `GET /api/visits/{id}/sync-pack` | Sami | `<150 KB` `SyncPackResponse` for offline basement (`Keller-Modus`) |
| 14 | `POST /api/checklists` | Vlad, Chris | Upload any Reonic `Checklist` JSON (`ConditionalAction` DAG compiled dynamically) |
| 15 | `POST /api/visits/batch` | Chris, Vlad | Bulk ingest synthetic fixture cases for demo seeding |
| 16 | `GET /api/eval` | Vlad, Chris | Live ClickHouse 10-bin ECE calibration, `mv_eval_leaderboard`, and Cost Saved vs All-LLM |

> **Note on Perception & Voice Ownership:** Matteo's backend does **not** duplicate Sami's **picture-to-text / OCR extraction** or **STT/TTS** layers (no `POST /voice-notes` audio-transcription endpoint). Sami's layer extracts visual observations (`VisionObservationPayload`) and transcribes speech (`TranscriptChunkPayload` / `VoiceNotePayload` / `ChatMessagePayload`) and sends them via `POST /api/visits/{id}/sync` (with optional evidence binaries stored via `POST /api/visits/{id}/photos`).

## 3.3 Copy-Paste `curl` Smoke Tests

```bash
# 1. Create visit (D1 intake -> instant <5 ms ClickHouse D3 compile)
curl -s -X POST http://localhost:8000/api/visits \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 11111111-1111-4111-8111-111111111111" \
  -d '{
    "postal_code": "86150",
    "construction_year": 1968,
    "project_scope": ["pv", "heat_pump"],
    "building_type": "sfh",
    "hp_neighbour_distance_m": 4.2,
    "hp_placement": "single_wall"
  }'

# 2. Upload photo (Phase 1 offline flush, defer recompute)
curl -s -X POST "http://localhost:8000/api/visits/vis_86150_demo_01/photos?defer_recompute=true" \
  -H "Idempotency-Key: 22222222-2222-4222-8222-222222222222" \
  -F "file=@meter_cabinet_open.jpg;type=image/jpeg" \
  -F "hint_part_id=fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5"

# 3. Flush D2 envelopes (Phase 2 -> single batched recompute + CopilotFeedView)
curl -s -X POST http://localhost:8000/api/visits/vis_86150_demo_01/sync \
  -H "Content-Type: application/json" \
  -d '{
    "client_id": "sami-field-pwa",
    "defer_recompute": false,
    "events": [
      {
        "event_id": "evt_001",
        "visit_id": "vis_86150_demo_01",
        "idempotency_key": "33333333-3333-4333-8333-333333333333",
        "client_seq": 1,
        "sync_state": "syncing",
        "captured_at": "2026-11-28T18:12:00Z",
        "event_kind": "transcript_chunk",
        "payload": {
          "source": "gradium_stt",
          "is_final": true,
          "segments": [
            {
              "segment_index": 0,
              "time_seconds": 12.5,
              "speaker": "Speaker 1",
              "speaker_role": "consultant",
              "text": "The meter cabinet has an old spinning Ferraris meter and no APZ field."
            }
          ]
        }
      }
    ]
  }'

# 4. Human item edit with optimistic concurrency lock
curl -s -X PATCH http://localhost:8000/api/visits/vis_86150_demo_01/items/9e18fc3f-02f8-4064-bc94-9179ee9393de \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 44444444-4444-4444-8444-444444444444" \
  -d '{
    "expected_item_revision": 3,
    "actor": "consultant",
    "action": "set_value",
    "selected_part_id": "b174a574-ffc1-40ec-9b8d-82e9fa590dd1",
    "note": "Confirmed on site — cabinet swap required under swa Netze TAB"
  }'

# 5. Confirm flag -> triggers live ClickHouse Empirical-Bayes flywheel (75.0% -> 77.3%) + SSE d3_update
curl -s -X PATCH http://localhost:8000/api/visits/vis_86150_demo_01/flags/flg_apz_01 \
  -H "Content-Type: application/json" \
  -d '{
    "status": "confirmed",
    "actor": "consultant",
    "resolution_note": "Verified no APZ/RfZ compartment in open cabinet photo"
  }'

# 6. Zero-leakage Reonic export
curl -s http://localhost:8000/api/visits/vis_86150_demo_01/export/reonic
```
