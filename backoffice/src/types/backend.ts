// Subset of app/contracts/ui_views.py that the backoffice reads. Keep in sync by hand.

export type BackendFieldStatus = 'filled' | 'needs_human' | 'missing' | 'not_applicable' | 'hidden'

export interface BackendProvenance {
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
  /** [ymin, xmin, ymax, xmax], 0-1000 */
  bbox?: number[] | null
  confidence?: number | null
  captured_at?: string | null
}

export interface BackendPart {
  part_id: string
  label: string
  required: boolean
  status: BackendFieldStatus
  checked?: boolean | null
  attachment_ids: string[]
  fact_id?: string | null
  confidence?: number | null
  provenance: BackendProvenance[]
  review_reasons: string[]
}

export interface BackendItem {
  item_id: string
  item_type: string
  title: string
  description: string
  required: boolean
  visible: boolean
  status: BackendFieldStatus
  locked_by_user: boolean
  selected_part_id?: string | null
  text_value?: string | null
  parts: BackendPart[]
  fact_id?: string | null
  confidence?: number | null
  review_reasons: string[]
  provenance: BackendProvenance[]
}

export interface BackendSegment {
  segment_index: number
  name: string
  visible: boolean
  items: BackendItem[]
}

export interface BackendBlock {
  block_index: number
  name: string
  visible: boolean
  segments: BackendSegment[]
}

export interface BackendFlag {
  flag_id: string
  visit_id: string
  reason: string
  severity: 'info' | 'warning' | 'critical'
  title: string
  detail: string
  item_id?: string | null
  status: 'open' | 'acknowledged' | 'confirmed' | 'dismissed' | 'resolved'
  part_id?: string | null
  rule_code?: string | null
  d3_fact_id?: string | null
  resolved_by?: string | null
  resolved_at?: string | null
  resolution_note?: string | null
  provenance: BackendProvenance[]
}

export interface BackendAuditEvent {
  seq: number
  event_type: string
  recorded_at: string
  payload: Record<string, unknown>
}

export interface BackendPhotoRequest {
  request_id: string
  slot_id: string
  part_id?: string | null
  note: string
  status: 'requested' | 'received'
  created_at: string
  received_at?: string | null
  received_photo_id?: string | null
}

export interface BackendFact {
  fact_id: string
  canonical_key: string
  value: unknown
  confidence: number
  provenance: BackendProvenance[]
  linked_item_ids: string[]
  conflict_fact_ids: string[]
}

export interface BackendTrace {
  stage: string
  status: 'ok' | 'skipped' | 'fallback' | 'error'
}

export interface BackendIntake {
  postal_code: string
  construction_year?: number | null
  project_scope: string[]
  building_type: string
  street_address?: string | null
  city?: string | null
  visit_label?: string | null
}

export interface BackendVisitSummary {
  visit_id: string
  checklist_id: string
  postal_code: string
  city?: string | null
  project_scope: string[]
  building_type: string
  created_at: string
  updated_at: string
  total_items: number
  filled_items: number
  open_flags_count: number
}

export interface BackendChecklistY {
  visit_id: string
  visit_revision: number
  intake: BackendIntake
  blocks: BackendBlock[]
  canonical_facts: BackendFact[]
  flags: BackendFlag[]
  pipeline_traces: BackendTrace[]
  homeowner_followup_draft?: string | null
  summary: BackendVisitSummary
  generated_at: string
}
