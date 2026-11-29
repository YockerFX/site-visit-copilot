import { useState } from 'react'
import { Camera, Mic } from 'lucide-react'
import { EvidenceThumb } from '@/components/EvidenceThumb'
import type { ChecklistItem, EvidenceItem } from '@/types/visit'

export type ConflictSource = 'photo' | 'transcript' | 'other'

interface Props {
  item: ChecklistItem
  onInspect: (primary: EvidenceItem, secondary?: EvidenceItem) => void
  onResolve: (item: ChecklistItem, value: string | string[], source: ConflictSource, reason?: string) => void
}

const BTN = 'cursor-pointer rounded-full px-3.5 py-1.5 text-[13px] font-medium transition-colors disabled:cursor-not-allowed disabled:bg-[#F4F4F5] disabled:text-[#6B6B73]'
const DARK = `${BTN} bg-[#1B1D20] text-[#FDFDFB] hover:bg-[#2E3136]`
const LIGHT = `${BTN} bg-[#F4F4F5] text-[#3F3F46] hover:bg-[#E4E4E7] hover:text-[#1B1D20]`

/** Both sources side by side, one click to pick, a reason is required for any other value. */
export function ConflictCard({ item, onInspect, onResolve }: Props) {
  const [otherOpen, setOtherOpen] = useState(false)
  const [otherValue, setOtherValue] = useState('')
  const [reason, setReason] = useState('')

  const photoEv = item.evidence.find((e) => e.type === 'photo')
  const quoteEv = item.evidence.find((e) => e.type === 'transcript')
  const photoOpt = item.conflictOptions?.find((o) => o.sourceType === 'photo')
  const quoteOpt = item.conflictOptions?.find((o) => o.sourceType === 'transcript')
  const canOther = otherValue.trim().length > 0 && reason.trim().length >= 3

  return (
    <div className="mt-3 rounded-[10px] border border-[#E4E4E7] bg-[#FAFAFA] p-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <section aria-label="Foto" className="rounded-lg border border-[#E4E4E7] bg-white p-3">
          <p className="mb-1.5 flex items-center gap-1 text-[12px] font-medium text-[#6B6B73]">
            <Camera className="h-3.5 w-3.5" aria-hidden />
            Foto sagt
          </p>
          <p className="mb-2 text-[14px] font-semibold text-[#1B1D20]">{photoOpt?.label ?? 'Kein Wert'}</p>
          <EvidenceThumb evidence={photoEv} large onOpen={() => photoEv && onInspect(photoEv, quoteEv)} />
        </section>
        <section aria-label="Gespräch" className="rounded-lg border border-[#E4E4E7] bg-white p-3">
          <p className="mb-1.5 flex items-center gap-1 text-[12px] font-medium text-[#6B6B73]">
            <Mic className="h-3.5 w-3.5" aria-hidden />
            Gespräch sagt
          </p>
          <p className="mb-2 text-[14px] font-semibold text-[#1B1D20]">{quoteOpt?.label ?? 'Kein Wert'}</p>
          <EvidenceThumb evidence={quoteEv} large onOpen={() => quoteEv && onInspect(quoteEv, photoEv)} />
        </section>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={!photoOpt}
          onClick={() => photoOpt && onResolve(item, photoOpt.value, 'photo')}
          className={DARK}
        >
          Foto übernehmen
        </button>
        <button
          type="button"
          disabled={!quoteOpt}
          onClick={() => quoteOpt && onResolve(item, quoteOpt.value, 'transcript')}
          className={DARK}
        >
          Gespräch übernehmen
        </button>
        <button
          type="button"
          aria-expanded={otherOpen}
          onClick={() => setOtherOpen((o) => !o)}
          className={LIGHT}
        >
          Anderer Wert
        </button>
      </div>

      {otherOpen && (
        <div className="mt-3 space-y-2 rounded-lg border border-[#E4E4E7] bg-white p-2.5">
          {item.options && item.options.length > 0 ? (
            <select
              aria-label="Anderer Wert"
              value={otherValue}
              onChange={(e) => setOtherValue(e.target.value)}
              className="w-full rounded-lg border border-[#D4D4D8] bg-white px-2 py-1.5 text-[13px]"
            >
              <option value="">Wert wählen …</option>
              {item.options.map((o) => (
                <option key={o} value={o}>
                  {o}
                </option>
              ))}
            </select>
          ) : (
            <input
              aria-label="Anderer Wert"
              value={otherValue}
              onChange={(e) => setOtherValue(e.target.value)}
              placeholder="Wert eingeben"
              className="w-full rounded-lg border border-[#D4D4D8] bg-white px-2 py-1.5 text-[13px]"
            />
          )}
          <input
            aria-label="Begründung"
            value={reason}
            maxLength={200}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Kurze Begründung (Pflicht)"
            className="w-full rounded-lg border border-[#D4D4D8] bg-white px-2 py-1.5 text-[13px]"
          />
          <button
            type="button"
            disabled={!canOther}
            onClick={() => onResolve(item, otherValue.trim(), 'other', reason.trim())}
            className={DARK}
          >
            Wert speichern
          </button>
        </div>
      )}
    </div>
  )
}
