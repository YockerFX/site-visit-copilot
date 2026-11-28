import { useState } from 'react'
import {
  AlertCircle,
  AlertTriangle,
  BarChart3,
  Check,
  CheckCircle2,
  ClipboardList,
  Database,
  Send,
  ShieldCheck,
  Smartphone,
  X,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { EVAL_BENCHMARK_METRICS, TEAM_OWNERS } from '@/data/demoVisits'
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
  onClose: () => void
}

type QueueFilter = 'all' | 'complete' | 'exception' | 'approved'

export function VisitListDrawer({
  open,
  visits,
  activeVisitId,
  onSelectVisit,
  onClose,
}: VisitListDrawerProps) {
  const [queueFilter, setQueueFilter] = useState<QueueFilter>('all')

  if (!open) return null

  const filteredVisits = visits.filter((v) => {
    if (queueFilter === 'complete') return v.submissionCompleteness === 'complete'
    if (queueFilter === 'exception') return v.submissionCompleteness === 'exception'
    if (queueFilter === 'approved') return v.reviewStatus === 'approved'
    return true
  })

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
            <button
              type="button"
              onClick={onClose}
              className="flex h-8 w-8 items-center justify-center rounded-full text-[#616161] hover:bg-[#F3F3F3] cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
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
          {filteredVisits.map((v) => {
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

                <div className="flex flex-wrap items-center justify-between gap-1.5 border-t border-[#F0F0F0] pt-2 text-[11.5px]">
                  <span className="font-medium text-[#1A1A1A]">
                    Stand: {STAGE_LABEL[v.workflowStage]}
                  </span>
                  <span className="text-[#616161]">
                    Ball bei: <strong className="font-medium text-[#1A1A1A]">{owner?.roleLabel ?? 'Team'}</strong>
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

/* ---------------- 3. Eval Scorecard Modal (ClickHouse) ---------------- */

interface EvalScorecardModalProps {
  open: boolean
  onClose: () => void
}

export function EvalScorecardModal({ open, onClose }: EvalScorecardModalProps) {
  if (!open) return null

  const avgAccuracy = Math.round(
    EVAL_BENCHMARK_METRICS.reduce((acc, m) => acc + m.fieldAccuracy, 0) /
      EVAL_BENCHMARK_METRICS.length,
  )
  const avgRecall = Math.round(
    EVAL_BENCHMARK_METRICS.reduce((acc, m) => acc + m.flagRecall, 0) /
      EVAL_BENCHMARK_METRICS.length,
  )

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4 backdrop-blur-xs"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Eval-Scorecard"
    >
      <div
        className="w-full max-w-2xl overflow-hidden rounded-2xl border border-[#E5E5E5] bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[#EFEFEF] px-5 py-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#FEF3C7] text-[#92400E]">
              <BarChart3 className="h-4 w-4" />
            </span>
            <div>
              <h3 className="text-[15px] font-semibold text-[#1A1A1A]">
                Eval-Scorecard · 5 synthetische Test-Besuche
              </h3>
              <p className="flex items-center gap-1 text-[12px] text-[#616161]">
                <Database className="h-3 w-3" />
                ClickHouse `eval_runs` · Transparente Qualitätsmessung inkl. Schwächen
              </p>
            </div>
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
          <div className="grid grid-cols-3 gap-3">
            <div className="rounded-xl border border-[#EAEAEA] bg-[#FAFAFA] p-3">
              <span className="text-[11.5px] text-[#737373]">Feld-Genauigkeit</span>
              <p className="mt-0.5 text-[22px] font-bold text-[#1A1A1A] tabular-nums">
                {avgAccuracy} %
              </p>
            </div>
            <div className="rounded-xl border border-[#EAEAEA] bg-[#FAFAFA] p-3">
              <span className="text-[11.5px] text-[#737373]">Risiko-Recall</span>
              <p className="mt-0.5 text-[22px] font-bold text-[#15803D] tabular-nums">
                {avgRecall} %
              </p>
            </div>
            <div className="rounded-xl border border-[#EAEAEA] bg-[#FAFAFA] p-3">
              <span className="text-[11.5px] text-[#737373]">Erfindungen (0-Beleg)</span>
              <p className="mt-0.5 text-[22px] font-bold text-[#15803D] tabular-nums">0</p>
            </div>
          </div>

          <div className="overflow-hidden rounded-xl border border-[#E5E5E5]">
            <table className="w-full text-left text-[13px]">
              <thead className="bg-[#FAFAFA] text-[11.5px] font-semibold text-[#616161]">
                <tr>
                  <th className="px-3.5 py-2.5">Test-Besuch</th>
                  <th className="px-3.5 py-2.5 text-right">Genauigkeit</th>
                  <th className="px-3.5 py-2.5 text-right">Flag-Recall</th>
                  <th className="px-3.5 py-2.5 text-right">Fehlalarme</th>
                  <th className="px-3.5 py-2.5 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EFEFEF]">
                {EVAL_BENCHMARK_METRICS.map((row) => (
                  <tr key={row.id} className="bg-white">
                    <td className="px-3.5 py-2.5">
                      <p className="font-medium text-[#1A1A1A]">{row.name}</p>
                      {row.knownFailure && (
                        <p className="mt-0.5 text-[11.5px] text-[#B45309]">
                          Bekannte Grenze: {row.knownFailure}
                        </p>
                      )}
                    </td>
                    <td className="px-3.5 py-2.5 text-right font-medium tabular-nums">
                      {row.fieldAccuracy} %
                    </td>
                    <td className="px-3.5 py-2.5 text-right font-medium tabular-nums">
                      {row.flagRecall} %
                    </td>
                    <td className="px-3.5 py-2.5 text-right tabular-nums">{row.falsePositives}</td>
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
                ))}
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
