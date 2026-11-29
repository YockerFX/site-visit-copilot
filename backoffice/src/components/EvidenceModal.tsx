import { Camera, CheckCircle2, Layers, Mic, ShieldAlert, X } from 'lucide-react'
import type { CanonicalFactView } from '@/types/reonic-contracts'
import type { EvidenceItem } from '@/types/visit'
import { AuthedImg } from '@/components/AuthedImg'

interface EvidenceModalProps {
  evidence: EvidenceItem | null
  secondaryEvidence?: EvidenceItem
  canonicalFact?: CanonicalFactView | null
  title: string
  onClose: () => void
}

type BboxTuple = [number, number, number, number]

function parseValidBbox(raw: unknown): BboxTuple | null {
  if (!Array.isArray(raw) || raw.length !== 4) return null
  const [ymin, xmin, ymax, xmax] = raw
  if (
    typeof ymin !== 'number' ||
    typeof xmin !== 'number' ||
    typeof ymax !== 'number' ||
    typeof xmax !== 'number'
  ) {
    return null
  }
  if (ymin < 0 || xmin < 0 || ymax > 1000 || xmax > 1000 || ymax <= ymin || xmax <= xmin) {
    return null
  }
  return [ymin, xmin, ymax, xmax]
}

export function EvidenceModal({
  evidence,
  secondaryEvidence,
  canonicalFact,
  title,
  onClose,
}: EvidenceModalProps) {
  if (!evidence) return null

  const activeBbox =
    parseValidBbox((evidence as EvidenceItem & { bbox?: unknown }).bbox) ??
    parseValidBbox(
      canonicalFact?.provenance.find(
        (p) =>
          p.bbox &&
          (p.source_id === evidence.fact_id ||
            (evidence.photoId != null && p.photo_id === evidence.photoId)),
      )?.bbox,
    )

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-xs"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div
        className="w-full max-w-3xl overflow-hidden rounded-[26px] border border-[#E6E3DC] bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-[#ECE9E1] bg-[#FBFAF7] px-5 py-3.5">
          <div className="min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#1C71EF]">
              Beleg-Inspektor · Fact ID {evidence.fact_id}
              {evidence.sourceType ? ` · ${evidence.sourceType}` : ''}
            </p>
            <h3 className="truncate text-[15px] font-semibold text-[#1B1D20]">{title}</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="flex h-8 w-8 items-center justify-center rounded-full text-[#52525B] hover:bg-[#ECE9E1] hover:text-[#1B1D20] cursor-pointer"
            aria-label="Schließen"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="max-h-[78vh] overflow-y-auto p-5 space-y-4">
          {evidence.type === 'photo' && evidence.url && (
            <div className="relative flex justify-center overflow-hidden rounded-[20px] border border-[#E6E3DC] bg-[#1B1D20] p-1.5">
              <div className="relative inline-block max-w-full">
                <AuthedImg
                  src={evidence.url}
                  alt={evidence.file ?? title}
                  className="block max-h-[52vh] max-w-full rounded-[15px] object-contain"
                />
                {activeBbox && (
                  <div
                    className="pointer-events-none absolute rounded-md border-2 border-[#FFDA44] bg-[#FFDA44]/12 shadow-[0_0_0_2px_rgba(27,29,32,0.55),0_0_16px_rgba(255,218,68,0.65)]"
                    style={{
                      top: `${activeBbox[0] / 10}%`,
                      left: `${activeBbox[1] / 10}%`,
                      height: `${(activeBbox[2] - activeBbox[0]) / 10}%`,
                      width: `${(activeBbox[3] - activeBbox[1]) / 10}%`,
                    }}
                    aria-label={evidence.highlightLabel ?? 'Erkannter Bildbereich'}
                  >
                    {evidence.highlightLabel && (
                      <span
                        className={`absolute left-0 inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-[#1B1D20]/90 px-2.5 py-0.5 text-[11px] font-semibold text-[#FFDA44] shadow-sm ${
                          activeBbox[0] < 80 ? 'top-1' : '-top-6'
                        }`}
                      >
                        <ShieldAlert className="h-3 w-3" />
                        <span>{evidence.highlightLabel}</span>
                      </span>
                    )}
                  </div>
                )}
              </div>
              {!activeBbox && evidence.highlightLabel && (
                <div className="absolute left-4 top-4 inline-flex items-center gap-1.5 rounded-full bg-[#1B1D20]/84 px-3 py-1 text-[12px] font-semibold text-white backdrop-blur-xs">
                  <ShieldAlert className="h-3.5 w-3.5 text-[#FFDA44]" />
                  <span>{evidence.highlightLabel}</span>
                </div>
              )}
            </div>
          )}

          {evidence.type === 'transcript' && (
            <div className="rounded-xl border border-[#E9D5FF] bg-[#FAF5FF] p-4 space-y-2">
              <div className="flex items-center gap-2 text-[12px] font-semibold text-[#6B21A8]">
                <Mic className="h-4 w-4" />
                <span>
                  {evidence.segment ? `Gesprächs-Segment #${evidence.segment} · ` : ''}
                  {evidence.timestamp ? `${evidence.timestamp} · ` : ''}
                  {evidence.speaker ?? 'Hausbesitzer'}
                </span>
              </div>
              <p className="text-[15px] italic leading-relaxed text-[#1A1A1A]">
                „{evidence.quote ?? evidence.text}“
              </p>
            </div>
          )}

          {/* Primary explanation */}
          <div className="rounded-xl border border-[#EAEAEA] bg-[#FAFAFA] p-3.5 text-[13px] space-y-1.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 font-semibold text-[#1A1A1A]">
                {evidence.type === 'photo' ? (
                  <Camera className="h-4 w-4 text-[#2563EB]" />
                ) : (
                  <Mic className="h-4 w-4 text-[#7C3AED]" />
                )}
                <span>{evidence.file ?? `Transkript-Segment #${evidence.segment ?? 1}`}</span>
              </span>
              <div className="flex items-center gap-1.5">
                {typeof evidence.confidence === 'number' && (
                  <span className="rounded-full bg-[#EEF5FF] px-2 py-0.5 text-[11px] font-medium text-[#1C71EF] tabular-nums">
                    {Math.round(evidence.confidence * 100)} % Konfidenz
                  </span>
                )}
                <span className="inline-flex items-center gap-1 rounded-full bg-[#ECFDF3] px-2 py-0.5 text-[11px] font-medium text-[#15803D]">
                  <CheckCircle2 className="h-3 w-3" />
                  Grounding verifiziert
                </span>
              </div>
            </div>
            {evidence.text && <p className="text-[#4A4A4A]">{evidence.text}</p>}
          </div>

          {/* Canonical Fact deduplication info (B2 <-> B3 linking) */}
          {canonicalFact && (
            <div className="rounded-xl border border-[#DCEBFF] bg-[#F5F9FF] p-3.5 text-[12.5px] space-y-1">
              <div className="flex items-center justify-between gap-2 font-semibold text-[#155FD0]">
                <span className="inline-flex items-center gap-1.5">
                  <Layers className="h-3.5 w-3.5" />
                  Kanonischer Fakt: {canonicalFact.canonical_key}
                </span>
                <span className="tabular-nums">
                  Priorität P{canonicalFact.source_priority} ·{' '}
                  {Math.round(canonicalFact.confidence * 100)} %
                </span>
              </div>
              <p className="text-[#3F3F46]">
                Verknüpft mit {canonicalFact.linked_item_ids.length} Checklisten-Feldern
                {canonicalFact.locked_by_user ? ' · vom Nutzer gesperrt' : ''}.
              </p>
            </div>
          )}

          {/* Secondary evidence (for conflicts: photo + transcript side-by-side) */}
          {secondaryEvidence && (
            <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2]/70 p-3.5 text-[13px] space-y-1.5">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-[#B91C1C]">
                Widersprüchlicher Gegenbeleg ({secondaryEvidence.fact_id})
              </p>
              {secondaryEvidence.type === 'transcript' ? (
                <p className="italic text-[#1A1A1A]">
                  [{secondaryEvidence.timestamp} · {secondaryEvidence.speaker ?? 'Hausbesitzer'}]: „
                  {secondaryEvidence.quote}“
                </p>
              ) : (
                <div className="flex items-center gap-3">
                  {secondaryEvidence.url && (
                    <AuthedImg
                      src={secondaryEvidence.url}
                      alt={secondaryEvidence.file ?? 'Gegenbeleg'}
                      className="h-14 w-14 rounded-lg object-cover border border-[#E5E5E5]"
                    />
                  )}
                  <p className="text-[#4A4A4A]">{secondaryEvidence.text}</p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
