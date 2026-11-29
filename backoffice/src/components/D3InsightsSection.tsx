import { useState } from 'react'
import { PlannerOnly } from '@/components/PlannerOnly'
import {
  Activity,
  ArrowUpRight,
  Check,
  ChevronDown,
  Database,
  Radio,
  Sparkles,
  TrendingUp,
  Volume2,
  X,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import type {
  D3InsightCard,
  PipelineStageTrace,
  SyncState,
} from '@/types/reonic-contracts'

interface D3InsightsSectionProps {
  insights: D3InsightCard[]
  pipelineTraces?: PipelineStageTrace[]
  sseStatus: 'connecting' | 'live' | 'reconnecting' | 'offline'
  syncState?: SyncState
  animatedCardIds: Record<string, boolean>
  onConfirmInsight?: (card: D3InsightCard) => void
  onDismissInsight?: (card: D3InsightCard) => void
  onJumpToItem?: (itemId: string) => void
}

const TIER_LABEL: Record<D3InsightCard['tier'], string> = {
  VNB_TAB_PROFILE: 'VNB / TAB Profil',
  RISK_PRIOR: 'Risiko-Prior',
  SUPPOSITION_CHECK: 'Prüf-Annahme',
  ACOUSTIC_CHECK: 'TA Lärm Check',
}

export function D3InsightsSection({
  insights,
  pipelineTraces = [],
  sseStatus,
  syncState = 'synced',
  animatedCardIds,
  onConfirmInsight,
  onDismissInsight,
  onJumpToItem,
}: D3InsightsSectionProps) {
  const [tracesOpen, setTracesOpen] = useState(false)

  // Silent-by-Default rule: filter out suppressed_silent_default cards.
  // When a modern house (2010_plus) has [], render cleanly with ZERO empty warning banners!
  const visibleInsights = insights.filter((c) => c.status !== 'suppressed_silent_default')

  if (visibleInsights.length === 0 && pipelineTraces.length === 0) {
    return null
  }

  return (
    <section className="space-y-3">
      {/* Only render the D3 Insights block when active cards exist (Silent-by-Default!) */}
      {visibleInsights.length > 0 && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-[#EEF5FF] text-[#1C71EF]">
                <Database className="h-3.5 w-3.5" />
              </span>
              <h2
                className="text-[15px] font-semibold tracking-[-0.01em] text-[#1B1D20]"
                title="ClickHouse D3 Risiko-Priors mit Bayes-Update aus Bestätigungen"
              >
                Risiko-Hinweise aus Vergleichsdaten
              </h2>
              <span className="rounded-full bg-[#ECE9E1] px-2 py-0.5 text-[11px] font-medium text-[#52525B]">
                Vorab-Prior · kein Auto-Fill
              </span>
            </div>

            <div className="flex items-center gap-2 text-[11.5px]">
              <span
                title="Live-Verbindung zum Backend (Server-Sent Events)"
                className={cn(
                  'inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 font-medium',
                  sseStatus === 'live'
                    ? 'bg-[#E6F7EE] text-[#15803D]'
                    : sseStatus === 'connecting' || sseStatus === 'reconnecting'
                      ? 'bg-[#FFF2B2] text-[#5C4500]'
                      : 'bg-[#ECE9E1] text-[#52525B]',
                )}
              >
                <Radio
                  className={cn('h-3 w-3', sseStatus === 'live' && 'animate-pulse text-[#10B981]')}
                />
                {sseStatus === 'live'
                  ? 'Live'
                  : sseStatus === 'reconnecting'
                    ? 'Verbinde neu…'
                    : 'Demo-Modus'}
              </span>
              {syncState !== 'synced' && (
                <span className="rounded-full bg-[#FEF3C7] px-2 py-0.5 font-medium text-[#92400E]">
                  {syncState === 'captured_offline' ? 'Offline erfasst' : 'Synchronisiere…'}
                </span>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {visibleInsights.map((card) => {
              const fw = card.flywheel_provenance
              const isFlashing = Boolean(animatedCardIds[card.d3_fact_id])
              const posteriorPct = (card.posterior * 100).toFixed(1)
              const beforePct = fw ? (fw.posterior_before * 100).toFixed(1) : null
              const afterPct = fw ? (fw.posterior_after * 100).toFixed(1) : null
              const didShift = Boolean(fw && fw.live_verified_count > 0 && beforePct !== afterPct)

              return (
                <article
                  key={card.d3_fact_id}
                  className={cn(
                    'shopify-card flex flex-col justify-between p-4 transition-all duration-500',
                    isFlashing &&
                      'ring-2 ring-[#1C71EF] bg-[#F5F9FF] shadow-md shadow-[#1C71EF]/15',
                    card.status === 'dismissed' && 'opacity-65',
                  )}
                >
                  <div className="space-y-2.5">
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="rounded-full bg-[#ECE9E1] px-2 py-0.5 text-[10.5px] font-semibold text-[#3F3F46]">
                          {TIER_LABEL[card.tier]}
                        </span>
                        {card.norm_ref && (
                          <span className="rounded-full bg-[#EEF5FF] px-2 py-0.5 text-[10.5px] font-semibold text-[#1C71EF]">
                            {card.norm_ref}
                          </span>
                        )}
                        {card.status === 'confirmed' && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#E6F7EE] px-2 py-0.5 text-[10.5px] font-semibold text-[#15803D]">
                            <Check className="h-3 w-3" />
                            Bestätigt
                          </span>
                        )}
                        {card.status === 'dismissed' && (
                          <span className="rounded-full bg-[#F4F4F5] px-2 py-0.5 text-[10.5px] font-medium text-[#71717A]">
                            Verworfen
                          </span>
                        )}
                      </div>

                      {/* Animated Posterior Readout */}
                      <div className="text-right shrink-0">
                        <div
                          className={cn(
                            'inline-flex items-center gap-1 text-[16px] font-bold tabular-nums transition-colors duration-300',
                            didShift ? 'text-[#1C71EF]' : 'text-[#1B1D20]',
                          )}
                        >
                          {didShift && <TrendingUp className="h-3.5 w-3.5 text-[#1C71EF]" />}
                          <span>{posteriorPct} %</span>
                        </div>
                        <p
                          className="text-[10.5px] text-[#71717A] tabular-nums"
                          title="Untere Grenze des 95-%-Vertrauensbereichs (CI₉₅)"
                        >
                          Vertrauensbereich ab {(card.ci_lower_95 * 100).toFixed(0)} % · {card.sample_n} Fälle
                        </p>
                      </div>
                    </div>

                    {/* Progress bar with flywheel animation */}
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#EFECE5]">
                      <div
                        className={cn(
                          'h-full rounded-full transition-all duration-700 ease-out',
                          card.status === 'confirmed'
                            ? 'bg-[#1C71EF]'
                            : card.tier === 'ACOUSTIC_CHECK'
                              ? 'bg-[#E11D48]'
                              : 'bg-[#1B1D20]',
                        )}
                        style={{ width: `${Math.min(100, Math.max(4, card.posterior * 100))}%` }}
                      />
                    </div>

                    {/* Live Flywheel Provenance Delta Banner (e.g., 75.0% -> 77.3%) */}
                    {didShift && fw && (
                      <div className="flex items-center justify-between gap-2 rounded-xl border border-[#BFDBFE] bg-[#EEF5FF] px-3 py-1.5 text-[11.5px] text-[#155FD0]">
                        <span className="inline-flex items-center gap-1.5 font-semibold">
                          <Sparkles className="h-3.5 w-3.5" />
                          Lernt aus Bestätigungen: {beforePct} % → {afterPct} %
                        </span>
                        <span
                          className="tabular-nums text-[11px] opacity-85"
                          title={`Bayes-Update, Vorwissen α₀=${fw.alpha_prior.toFixed(0)}`}
                        >
                          +{fw.live_verified_count} bestätigt
                        </span>
                      </div>
                    )}

                    <div>
                      <h3 className="text-[13.5px] font-semibold text-[#1B1D20]">{card.title}</h3>
                      <p className="mt-0.5 text-[12.5px] leading-snug text-[#52525B]">
                        {card.action_prompt}
                      </p>
                    </div>

                    {/* Meta metrics row */}
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11.5px] text-[#71717A] tabular-nums">
                      {card.vnb_name && <span>VNB: {card.vnb_name}</span>}
                      {card.cost_delta_eur_max > 0 && (
                        <span>
                          Kosten: €{card.cost_delta_eur_min.toLocaleString('de-DE')}–€
                          {card.cost_delta_eur_max.toLocaleString('de-DE')}
                        </span>
                      )}
                      {card.delay_weeks_max > 0 && <span>Verzug: bis {card.delay_weeks_max} Wo.</span>}
                      {typeof card.acoustic_db_a_margin === 'number' && (
                        <span
                          className={cn(
                            'inline-flex items-center gap-1 font-semibold',
                            card.acoustic_db_a_margin < 0 ? 'text-[#E11D48]' : 'text-[#B45309]',
                          )}
                        >
                          <Volume2 className="h-3 w-3" />
                          Reserve {card.acoustic_db_a_margin > 0 ? '+' : ''}
                          {card.acoustic_db_a_margin} dB(A)
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Card footer actions */}
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[#F0EDE6] pt-2.5">
                    <span className="truncate text-[11px] text-[#8A8A8A]">
                      {card.prior_source}
                    </span>
                    <div className="flex items-center gap-1.5">
                      {card.linked_item_ids[0] && onJumpToItem && (
                        <button
                          type="button"
                          onClick={() => onJumpToItem(card.linked_item_ids[0])}
                          className="inline-flex items-center gap-1 rounded-full px-2 py-1 text-[11.5px] font-medium text-[#52525B] hover:bg-[#ECE9E1] hover:text-[#1B1D20] cursor-pointer"
                        >
                          <span>Feld</span>
                          <ArrowUpRight className="h-3 w-3" />
                        </button>
                      )}
                      <PlannerOnly>
                      {card.status === 'active' && onConfirmInsight && (
                        <button
                          type="button"
                          onClick={() => onConfirmInsight(card)}
                          className="inline-flex items-center gap-1 rounded-full border border-[#BFDBFE] bg-[#EEF5FF] px-2.5 py-1 text-[11.5px] font-medium text-[#1C71EF] hover:bg-[#DCEBFF] cursor-pointer"
                          title="Vor-Ort-Befund bestätigen, die Wahrscheinlichkeit lernt mit"
                        >
                          <Check className="h-3 w-3" />
                          <span>Bestätigen</span>
                        </button>
                      )}
                      {card.status === 'active' && onDismissInsight && (
                        <button
                          type="button"
                          onClick={() => onDismissInsight(card)}
                          className="inline-flex items-center gap-1 rounded-full border border-[#E6E3DC] bg-white px-2 py-1 text-[11.5px] text-[#71717A] hover:text-[#1B1D20] cursor-pointer"
                          title="Nicht zutreffend / verwerfen"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      )}
                      </PlannerOnly>
                    </div>
                  </div>
                </article>
              )
            })}
          </div>
        </>
      )}

      {/* Compact Pipeline Stage Trace Disclosure (shows <5 ms ClickHouse + Gemini Decision) */}
      {pipelineTraces.length > 0 && (
        <div className="rounded-2xl border border-[#E6E3DC] bg-[#FBFAF7] px-4 py-2.5">
          <button
            type="button"
            onClick={() => setTracesOpen((p) => !p)}
            className="flex w-full items-center justify-between gap-2 text-left text-[12px] text-[#52525B] hover:text-[#1B1D20] cursor-pointer"
          >
            <span className="inline-flex items-center gap-2 font-medium">
              <Activity className="h-3.5 w-3.5 text-[#1C71EF]" />
              <span>
                Pipeline-Trace ({pipelineTraces.length} Stufen · ClickHouse D3{' '}
                {pipelineTraces[0]?.elapsed_ms.toFixed(1)} ms)
              </span>
            </span>
            <ChevronDown
              className={cn('h-3.5 w-3.5 transition-transform', tracesOpen && 'rotate-180')}
            />
          </button>

          {tracesOpen && (
            <ul className="mt-2.5 grid grid-cols-1 gap-2 border-t border-[#ECE9E1] pt-2.5 sm:grid-cols-2 lg:grid-cols-4">
              {pipelineTraces.map((trace) => (
                <li
                  key={`${trace.stage}-${trace.timestamp}`}
                  className="rounded-xl border border-[#ECE9E1] bg-white px-3 py-2 text-[11.5px]"
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-semibold text-[#1B1D20] truncate">{trace.stage}</span>
                    <span className="font-mono text-[11px] text-[#1C71EF] tabular-nums">
                      {trace.elapsed_ms.toFixed(1)} ms
                    </span>
                  </div>
                  {trace.model_used && (
                    <p className="mt-0.5 text-[11px] text-[#71717A] truncate">{trace.model_used}</p>
                  )}
                  {trace.detail && (
                    <p className="mt-0.5 text-[11px] text-[#52525B] line-clamp-2">{trace.detail}</p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}
