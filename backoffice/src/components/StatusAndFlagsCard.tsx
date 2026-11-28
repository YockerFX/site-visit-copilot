import { useState, useRef, useEffect } from 'react'
import {
  AlertTriangle,
  Camera,
  Check,
  CheckCircle2,
  ChevronDown,
  CircleDashed,
  Clock,
  GitCompareArrows,
  Loader2,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { AuthImage } from '@/components/AuthImage'
import { cn } from '@/lib/utils'
import type { EvidenceItem, VisitFlag, VisitRecord, VisitReviewStatus } from '@/types/visit'

interface StatusAndFlagsCardProps {
  visit: VisitRecord
  hasHakPhoto: boolean
  isRerunning: boolean
  onChangeReviewStatus: (status: VisitReviewStatus) => void
  onResolveHotWaterWithPhoto: () => void
  onSimulateHakPhoto: () => void
  onRequestRetake: (flag: VisitFlag) => void
  onToggleFlagResolved: (flagId: string) => void
  onInspectEvidence: (evidence: EvidenceItem, title: string, secondary?: EvidenceItem) => void
  onJumpToItem: (itemId: string) => void
}

const STEP_LABELS: Array<{ key: keyof VisitRecord['progress']; label: string }> = [
  { key: 'triage', label: '1. Foto-Triage' },
  { key: 'facts', label: '2. Fakten (Sprache)' },
  { key: 'fill', label: '3. Checkliste + Belege' },
  { key: 'crosscheck', label: '4. Cross-Check' },
]

export function StatusAndFlagsCard({
  visit,
  hasHakPhoto,
  isRerunning,
  onChangeReviewStatus,
  onResolveHotWaterWithPhoto,
  onSimulateHakPhoto,
  onRequestRetake,
  onToggleFlagResolved,
  onInspectEvidence,
  onJumpToItem,
}: StatusAndFlagsCardProps) {
  const [ctaMenuOpen, setCtaMenuOpen] = useState(false)
  const ctaRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    function onOutside(e: MouseEvent) {
      if (ctaRef.current && !ctaRef.current.contains(e.target as Node)) {
        setCtaMenuOpen(false)
      }
    }
    document.addEventListener('mousedown', onOutside)
    return () => document.removeEventListener('mousedown', onOutside)
  }, [])

  const openFlags = visit.flags.filter((f) => !f.resolved)
  const highCount = openFlags.filter((f) => f.level === 'high').length
  const isApproved = visit.reviewStatus === 'approved'

  return (
    <section className="space-y-3">
      {/* Shopify-style section action bar: status badge left, black pill CTA right */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          {isApproved ? (
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#DCFCE7] text-[#15803D]">
              <ShieldCheck className="h-4 w-4" />
            </span>
          ) : (
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#FFE867] text-[#5C4500]">
              <AlertTriangle className="h-4 w-4" />
            </span>
          )}
          <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1A1A1A]">
            {isApproved
              ? 'Geprüft & für Planung freigegeben'
              : highCount > 0
                ? `Prüfung erforderlich (${openFlags.length} Hinweise · ${highCount} kritisch)`
                : openFlags.length > 0
                  ? `Prüfung offen (${openFlags.length} Hinweise)`
                  : 'Alle Risiken geklärt — bereit zur Freigabe'}
          </h2>
        </div>

        {/* Black split pill CTA mirroring Shopify's 'Als „ausgeführt“ markieren ▾' */}
        <div className="relative flex items-center" ref={ctaRef}>
          <button
            type="button"
            onClick={() =>
              onChangeReviewStatus(isApproved ? 'needs_review' : 'approved')
            }
            className="shopify-primary-pill rounded-r-none pr-3"
          >
            {isApproved ? (
              <>
                <Check className="h-3.5 w-3.5" />
                <span>Geprüft (Zurücksetzen)</span>
              </>
            ) : (
              <span>Als „geprüft“ markieren</span>
            )}
          </button>
          <button
            type="button"
            onClick={() => setCtaMenuOpen((p) => !p)}
            className="shopify-primary-pill rounded-l-none border-l border-white/15 pl-2.5 pr-3"
            aria-label="Status-Optionen öffnen"
          >
            <ChevronDown className="h-3.5 w-3.5" />
          </button>

          {ctaMenuOpen && (
            <div className="absolute right-0 top-full z-20 mt-2 w-60 rounded-2xl border border-[#E5E5E5] bg-white p-1.5 shadow-lg shadow-black/10">
              <button
                type="button"
                onClick={() => {
                  onChangeReviewStatus('approved')
                  setCtaMenuOpen(false)
                }}
                className="flex w-full items-center gap-2 rounded-xl px-2.5 py-2 text-left text-[13px] text-[#1A1A1A] hover:bg-[#F5F5F5] cursor-pointer"
              >
                <CheckCircle2 className="h-4 w-4 text-[#15803D]" />
                <span>Als „geprüft“ freigeben</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  onChangeReviewStatus('in_clarification')
                  setCtaMenuOpen(false)
                }}
                className="flex w-full items-center gap-2 rounded-xl px-2.5 py-2 text-left text-[13px] text-[#1A1A1A] hover:bg-[#F5F5F5] cursor-pointer"
              >
                <Clock className="h-4 w-4 text-[#B45309]" />
                <span>Status: In Rückfrage mit Uwe</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  onChangeReviewStatus('needs_review')
                  setCtaMenuOpen(false)
                }}
                className="flex w-full items-center gap-2 rounded-xl px-2.5 py-2 text-left text-[13px] text-[#1A1A1A] hover:bg-[#F5F5F5] cursor-pointer"
              >
                <CircleDashed className="h-4 w-4 text-[#616161]" />
                <span>Wieder auf „Prüfung offen“</span>
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Main white card mirroring Shopify fulfillment box with Reonic warmth */}
      <div className="shopify-card overflow-hidden">
        {/* Top subtle bar: 4-step pipeline status */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ECE9E1] bg-[#FBFAF7] px-4 py-2.5">
          <div className="flex flex-wrap items-center gap-1.5 text-[12px]">
            <Sparkles className="mr-1 h-3.5 w-3.5 text-[#1C71EF]" />
            {STEP_LABELS.map((step, idx) => {
              const state = visit.progress[step.key]
              return (
                <div key={step.key} className="inline-flex items-center gap-1.5">
                  <span
                    className={cn(
                      'inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-medium transition-colors',
                      state === 'done' && 'bg-white text-[#1B1D20] border border-[#E6E3DC]',
                      state === 'running' && 'bg-[#EEF5FF] text-[#1C71EF] border border-[#BFDBFE]',
                      state === 'pending' && 'text-[#8A8A8A]',
                    )}
                  >
                    {state === 'done' && <Check className="h-3 w-3 text-[#10B981]" />}
                    {state === 'running' && <Loader2 className="h-3 w-3 animate-spin text-[#1C71EF]" />}
                    <span>{step.label}</span>
                  </span>
                  {idx < STEP_LABELS.length - 1 && (
                    <span className="text-[#C8C4BC]" aria-hidden="true">
                      →
                    </span>
                  )}
                </div>
              )
            })}
          </div>
          <span className="text-[11px] font-medium text-[#71717A]">
            {isRerunning ? 'Inkrementeller Re-Run läuft…' : 'Gemini Vision + Regelwerk DE'}
          </span>
        </div>

        {/* Flags list */}
        {visit.flags.length === 0 ? (
          <div className="flex items-center gap-3 px-5 py-6">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#ECFDF3] text-[#15803D]">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <p className="text-[14px] font-semibold text-[#1A1A1A]">
                Keine Risiken, Konflikte oder fehlenden Pflichtfotos erkannt
              </p>
              <p className="text-[13px] text-[#616161]">
                Alle Pflichtfelder sind belegt (100 % Grounding) und entsprechen den VDE-/TA-Lärm-Regeln.
              </p>
            </div>
          </div>
        ) : (
          <ul className="divide-y divide-[#EFEFEF]">
            {visit.flags.map((flag) => {
              const photoEv = flag.evidence.find((e) => e.type === 'photo')
              const transcriptEv = flag.evidence.find((e) => e.type === 'transcript')

              return (
                <li
                  key={flag.id}
                  className={cn(
                    'flex flex-col gap-3 px-4 py-3.5 transition-colors sm:flex-row sm:items-start sm:justify-between',
                    flag.resolved ? 'bg-[#FAFAFA]/70 opacity-65' : 'hover:bg-[#FCFCFC]',
                  )}
                >
                  <div className="flex items-start gap-3.5 min-w-0">
                    {/* Thumbnail or icon box with Reonic rounded-[14px] frame */}
                    {photoEv?.url ? (
                      <button
                        type="button"
                        onClick={() => onInspectEvidence(photoEv, flag.title, transcriptEv)}
                        className="group relative h-13 w-13 shrink-0 overflow-hidden rounded-[14px] border border-[#E6E3DC] bg-[#F7F5EF] ring-1 ring-black/5 cursor-pointer"
                        title="Belegfoto vergrößern"
                      >
                        <AuthImage
                          src={photoEv.url}
                          alt={flag.title}
                          className="h-full w-full object-cover transition-transform duration-200 group-hover:scale-106"
                        />
                      </button>
                    ) : (
                      <div
                        className={cn(
                          'flex h-13 w-13 shrink-0 items-center justify-center rounded-[14px] border',
                          flag.kind === 'missing'
                            ? 'border-dashed border-[#D5D1C8] bg-[#FBFAF7] text-[#1C71EF]'
                            : 'border-[#FEE2E2] bg-[#FEF2F2] text-[#B91C1C]',
                        )}
                      >
                        {flag.kind === 'missing' ? (
                          <Camera className="h-5 w-5" />
                        ) : (
                          <ShieldAlert className="h-5 w-5" />
                        )}
                      </div>
                    )}

                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => onJumpToItem(flag.itemId)}
                          className={cn(
                            'text-left text-[14px] font-semibold text-[#1A1A1A] hover:underline cursor-pointer',
                            flag.resolved && 'line-through text-[#616161]',
                          )}
                        >
                          {flag.title}
                        </button>

                        {flag.resolved ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#ECFDF3] px-2 py-0.5 text-[11px] font-semibold text-[#15803D]">
                            <Check className="h-3 w-3" />
                            Geklärt
                          </span>
                        ) : (
                          <span
                            className={cn(
                              'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold',
                              flag.level === 'high' && 'bg-[#FEE2E2] text-[#B91C1C]',
                              flag.level === 'medium' && 'bg-[#FEF3C7] text-[#92400E]',
                              flag.level === 'info' && 'bg-[#EFF6FF] text-[#1D4ED8]',
                            )}
                          >
                            {flag.kind === 'conflict' && <GitCompareArrows className="h-3 w-3" />}
                            {flag.kind === 'conflict'
                              ? 'Konflikt'
                              : flag.kind === 'missing'
                                ? 'Fehlt'
                                : flag.kind === 'quality'
                                  ? 'Qualität'
                                  : flag.level === 'high'
                                    ? 'Hohes Risiko'
                                    : 'Hinweis'}
                          </span>
                        )}
                      </div>

                      <p className="text-[13px] leading-snug text-[#4A4A4A]">{flag.text}</p>

                      {/* Indented structured metadata mimicking Shopify line-item properties */}
                      <div className="mt-1.5 border-l-2 border-[#EAEAEA] pl-3 text-[12px] text-[#616161] space-y-0.5">
                        <p>
                          <span className="font-medium text-[#1A1A1A]">Empfehlung:</span>{' '}
                          {flag.recommendedAction}
                        </p>
                        {flag.estimatedImpact && (
                          <p>
                            <span className="font-medium text-[#1A1A1A]">Auswirkung:</span>{' '}
                            {flag.estimatedImpact}
                          </p>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Right-aligned inline action buttons */}
                  <div className="flex shrink-0 flex-wrap items-center gap-1.5 sm:flex-col sm:items-end">
                    {!flag.resolved && flag.id === 'flag_hot_water' && (
                      <button
                        type="button"
                        onClick={onResolveHotWaterWithPhoto}
                        className="shopify-primary-pill px-3 py-1.5 text-[12px]"
                      >
                        <Check className="h-3.5 w-3.5" />
                        <span>Foto vertrauen (Speicher)</span>
                      </button>
                    )}

                    {!flag.resolved && flag.id === 'flag_hak_missing' && !hasHakPhoto && (
                      <button
                        type="button"
                        onClick={onSimulateHakPhoto}
                        className="shopify-primary-pill px-3 py-1.5 text-[12px]"
                      >
                        <Camera className="h-3.5 w-3.5" />
                        <span>Demo: HAK-Foto empfangen</span>
                      </button>
                    )}

                    {!flag.resolved && flag.kind === 'quality' && (
                      <button
                        type="button"
                        onClick={() => onRequestRetake(flag)}
                        className="shopify-pill-btn px-3 py-1 text-[12px]"
                      >
                        <Send className="h-3 w-3" />
                        <span>Neuaufnahme anfordern</span>
                      </button>
                    )}

                    <div className="flex items-center gap-1.5">
                      {photoEv && (
                        <button
                          type="button"
                          onClick={() => onInspectEvidence(photoEv, flag.title, transcriptEv)}
                          className="rounded-full px-2.5 py-1 text-[12px] font-medium text-[#2563EB] hover:bg-[#EFF6FF] cursor-pointer"
                        >
                          Beleg prüfen
                        </button>
                      )}
                      {flag.id !== 'flag_hot_water' && flag.id !== 'flag_hak_missing' && (
                        <button
                          type="button"
                          onClick={() => onToggleFlagResolved(flag.id)}
                          className="rounded-full border border-[#E5E5E5] bg-white px-2.5 py-1 text-[12px] font-medium text-[#4A4A4A] hover:bg-[#F5F5F5] cursor-pointer"
                        >
                          {flag.resolved ? 'Wieder öffnen' : 'Abhaken'}
                        </button>
                      )}
                    </div>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </div>
    </section>
  )
}
