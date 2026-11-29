import { Camera, Check, Mic, User } from 'lucide-react'
import { AuthedImg } from '@/components/AuthedImg'
import { PlannerOnly } from '@/components/PlannerOnly'
import { conflictChoiceFor, conflictEvidenceFor, type ConflictSide } from '@/lib/conflictChoice'
import type { ChecklistItem, EvidenceItem } from '@/types/visit'

interface ConflictSideBySideProps {
  item: ChecklistItem
  onPickSide: (item: ChecklistItem, side: ConflictSide) => void
  onInspectEvidence: (evidence: EvidenceItem, secondary?: EvidenceItem) => void
}

function formatValue(value: string | string[]): string {
  return Array.isArray(value) ? value.join(', ') : value
}

// Planner sees both sources at once and settles the conflict in one click (demo step 3).
export function ConflictSideBySide({ item, onPickSide, onInspectEvidence }: ConflictSideBySideProps) {
  const photoEv = conflictEvidenceFor(item, 'photo')
  const spokenEv = conflictEvidenceFor(item, 'transcript')
  const photoChoice = conflictChoiceFor(item, 'photo')
  const spokenChoice = conflictChoiceFor(item, 'transcript')

  return (
    <div className="grid grid-cols-1 gap-2.5 pt-1 sm:grid-cols-2" data-testid="conflict-side-by-side">
      <div className="flex flex-col gap-2 rounded-xl border border-[#FECACA] bg-[#FFFBFB] p-3">
        <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-[#B91C1C]">
          <Camera className="h-3.5 w-3.5" />
          Photo says
        </div>
        {photoEv ? (
          <button
            type="button"
            onClick={() => onInspectEvidence(photoEv, spokenEv)}
            className="overflow-hidden rounded-lg border border-[#E6E3DC] bg-[#F4F2EC] cursor-pointer"
            title="Open photo evidence"
          >
            {photoEv.url ? (
              <AuthedImg
                src={photoEv.url}
                alt={photoEv.file ?? 'Photo evidence'}
                className="h-28 w-full object-cover"
              />
            ) : (
              <div className="flex h-28 items-center justify-center text-[12px] text-[#71717A]">
                {photoEv.file ?? 'Photo evidence'}
              </div>
            )}
          </button>
        ) : (
          <p className="text-[12px] text-[#A1A1AA]">No photo evidence</p>
        )}
        <p className="text-[13px] font-semibold text-[#1B1D20]">
          {photoChoice ? formatValue(photoChoice.value) : (photoEv?.candidateValue ?? '—')}
        </p>
        <PlannerOnly>
        <button
          type="button"
          disabled={!photoChoice}
          onClick={() => onPickSide(item, 'photo')}
          className="shopify-primary-pill justify-center px-3 py-1.5 text-[12.5px] disabled:cursor-not-allowed disabled:opacity-40"
          title={photoChoice ? photoChoice.label : 'Photo value matches no answer option'}
        >
          <Check className="h-3.5 w-3.5" />
          <span>Photo is right</span>
        </button>
        </PlannerOnly>
      </div>

      <div className="flex flex-col gap-2 rounded-xl border border-[#FECACA] bg-[#FFFBFB] p-3">
        <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-[#B91C1C]">
          <Mic className="h-3.5 w-3.5" />
          Customer says
        </div>
        {spokenEv ? (
          <button
            type="button"
            onClick={() => onInspectEvidence(spokenEv, photoEv)}
            className="min-h-28 rounded-lg border border-[#E6E3DC] bg-white p-2.5 text-left text-[12.5px] leading-relaxed text-[#3F3F46] cursor-pointer"
            title="Open conversation quote"
          >
            <span className="mb-1 flex items-center gap-1 text-[11px] text-[#71717A]">
              <User className="h-3 w-3" />
              {spokenEv.speaker ?? 'Conversation'}
              {spokenEv.timestamp ? ` · ${spokenEv.timestamp}` : ''}
            </span>
            {spokenEv.quote ? `"${spokenEv.quote}"` : (spokenEv.text ?? 'Transcript')}
          </button>
        ) : (
          <p className="text-[12px] text-[#A1A1AA]">No conversation evidence</p>
        )}
        <p className="text-[13px] font-semibold text-[#1B1D20]">
          {spokenChoice ? formatValue(spokenChoice.value) : (spokenEv?.candidateValue ?? '—')}
        </p>
        <PlannerOnly>
        <button
          type="button"
          disabled={!spokenChoice}
          onClick={() => onPickSide(item, 'transcript')}
          className="shopify-pill-btn justify-center px-3 py-1.5 text-[12.5px] disabled:cursor-not-allowed disabled:opacity-40"
          title={spokenChoice ? spokenChoice.label : 'Conversation value matches no answer option'}
        >
          <Check className="h-3.5 w-3.5" />
          <span>Customer is right</span>
        </button>
        </PlannerOnly>
      </div>
    </div>
  )
}
