import { useState } from 'react'
import { FileX, Mic } from 'lucide-react'
import { AuthImage } from '@/components/AuthImage'
import { cropRect } from '@/lib/attention'
import type { EvidenceItem } from '@/types/visit'

interface Props {
  evidence?: EvidenceItem
  /** Plain-text source (intake, prior, edit) when there is no photo or quote. */
  sourceNote?: string
  onOpen?: () => void
  large?: boolean
}

/** Inline proof next to a value: bbox crop of the photo, or a quote with mm:ss. */
export function EvidenceThumb({ evidence, sourceNote, onOpen, large }: Props) {
  const [aspect, setAspect] = useState(4 / 3)
  const width = large ? 168 : 104

  if (!evidence) {
    if (sourceNote) {
      return (
        <div className="max-w-[160px] rounded-lg border border-[#E4E4E7] bg-white px-2 py-1 text-[12px] text-[#3F3F46]">
          Quelle: {sourceNote}
        </div>
      )
    }
    return (
      <div
        data-testid="no-evidence"
        className="inline-flex items-center gap-1 rounded-lg border border-dashed border-[#E5533F] bg-white px-2 py-1 text-[12px] font-medium text-[#C2371F]"
      >
        <FileX className="h-3.5 w-3.5" aria-hidden />
        Kein Beleg
      </div>
    )
  }

  if (evidence.type === 'transcript') {
    return (
      <button
        type="button"
        onClick={onOpen}
        className="max-w-[240px] cursor-pointer rounded-lg border border-[#E4E4E7] bg-[#F4F4F5] px-2 py-1 text-left text-[12px] text-[#1B1D20] hover:border-[#A1A1AA]"
        aria-label={`Gesprächsbeleg bei ${evidence.timestamp ?? '00:00'} öffnen`}
      >
        <span className="mb-0.5 flex items-center gap-1 font-semibold text-[#3F3F46]">
          <Mic className="h-3 w-3" aria-hidden />
          {evidence.timestamp ?? '00:00'}
        </span>
        <span className="line-clamp-2 italic">„{evidence.quote}“</span>
      </button>
    )
  }

  const crop = evidence.bbox && evidence.bbox.length === 4 ? cropRect(evidence.bbox) : null
  // The crop box takes the aspect ratio of the cropped region so the photo is never stretched.
  const boxAspect = crop ? Math.min(2, Math.max(0.6, (crop.w * aspect) / crop.h)) : aspect
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-label="Foto-Beleg öffnen"
      className="relative block cursor-pointer overflow-hidden rounded-lg border border-[#E4E4E7] bg-[#F4F4F5] hover:border-[#A1A1AA]"
      style={{ width, aspectRatio: boxAspect }}
    >
      {crop ? (
        <AuthImage
          src={evidence.url ?? ''}
          alt={evidence.highlightLabel ?? 'Ausschnitt aus dem Foto'}
          onLoad={(e) => {
            const img = e.currentTarget
            if (img.naturalWidth && img.naturalHeight) setAspect(img.naturalWidth / img.naturalHeight)
          }}
          className="absolute max-w-none"
          style={{
            width: `${100 / crop.w}%`,
            height: `${100 / crop.h}%`,
            left: `${(-crop.left / crop.w) * 100}%`,
            top: `${(-crop.top / crop.h) * 100}%`,
          }}
        />
      ) : (
        <AuthImage
          src={evidence.url ?? ''}
          alt={evidence.highlightLabel ?? 'Foto'}
          onLoad={(e) => {
            const img = e.currentTarget
            if (img.naturalWidth && img.naturalHeight) setAspect(img.naturalWidth / img.naturalHeight)
          }}
          className="h-full w-full object-cover"
        />
      )}
    </button>
  )
}
