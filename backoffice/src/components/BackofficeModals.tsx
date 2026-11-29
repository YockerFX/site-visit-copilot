import { useEffect, useState } from 'react'
import {
  AlertCircle,
  AlertTriangle,
  BarChart3,
  Check,
  CheckCircle2,
  ClipboardList,
  Copy,
  Database,
  Download,
  Loader2,
  Plus,
  Send,
  ShieldCheck,
  Smartphone,
  X,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { TEAM_OWNERS } from '@/data/demoVisits'
import { fetchEvalDashboard, isBackendConfigured } from '@/lib/api'
import { PlannerOnly } from '@/components/PlannerOnly'
import { DEMO_EVAL_DASHBOARD } from '@/lib/d3Engine'
import type { EvalDashboardResponse, ReonicStrictExport } from '@/types/reonic-contracts'
import type { VisitRecord, WorkflowStageId } from '@/types/visit'

const STAGE_LABEL: Record<WorkflowStageId, string> = {
  onsite_capture: 'Vor-Ort-Aufnahme',
  ai_check: 'KI-Prüfung',
  cs_clarification: 'Klärung (CS)',
  planner_review: 'Techn. Planung',
  offer_ready: 'Angebotsbereit',
}

/* ---------------- 1. Visit List Drawer (Backoffice Queue) ---------------- */

interface VisitListDrawerProps {
  open: boolean
  visits: VisitRecord[]
  activeVisitId: string
  onSelectVisit: (id: string) => void
  onOpenNewVisitModal: () => void
  onClose: () => void
}

type QueueFilter = 'all' | 'complete' | 'exception' | 'approved'

function countOpenHighFlags(visit: VisitRecord): number {
  return visit.flags.filter(
    (f) => f.level === 'high' && !f.resolved && (f.flagStatus ?? 'open') === 'open',
  ).length
}

export function VisitListDrawer({
  open,
  visits,
  activeVisitId,
  onSelectVisit,
  onOpenNewVisitModal,
  onClose,
}: VisitListDrawerProps) {
  const [queueFilter, setQueueFilter] = useState<QueueFilter>('all')

  if (!open) return null

  // Planner triage: visits with open HIGH flags (asbestos, old meter cabinet) come first; sort is stable.
  const filteredVisits = visits
    .filter((v) => {
      if (queueFilter === 'complete') return v.submissionCompleteness === 'complete'
      if (queueFilter === 'exception') return v.submissionCompleteness === 'exception'
      if (queueFilter === 'approved') return v.reviewStatus === 'approved'
      return true
    })
    .map((v) => ({ v, high: countOpenHighFlags(v) }))
    .sort((a, b) => b.high - a.high)

  return (
    <div
      className="fixed inset-0 z-50 flex bg-black/40 backdrop-blur-xs"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Besuchsübersicht"
    >
      <div
        className="flex h-full w-full max-w-md flex-col bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="border-b border-[#EFEFEF] px-5 py-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <ClipboardList className="h-4 w-4 text-[#1A1A1A]" />
              <h2 className="text-[15px] font-semibold text-[#1A1A1A]">
                Backoffice-Eingang ({visits.length})
              </h2>
            </div>
            <div className="flex items-center gap-1.5">
              <PlannerOnly>
              <button
                type="button"
                onClick={() => {
                  onClose()
                  onOpenNewVisitModal()
                }}
                className="inline-flex items-center gap-1 rounded-full bg-[#1C71EF] px-2.5 py-1 text-[11.5px] font-semibold text-white hover:bg-[#155FD0] cursor-pointer"
              >
                <Plus className="h-3 w-3" />
                <span>Neu (D1)</span>
              </button>
              </PlannerOnly>
              <button
                type="button"
                onClick={onClose}
                className="flex h-8 w-8 items-center justify-center rounded-full text-[#616161] hover:bg-[#F3F3F3] cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          <p className="text-[12px] leading-snug text-[#616161]">
            Standardmäßig kommen nur 100 % abgeschlossene Vor-Ort-Termine rein. Praxis-Ausnahmen werden separat markiert & an Customer Support geroutet.
          </p>

          <div className="flex flex-wrap gap-1">
            {(
              [
                { id: 'all', label: `Alle (${visits.length})` },
                {
                  id: 'complete',
                  label: `Vollständig (${visits.filter((v) => v.submissionCompleteness === 'complete').length})`,
                },
                {
                  id: 'exception',
                  label: `Ausnahmen (${visits.filter((v) => v.submissionCompleteness === 'exception').length})`,
                },
                {
                  id: 'approved',
                  label: `Freigegeben (${visits.filter((v) => v.reviewStatus === 'approved').length})`,
                },
              ] as Array<{ id: QueueFilter; label: string }>
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setQueueFilter(tab.id)}
                className={cn(
                  'rounded-full px-2.5 py-1 text-[11.5px] font-medium transition-colors cursor-pointer',
                  queueFilter === tab.id
                    ? 'bg-[#1A1A1A] text-white'
                    : 'bg-[#F3F3F3] text-[#4A4A4A] hover:bg-[#E8E8E8]',
                )}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-3 space-y-2">
          {filteredVisits.map(({ v, high }) => {
            const owner = TEAM_OWNERS.find((o) => o.id === v.currentOwnerId)
            const doneTasks = v.handoffTasks.filter((t) => t.done).length
            const isSelected = v.id === activeVisitId

            return (
              <button
                key={v.id}
                type="button"
                onClick={() => {
                  onSelectVisit(v.id)
                  onClose()
                }}
                className={cn(
                  'w-full rounded-2xl border p-3.5 text-left transition-colors cursor-pointer space-y-2',
                  isSelected
                    ? 'border-[#1A1A1A] bg-[#F7F7F7]'
                    : 'border-[#EAEAEA] bg-white hover:border-[#CCCCCC]',
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[14px] font-semibold text-[#1A1A1A]">
                    {v.orderNumber} · {v.title}
                  </span>
                  {v.submissionCompleteness === 'exception' ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-[#FEF3C7] px-2 py-0.5 text-[10.5px] font-semibold text-[#92400E]">
                      <AlertCircle className="h-3 w-3" />
                      Praxis-Ausnahme
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 rounded-full bg-[#ECFDF3] px-2 py-0.5 text-[10.5px] font-semibold text-[#15803D]">
                      <ShieldCheck className="h-3 w-3" />
                      Vollständig
                    </span>
                  )}
                </div>

                <p className="text-[12.5px] text-[#4A4A4A]">
                  {v.customer.name} · {v.scopeSummary}
                </p>

                {high > 0 && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#FEE2E2] px-2 py-0.5 text-[10.5px] font-semibold text-[#B91C1C]">
                    <AlertCircle className="h-3 w-3" />
                    {high} offene{high === 1 ? 'r' : ''} HIGH-Flag{high === 1 ? '' : 's'}
                  </span>
                )}

                <div className="flex flex-wrap items-center justify-between gap-1.5 border-t border-[#F0F0F0] pt-2 text-[11.5px]">
                  <span className="font-medium text-[#1A1A1A]">
                    Stand: {STAGE_LABEL[v.workflowStage]}
                  </span>
                  <span className="text-[#616161]">
                    Ball bei:{' '}
                    <strong className="font-medium text-[#1A1A1A]">
                      {owner?.roleLabel ?? 'Team'}
                    </strong>
                  </span>
                </div>

                <div className="flex items-center justify-between text-[11px] text-[#737373]">
                  <span>
                    Aufgaben {doneTasks}/{v.handoffTasks.length} · {v.photos.length} Fotos
                  </span>
                  <span>{v.lastActivityLabel}</span>
                </div>
              </button>
            )
          })}
        </div>
      </div>
    </div>
  )
}

/* ---------------- 2. Follow-Up / Nachforderung Modal ---------------- */

interface FollowUpModalProps {
  open: boolean
  visit: VisitRecord
  onSend: (recipient: 'uwe' | 'customer', message: string) => void
  onClose: () => void
}

export function FollowUpModal({ open, visit, onSend, onClose }: FollowUpModalProps) {
  const [recipient, setRecipient] = useState<'uwe' | 'customer'>('customer')
  const [message, setMessage] = useState(
    visit.homeownerFollowupDraft ||
      'Bitte noch 1 scharfes Foto vom Hausanschlusskasten (HAK) mit lesbarer Hauptsicherung sowie eine neue Aufnahme vom Kellerzugang mit Licht über unseren sicheren Upload-Link senden.',
  )

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4 backdrop-blur-xs"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Nachforderung senden"
    >
      <div
        className="w-full max-w-lg overflow-hidden rounded-2xl border border-[#E5E5E5] bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[#EFEFEF] px-5 py-4">
          <div>
            <h3 className="text-[15px] font-semibold text-[#1A1A1A]">
              Fehlende Fotos / Angaben nachfordern
            </h3>
            <p className="text-[12px] text-[#616161]">
              {visit.orderNumber} · {visit.title}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="flex h-8 w-8 items-center justify-center rounded-full text-[#616161] hover:bg-[#F3F3F3] cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => setRecipient('customer')}
              className={cn(
                'flex items-center gap-2 rounded-xl border p-3 text-left transition-colors cursor-pointer',
                recipient === 'customer'
                  ? 'border-[#1A1A1A] bg-[#F7F7F7]'
                  : 'border-[#E5E5E5] hover:bg-[#FAFAFA]',
              )}
            >
              <Send className="h-4 w-4 text-[#1A1A1A]" />
              <div>
                <p className="text-[13px] font-semibold text-[#1A1A1A]">An Hausbesitzer</p>
                <p className="text-[11px] text-[#616161]">Sicherer Upload-Link (SMS)</p>
              </div>
            </button>
            <button
              type="button"
              onClick={() => setRecipient('uwe')}
              className={cn(
                'flex items-center gap-2 rounded-xl border p-3 text-left transition-colors cursor-pointer',
                recipient === 'uwe'
                  ? 'border-[#1A1A1A] bg-[#F7F7F7]'
                  : 'border-[#E5E5E5] hover:bg-[#FAFAFA]',
              )}
            >
              <Smartphone className="h-4 w-4 text-[#1A1A1A]" />
              <div>
                <p className="text-[13px] font-semibold text-[#1A1A1A]">An Uwe (iOS App)</p>
                <p className="text-[11px] text-[#616161]">Push + Sprachhinweis</p>
              </div>
            </button>
          </div>

          <div className="space-y-1.5">
            <label className="text-[12.5px] font-medium text-[#1A1A1A]">
              Nachricht & angeforderte Positionen
            </label>
            <textarea
              rows={4}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              className="w-full rounded-xl border border-[#D4D4D4] p-3 text-[13px] text-[#1A1A1A] focus:border-[#1A1A1A] focus:outline-none"
            />
          </div>

          <div className="flex justify-end gap-2 pt-1">
            <button type="button" onClick={onClose} className="shopify-pill-btn">
              Abbrechen
            </button>
            <button
              type="button"
              onClick={() => {
                onSend(recipient, message)
                onClose()
              }}
              className="shopify-primary-pill"
            >
              <Send className="h-3.5 w-3.5" />
              <span>Nachforderung absenden</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

/* ---------------- 3. Eval Scorecard Modal (Live GET /api/eval + 10-Bin ECE) ---------------- */

interface EvalScorecardModalProps {
  open: boolean
  onClose: () => void
}

function safeFixed(value: number | null | undefined, digits: number): string {
  return typeof value === 'number' && Number.isFinite(value) ? value.toFixed(digits) : (0).toFixed(digits)
}

function formatCostEur(value: number | null | undefined): string {
  const n = typeof value === 'number' && Number.isFinite(value) ? value : 0
  if (n > 0 && n < 0.01) return n.toFixed(4)
  return n.toFixed(2)
}

export function EvalScorecardModal({ open, onClose }: EvalScorecardModalProps) {
  const [data, setData] = useState<EvalDashboardResponse>(DEMO_EVAL_DASHBOARD)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!open || !isBackendConfigured()) return
    let cancelled = false
    setLoading(true)
    fetchEvalDashboard()
      .then((live) => {
        if (!cancelled) setData(live)
      })
      .catch((err: unknown) => {
        console.warn('eval dashboard fallback to demo fixture', err instanceof Error ? err.message : err)
        if (!cancelled) setData(DEMO_EVAL_DASHBOARD)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [open])

  if (!open) return null

  const calibrationBins = Array.isArray(data.calibration_bins) ? data.calibration_bins : []
  const leaderboardRows = Array.isArray(data.leaderboard) ? data.leaderboard : []

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4 backdrop-blur-xs"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Eval-Scorecard"
    >
      <div
        className="w-full max-w-3xl overflow-hidden rounded-[26px] border border-[#E6E3DC] bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[#EFEFEF] bg-[#FBFAF7] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#EEF5FF] text-[#1C71EF]">
              <BarChart3 className="h-4 w-4" />
            </span>
            <div>
              <h3 className="text-[15px] font-semibold text-[#1A1A1A]">
                ClickHouse Eval Bar · {data.evaluated_visits ?? 0} Test-Besuche & 10-Bin ECE
              </h3>
              <p className="flex items-center gap-1.5 text-[12px] text-[#616161]">
                <Database className="h-3 w-3 text-[#1C71EF]" />
                <span>
                  {data.run_label ??
                    (data.source === 'clickhouse_live'
                      ? 'Live GET /api/eval (ClickHouse)'
                      : data.source === 'backend_seed'
                        ? 'Backend Seed-Daten (ohne ClickHouse)'
                        : 'Demo-Fixture')}
                  {data.d3_p50_latency_ms != null &&
                    ` · D3 p50 ${safeFixed(data.d3_p50_latency_ms, 1)} ms`}
                </span>
                {loading && <Loader2 className="h-3 w-3 animate-spin" />}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="flex h-8 w-8 items-center justify-center rounded-full text-[#616161] hover:bg-[#ECE9E1] cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-[80vh] overflow-y-auto p-5 space-y-5">
          {/* Top KPI Strip */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-2xl border border-[#ECE9E1] bg-[#FBFAF7] p-3">
              <span className="text-[11px] text-[#71717A]">Feld-Genauigkeit</span>
              <p className="mt-0.5 text-[20px] font-bold text-[#1B1D20] tabular-nums">
                {safeFixed(data.avg_field_accuracy, 1)} %
              </p>
            </div>
            <div className="rounded-2xl border border-[#ECE9E1] bg-[#FBFAF7] p-3">
              <span className="text-[11px] text-[#71717A]">Risiko-Recall</span>
              <p className="mt-0.5 text-[20px] font-bold text-[#15803D] tabular-nums">
                {safeFixed(data.avg_flag_recall, 1)} %
              </p>
            </div>
            <div className="rounded-2xl border border-[#ECE9E1] bg-[#FBFAF7] p-3">
              <span className="text-[11px] text-[#71717A]">10-Bin ECE</span>
              <p className="mt-0.5 text-[20px] font-bold text-[#1C71EF] tabular-nums">
                {data.ece_10_bin != null ? safeFixed(data.ece_10_bin, 3) : '–'}
              </p>
              {data.ece_10_bin == null && <span className="text-[10.5px] text-[#71717A]">nicht gemessen</span>}
            </div>
            <div className="rounded-2xl border border-[#ECE9E1] bg-[#FBFAF7] p-3">
              <span className="text-[11px] text-[#71717A]">Kostenersparnis vs. All-LLM</span>
              <p className="mt-0.5 text-[20px] font-bold text-[#15803D] tabular-nums">
                {data.cost_saved_pct != null ? `-${safeFixed(data.cost_saved_pct, 0)} %` : '–'}
              </p>
              <span className="text-[10.5px] text-[#71717A] tabular-nums">
                {data.cost_per_visit_eur != null && data.all_llm_cost_per_visit_eur != null
                  ? `€${formatCostEur(data.cost_per_visit_eur)} statt €${formatCostEur(data.all_llm_cost_per_visit_eur)}`
                  : 'nicht gemessen'}
              </span>
            </div>
          </div>

          {/* 10-Bin Reliability / Calibration Visualization */}
          <div className="rounded-2xl border border-[#ECE9E1] bg-[#FBFAF7] p-4 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
              <span className="font-semibold text-[#1B1D20]">
                Konfidenz-Kalibrierung (10-Bin ECE · Empirisch vs. Konfidenz)
              </span>
              <div className="flex flex-wrap items-center gap-2">
                {data.calibrated_thresholds && (
                  <span className="inline-flex items-center gap-1 rounded-full border border-[#DCEBFF] bg-[#EEF5FF] px-2.5 py-0.5 text-[11px] font-medium text-[#155FD0] tabular-nums">
                    τ_fill: {data.calibrated_thresholds.tau_fill_standard.toFixed(2)} /{' '}
                    {data.calibrated_thresholds.tau_fill_grid.toFixed(2)} ·{' '}
                    {data.calibrated_thresholds.source}
                    {data.engine_mode ? ` (${data.engine_mode})` : ''}
                  </span>
                )}
                <span className="text-[#71717A] tabular-nums">
                  Erfindungen (0-Beleg): <strong className="text-[#15803D]">{data.invented_answers_total ?? 0}</strong>
                </span>
              </div>
            </div>
            {calibrationBins.length === 0 ? (
              <p className="text-[12px] text-[#71717A]">
                In diesem Lauf nicht gemessen (Kalibrierung braucht den Lauf mit Gemini).
              </p>
            ) : (
              <div className="grid grid-cols-10 items-end gap-1.5 h-24 pt-2">
                {calibrationBins.map((bin) => {
                  const isEmpty = bin.count === 0
                  return (
                    <div key={bin.bin_index} className="flex h-full flex-col items-center justify-end gap-1">
                      <div className="relative flex h-full w-full items-end justify-center gap-0.5">
                        <div
                          className={cn('w-2 rounded-t bg-[#D4D1C9]', isEmpty && 'opacity-30')}
                          style={{
                            height: isEmpty
                              ? '4%'
                              : `${Math.max(6, Math.round(bin.avg_confidence * 100))}%`,
                          }}
                          title={
                            isEmpty
                              ? 'Keine Stichproben in diesem Bin'
                              : `Konfidenz: ${(bin.avg_confidence * 100).toFixed(0)}%`
                          }
                        />
                        <div
                          className={cn('w-2 rounded-t bg-[#1C71EF]', isEmpty && 'opacity-20')}
                          style={{
                            height: isEmpty
                              ? '4%'
                              : `${Math.max(6, Math.round(bin.empirical_accuracy * 100))}%`,
                          }}
                          title={
                            isEmpty
                              ? 'Keine Stichproben in diesem Bin'
                              : `Empirische Genauigkeit: ${(bin.empirical_accuracy * 100).toFixed(0)}% (n=${bin.count})`
                          }
                        />
                      </div>
                      <span className="text-[10px] text-[#71717A] tabular-nums">{bin.range_label}</span>
                    </div>
                  )
                })}
              </div>
            )}
          </div>

          {/* Leaderboard Table */}
          <div className="overflow-hidden rounded-2xl border border-[#E6E3DC]">
            <table className="w-full text-left text-[13px]">
              <thead className="bg-[#FBFAF7] text-[11.5px] font-semibold text-[#616161]">
                <tr>
                  <th className="px-3.5 py-2.5">Test-Besuch</th>
                  <th className="px-3.5 py-2.5 text-right">Genauigkeit</th>
                  <th className="px-3.5 py-2.5 text-right">Flag-Recall</th>
                  <th className="px-3.5 py-2.5 text-right">Fehlalarme</th>
                  <th className="px-3.5 py-2.5 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EFEFEF]">
                {leaderboardRows.length === 0 ? (
                  <tr className="bg-white">
                    <td colSpan={5} className="px-3.5 py-4 text-center text-[12.5px] text-[#71717A]">
                      Noch keine Eval-Läufe im Backend erfasst.
                    </td>
                  </tr>
                ) : (
                  leaderboardRows.map((row) => (
                    <tr key={row.visit_id} className="bg-white">
                      <td className="px-3.5 py-2.5">
                        <p className="font-medium text-[#1A1A1A]">{row.label}</p>
                        {row.known_failure && (
                          <p className="mt-0.5 text-[11.5px] text-[#B45309]">
                            Bekannte Grenze: {row.known_failure}
                          </p>
                        )}
                      </td>
                      <td className="px-3.5 py-2.5 text-right font-medium tabular-nums">
                        {safeFixed(row.field_accuracy, 1)} %
                      </td>
                      <td className="px-3.5 py-2.5 text-right font-medium tabular-nums">
                        {row.flag_recall != null ? `${safeFixed(row.flag_recall, 1)} %` : '–'}
                      </td>
                      <td className="px-3.5 py-2.5 text-right tabular-nums">
                        {row.false_positives}
                      </td>
                      <td className="px-3.5 py-2.5 text-right">
                        {row.status === 'pass' ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#ECFDF3] px-2 py-0.5 text-[11px] font-semibold text-[#15803D]">
                            <CheckCircle2 className="h-3 w-3" />
                            OK
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#FEF3C7] px-2 py-0.5 text-[11px] font-semibold text-[#92400E]">
                            <AlertTriangle className="h-3 w-3" />
                            Grenze
                          </span>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  )
}

/* ---------------- 4. 5-Minute House Brief Modal ---------------- */

interface HouseBriefModalProps {
  open: boolean
  visit: VisitRecord
  onClose: () => void
}

export function HouseBriefModal({ open, visit, onClose }: HouseBriefModalProps) {
  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4 backdrop-blur-xs"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="5-Minuten-Objektbrief"
    >
      <div
        className="w-full max-w-xl overflow-hidden rounded-2xl border border-[#E5E5E5] bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[#EFEFEF] px-5 py-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-[#1A1A1A]" />
            <h3 className="text-[15px] font-semibold text-[#1A1A1A]">
              5-Minuten-Objektbrief · {visit.title}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="flex h-8 w-8 items-center justify-center rounded-full text-[#616161] hover:bg-[#F3F3F3] cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-5 space-y-4 text-[13.5px]">
          <div className="rounded-xl bg-[#FAFAFA] border border-[#EAEAEA] p-3.5">
            <p className="font-semibold text-[#1A1A1A]">{visit.houseBrief.headline}</p>
            <p className="mt-1 text-[12.5px] text-[#616161]">
              {visit.customer.street}, {visit.customer.postalCode} {visit.customer.city} ·{' '}
              {visit.customer.buildingType} · Bj. {visit.customer.buildingYear}
            </p>
          </div>

          <div className="space-y-2">
            <h4 className="text-[12px] font-semibold uppercase tracking-wider text-[#8A8A8A]">
              Wichtigste Erkenntnisse
            </h4>
            <ul className="space-y-2">
              {visit.houseBrief.topTakeaways.map((t) => (
                <li key={t} className="flex items-start gap-2 text-[#303030]">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-[#15803D]" />
                  <span>{t}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="space-y-2">
            <h4 className="text-[12px] font-semibold uppercase tracking-wider text-[#8A8A8A]">
              Nächste Schritte für Planung & Montage
            </h4>
            <ol className="list-decimal space-y-1.5 pl-5 text-[#303030]">
              {visit.houseBrief.nextSteps.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ol>
          </div>
        </div>
      </div>
    </div>
  )
}

/* ---------------- 5. Strict Reonic UUID-Only Export Preview Modal ---------------- */

interface ReonicExportModalProps {
  open: boolean
  payload: ReonicStrictExport | null
  visitOrderNumber: string
  onDownload: () => void
  onClose: () => void
}

export function ReonicExportModal({
  open,
  payload,
  visitOrderNumber,
  onDownload,
  onClose,
}: ReonicExportModalProps) {
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'failed'>('idle')

  if (!open || !payload) return null

  const jsonText = JSON.stringify(payload, null, 2)
  const answerCount = Object.keys(payload.answers).length

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Strict Reonic Export"
    >
      <div
        className="w-full max-w-2xl overflow-hidden rounded-[26px] border border-[#E6E3DC] bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[#ECE9E1] bg-[#FBFAF7] px-5 py-4">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#15803D]">
              Zero-Leakage Contract · Verbatim Checklist X UUIDs only
            </p>
            <h3 className="text-[15px] font-semibold text-[#1B1D20]">
              Reonic Strict Export · {visitOrderNumber} ({answerCount} UUID-Antworten)
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="flex h-8 w-8 items-center justify-center rounded-full text-[#52525B] hover:bg-[#ECE9E1] cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          <pre className="max-h-[52vh] overflow-auto rounded-2xl border border-[#ECE9E1] bg-[#1B1D20] p-4 text-[12px] leading-relaxed text-[#E4E4E7]">
            {jsonText}
          </pre>

          <div className="flex items-center justify-between gap-2">
            <span className="text-[12px] text-[#71717A]">
              Keine <code>d3:*</code> IDs, keine internen Debug-Felder, keine ausgeblendeten Items.
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  // The toast sits under this modal's backdrop, so copy feedback stays on the button.
                  const done = (state: 'copied' | 'failed') => {
                    setCopyState(state)
                    window.setTimeout(() => setCopyState('idle'), 1800)
                  }
                  if (!navigator.clipboard) {
                    done('failed')
                    return
                  }
                  navigator.clipboard.writeText(jsonText).then(
                    () => done('copied'),
                    () => done('failed'),
                  )
                }}
                className="shopify-pill-btn text-[12.5px]"
              >
                {copyState === 'copied' ? <Check className="h-3.5 w-3.5 text-[#10B981]" /> : <Copy className="h-3.5 w-3.5" />}
                <span>
                  {copyState === 'copied' ? 'Kopiert' : copyState === 'failed' ? 'Kopieren fehlgeschlagen' : 'Kopieren'}
                </span>
              </button>
              <button
                type="button"
                onClick={onDownload}
                className="shopify-primary-pill text-[12.5px]"
              >
                <Download className="h-3.5 w-3.5" />
                <span>JSON herunterladen</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
