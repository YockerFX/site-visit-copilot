export type ItemStatus = 'filled' | 'missing' | 'conflict' | 'needs_human'
export type ItemType = 'Radio' | 'Checkbox' | 'Freetext' | 'Image' | 'Signature'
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
  speaker?: 'Berater (Uwe)' | 'Hausbesitzer'
  quote?: string
  text?: string
  highlightLabel?: string
  /** [ymin, xmin, ymax, xmax] on a 0-1000 scale (backend photo evidence only) */
  bbox?: number[]
}

export interface ConflictOption {
  label: string
  value: string | string[]
  sourceType: 'photo' | 'transcript'
  rationale: string
}

export interface ChecklistItem {
  id: string
  blockId: string
  segment: string
  label: string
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
  /** Required by the checklist template; absent in demo data (treated as required). */
  required?: boolean
  /** Reonic image part ids of an Image item, used to request a photo from Uwe. */
  partIds?: string[]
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
  /** Backend flag state; absent in demo data. */
  status?: 'open' | 'acknowledged' | 'confirmed' | 'dismissed' | 'resolved'
  /** Regulatory flags (asbestos, meter cabinet standard, ...) block the approval until acknowledged. */
  regulatory?: boolean
  ruleCode?: string
  acknowledgedBy?: string
  acknowledgedAt?: string
  acknowledgeNote?: string
}

export interface PhotoRequest {
  id: string
  slotId: string
  partId?: string
  note: string
  status: 'requested' | 'received'
  createdAt: string
  receivedAt?: string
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
  /** Planner requests for missing photos (live data only). */
  requests?: PhotoRequest[]
  documents: DocumentRef[]
  houseBrief: HouseBrief
}

export interface EvalVisitMetric {
  id: string
  name: string
  fieldAccuracy: number
  flagRecall: number
  falsePositives: number
  inventedAnswers: number
  status: 'pass' | 'warn'
  knownFailure?: string
}
