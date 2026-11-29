import { Camera, CheckCircle2, Mic, ShieldAlert, X } from 'lucide-react'
import { AuthImage } from '@/components/AuthImage'
import type { EvidenceItem } from '@/types/visit'

interface EvidenceModalProps {
  evidence: EvidenceItem | null
  secondaryEvidence?: EvidenceItem
  title: string
  onClose: () => void
}

/** bbox is [ymin, xmin, ymax, xmax] on a 0-1000 scale. */
function bboxStyle(bbox: number[]) {
  const [ymin, xmin, ymax, xmax] = bbox.map((v) => Math.min(1000, Math.max(0, v)))
  return {
    top: `${ymin / 10}%`,
    left: `${xmin / 10}%`,
    height: `${(ymax - ymin) / 10}%`,
    width: `${(xmax - xmin) / 10}%`,
  }
}

export function EvidenceModal({
  evidence,
  secondaryEvidence,
  title,
  onClose,
}: EvidenceModalProps) {
  if (!evidence) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#1B1D20]/40 p-4 "
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div
        className="w-full max-w-3xl overflow-hidden rounded-[10px] border border-[#E4E4E7] bg-white"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[#E4E4E7] bg-[#FAFAFA] px-5 py-3.5">
          <div className="min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#1B1D20]">
              Beleg-Inspektor · Fact ID {evidence.fact_id}
            </p>
            <h3 className="truncate text-[15px] font-semibold text-[#1B1D20]">{title}</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="flex h-8 w-8 items-center justify-center rounded-full text-[#3F3F46] hover:bg-[#E4E4E7] hover:text-[#1B1D20] cursor-pointer"
            aria-label="Schließen"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="max-h-[78vh] overflow-y-auto p-5 space-y-4">
          {evidence.type === 'photo' && evidence.url && (
            <div className="relative overflow-hidden rounded-[10px] border border-[#E4E4E7] bg-[#1B1D20] p-1.5">
              {/* The wrapper shrinks to the rendered image so percent boxes line up with it. */}
              <div className="relative mx-auto w-fit max-w-full">
                <AuthImage
                  src={evidence.url}
                  alt={evidence.file ?? title}
                  className="block max-h-[52vh] max-w-full rounded-[10px] object-contain"
                />
                {evidence.bbox && evidence.bbox.length === 4 && (
                  <div
                    data-testid="evidence-bbox"
                    className="pointer-events-none absolute rounded-sm border-2 border-[#FFE867] bg-[#FFE867]/15"
                    style={bboxStyle(evidence.bbox)}
                  />
                )}
              </div>
              {evidence.highlightLabel && (
                <div className="absolute left-4 top-4 inline-flex items-center gap-1.5 rounded-full bg-[#1B1D20]/84 px-3 py-1 text-[12px] font-semibold text-[#FDFDFB] backdrop-blur-xs">
                  <ShieldAlert className="h-3.5 w-3.5 text-[#D97706]" />
                  <span>{evidence.highlightLabel}</span>
                </div>
              )}
            </div>
          )}

          {evidence.type === 'transcript' && (
            <div className="rounded-[10px] border border-[#D4D4D8] bg-[#F4F4F5] p-4 space-y-2">
              <div className="flex items-center gap-2 text-[12px] font-semibold text-[#3F3F46]">
                <Mic className="h-4 w-4" />
                <span>
                  Gesprächs-Segment #{evidence.segment} · {evidence.timestamp} ·{' '}
                  {evidence.speaker ?? 'Hausbesitzer'}
                </span>
              </div>
              <p className="text-[15px] italic leading-relaxed text-[#1B1D20]">
                „{evidence.quote}“
              </p>
            </div>
          )}

          {/* Primary explanation */}
          <div className="rounded-[10px] border border-[#E4E4E7] bg-[#FAFAFA] p-3.5 text-[13px] space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 font-semibold text-[#1B1D20]">
                {evidence.type === 'photo' ? (
                  <Camera className="h-4 w-4 text-[#1B1D20]" />
                ) : (
                  <Mic className="h-4 w-4 text-[#3F3F46]" />
                )}
                <span>{evidence.file ?? `Transkript-Segment #${evidence.segment}`}</span>
              </span>
              <span className="inline-flex items-center gap-1 rounded-full bg-[#F4F4F5] px-2 py-0.5 text-[11px] font-medium text-[#047857]">
                <CheckCircle2 className="h-3 w-3" />
                Grounding verifiziert
              </span>
            </div>
            {evidence.text && <p className="text-[#3F3F46]">{evidence.text}</p>}
          </div>

          {/* Secondary evidence (for conflicts: photo + transcript side-by-side) */}
          {secondaryEvidence && (
            <div className="rounded-[10px] border border-[#E5533F]/40 bg-white p-3.5 text-[13px] space-y-1.5">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#C2371F]">
                Widersprüchlicher Gegenbeleg ({secondaryEvidence.fact_id})
              </p>
              {secondaryEvidence.type === 'transcript' ? (
                <p className="italic text-[#1B1D20]">
                  [{secondaryEvidence.timestamp} · {secondaryEvidence.speaker ?? 'Hausbesitzer'}]: „
                  {secondaryEvidence.quote}“
                </p>
              ) : (
                <div className="flex items-center gap-3">
                  {secondaryEvidence.url && (
                    <AuthImage
                      src={secondaryEvidence.url}
                      alt={secondaryEvidence.file ?? 'Gegenbeleg'}
                      className="h-14 w-14 rounded-lg object-cover border border-[#E4E4E7]"
                    />
                  )}
                  <p className="text-[#3F3F46]">{secondaryEvidence.text}</p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
