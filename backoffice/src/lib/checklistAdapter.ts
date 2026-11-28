// Single adapter from the backend ChecklistYView (app/contracts/ui_views.py) to the UI
// VisitRecord. Pure functions only (no fetch, no DOM) so it can be checked in isolation.
import type {
  ChecklistBlock,
  ChecklistItem,
  ConflictOption,
  EvidenceItem,
  FlagKind,
  FlagLevel,
  ItemStatus,
  ItemType,
  PhotoRecord,
  PhotoRequest,
  PhotoSlotDef,
  PipelineProgress,
  StepState,
  TimelineEvent,
  VisitFlag,
  VisitRecord,
} from '../types/visit'
import type {
  BackendAuditEvent,
  BackendBlock,
  BackendChecklistY,
  BackendFact,
  BackendFlag,
  BackendItem,
  BackendPhotoRequest,
  BackendProvenance,
  BackendTrace,
  BackendVisitSummary,
} from '../types/backend'

/** Marker scheme for photos served by the backend; resolved to blob URLs by AuthImage. */
export const BACKEND_PHOTO_PREFIX = 'backend-photo:'

export function backendPhotoRef(visitId: string, photoId: string): string {
  return `${BACKEND_PHOTO_PREFIX}${encodeURIComponent(visitId)}/${encodeURIComponent(photoId)}`
}

export function parseBackendPhotoRef(
  ref: string,
): { visitId: string; photoId: string } | null {
  if (!ref.startsWith(BACKEND_PHOTO_PREFIX)) return null
  const [visitId, photoId] = ref.slice(BACKEND_PHOTO_PREFIX.length).split('/')
  if (!visitId || !photoId) return null
  return { visitId: decodeURIComponent(visitId), photoId: decodeURIComponent(photoId) }
}

const SUPPORTED_TYPES: ItemType[] = ['Radio', 'Checkbox', 'Freetext', 'Image', 'Signature']
const BLOCK_COLORS: ChecklistBlock['color'][] = ['amber', 'sky', 'emerald', 'violet', 'slate']

function formatTimestamp(seconds: number | null | undefined): string {
  const total = Math.max(0, Math.round(seconds ?? 0))
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}

function formatClock(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

function formatDateTimeLabel(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return d.toLocaleString('de-DE', { dateStyle: 'long', timeStyle: 'short' })
}

export function provenanceToEvidence(
  visitId: string,
  prov: BackendProvenance,
  factId: string,
): EvidenceItem | null {
  if (prov.source_type === 'photo' || prov.photo_id) {
    const photoId = prov.photo_id ?? prov.source_id
    const ev: EvidenceItem = {
      type: 'photo',
      fact_id: factId,
      file: photoId,
      url: backendPhotoRef(visitId, photoId),
      text: prov.label,
      highlightLabel: prov.label,
    }
    if (prov.bbox && prov.bbox.length === 4) ev.bbox = [...prov.bbox]
    return ev
  }
  if (
    prov.source_type === 'transcript' ||
    prov.source_type === 'voice_note' ||
    prov.source_type === 'chat'
  ) {
    const speaker = (prov.speaker ?? '').toLowerCase()
    return {
      type: 'transcript',
      fact_id: factId,
      segment: Math.round(prov.time_seconds ?? 0),
      timestamp: formatTimestamp(prov.time_seconds),
      speaker: /berater|consultant|uwe/.test(speaker) ? 'Berater (Uwe)' : 'Hausbesitzer',
      quote: prov.quote ?? prov.label,
      text: prov.label,
    }
  }
  // d1_intake, d3_prior, human_edit, rule_engine have no photo/transcript view.
  return null
}

function collectProvenance(item: BackendItem): BackendProvenance[] {
  const seen = new Set<string>()
  const out: BackendProvenance[] = []
  for (const prov of [...item.provenance, ...item.parts.flatMap((p) => p.provenance)]) {
    const key = `${prov.source_type}|${prov.source_id}|${prov.photo_id ?? ''}|${(prov.bbox ?? []).join(',')}`
    if (!seen.has(key)) {
      seen.add(key)
      out.push(prov)
    }
  }
  return out
}

function mapStatus(item: BackendItem): ItemStatus {
  const reasons = [...item.review_reasons, ...item.parts.flatMap((p) => p.review_reasons)]
  if (reasons.includes('conflict') || reasons.includes('post_edit_evidence_conflict')) {
    return 'conflict'
  }
  switch (item.status) {
    case 'filled':
    case 'not_applicable':
      return 'filled'
    case 'needs_human':
      return 'needs_human'
    default:
      return 'missing'
  }
}

function mapValue(item: BackendItem, type: ItemType): string | string[] | null {
  if (item.status === 'not_applicable') return 'Nicht zutreffend'
  switch (type) {
    case 'Radio': {
      const part = item.parts.find((p) => p.part_id === item.selected_part_id)
      return part ? part.label : null
    }
    case 'Checkbox': {
      const labels = item.parts.filter((p) => p.checked).map((p) => p.label)
      return labels.length > 0 ? labels : null
    }
    case 'Image': {
      const ids = item.parts.flatMap((p) => p.attachment_ids)
      return ids.length > 0 ? ids : null
    }
    default:
      return item.text_value ?? null
  }
}

function factValueText(fact: BackendFact): string {
  const v = fact.value
  if (Array.isArray(v)) return v.map(String).join(', ')
  if (v === null || v === undefined) return ''
  return typeof v === 'object' ? JSON.stringify(v) : String(v)
}

function buildConflictOptions(
  item: BackendItem,
  factsById: Map<string, BackendFact>,
): ConflictOption[] | undefined {
  const own = item.fact_id ? factsById.get(item.fact_id) : undefined
  if (!own) return undefined
  const facts = [own, ...own.conflict_fact_ids.map((id) => factsById.get(id)).filter(Boolean)] as BackendFact[]
  const options: ConflictOption[] = []
  for (const fact of facts) {
    const label = factValueText(fact)
    if (!label) continue
    const prov = fact.provenance[0]
    options.push({
      label,
      value: label,
      sourceType: prov && (prov.source_type === 'photo' || prov.photo_id) ? 'photo' : 'transcript',
      rationale: prov ? (prov.quote ?? prov.label) : 'Kein Beleg angegeben',
    })
  }
  return options.length >= 2 ? options : undefined
}

function mapItem(
  visitId: string,
  blockId: string,
  segmentName: string,
  item: BackendItem,
  factsById: Map<string, BackendFact>,
): ChecklistItem | null {
  const type = item.item_type as ItemType
  if (!SUPPORTED_TYPES.includes(type) || !item.visible || item.status === 'hidden') return null

  const provenance = collectProvenance(item)
  const factId = item.fact_id ?? item.item_id
  const evidence = provenance
    .map((p) => provenanceToEvidence(visitId, p, factId))
    .filter((e): e is EvidenceItem => e !== null)
  const otherLabels = provenance
    .filter((p) => !provenanceToEvidence(visitId, p, factId))
    .map((p) => p.label)
  const status = mapStatus(item)

  return {
    id: item.item_id,
    blockId,
    segment: segmentName,
    label: item.title,
    type,
    options: type === 'Radio' || type === 'Checkbox' ? item.parts.map((p) => p.label) : undefined,
    value: mapValue(item, type),
    status,
    confidence: item.confidence ?? null,
    evidence,
    note: otherLabels.length > 0 ? otherLabels.join(' · ') : undefined,
    source: item.locked_by_user ? 'user' : 'pipeline',
    lockedByUser: item.locked_by_user || undefined,
    conflictOptions: status === 'conflict' ? buildConflictOptions(item, factsById) : undefined,
    required: item.required,
    partIds: type === 'Image' ? item.parts.map((p) => p.part_id) : undefined,
  }
}

function mapFlag(visitId: string, flag: BackendFlag): VisitFlag {
  const level: FlagLevel =
    flag.severity === 'critical' ? 'high' : flag.severity === 'warning' ? 'medium' : 'info'
  let kind: FlagKind
  switch (flag.reason) {
    case 'conflict':
    case 'post_edit_evidence_conflict':
      kind = 'conflict'
      break
    case 'retake_recommended':
    case 'low_confidence':
      kind = 'quality'
      break
    case 'door_closed':
    case 'signature_required':
      kind = 'missing'
      break
    default:
      kind = 'overlooked'
  }
  const evidence = flag.provenance
    .map((p) => provenanceToEvidence(visitId, p, flag.flag_id))
    .filter((e): e is EvidenceItem => e !== null)
  return {
    id: flag.flag_id,
    level,
    kind,
    title: flag.title,
    text: flag.detail,
    recommendedAction: flag.resolution_note ?? 'Beleg prüfen und Hinweis bestätigen oder verwerfen.',
    itemId: flag.item_id ?? '',
    evidence,
    resolved: flag.status === 'resolved' || flag.status === 'dismissed',
    status: flag.status,
    regulatory: flag.severity === 'critical' || Boolean(flag.rule_code ?? flag.d3_fact_id),
    ruleCode: flag.rule_code ?? flag.d3_fact_id?.replace(/^d3:/, '') ?? undefined,
    acknowledgedBy: flag.status === 'acknowledged' ? (flag.resolved_by ?? undefined) : undefined,
    acknowledgedAt: flag.status === 'acknowledged' ? formatClock(flag.resolved_at) : undefined,
    acknowledgeNote: flag.status === 'acknowledged' ? (flag.resolution_note ?? undefined) : undefined,
  }
}

export function adaptPhotoRequests(requests: BackendPhotoRequest[]): PhotoRequest[] {
  return requests.map((r) => ({
    id: r.request_id,
    slotId: r.slot_id,
    partId: r.part_id ?? undefined,
    note: r.note,
    status: r.status,
    createdAt: r.created_at,
    receivedAt: r.received_at ?? undefined,
  }))
}

const DATE_FORMAT: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short', year: 'numeric' }

/** Maps the backend audit log (newest first) to timeline entries; internal bookkeeping events are dropped. */
export function adaptAuditEvents(events: BackendAuditEvent[], visit: VisitRecord): TimelineEvent[] {
  const itemLabel = (id: unknown) => visit.items.find((i) => i.id === id)?.label ?? 'Feld'
  const flagLabel = (id: unknown) => visit.flags.find((f) => f.id === id)?.title ?? 'Hinweis'
  const slotLabel = (id: unknown) => String(id ?? '').replace(/_/g, ' ')
  const str = (v: unknown) => (typeof v === 'string' ? v : '')
  const out: TimelineEvent[] = []
  for (const ev of [...events].sort((a, b) => b.seq - a.seq)) {
    const p = ev.payload
    const base = {
      id: `audit-${ev.seq}`,
      dateGroup: new Date(ev.recorded_at).toLocaleDateString('de-DE', DATE_FORMAT),
      time: formatClock(ev.recorded_at),
    }
    const planner = p.actor === 'planner'
    switch (ev.event_type) {
      case 'visit_created':
        out.push({ ...base, kind: 'system', role: 'system', text: 'Besuch angelegt.' })
        break
      case 'd2_event':
        if (p.kind === 'photo_stored') {
          out.push({ ...base, kind: 'photo', role: 'field', author: 'Uwe', text: 'Foto eingegangen und von der Pipeline geprüft.', badge: 'Foto' })
        } else {
          out.push({ ...base, kind: 'system', role: 'system', text: 'Neue Eingabe von Uwe verarbeitet.' })
        }
        break
      case 'photo_requested':
        out.push({ ...base, kind: 'action', role: 'planner', author: 'Planer', text: `Foto bei Uwe angefordert: ${slotLabel(p.slot_id)}${str(p.note) ? ` – ${str(p.note)}` : ''}`, badge: 'Angefordert' })
        break
      case 'photo_request_received':
        out.push({ ...base, kind: 'photo', role: 'field', author: 'Uwe', text: `Angefordertes Foto eingegangen: ${slotLabel(p.slot_id)}`, badge: 'Erhalten' })
        break
      case 'item_patched':
        out.push({
          ...base,
          kind: 'action',
          role: planner ? 'planner' : 'field',
          author: planner ? 'Planer' : 'Uwe',
          text: `${itemLabel(p.item_id)} geändert${str(p.note) ? `: ${str(p.note)}` : '.'}`,
          badge: 'Änderung',
        })
        break
      case 'flag_patched':
        out.push({
          ...base,
          kind: 'flag',
          role: planner ? 'planner' : 'field',
          author: planner ? 'Planer' : 'Uwe',
          text: `Hinweis „${flagLabel(p.flag_id)}“ ${p.status === 'acknowledged' ? 'zur Kenntnis genommen' : `als ${str(p.status)} markiert`}${str(p.note) ? `: ${str(p.note)}` : '.'}`,
          badge: p.status === 'acknowledged' ? 'Quittiert' : 'Hinweis',
        })
        break
      case 'visit_submitted':
        out.push({ ...base, kind: 'action', role: 'field', author: 'Uwe', text: 'Besuch von Uwe abgeschickt.', badge: 'Eingereicht' })
        break
      default:
        break // snapshot_saved / idempotency_recorded are bookkeeping
    }
  }
  return out
}

function stepState(traces: BackendTrace[], stages: string[]): StepState {
  const hits = traces.filter((t) => stages.some((s) => t.stage.startsWith(s)))
  if (hits.length === 0) return traces.length === 0 ? 'pending' : 'done'
  return hits.some((t) => t.status === 'error') ? 'error' : 'done'
}

export function mapProgress(traces: BackendTrace[]): PipelineProgress {
  return {
    triage: stepState(traces, ['d2_ingest']),
    facts: stepState(traces, ['d3_engine', 'rules_dag']),
    fill: stepState(traces, ['adjudicator', 'decision1']),
    crosscheck: stepState(traces, ['evidence_fusion', 'projector']),
  }
}

function initialsOf(name: string): string {
  const words = name.replace(/[^\p{L}\p{N} ]/gu, '').split(' ').filter(Boolean)
  return (words.length > 1 ? words[0][0] + words[1][0] : name.slice(0, 2)).toUpperCase()
}

const SCOPE_LABELS: Record<string, string> = {
  pv: 'PV',
  battery: 'Speicher',
  heat_pump: 'Wärmepumpe',
  wallbox: 'Wallbox',
}

function scopeSummary(scope: string[]): string {
  return scope.map((s) => SCOPE_LABELS[s] ?? s).join(' + ')
}

export function adaptChecklistY(y: BackendChecklistY): VisitRecord {
  const visitId = y.visit_id
  const factsById = new Map(y.canonical_facts.map((f) => [f.fact_id, f]))

  const blocks: ChecklistBlock[] = []
  const items: ChecklistItem[] = []
  const photoSlots: PhotoSlotDef[] = []
  const photos = new Map<string, PhotoRecord>()

  const addPhoto = (photoId: string, slot: PhotoSlotDef | null, itemId: string, summary: string, capturedAt: string) => {
    const existing = photos.get(photoId)
    if (existing) {
      if (!existing.linkedItemIds.includes(itemId)) existing.linkedItemIds.push(itemId)
      return
    }
    photos.set(photoId, {
      file: photoId,
      url: backendPhotoRef(visitId, photoId),
      slotId: slot?.id ?? 'slot_unassigned',
      slotLabel: slot?.label ?? 'Nicht zugeordnet',
      category: 'backend',
      capturedAt,
      quality: { ok: true, issues: [] },
      aiSummary: summary,
      linkedItemIds: [itemId],
    })
  }

  y.blocks
    .filter((b: BackendBlock) => b.visible)
    .forEach((block, idx) => {
      const blockId = `block-${block.block_index}`
      blocks.push({
        id: blockId,
        name: block.name,
        shortCode: initialsOf(block.name),
        color: BLOCK_COLORS[idx % BLOCK_COLORS.length],
        active: true,
        description: '',
      })
      for (const segment of block.segments.filter((s) => s.visible)) {
        for (const backendItem of segment.items) {
          const mapped = mapItem(visitId, blockId, segment.name, backendItem, factsById)
          if (!mapped) continue
          items.push(mapped)

          if (mapped.type === 'Image') {
            for (const part of backendItem.parts) {
              const slot: PhotoSlotDef = {
                id: part.part_id,
                label: part.label || backendItem.title,
                blockName: segment.name,
                required: part.required,
                hint: backendItem.description,
              }
              photoSlots.push(slot)
              for (const attachment of part.attachment_ids) {
                const prov = part.provenance.find((p) => (p.photo_id ?? p.source_id) === attachment)
                addPhoto(attachment, slot, mapped.id, prov?.label ?? '', formatClock(prov?.captured_at))
              }
            }
          }
          // Photos cited as evidence for non-image items are still shown in the photo gallery.
          for (const prov of collectProvenance(backendItem)) {
            if (prov.source_type === 'photo' || prov.photo_id) {
              addPhoto(prov.photo_id ?? prov.source_id, null, mapped.id, prov.label, formatClock(prov.captured_at))
            }
          }
        }
      }
    })

  const intake = y.intake
  const flags = y.flags.map((f) => mapFlag(visitId, f))
  const title = intake.visit_label ?? intake.street_address ?? `${intake.postal_code} ${intake.city ?? ''}`.trim()

  return {
    id: visitId,
    orderNumber: visitId.length > 12 ? `${visitId.slice(0, 8)}…` : visitId,
    title,
    createdAtLabel: formatDateTimeLabel(y.summary.created_at),
    sourceLabel: 'iOS Vor-Ort-App',
    scopeSummary: scopeSummary(intake.project_scope),
    reviewStatus: 'needs_review',
    submissionCompleteness: 'complete',
    workflowStage: 'planner_review',
    currentOwnerId: '',
    nextActionSummary:
      flags.some((f) => !f.resolved)
        ? `${flags.filter((f) => !f.resolved).length} offene Hinweise prüfen`
        : 'Keine offenen Hinweise',
    lastActivityLabel: formatDateTimeLabel(y.summary.updated_at),
    handoffTasks: [],
    notes: '',
    tags: [],
    customer: {
      name: title,
      projectCode: visitId,
      visitCountLabel: '',
      email: '',
      phone: '',
      preferredChannel: '',
      street: intake.street_address ?? '',
      postalCode: intake.postal_code,
      city: intake.city ?? '',
      country: 'Deutschland',
      buildingYear: intake.construction_year ?? 0,
      buildingType: intake.building_type,
      livingAreaSqm: 0,
      ownership: '',
      lastContactedLabel: '',
    },
    consultant: {
      name: 'Uwe',
      role: 'Berater',
      device: 'iPhone',
      syncStatus: '',
      lastSync: formatClock(y.generated_at),
    },
    timeSavedMinutes: 0,
    blocks,
    availableExtraBlocks: [],
    items,
    photoSlots,
    photos: [...photos.values()],
    flags,
    progress: mapProgress(y.pipeline_traces),
    timeline: [],
    documents: [],
    houseBrief: { headline: '', topTakeaways: [], nextSteps: [] },
  }
}

/** Placeholder row for the visit list before a visit is opened (summary only). */
export function adaptSummary(s: BackendVisitSummary): VisitRecord {
  const base = adaptChecklistY({
    visit_id: s.visit_id,
    visit_revision: 0,
    intake: {
      postal_code: s.postal_code,
      city: s.city,
      project_scope: s.project_scope,
      building_type: s.building_type,
    },
    blocks: [],
    canonical_facts: [],
    flags: [],
    pipeline_traces: [],
    summary: s,
    generated_at: s.updated_at,
  })
  return { ...base, nextActionSummary: `${s.open_flags_count} offene Hinweise` }
}

/**
 * Overlay fresh backend data on the previous local record. Fields that only exist in the UI
 * (notes, tags, timeline, handoff, owner, review status) are kept from the previous record.
 */
export function mergeLive(prev: VisitRecord | undefined, next: VisitRecord): VisitRecord {
  if (!prev) return next
  return {
    ...next,
    reviewStatus: prev.reviewStatus,
    workflowStage: prev.workflowStage,
    currentOwnerId: prev.currentOwnerId,
    handoffTasks: prev.handoffTasks,
    notes: prev.notes,
    tags: prev.tags,
    // Live timeline comes from the audit log; only local comments are kept from the previous record.
    timeline: [...prev.timeline.filter((e) => e.kind === 'comment'), ...next.timeline],
    availableExtraBlocks: prev.availableExtraBlocks,
  }
}
