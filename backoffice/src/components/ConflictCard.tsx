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

const BTN = 'cursor-pointer rounded-lg border-2 border-[#1B1D20] px-3 py-1.5 text-[13px] font-bold disabled:cursor-not-allowed disabled:opacity-40'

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
    <div className="mt-3 rounded-xl border-2 border-[#991B1B] bg-white p-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <section aria-label="Foto" className="rounded-lg border border-[#D4D4D8] p-2.5">
          <p className="mb-1.5 flex items-center gap-1 text-[12px] font-bold uppercase tracking-wide text-[#1E3A8A]">
            <Camera className="h-3.5 w-3.5" aria-hidden />
            Foto sagt
          </p>
          <p className="mb-2 text-[15px] font-bold text-[#1A1A1A]">{photoOpt?.label ?? 'Kein Wert'}</p>
          <EvidenceThumb evidence={photoEv} large onOpen={() => photoEv && onInspect(photoEv, quoteEv)} />
        </section>
        <section aria-label="Gespräch" className="rounded-lg border border-[#D4D4D8] p-2.5">
          <p className="mb-1.5 flex items-center gap-1 text-[12px] font-bold uppercase tracking-wide text-[#6B21A8]">
            <Mic className="h-3.5 w-3.5" aria-hidden />
            Gespräch sagt
          </p>
          <p className="mb-2 text-[15px] font-bold text-[#1A1A1A]">{quoteOpt?.label ?? 'Kein Wert'}</p>
          <EvidenceThumb evidence={quoteEv} large onOpen={() => quoteEv && onInspect(quoteEv, photoEv)} />
        </section>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={!photoOpt}
          onClick={() => photoOpt && onResolve(item, photoOpt.value, 'photo')}
          className={`${BTN} bg-[#1B1D20] text-white`}
        >
          Foto übernehmen
        </button>
        <button
          type="button"
          disabled={!quoteOpt}
          onClick={() => quoteOpt && onResolve(item, quoteOpt.value, 'transcript')}
          className={`${BTN} bg-[#1B1D20] text-white`}
        >
          Gespräch übernehmen
        </button>
        <button
          type="button"
          aria-expanded={otherOpen}
          onClick={() => setOtherOpen((o) => !o)}
          className={`${BTN} bg-white text-[#1B1D20]`}
        >
          Anderer Wert
        </button>
      </div>

      {otherOpen && (
        <div className="mt-3 space-y-2 rounded-lg bg-[#F4F4F5] p-2.5">
          {item.options && item.options.length > 0 ? (
            <select
              aria-label="Anderer Wert"
              value={otherValue}
              onChange={(e) => setOtherValue(e.target.value)}
              className="w-full rounded-lg border border-[#52525B] bg-white px-2 py-1.5 text-[13px]"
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
              className="w-full rounded-lg border border-[#52525B] bg-white px-2 py-1.5 text-[13px]"
            />
          )}
          <input
            aria-label="Begründung"
            value={reason}
            maxLength={200}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Kurze Begründung (Pflicht)"
            className="w-full rounded-lg border border-[#52525B] bg-white px-2 py-1.5 text-[13px]"
          />
          <button
            type="button"
            disabled={!canOther}
            onClick={() => onResolve(item, otherValue.trim(), 'other', reason.trim())}
            className={`${BTN} bg-[#1B1D20] text-white`}
          >
            Wert speichern
          </button>
        </div>
      )}
    </div>
  )
}
