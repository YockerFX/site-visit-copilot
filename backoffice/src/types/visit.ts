// UI view model rendered by the backoffice components. Wire shapes from the backend live in
// reonic-contracts.ts and are mapped into this model by lib/checklistYAdapter.ts.
import type {
  CanonicalFactView,
  ChecklistItemType,
  D1Intake,
  D3InsightCard,
  FlywheelProvenance,
  ItemOrigin,
  PartStateView,
  PipelineStageTrace,
  PostVisitAction,
  ProvenanceBadge,
  ReviewReason,
  SyncState,
} from '@/types/reonic-contracts'

export type ItemStatus =
  | 'filled'
  | 'missing'
  | 'conflict'
  | 'needs_human'
  | 'not_applicable'
  | 'hidden'

export type ItemType = ChecklistItemType
export type FlagLevel = 'high' | 'medium' | 'info'
export type FlagKind = 'overlooked' | 'missing' | 'conflict' | 'quality'
export type StepState = 'done' | 'running' | 'pending' | 'error'
export type VisitReviewStatus = 'needs_review' | 'in_clarification' | 'approved'

export type TeamRole = 'field' | 'support' | 'planner' | 'sales' | 'system'
export type WorkspaceRoleView = 'overview' | 'planner' | 'support'
export type WorkflowStageId =
  | 'onsite_capture'
  | 'ai_check'
  | 'cs_clarification'
  | 'planner_review'
  | 'offer_ready'

export type SubmissionCompleteness = 'complete' | 'exception'

export interface OwnerOption {
  id: string
  name: string
  role: Exclude<TeamRole, 'system'>
  roleLabel: string
  initials: string
}

export interface HandoffTask {
  id: string
  title: string
  description: string
  ownerRole: Exclude<TeamRole, 'system'>
  done: boolean
  completedBy?: string
  completedAt?: string
  linkedFlagId?: string
  linkedItemId?: string
  blockingOffer?: boolean
}

export interface EvidenceItem {
  type: 'photo' | 'transcript'
  fact_id: string
  file?: string
  url?: string
  segment?: number
  timestamp?: string
  speaker?: string
  quote?: string
  text?: string
  highlightLabel?: string
  sourceType?: ProvenanceBadge['source_type']
  confidence?: number | null
  capturedAt?: string | null
  photoId?: string | null
  bbox?: number[] | null
  candidateValue?: string | null
}

export interface ConflictOption {
  label: string
  value: string | string[]
  selectedPartId?: string | null
  sourceType: 'photo' | 'transcript'
  rationale: string
}

export interface ChecklistItem {
  id: string
  blockId: string
  segment: string
  label: string
  description?: string
  type: ItemType
  options?: string[]
  value: string | string[] | null
  status: ItemStatus
  confidence: number | null
  evidence: EvidenceItem[]
  note?: string
  source: 'pipeline' | 'user'
  lockedByUser?: boolean
  conflictOptions?: ConflictOption[]
  // Frozen v1.0.0 Checklist Y contract fields
  canonicalKey?: string | null
  itemRevision?: number
  origin?: ItemOrigin
  visible?: boolean
  required?: boolean
  selectedPartId?: string | null
  parts?: PartStateView[]
  factId?: string | null
  reviewReasons?: ReviewReason[]
  provenance?: ProvenanceBadge[]
  d3InsightIds?: string[]
  locksSegment?: boolean
  signingPersonType?: 'User' | 'Customer' | 'Other' | null
  signerName?: string | null
  syncState?: SyncState
}

export interface ChecklistBlock {
  id: string
  name: string
  shortCode: string
  color: 'amber' | 'sky' | 'emerald' | 'violet' | 'slate'
  active: boolean
  description: string
}

export interface PhotoRecord {
  file: string
  url: string
  photoId?: string
  slotId: string
  slotLabel: string
  category: string
  capturedAt: string
  quality: {
    ok: boolean
    issues: string[]
  }
  aiSummary: string
  riskBadge?: string
  linkedItemIds: string[]
  isDeferredDemoPhoto?: boolean
  bbox?: number[] | null
}

export interface PhotoSlotDef {
  id: string
  label: string
  blockName: string
  required: boolean
  hint: string
}

export interface VisitFlag {
  id: string
  level: FlagLevel
  kind: FlagKind
  title: string
  text: string
  recommendedAction: string
  estimatedImpact?: string
  itemId: string
  evidence: EvidenceItem[]
  resolved?: boolean
  // Frozen v1.0.0 FlagView contract fields
  flagStatus?: 'open' | 'confirmed' | 'dismissed' | 'resolved'
  reason?: ReviewReason
  partId?: string | null
  d3FactId?: string | null
  ruleCode?: string | null
  resolutionNote?: string | null
  flywheelProvenance?: FlywheelProvenance | null
}

export interface PipelineProgress {
  triage: StepState
  facts: StepState
  fill: StepState
  crosscheck: StepState
}

export interface TimelineEvent {
  id: string
  dateGroup: string
  time: string
  kind: 'system' | 'voice' | 'photo' | 'flag' | 'comment' | 'action'
  role: TeamRole
  author?: string
  authorInitials?: string
  text: string
  badge?: string
  detailLabel?: string
  detailContent?: string
  evidenceFile?: string
}

export interface CustomerInfo {
  name: string
  projectCode: string
  visitCountLabel: string
  email: string
  phone: string
  preferredChannel: string
  street: string
  postalCode: string
  city: string
  country: string
  buildingYear: number
  buildingType: string
  livingAreaSqm: number
  ownership: string
  lastContactedLabel: string
}

export interface ConsultantInfo {
  name: string
  role: string
  device: string
  syncStatus: string
  lastSync: string
}

export interface DocumentRef {
  code: string
  title: string
  date: string
  status: string
  format: 'JSON' | 'PDF' | 'REONIC'
}

export interface HouseBrief {
  headline: string
  topTakeaways: string[]
  nextSteps: string[]
}

export interface VisitRecord {
  /** Planner changed local-only workspace fields; kept across server refetches. */
  workspaceTouched?: boolean
  id: string
  orderNumber: string
  title: string
  createdAtLabel: string
  sourceLabel: string
  scopeSummary: string
  reviewStatus: VisitReviewStatus
  submissionCompleteness: SubmissionCompleteness
  exceptionReason?: string
  workflowStage: WorkflowStageId
  currentOwnerId: string
  nextActionSummary: string
  lastActivityLabel: string
  handoffTasks: HandoffTask[]
  notes: string
  tags: string[]
  customer: CustomerInfo
  consultant: ConsultantInfo
  timeSavedMinutes: number
  blocks: ChecklistBlock[]
  availableExtraBlocks: ChecklistBlock[]
  items: ChecklistItem[]
  photoSlots: PhotoSlotDef[]
  photos: PhotoRecord[]
  flags: VisitFlag[]
  progress: PipelineProgress
  timeline: TimelineEvent[]
  documents: DocumentRef[]
  houseBrief: HouseBrief
  // Frozen v1.0.0 ChecklistYView extensions
  isLiveBackend?: boolean
  visitRevision?: number
  checklistType?: string
  syncState?: SyncState
  d1Intake?: D1Intake
  d3Insights?: D3InsightCard[]
  canonicalFacts?: CanonicalFactView[]
  pipelineTraces?: PipelineStageTrace[]
  postVisitAction?: PostVisitAction
  homeownerFollowupDraft?: string | null
}
