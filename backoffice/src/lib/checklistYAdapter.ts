import { getVisitPhotoUrl } from '@/lib/api'
import { eraBucketToApproxYear } from '@/lib/d3Engine'
import type {
  BuildingType,
  ChecklistYView,
  ItemView,
  ProjectScope,
  ProvenanceBadge,
} from '@/types/reonic-contracts'
import type {
  ChecklistBlock,
  ChecklistItem,
  EvidenceItem,
  ItemStatus,
  PhotoRecord,
  PhotoSlotDef,
  VisitFlag,
  VisitRecord,
} from '@/types/visit'

// Reonic Checklist X canonical UUIDs for quick-action matching across standalone and live modes.
export const HAK_REONIC_PART_ID = 'd9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0'
export const HAK_REONIC_ITEM_ID = '2dd18f63-5bfd-474b-81d0-f7a8f4ebc287'
export const HOT_WATER_REONIC_ITEM_ID = 'b4da743f-5a00-4b3f-b8d5-2a2760ad8a3a'
export const HOT_WATER_STORAGE_TANK_PART_ID = '9bf40ee2-5231-49c2-af35-8b44eccbd5eb'

const HAK_TEXT_RE = /\bhak\b|hausanschluss|service connection box/i
const HOT_WATER_TEXT_RE = /hot[_ ]?water|warmwasser/i

export function isHakSlot(slot: Pick<PhotoSlotDef, 'id' | 'label'>): boolean {
  return slot.id === 'slot_hak' || slot.id === HAK_REONIC_PART_ID || HAK_TEXT_RE.test(slot.label)
}

export function isHakPhotoRecord(
  photo: Pick<PhotoRecord, 'slotId' | 'slotLabel' | 'linkedItemIds'>,
): boolean {
  return (
    photo.slotId === 'slot_hak' ||
    photo.slotId === HAK_REONIC_PART_ID ||
    photo.linkedItemIds.includes(HAK_REONIC_ITEM_ID) ||
    photo.linkedItemIds.includes('photo_house_connection_box') ||
    HAK_TEXT_RE.test(photo.slotLabel)
  )
}

export function isHakItem(
  item: Pick<ChecklistItem, 'id' | 'label' | 'canonicalKey' | 'parts'>,
): boolean {
  return (
    item.id === 'photo_house_connection_box' ||
    item.id === HAK_REONIC_ITEM_ID ||
    item.canonicalKey === 'pv_grid.service_connection_box_photo' ||
    Boolean(item.parts?.some((p) => p.part_id === HAK_REONIC_PART_ID)) ||
    HAK_TEXT_RE.test(item.label)
  )
}

export function isHakMissingFlag(
  flag: Pick<VisitFlag, 'id' | 'itemId' | 'partId' | 'ruleCode' | 'reason' | 'title' | 'text'>,
): boolean {
  if (flag.id === 'flag_hak_missing') return true
  if (flag.partId === HAK_REONIC_PART_ID || flag.id.includes(HAK_REONIC_PART_ID)) return true
  if (
    flag.itemId === HAK_REONIC_ITEM_ID ||
    flag.itemId === 'photo_house_connection_box'
  ) {
    return true
  }
  const isMissingPhoto = flag.ruleCode === 'MISSING-PHOTO' || flag.reason === 'missing_photo'
  return isMissingPhoto && HAK_TEXT_RE.test(`${flag.title} ${flag.text}`)
}

export function isHotWaterItem(
  item: Pick<ChecklistItem, 'id' | 'label' | 'canonicalKey'>,
): boolean {
  return (
    item.id === 'hot_water_supply' ||
    item.id === HOT_WATER_REONIC_ITEM_ID ||
    item.canonicalKey === 'hp.hot_water_supply' ||
    HOT_WATER_TEXT_RE.test(item.label)
  )
}

export function isHotWaterConflictFlag(
  flag: Pick<VisitFlag, 'id' | 'itemId' | 'kind' | 'reason' | 'ruleCode' | 'title' | 'text'>,
): boolean {
  if (flag.id === 'flag_hot_water') return true
  if (flag.ruleCode && /CONFLICT.*HOT[_-]?WATER/i.test(flag.ruleCode)) return true
  const isConflict =
    flag.kind === 'conflict' ||
    flag.reason === 'conflict' ||
    flag.reason === 'post_edit_evidence_conflict'
  if (!isConflict) return false
  return (
    flag.itemId === HOT_WATER_REONIC_ITEM_ID ||
    flag.itemId === 'hot_water_supply' ||
    HOT_WATER_TEXT_RE.test(`${flag.title} ${flag.text}`)
  )
}

const BLOCK_COLORS: Array<ChecklistBlock['color']> = ['amber', 'sky', 'emerald', 'violet', 'slate']

const BUILDING_LABELS: Record<BuildingType, string> = {
  sfh: 'Single-family house',
  mfh: 'Multi-family house',
  semi_detached: 'Semi-detached house',
  terraced: 'Terraced house',
  commercial: 'Commercial building',
}

const SCOPE_LABELS: Record<ProjectScope, string> = {
  pv: 'PV',
  heat_pump: 'Heat pump',
  battery: 'Battery',
  wallbox: 'Wallbox',
}

function formatSeconds(sec?: number | null): string | undefined {
  if (typeof sec !== 'number' || Number.isNaN(sec)) return undefined
  const mins = Math.floor(sec / 60)
  const rem = Math.floor(sec % 60)
  return `${String(mins).padStart(2, '0')}:${String(rem).padStart(2, '0')}`
}

function provenanceToEvidence(visitId: string, badges: ProvenanceBadge[]): EvidenceItem[] {
  return badges.map((b) => {
    const isPhoto = b.source_type === 'photo' || Boolean(b.photo_id)
    return {
      type: isPhoto ? 'photo' : 'transcript',
      fact_id: b.source_id,
      file: isPhoto ? b.label : undefined,
      url: b.photo_id ? getVisitPhotoUrl(visitId, b.photo_id) : undefined,
      photoId: b.photo_id,
      timestamp: formatSeconds(b.time_seconds),
      segment: Number(/:seg(\d+)$/.exec(b.source_id)?.[1] ?? NaN) || undefined,
      speaker: b.speaker ?? undefined,
      quote: b.quote ?? undefined,
      text: b.label,
      sourceType: b.source_type,
      confidence: b.confidence,
      capturedAt: b.captured_at,
      bbox: b.bbox ?? null,
      candidateValue: b.candidate_value ?? null,
    }
  })
}

function mapItemStatus(item: ItemView): ItemStatus {
  if (!item.visible || item.status === 'hidden') return 'hidden'
  if (
    item.review_reasons.includes('conflict') ||
    item.review_reasons.includes('post_edit_evidence_conflict')
  ) {
    return 'conflict'
  }
  return item.status
}

function extractItemDisplayValue(item: ItemView): string | string[] | null {
  if (item.item_type === 'Radio') {
    if (!item.selected_part_id) return null
    const selected = item.parts.find((p) => p.part_id === item.selected_part_id)
    return selected?.label ?? item.selected_part_id
  }
  if (item.item_type === 'Checkbox') {
    const checked = item.parts.filter((p) => p.checked).map((p) => p.label)
    return checked.length > 0 ? checked : null
  }
  if (item.item_type === 'Image') {
    return item.parts.flatMap((p) => p.attachment_ids)
  }
  if (item.item_type === 'Freetext' || item.item_type === 'Signature') {
    return item.text_value ?? null
  }
  return item.text_value ?? null
}

export function mapChecklistYToVisitRecord(view: ChecklistYView): VisitRecord {
  const blocks: ChecklistBlock[] = view.blocks
    .filter((b) => b.visible)
    .map((b, idx) => ({
      id: `block-${b.block_index}`,
      name: b.name,
      shortCode: b.name.slice(0, 2).toUpperCase(),
      color: BLOCK_COLORS[idx % BLOCK_COLORS.length],
      active: true,
      description: `${b.filled_count}/${b.required_count} required fields backed`,
    }))

  const items: ChecklistItem[] = []
  const photoSlots: PhotoSlotDef[] = []
  const photoMap = new Map<string, PhotoRecord>()
  const photoBboxById = new Map<string, number[]>()

  for (const fact of view.canonical_facts) {
    for (const p of fact.provenance) {
      if (p.photo_id && p.bbox && p.bbox.length === 4 && !photoBboxById.has(p.photo_id)) {
        photoBboxById.set(p.photo_id, p.bbox)
      }
    }
  }

  for (const block of view.blocks) {
    const blockId = `block-${block.block_index}`
    for (const segment of block.segments) {
      if (!segment.visible) continue
      for (const item of segment.items) {
        const mappedStatus = mapItemStatus(item)
        const evidence = provenanceToEvidence(view.visit_id, item.provenance)
        for (const p of item.provenance) {
          if (p.photo_id && p.bbox && p.bbox.length === 4 && !photoBboxById.has(p.photo_id)) {
            photoBboxById.set(p.photo_id, p.bbox)
          }
        }

        items.push({
          id: item.item_id,
          blockId,
          segment: segment.name,
          label: item.title,
          description: plainText(item.description),
          type: item.item_type,
          options: item.item_type === 'Radio' ? item.parts.map((p) => p.label) : undefined,
          value: extractItemDisplayValue(item),
          status: mappedStatus,
          confidence: item.confidence ?? null,
          evidence,
          note: plainText(item.description) || undefined,
          source: item.locked_by_user ? 'user' : 'pipeline',
          lockedByUser: item.locked_by_user,
          canonicalKey: item.canonical_key ?? null,
          itemRevision: item.item_revision,
          origin: item.origin,
          visible: item.visible && item.status !== 'hidden',
          required: item.required,
          selectedPartId: item.selected_part_id,
          parts: item.parts,
          factId: item.fact_id,
          reviewReasons: item.review_reasons,
          provenance: item.provenance,
          d3InsightIds: item.d3_insight_ids,
          locksSegment: item.locks_segment,
          signingPersonType: item.signing_person_type,
          signerName: item.item_type === 'Signature' ? item.text_value : null,
          syncState: item.sync_state,
        })

        if (item.item_type === 'Image' && item.visible && item.status !== 'hidden') {
          for (const part of item.parts) {
            photoSlots.push({
              id: part.part_id,
              label: part.label || item.title,
              blockName: block.name,
              required: part.required,
              hint: plainText(item.description) || segment.name,
            })
            for (const attId of part.attachment_ids) {
              if (!photoMap.has(attId)) {
                photoMap.set(attId, {
                  file: attId,
                  photoId: attId,
                  url: getVisitPhotoUrl(view.visit_id, attId),
                  slotId: part.part_id,
                  slotLabel: part.label || item.title,
                  category: segment.name,
                  capturedAt: 'Live',
                  quality: {
                    ok: !part.review_reasons.includes('retake_recommended'),
                    issues: part.review_reasons.includes('retake_recommended')
                      ? ['Retake recommended']
                      : [],
                  },
                  aiSummary: plainText(item.description) || part.label,
                  linkedItemIds: [item.item_id],
                  bbox: photoBboxById.get(attId) ?? null,
                })
              }
            }
          }
        }
      }
    }
  }

  // Also collect photos referenced in provenance badges
  for (const fact of view.canonical_facts) {
    for (const p of fact.provenance) {
      if (p.photo_id && !photoMap.has(p.photo_id)) {
        photoMap.set(p.photo_id, {
          file: p.label || p.photo_id,
          photoId: p.photo_id,
          url: getVisitPhotoUrl(view.visit_id, p.photo_id),
          slotId: 'provenance',
          slotLabel: p.label || 'Evidence photo',
          category: fact.canonical_key,
          capturedAt: p.captured_at ? p.captured_at.slice(11, 16) : 'Live',
          quality: { ok: true, issues: [] },
          aiSummary: `${fact.canonical_key}: ${String(fact.normalized_value ?? fact.value ?? '')}`,
          linkedItemIds: fact.linked_item_ids,
          bbox: p.bbox ?? photoBboxById.get(p.photo_id) ?? null,
        })
      }
    }
  }

  const flags: VisitFlag[] = view.flags.map((f) => ({
    id: f.flag_id,
    level: f.severity === 'critical' ? 'high' : f.severity === 'warning' ? 'medium' : 'info',
    kind:
      f.reason === 'conflict' || f.reason === 'post_edit_evidence_conflict'
        ? 'conflict'
        : f.reason === 'retake_recommended'
          ? 'quality'
          : f.reason === 'door_closed' || f.reason === 'missing_photo'
            ? 'missing'
            : 'overlooked',
    title: f.title,
    text: f.detail,
    recommendedAction: f.detail,
    itemId: f.item_id ?? '',
    evidence: provenanceToEvidence(view.visit_id, f.provenance),
    resolved: f.status !== 'open',
    flagStatus: f.status,
    reason: f.reason,
    partId: f.part_id,
    d3FactId: f.d3_fact_id,
    ruleCode: f.rule_code,
    resolutionNote: f.resolution_note,
    flywheelProvenance: f.flywheel_provenance,
  }))

  const scopeSummary = view.intake.project_scope.map((s) => SCOPE_LABELS[s] ?? s).join(' + ')
  const street =
    view.summary.street_address?.trim() ||
    view.intake.street_address?.trim() ||
    view.summary.title?.trim() ||
    view.intake.visit_label?.trim() ||
    `Postcode ${view.intake.postal_code}`
  const displayTitle =
    view.summary.title?.trim() ||
    view.summary.street_address?.trim() ||
    view.intake.street_address?.trim() ||
    view.intake.visit_label?.trim() ||
    `Postcode ${view.intake.postal_code}`
  const homeownerName =
    view.summary.homeowner_name?.trim() ||
    view.intake.homeowner_name?.trim() ||
    view.intake.visit_label?.trim() ||
    `Property ${view.intake.postal_code}`
  const scheduledDate = view.summary.scheduled_date ?? view.intake.scheduled_date
  const scheduledWindow = view.summary.scheduled_window ?? view.intake.scheduled_window
  const scheduledLabel = [scheduledDate, scheduledWindow].filter(Boolean).join(' · ')
  const jobDescription =
    view.summary.job_description?.trim() || view.intake.job_description?.trim() || ''
  const createdDate = new Date(view.summary.created_at)
  const fallbackCreatedLabel = Number.isNaN(createdDate.getTime())
    ? view.summary.created_at
    : createdDate.toLocaleString('de-DE', {
        day: '2-digit',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
  const year =
    view.intake.construction_year ?? eraBucketToApproxYear(view.summary.era_bucket)

  const reviewStatus =
    view.post_visit_action === 'auto_approve'
      ? 'approved'
      : view.post_visit_action === 'homeowner_magic_link'
        ? 'in_clarification'
        : 'needs_review'

  const submissionCompleteness =
    view.summary.submission_status === 'exception' || view.summary.missing_required_items > 0
      ? 'exception'
      : 'complete'

  return {
    id: view.visit_id,
    orderNumber: shortOrderNumber(view.visit_id),
    title: displayTitle,
    createdAtLabel: scheduledLabel || fallbackCreatedLabel,
    sourceLabel: `Live backend · rev ${view.visit_revision}`,
    scopeSummary,
    reviewStatus,
    submissionCompleteness,
    workflowStage:
      reviewStatus === 'approved'
        ? 'offer_ready'
        : reviewStatus === 'in_clarification'
          ? 'cs_clarification'
          : 'planner_review',
    currentOwnerId: reviewStatus === 'in_clarification' ? 'cs-lisa' : 'planner-christoph',
    nextActionSummary:
      view.homeowner_followup_draft ||
      jobDescription ||
      `${view.summary.filled_items}/${view.summary.total_items} fields backed · ${view.summary.open_flags_count} open flags.`,
    lastActivityLabel: `Rev. ${view.visit_revision} · ${view.summary.sync_state}`,
    handoffTasks: [],
    notes: view.homeowner_followup_draft || jobDescription || '',
    tags: [
      ...view.intake.project_scope.map((s) => SCOPE_LABELS[s]),
      `Postcode ${view.intake.postal_code}`,
      view.summary.era_bucket,
      ...(view.summary.vnb_name ? [view.summary.vnb_name] : []),
    ],
    customer: {
      name: homeownerName,
      projectCode: `REO-${view.visit_id.slice(0, 6).toUpperCase()}`,
      visitCountLabel: `${view.checklist_type} · v${view.contract_version}`,
      email: 'kunde@example.de',
      phone: '+49 30 5550199',
      preferredChannel: 'Magic Link / SMS',
      street,
      postalCode: view.intake.postal_code,
      city: view.intake.city || view.summary.city || 'Germany',
      country: 'Germany',
      buildingYear: year,
      buildingType: BUILDING_LABELS[view.summary.building_type] ?? 'Single-family house',
      livingAreaSqm: 150,
      ownership: 'Owner',
      lastContactedLabel: 'Live sync',
    },
    consultant: {
      name: 'Uwe Lindner',
      role: 'Technical consultant · field service',
      device: 'Site Visit Copilot (Live)',
      syncStatus: view.summary.sync_state,
      lastSync: new Date(view.generated_at).toLocaleTimeString('de-DE', {
        hour: '2-digit',
        minute: '2-digit',
      }),
    },
    timeSavedMinutes: 40,
    blocks,
    availableExtraBlocks: [],
    items,
    photoSlots,
    photos: Array.from(photoMap.values()),
    flags,
    progress: { triage: 'done', facts: 'done', fill: 'done', crosscheck: 'done' },
    timeline: view.pipeline_traces.map((tr, i) => ({
      id: `trace-${i}-${tr.stage}`,
      dateGroup: 'Today',
      time: tr.timestamp ? tr.timestamp.slice(11, 16) : '--:--',
      kind: 'system',
      role: 'system',
      text: `${tr.stage} (${tr.elapsed_ms.toFixed(1)} ms${tr.model_used ? ` · ${tr.model_used}` : ''}): ${tr.detail ?? tr.status}`,
    })),
    documents: [
      {
        code: `REONIC-${view.visit_id.slice(0, 6).toUpperCase()}`,
        title: 'Strict Reonic UUID export (JSON)',
        date: 'Live',
        status: 'Ready',
        format: 'JSON',
      },
    ],
    houseBrief: {
      headline: `${street} (${view.intake.postal_code}) · ${scopeSummary}`,
      topTakeaways:
        view.d3_insights.length > 0
          ? view.d3_insights.map((d) => `${d.title} (${Math.round(d.posterior * 100)} %)`)
          : ['No D3 risk cards (silent by default).'],
      nextSteps: [
        view.post_visit_action === 'auto_approve'
          ? 'Eligible for automatic approval for Reonic export.'
          : `Recommended action: ${view.post_visit_action}`,
      ],
    },
    isLiveBackend: true,
    visitRevision: view.visit_revision,
    checklistType: view.checklist_type,
    syncState: view.summary.sync_state,
    d1Intake: view.intake,
    d3Insights: view.d3_insights,
    canonicalFacts: view.canonical_facts,
    pipelineTraces: view.pipeline_traces,
    postVisitAction: view.post_visit_action,
    homeownerFollowupDraft: view.homeowner_followup_draft,
  }
}

// Stable 4-digit label per visit id; slice(-4) collided for demo-lindenweg / demo-kastanienweg.
function shortOrderNumber(visitId: string): string {
  let h = 0
  for (const ch of visitId) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return `V-${1000 + (h % 9000)}`
}

// Reonic template descriptions carry markdown/HTML (**, <mark>); React would show them raw.
function plainText(text: string | null | undefined): string {
  return (text ?? '').replace(/<[^>]*>/g, '').replace(/\*\*|__/g, '').trim()
}
