// Pure helpers for the planner's "exceptions first" view. No DOM, no fetch.
import type { ChecklistItem, EvidenceItem, VisitFlag, VisitRecord } from '@/types/visit'

export type ConfidenceBand = 'sure' | 'check' | 'unsure'

/** Three bands with an action word; the number is only shown on hover. */
export function confidenceBand(confidence: number | null): ConfidenceBand | null {
  if (confidence === null) return null
  if (confidence >= 0.85) return 'sure'
  if (confidence >= 0.6) return 'check'
  return 'unsure'
}

export const CONFIDENCE_WORDS: Record<ConfidenceBand, string> = {
  sure: 'sicher',
  check: 'prüfen',
  unsure: 'unsicher',
}

export type AttentionEntry =
  | { id: string; kind: 'flag'; regulatory: boolean; flag: VisitFlag }
  | { id: string; kind: 'conflict'; item: ChecklistItem }
  | { id: string; kind: 'missing'; item: ChecklistItem }
  | { id: string; kind: 'needs_human'; item: ChecklistItem }

/** A flag no longer blocks the approval once somebody has looked at it. */
export function isFlagHandled(flag: VisitFlag): boolean {
  return (
    Boolean(flag.resolved) ||
    flag.status === 'acknowledged' ||
    flag.status === 'confirmed' ||
    flag.status === 'resolved' ||
    flag.status === 'dismissed'
  )
}

/** Not-applicable rows and signatures are neither a finding nor a checked answer. */
function isReviewable(item: ChecklistItem): boolean {
  return item.type !== 'Signature' && item.value !== 'Nicht zutreffend'
}

export function buildAttention(visit: VisitRecord): AttentionEntry[] {
  const items = visit.items.filter(isReviewable)
  const conflicts = items.filter((i) => i.status === 'conflict')
  const missing = items.filter((i) => i.status === 'missing' && i.required !== false)
  const needsHuman = items.filter((i) => i.status === 'needs_human')
  const itemIdsShown = new Set([...conflicts, ...missing, ...needsHuman].map((i) => i.id))

  const level = { high: 0, medium: 1, info: 2 } as const
  const visibleFlags = visit.flags
    .filter((f) => f.status !== 'dismissed' && !(f.resolved && f.status === undefined))
    .filter((f) => f.status !== 'resolved')
    .sort((a, b) => level[a.level] - level[b.level])

  const regulatory = visibleFlags.filter((f) => f.regulatory ?? f.level === 'high')
  const otherFlags = visibleFlags.filter(
    (f) => !(f.regulatory ?? f.level === 'high') && !itemIdsShown.has(f.itemId),
  )
  // Unhandled first inside each group, handled ones stay visible below.
  const unhandledFirst = (a: VisitFlag, b: VisitFlag) => Number(isFlagHandled(a)) - Number(isFlagHandled(b))

  return [
    ...regulatory.sort(unhandledFirst).map((flag): AttentionEntry => ({ id: `flag:${flag.id}`, kind: 'flag', regulatory: true, flag })),
    ...otherFlags.sort(unhandledFirst).map((flag): AttentionEntry => ({ id: `flag:${flag.id}`, kind: 'flag', regulatory: false, flag })),
    ...conflicts.map((item): AttentionEntry => ({ id: `item:${item.id}`, kind: 'conflict', item })),
    ...missing.map((item): AttentionEntry => ({ id: `item:${item.id}`, kind: 'missing', item })),
    ...needsHuman.map((item): AttentionEntry => ({ id: `item:${item.id}`, kind: 'needs_human', item })),
  ]
}

/** Photo with a box first (best crop), then any photo, then a quote. */
export function primaryEvidence(evidence: EvidenceItem[]): EvidenceItem | undefined {
  return (
    evidence.find((e) => e.type === 'photo' && e.bbox && e.bbox.length === 4) ??
    evidence.find((e) => e.type === 'photo') ??
    evidence.find((e) => e.type === 'transcript')
  )
}

export function entryEvidence(entry: AttentionEntry): EvidenceItem[] {
  return entry.kind === 'flag' ? entry.flag.evidence : entry.item.evidence
}

export function entryTitle(entry: AttentionEntry): string {
  return entry.kind === 'flag' ? entry.flag.title : entry.item.label
}

export function formatValue(item: ChecklistItem): string {
  if (item.value === null) return ''
  if (item.type === 'Image') {
    const n = Array.isArray(item.value) ? item.value.length : 1
    return n === 1 ? '1 Foto' : `${n} Fotos`
  }
  return Array.isArray(item.value) ? item.value.join(', ') : item.value
}

/** Filled rows grouped by checklist block, in template order. */
export function groupFilledByBlock(visit: VisitRecord) {
  const filled = visit.items.filter((i) => i.status === 'filled' && isReviewable(i))
  return visit.blocks
    .map((block) => ({ block, items: filled.filter((i) => i.blockId === block.id) }))
    .filter((g) => g.items.length > 0)
}

/** Crop rectangle of a [ymin, xmin, ymax, xmax] box (0-1000), grown to a minimum size so tiny boxes stay readable. */
export function cropRect(bbox: number[]) {
  const [y0, x0, y1, x1] = bbox.map((v) => Math.min(1000, Math.max(0, v)) / 1000)
  const minSize = 0.18
  const w = Math.max(x1 - x0, minSize)
  const h = Math.max(y1 - y0, minSize)
  const left = Math.min(Math.max((x0 + x1) / 2 - w / 2, 0), 1 - w)
  const top = Math.min(Math.max((y0 + y1) / 2 - h / 2, 0), 1 - h)
  return { left, top, w: Math.min(w, 1), h: Math.min(h, 1) }
}
