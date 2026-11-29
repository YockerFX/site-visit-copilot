import {
  AlertCircle,
  ArrowRight,
  Check,
  CheckCircle2,
  Circle,
  ClipboardCheck,
  Headphones,
  Layers,
  ShieldCheck,
  UserCheck,
  Wrench,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { TEAM_OWNERS } from '@/data/demoVisits'
import type {
  HandoffTask,
  TeamRole,
  VisitRecord,
  WorkflowStageId,
  WorkspaceRoleView,
} from '@/types/visit'

interface WorkflowHandoffBarProps {
  visit: VisitRecord
  roleView: WorkspaceRoleView
  onChangeRoleView: (view: WorkspaceRoleView) => void
  onChangeOwner: (ownerId: string) => void
  onChangeWorkflowStage: (stage: WorkflowStageId) => void
  onToggleTask: (taskId: string) => void
  onJumpToItem: (itemId: string) => void
}

const STAGES: Array<{ id: WorkflowStageId; label: string; sub: string }> = [
  { id: 'onsite_capture', label: '1. Vor-Ort', sub: 'Uwe (App)' },
  { id: 'ai_check', label: '2. KI-Check', sub: 'Belege & Risiken' },
  { id: 'cs_clarification', label: '3. Klärung / CS', sub: 'Bei Ausnahmen' },
  { id: 'planner_review', label: '4. Techn. Planung', sub: 'Freigabe' },
  { id: 'offer_ready', label: '5. Angebot', sub: 'Reonic Übergabe' },
]

const ROLE_BADGE: Record<Exclude<TeamRole, 'system'>, { label: string; className: string }> = {
  field: { label: 'Vor-Ort', className: 'bg-[#F4F4F5] text-[#047857]' },
  support: { label: 'Customer Support', className: 'bg-[#F4F4F5] text-[#3F3F46]' },
  planner: { label: 'Techn. Planung', className: 'bg-[#F4F4F5] text-[#92400E]' },
  sales: { label: 'Angebots-Team', className: 'bg-[#F4F4F5] text-[#075985]' },
}

export function WorkflowHandoffBar({
  visit,
  roleView,
  onChangeRoleView,
  onChangeOwner,
  onChangeWorkflowStage,
  onToggleTask,
  onJumpToItem,
}: WorkflowHandoffBarProps) {
  const currentStageIndex = STAGES.findIndex((s) => s.id === visit.workflowStage)
  const currentOwner =
    TEAM_OWNERS.find((o) => o.id === visit.currentOwnerId) ?? TEAM_OWNERS[0]
  const doneTasks = visit.handoffTasks.filter((t) => t.done).length
  const openTasks = visit.handoffTasks.length - doneTasks

  return (
    <section className="space-y-3.5">
      {/* Main Status, Completeness Gate & Workflow Stepper Card */}
      <div className="shopify-card overflow-hidden">
        {/* Top Banner: Completeness Gate (Standard Complete vs Praxis-Exception) + Owner Handoff */}
        <div
          className={cn(
            'flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3',
            visit.submissionCompleteness === 'exception'
              ? 'border-[#F4F4F5] bg-[#F4F4F5]'
              : 'border-[#F4F4F5] bg-[#F4F4F5]',
          )}
        >
          <div className="flex items-start gap-2.5 min-w-0">
            {visit.submissionCompleteness === 'exception' ? (
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#92400E]" />
            ) : (
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#047857]" />
            )}
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={cn(
                    'text-[12.5px] font-semibold',
                    visit.submissionCompleteness === 'exception'
                      ? 'text-[#92400E]'
                      : 'text-[#047857]',
                  )}
                >
                  {visit.submissionCompleteness === 'exception'
                    ? 'Praxis-Ausnahme: Unvollständig eingereicht (normalerweise in App gesperrt)'
                    : 'Standard-Eingang: 100 % vollständig aus der Vor-Ort-App abgeschlossen'}
                </span>
              </div>
              {visit.exceptionReason && (
                <p className="mt-0.5 text-[12px] leading-snug text-[#92400E]">
                  <span className="font-medium">Ausnahmegrund (Uwe):</span> {visit.exceptionReason}
                </p>
              )}
            </div>
          </div>

          {/* Interactive Current Owner Dropdown */}
          <div className="flex items-center gap-2 shrink-0">
            <span className="text-[11.5px] font-medium text-[#6B6B73]">Ball liegt bei:</span>
            <div className="relative">
              <select
                value={currentOwner.id}
                onChange={(e) => onChangeOwner(e.target.value)}
                aria-label="Aktuell zuständige Person wählen"
                className="h-8 rounded-full border border-[#A1A1AA] bg-white pl-3 pr-7 text-[12.5px] font-semibold text-[#1B1D20] focus:border-[#1B1D20] cursor-pointer"
              >
                {TEAM_OWNERS.map((owner) => (
                  <option key={owner.id} value={owner.id}>
                    {owner.roleLabel}: {owner.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {/* 5-Step Operational Workflow Stepper */}
        <div className="border-b border-[#E4E4E7] px-4 py-3.5">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
            {STAGES.map((stage, idx) => {
              const isSkipped =
                stage.id === 'cs_clarification' &&
                visit.submissionCompleteness === 'complete' &&
                currentStageIndex > idx
              const isDone = idx < currentStageIndex && !isSkipped
              const isCurrent = idx === currentStageIndex

              return (
                <button
                  key={stage.id}
                  type="button"
                  onClick={() => onChangeWorkflowStage(stage.id)}
                  className={cn(
                    'flex items-center gap-2 rounded-[10px] border px-3 py-2 text-left transition-colors cursor-pointer',
                    isCurrent && 'border-[#1B1D20] bg-[#1B1D20] text-[#FDFDFB]',
                    isDone && 'border-[#F4F4F5] bg-[#F4F4F5] text-[#1B1D20] hover:border-[#6EE7B7]',
                    isSkipped && 'border-[#E4E4E7] bg-[#FAFAFA] text-[#6B6B73]',
                    !isCurrent &&
                      !isDone &&
                      !isSkipped &&
                      'border-[#E4E4E7] bg-white text-[#6B6B73] hover:border-[#1B1D20]/50',
                  )}
                >
                  <span
                    className={cn(
                      'flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold',
                      isCurrent && 'bg-white text-[#1B1D20]',
                      isDone && 'bg-[#10B981] text-[#FDFDFB]',
                      isSkipped && 'bg-[#E4E4E7] text-[#6B6B73]',
                      !isCurrent && !isDone && !isSkipped && 'bg-[#E4E4E7] text-[#6B6B73]',
                    )}
                  >
                    {isDone ? <Check className="h-3 w-3" /> : idx + 1}
                  </span>
                  <div className="min-w-0">
                    <p
                      className={cn(
                        'truncate text-[12px] font-semibold leading-tight',
                        isCurrent ? 'text-[#FDFDFB]' : isSkipped ? 'text-[#6B6B73]' : 'text-[#1B1D20]',
                      )}
                    >
                      {stage.label.replace(/^\d+\.\s*/, '')}
                    </p>
                    <p
                      className={cn(
                        'truncate text-[10.5px] leading-tight',
                        isCurrent ? 'text-[#FDFDFB]/80' : 'text-[#6B6B73]',
                      )}
                    >
                      {isSkipped ? 'Übersprungen' : stage.sub}
                    </p>
                  </div>
                </button>
              )
            })}
          </div>

          {/* Current State + Next Action Summary */}
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-[10px] bg-[#FAFAFA] border border-[#E4E4E7] px-3.5 py-2.5 text-[12.5px]">
            <div className="flex items-start gap-2 min-w-0">
              <ArrowRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#1B1D20]" />
              <p className="text-[#3F3F46]">
                <span className="font-semibold text-[#1B1D20]">Nächster Schritt:</span>{' '}
                {visit.nextActionSummary}
              </p>
            </div>
            <span className="shrink-0 text-[11.5px] text-[#6B6B73] tabular-nums">
              Letzte Aktivität: {visit.lastActivityLabel}
            </span>
          </div>
        </div>

        {/* Operational Handoff Tasks: Who did what, and what is still open */}
        <div className="px-4 py-3">
          <div className="mb-2 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <UserCheck className="h-4 w-4 text-[#3F3F46]" />
              <span className="text-[12.5px] font-semibold text-[#1B1D20]">
                Bearbeitungsstand & Übergabe-Aufgaben
              </span>
              <span className="rounded-full bg-[#E4E4E7] px-2 py-0.5 text-[11px] font-semibold text-[#3F3F46] tabular-nums">
                {doneTasks}/{visit.handoffTasks.length} erledigt
              </span>
            </div>
            {openTasks > 0 ? (
              <span className="text-[11.5px] font-medium text-[#92400E]">
                {openTasks} Aufgabe{openTasks === 1 ? '' : 'n'} offen
              </span>
            ) : (
              <span className="text-[11.5px] font-medium text-[#047857]">
                Alle Schritte erledigt
              </span>
            )}
          </div>

          <ul className="divide-y divide-[#E4E4E7]">
            {visit.handoffTasks.map((task: HandoffTask) => {
              const roleBadge = ROLE_BADGE[task.ownerRole]
              return (
                <li
                  key={task.id}
                  className="flex flex-col gap-1.5 py-2 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="flex items-start gap-2.5 min-w-0">
                    <button
                      type="button"
                      onClick={() => onToggleTask(task.id)}
                      className="mt-0.5 shrink-0 text-[#3F3F46] hover:text-[#1B1D20] cursor-pointer"
                      aria-label={task.done ? 'Aufgabe wieder öffnen' : 'Aufgabe abhaken'}
                    >
                      {task.done ? (
                        <CheckCircle2 className="h-4 w-4 text-[#047857]" />
                      ) : (
                        <Circle className="h-4 w-4 text-[#A1A1AA]" />
                      )}
                    </button>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span
                          className={cn(
                            'text-[13px] font-medium',
                            task.done ? 'line-through text-[#6B6B73]' : 'text-[#1B1D20]',
                          )}
                        >
                          {task.title}
                        </span>
                        <span
                          className={cn(
                            'rounded-full px-2 py-0.5 text-[10.5px] font-semibold',
                            roleBadge.className,
                          )}
                        >
                          {roleBadge.label}
                        </span>
                        {task.blockingOffer && !task.done && (
                          <span className="rounded-full bg-[#F4F4F5] px-2 py-0.5 text-[10.5px] font-semibold text-[#C2371F]">
                            Blockiert Angebot
                          </span>
                        )}
                      </div>
                      <p className="text-[12px] text-[#6B6B73]">{task.description}</p>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-2 pl-6 sm:pl-0">
                    {task.done && task.completedBy ? (
                      <span className="text-[11.5px] text-[#047857] tabular-nums">
                        ✓ {task.completedBy} · {task.completedAt}
                      </span>
                    ) : task.linkedItemId ? (
                      <button
                        type="button"
                        onClick={() => onJumpToItem(task.linkedItemId!)}
                        className="rounded-full border border-[#E4E4E7] bg-white px-2.5 py-0.5 text-[11.5px] font-medium text-[#1B1D20] hover:bg-[#F4F4F5] cursor-pointer"
                      >
                        Zum Feld →
                      </button>
                    ) : (
                      <span className="text-[11.5px] text-[#6B6B73]">Offen</span>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
        </div>
      </div>

      {/* Role Workspace Switcher: Overview vs Planner (Technical) vs Customer Support */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div
          className="inline-flex items-center rounded-full border border-[#E4E4E7] bg-white p-1"
          role="tablist"
          aria-label="Arbeitsmodus nach Rolle"
        >
          {(
            [
              { id: 'overview', label: 'Gesamtansicht', icon: Layers },
              { id: 'planner', label: 'Planer (Technik)', icon: Wrench },
              { id: 'support', label: 'Customer Support', icon: Headphones },
            ] as Array<{ id: WorkspaceRoleView; label: string; icon: typeof Layers }>
          ).map((tab) => {
            const Icon = tab.icon
            const active = roleView === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => onChangeRoleView(tab.id)}
                className={cn(
                  'inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-[12.5px] font-medium transition-colors cursor-pointer',
                  active
                    ? 'bg-[#1B1D20] text-[#FDFDFB]'
                    : 'text-[#6B6B73] hover:text-[#1B1D20]',
                )}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{tab.label}</span>
              </button>
            )
          })}
        </div>

        <span className="hidden sm:inline-flex items-center gap-1.5 text-[12px] text-[#6B6B73]">
          <ClipboardCheck className="h-3.5 w-3.5" />
          {roleView === 'support'
            ? 'Fokus: Kundenrückfragen, Upload-Links & Kontakt-Protokoll'
            : roleView === 'planner'
              ? 'Fokus: Technische Risiken, Belege & Reonic-Checkliste'
              : 'Vollständige Akte für Planung & Support'}
        </span>
      </div>
    </section>
  )
}
