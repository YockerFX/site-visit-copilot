import type { ChecklistItem, EvidenceItem } from '@/types/visit'

export type ConflictSide = 'photo' | 'transcript'

export interface ConflictChoice {
  value: string | string[]
  label: string
  selectedPartId?: string | null
}

const SPOKEN_SOURCES = new Set(['transcript', 'voice_note', 'chat'])

// Non-photo evidence also includes D3 priors and human edits; only these are real conversation quotes.
export function isSpokenEvidence(e: EvidenceItem): boolean {
  return e.type === 'transcript' && SPOKEN_SOURCES.has(e.sourceType ?? 'transcript')
}

export function evidenceSourceLabel(e: EvidenceItem): string {
  if (e.type === 'photo') return 'Photo'
  if (isSpokenEvidence(e)) return 'Conversation'
  if (e.sourceType === 'human_edit') return 'Manual edit'
  if (e.sourceType === 'd3_prior') return 'D3 prior'
  return 'Evidence'
}

export function conflictEvidenceFor(item: ChecklistItem, side: ConflictSide): EvidenceItem | undefined {
  if (side === 'photo') return item.evidence.find((e) => e.type === 'photo')
  // Latest spoken statement wins: extraction sometimes also tags the consultant's question
  // (01:33 "Steht das Haus unter Denkmalschutz?") although the customer answers at 01:42.
  const spoken = item.evidence
    .filter(isSpokenEvidence)
    .sort((a, b) => (a.timestamp ?? '').localeCompare(b.timestamp ?? ''))
  return spoken[spoken.length - 1]
}

function norm(s: string): string {
  return s.trim().toLowerCase()
}

/**
 * What "Photo is right" / "Customer is right" writes back via the item PATCH.
 * Demo visits carry curated conflictOptions; live visits use the value each source asserted.
 * Returns null when that side cannot be mapped to a valid answer (button is then disabled).
 */
export function conflictChoiceFor(item: ChecklistItem, side: ConflictSide): ConflictChoice | null {
  const curated = item.conflictOptions?.find((o) => o.sourceType === side)
  if (curated) {
    return { value: curated.value, label: curated.label, selectedPartId: curated.selectedPartId }
  }

  const raw = conflictEvidenceFor(item, side)?.candidateValue?.trim()
  if (!raw) return null
  const label = side === 'photo' ? `Photo: ${raw}` : `Customer: ${raw}`

  if (item.type === 'Radio' || item.type === 'Checkbox') {
    const part = item.parts?.find((p) => norm(p.label) === norm(raw) || p.part_id === raw)
    if (!part) return null
    return { value: part.label, label, selectedPartId: part.part_id }
  }
  if (item.type === 'Freetext') return { value: raw, label }
  return null
}
