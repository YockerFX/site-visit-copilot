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
        <div className="max-w-[160px] rounded-lg border border-[#D4D4D8] bg-white px-2 py-1 text-[12px] text-[#3F3F46]">
          Quelle: {sourceNote}
        </div>
      )
    }
    return (
      <div
        data-testid="no-evidence"
        className="inline-flex items-center gap-1 rounded-lg border border-dashed border-[#991B1B] bg-white px-2 py-1 text-[12px] font-bold text-[#991B1B]"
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
        className="max-w-[240px] cursor-pointer rounded-lg border border-[#6B21A8] bg-[#FAF5FF] px-2 py-1 text-left text-[12px] text-[#1A1A1A] hover:bg-[#F3E8FF]"
        aria-label={`Gesprächsbeleg bei ${evidence.timestamp ?? '00:00'} öffnen`}
      >
        <span className="mb-0.5 flex items-center gap-1 font-bold text-[#6B21A8]">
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
      className="relative block cursor-pointer overflow-hidden rounded-lg border-2 border-[#1B1D20] bg-[#ECE9E1]"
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
