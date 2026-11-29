// Wire contract between backend and backoffice (JSON shapes of /api/* responses).
// checklistYAdapter.ts maps these into the UI view model in types/visit.ts.

// --- Shared Enums ---

export type FieldStatus =
  | 'filled'
  | 'needs_human'
  | 'missing'
  | 'not_applicable'
  | 'hidden'

export type ReviewReason =
  | 'conflict'
  | 'post_edit_evidence_conflict'
  | 'hazard'
  | 'low_confidence'
  | 'signature_required'
  | 'door_closed'
  | 'd3_supposition'
  | 'retake_recommended'
  | 'missing_photo'

export type SyncState = 'captured_offline' | 'syncing' | 'synced'
export type ItemOrigin = 'reonic_template' | 'd3_injected'

export type EraBucket =
  | 'pre_1919'
  | '1919_1948'
  | '1949_1957'
  | '1958_1968'
  | '1969_1978'
  | '1979_1983'
  | '1984_1994'
  | '1995_2001'
  | '2002_2009'
  | '2010_plus'

export const ERA_BUCKETS: ReadonlyArray<{ value: EraBucket; label: string; range: string }> = [
  { value: 'pre_1919', label: 'Before 1919', range: '≤ 1918' },
  { value: '1919_1948', label: '1919 – 1948', range: '1919–1948' },
  { value: '1949_1957', label: '1949 – 1957', range: '1949–1957' },
  { value: '1958_1968', label: '1958 – 1968', range: '1958–1968' },
  { value: '1969_1978', label: '1969 – 1978', range: '1969–1978' },
  { value: '1979_1983', label: '1979 – 1983', range: '1979–1983' },
  { value: '1984_1994', label: '1984 – 1994', range: '1984–1994' },
  { value: '1995_2001', label: '1995 – 2001', range: '1995–2001' },
  { value: '2002_2009', label: '2002 – 2009', range: '2002–2009' },
  { value: '2010_plus', label: 'From 2010 (new build)', range: '≥ 2010' },
]

export type ProjectScope = 'pv' | 'heat_pump' | 'battery' | 'wallbox'
export type BuildingType = 'sfh' | 'mfh' | 'semi_detached' | 'terraced' | 'commercial'
export type D3InsightTier = 'RISK_PRIOR' | 'SUPPOSITION_CHECK' | 'VNB_TAB_PROFILE' | 'ACOUSTIC_CHECK'
export type PostVisitAction = 'auto_approve' | 'planner_review' | 'homeowner_magic_link' | 'revisit'
export type AudioOwner = 'gemini_live' | 'gradium_ptt' | 'silent_cards' | 'offline_local_tts'

export type ChecklistParentType =
  | 'h360Request'
  | 'h360Offer'
  | 'h360Installation'
  | 'b360Request'
  | 'b360Offer'
  | 'b360Installation'
  | 'electricalRequest'
  | 'electricalOffer'
  | 'electricalInstallation'

export type ChecklistItemType =
  | 'Checkbox'
  | 'Radio'
  | 'Image'
  | 'Freetext'
  | 'Signature'
  | 'Title'
  | 'Description'
  | 'PlannedLayout'
  | 'Datasheets'
  | 'ComponentList'
  | 'CircuitPlan'

// --- Write: D1 Intake (POST /api/visits, POST /api/d3/preview) ---

export interface D1Intake {
  postal_code: string // /^\d{5}$/ (alias "plz" also accepted)
  construction_year?: number | null // 1850..2026 (provide year OR era_bucket)
  era_bucket?: EraBucket | null
  project_scope: ProjectScope[] // min 1
  building_type?: BuildingType // default "sfh"
  street_address?: string | null
  city?: string | null
  lat?: number | null
  lon?: number | null
  hp_neighbour_distance_m?: number | null // > 0, <= 500
  hp_placement?: 'free_field' | 'single_wall' | 'corner' // default "single_wall"
  hp_archetype_id?: string | null
  checklist_id?: string // default "reonic_h360_offer_en"
  visit_label?: string | null
  homeowner_name?: string | null
  scheduled_date?: string | null
  scheduled_window?: string | null
  job_description?: string | null
  is_current_visit?: boolean
}

// --- Read: Provenance, D3 Insights & Flywheel ---

export interface ProvenanceBadge {
  source_type:
    | 'photo'
    | 'transcript'
    | 'voice_note'
    | 'chat'
    | 'd1_intake'
    | 'd3_prior'
    | 'human_edit'
    | 'rule_engine'
  source_id: string
  label: string
  quote?: string | null
  time_seconds?: number | null
  speaker?: string | null
  photo_id?: string | null
  bbox?: number[] | null // [ymin, xmin, ymax, xmax] in 0..1000 normalized coords
  confidence?: number | null // 0..1
  candidate_value?: string | null // value this source asserted (conflict cards)
  captured_at?: string | null // ISO-8601 UTC
}

export interface FlywheelProvenance {
  alpha_prior: number // e.g. 10.0
  live_verified_count: number
  posterior_before: number // e.g. 0.750
  posterior_after: number // e.g. 0.773 after a planner confirmation
}

export interface D3InsightCard {
  d3_fact_id: string
  tier: D3InsightTier
  title: string
  gitter_id_1km?: string | null
  vnb_mastr_id?: string | null
  vnb_name?: string | null
  posterior: number // 0..1
  ci_lower_95: number // ClickHouse SQL Wilson 95% lower bound
  sample_n: number
  prior_source: string
  compiled_decision_q_ids: string[]
  cost_delta_eur_min: number
  cost_delta_eur_max: number
  delay_weeks_max: number
  norm_ref?: string | null // e.g. "VDE-AR-N 4100", "TRGS 519"
  action_prompt: string
  linked_item_ids: string[]
  flywheel_provenance?: FlywheelProvenance | null
  status: 'active' | 'confirmed' | 'dismissed' | 'suppressed_silent_default'
  acoustic_db_a_margin?: number | null
}

export interface PipelineStageTrace {
  stage: string
  status: 'ok' | 'skipped' | 'fallback' | 'error'
  elapsed_ms: number
  model_used?: string | null
  detail?: string | null
  timestamp: string
}

// --- Read: Checklist Y Tree (GET /api/visits/{id}/checklist-y) ---

export interface CanonicalFactView {
  fact_id: string
  canonical_key: string
  value: unknown
  normalized_value?: string | null
  confidence: number
  source_priority: number // 1..5
  locked_by_user: boolean
  provenance: ProvenanceBadge[]
  linked_item_ids: string[] // shows B2 <-> B3 deduplication
  conflict_fact_ids: string[]
  updated_at: string
}

export interface PartStateView {
  part_id: string // Reonic CheckboxPart / RadioPart / ImagePart UUID
  label: string
  required: boolean
  status: FieldStatus
  checked?: boolean | null
  attachment_ids: string[]
  max_attachments?: number | null
  allowed_attachment_type?: string | null
  fact_id?: string | null
  confidence?: number | null
  provenance: ProvenanceBadge[]
  review_reasons: ReviewReason[]
}

export interface ItemView {
  item_id: string // Reonic UUID or "d3:<rule_code>"
  item_type: ChecklistItemType
  title: string
  description: string
  origin: ItemOrigin
  canonical_key?: string | null
  required: boolean
  visible: boolean
  status: FieldStatus
  item_revision: number // send as expected_item_revision on PATCH
  locked_by_user: boolean
  selected_part_id?: string | null // Radio
  text_value?: string | null // Freetext
  parts: PartStateView[] // Radio / Checkbox / Image
  fact_id?: string | null
  confidence?: number | null
  review_reasons: ReviewReason[]
  provenance: ProvenanceBadge[]
  d3_insight_ids: string[]
  locks_segment: boolean
  signing_person_type?: 'User' | 'Customer' | 'Other' | null
  sync_state: SyncState
}

export interface SegmentView {
  segment_index: number
  name: string
  text_color: string
  background_color: string
  visible: boolean
  completed: boolean
  locked: boolean
  filled_count: number
  required_count: number
  needs_human_count: number
  missing_required_count: number
  items: ItemView[]
}

export interface BlockView {
  block_index: number
  name: string
  text_color: string
  background_color: string
  visible: boolean
  filled_count: number
  required_count: number
  needs_human_count: number
  missing_required_count: number
  segments: SegmentView[]
}

export interface FlagView {
  flag_id: string
  visit_id: string
  reason: ReviewReason
  severity: 'info' | 'warning' | 'critical'
  title: string
  detail: string
  item_id?: string | null
  part_id?: string | null
  d3_fact_id?: string | null
  rule_code?: string | null
  status: 'open' | 'confirmed' | 'dismissed' | 'resolved'
  resolved_by?: string | null
  resolved_at?: string | null
  resolution_note?: string | null
  provenance: ProvenanceBadge[]
  flywheel_provenance?: FlywheelProvenance | null
}

export interface VisitSummaryView {
  visit_id: string
  checklist_id: string
  postal_code: string
  city?: string | null
  title?: string | null
  street_address?: string | null
  homeowner_name?: string | null
  scheduled_date?: string | null
  scheduled_window?: string | null
  job_description?: string | null
  is_current_visit?: boolean
  era_bucket: EraBucket
  project_scope: ProjectScope[]
  building_type: BuildingType
  vnb_name?: string | null
  created_at: string
  updated_at: string
  total_items: number
  filled_items: number
  needs_human_items: number
  missing_required_items: number
  open_flags_count: number
  photo_count?: number
  audio_count?: number
  submission_status?: 'not_started' | 'in_progress' | 'submitted' | 'exception'
  submitted_at?: string | null
  post_visit_action: PostVisitAction
  sync_state: SyncState
}

export interface ChecklistYView {
  contract_version: '1.0.0'
  visit_id: string
  checklist_id: string
  checklist_type: ChecklistParentType
  visit_revision: number
  intake: D1Intake
  blocks: BlockView[]
  canonical_facts: CanonicalFactView[]
  flags: FlagView[]
  d3_insights: D3InsightCard[]
  pipeline_traces: PipelineStageTrace[]
  post_visit_action: PostVisitAction
  homeowner_followup_draft?: string | null
  summary: VisitSummaryView
  generated_at: string
}

// --- Write: Human Edits & Flag Disposition ---

export interface ItemPatchRequest {
  expected_item_revision: number // >= 1 (item-scoped optimistic lock)
  actor?: 'consultant' | 'planner' | 'homeowner' // default "consultant"
  action: 'set_value' | 'mark_not_applicable' | 'clear' | 'unlock' | 'sign'
  part_id?: string | null // required for Checkbox / Image part edits
  text_value?: string | null // Freetext
  selected_part_id?: string | null // Radio UUID
  checked?: boolean | null // Checkbox part
  attachment_ids?: string[] | null // Image part
  signer_name?: string | null // Signature only
  note?: string | null
}

export interface FlagPatchRequest {
  status: 'confirmed' | 'dismissed' | 'resolved'
  actor?: 'consultant' | 'planner'
  resolution_note?: string | null
  override_item_id?: string | null
  override_part_id?: string | null
  override_value?: string | null
}

export interface PhotoRequestCreate {
  item_id: string
  actor?: 'planner' | 'consultant'
}

export interface PhotoRequestView {
  request_id: string
  visit_id: string
  item_id: string
  item_title: string
  status: 'open' | 'fulfilled'
  requested_by: string
  requested_at: string
}

// --- Stream: SSE (GET /api/visits/{id}/events) & Errors ---

export interface SSEEventPayload {
  event_type:
    | 'y_delta'
    | 'd3_update'
    | 'flag_update'
    | 'photo_processed'
    | 'sync_ack'
    | 'heartbeat'
  visit_id: string
  visit_revision: number
  changed_item_ids: string[]
  changed_flag_ids: string[]
  d3_insights: D3InsightCard[]
  flywheel_provenance?: FlywheelProvenance | null
  message?: string | null
  emitted_at: string
}

export interface ApiErrorResponse {
  error_code: string // e.g. "REVISION_CONFLICT", "VALIDATION_ERROR"
  message: string
  detail?: Record<string, unknown> | null
  request_id?: string | null
}

// --- Read: Strict Export (GET /api/visits/{id}/export/reonic) ---

export type ReonicExportAnswer =
  | { type: 'Radio'; selectedPartId: string | null; notApplicable: boolean }
  | { type: 'Freetext'; text: string | null; notApplicable: boolean }
  | { type: 'Checkbox'; parts: Record<string, { checked: boolean; notApplicable: boolean }> }
  | { type: 'Image'; parts: Record<string, { attachmentIds: string[]; notApplicable: boolean }> }
  | { type: 'Signature'; signed: boolean; signerName: string | null }

export interface ReonicStrictExport {
  checklistType: ChecklistParentType
  templateName?: string | null
  answers: Record<string, ReonicExportAnswer> // Verbatim Checklist X UUIDs only
}

// --- Wave 3 Read Models (POST /api/d3/preview, GET /api/visits/{id}/sync-pack, GET /api/eval) ---

export interface D3PreviewResponse {
  elapsed_ms: number
  era_bucket: EraBucket
  postal_code: string
  vnb_name?: string | null
  silent_by_default: boolean
  d3_insights: D3InsightCard[]
  street_twin?: Record<string, unknown> | null
}

export interface SyncPackResponse {
  visit_id: string
  visit_revision?: number
  plz?: string
  era_bucket?: EraBucket
  vnb_name?: string | null
  generated_at: string
  estimated_bytes?: number
  byte_size?: number
  offline_checklist_version?: string
  d3_insights?: D3InsightCard[]
  required_item_ids?: string[]
  missing_item_ids?: string[]
  open_flags_count?: number
  compiled_batch?: Record<string, unknown>
  photo_slots?: Array<Record<string, unknown>>
}

export interface EvalCalibrationBin {
  bin_index: number
  range_label: string
  avg_confidence: number
  empirical_accuracy: number
  count: number
}

export interface EvalLeaderboardRow {
  visit_id: string
  label: string
  field_accuracy: number
  flag_recall: number | null
  false_positives: number
  invented_answers: number
  status: 'pass' | 'warn'
  known_failure?: string | null
}

export interface RawBackendEvalLeaderboardRow {
  visit_id?: string
  label?: string
  suite_id?: string
  model_name?: string
  runs?: number
  field_accuracy?: number
  avg_field_accuracy?: number
  flag_recall?: number
  avg_flag_recall?: number
  false_positives?: number
  invented_answers?: number
  hallucinated_fields?: number
  avg_latency_ms?: number
  total_cost_usd?: number
  status?: 'pass' | 'warn'
  known_failure?: string | null
}

export interface RawBackendEvalCalibrationBin {
  bin?: number
  bin_index?: number
  range_label?: string
  sample_count?: number
  count?: number
  accuracy?: number
  empirical_accuracy?: number
  avg_confidence?: number
  abs_gap?: number
}

export interface RawBackendEvalCalibration {
  ece_10bin?: number
  ece_10_bin?: number
  total_samples?: number
  bins?: RawBackendEvalCalibrationBin[]
  total_cost_usd?: number
  total_baseline_cost_usd?: number
  cost_saved_usd?: number
  cost_saved_pct?: number
}

export interface RawBackendEvalResponse {
  source?: EvalDashboardResponse['source']
  engine_mode?: string
  server_elapsed_ms?: number
  evaluated_visits?: number
  avg_field_accuracy?: number
  avg_flag_recall?: number
  invented_answers_total?: number
  ece_10_bin?: number
  cost_saved_pct?: number
  cost_per_visit_eur?: number
  all_llm_cost_per_visit_eur?: number
  d3_p50_latency_ms?: number
  calibration?: RawBackendEvalCalibration
  calibration_bins?: RawBackendEvalCalibrationBin[]
  leaderboard?: RawBackendEvalLeaderboardRow[]
  calibrated_thresholds?: EvalDashboardResponse['calibrated_thresholds']
  updated_at?: string
}

export interface EvalDashboardResponse {
  source: 'clickhouse_live' | 'backend_seed' | 'demo_fallback'
  run_label?: string
  evaluated_visits: number
  avg_field_accuracy: number
  avg_flag_recall: number
  invented_answers_total: number
  ece_10_bin: number | null
  cost_saved_pct: number | null
  cost_per_visit_eur: number | null
  all_llm_cost_per_visit_eur: number | null
  d3_p50_latency_ms: number | null
  calibration_bins: EvalCalibrationBin[]
  leaderboard: EvalLeaderboardRow[]
  calibrated_thresholds?: {
    tau_fill_standard: number
    tau_fill_grid: number
    source: string
    total_samples: number
    target_precision?: number
  } | null
  engine_mode?: string
  updated_at: string
}
