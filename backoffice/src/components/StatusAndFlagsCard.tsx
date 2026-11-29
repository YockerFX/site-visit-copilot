import { useState, useRef, useEffect } from 'react'
import { PlannerOnly } from '@/components/PlannerOnly'
import {
  Camera,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Circle,
  Loader2,
  Send,
  X,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { isHakMissingFlag, isHotWaterConflictFlag } from '@/lib/checklistYAdapter'
import { AuthedImg } from '@/components/AuthedImg'
import { DEMO_IDS } from '@/data/demoIds'
import { TEAM_OWNERS } from '@/data/demoVisits'
import type {
  EvidenceItem,
  VisitFlag,
  VisitRecord,
  VisitReviewStatus,
  WorkflowStageId,
} from '@/types/visit'

interface StatusAndFlagsCardProps {
  visit: VisitRecord
  hasHakPhoto: boolean
  isRerunning: boolean
  onChangeReviewStatus: (status: VisitReviewStatus) => void
  onChangeOwner: (ownerId: string) => void
  onChangeWorkflowStage: (stage: WorkflowStageId) => void
  onResolveHotWaterWithPhoto: () => void
  onSimulateHakPhoto: () => void
  onRequestRetake: (flag: VisitFlag) => void
  onPatchFlagStatus: (
    flagId: string,
    status: 'confirmed' | 'dismissed' | 'resolved',
    note?: string,
  ) => void
  onInspectEvidence: (evidence: EvidenceItem, title: string, secondary?: EvidenceItem) => void
  onJumpToItem: (itemId: string) => void
}

const STAGES: Array<{ id: WorkflowStageId; label: string }> = [
  { id: 'onsite_capture', label: 'On site' },
  { id: 'ai_check', label: 'AI check' },
  { id: 'cs_clarification', label: 'Clarification' },
  { id: 'planner_review', label: 'Planning' },
  { id: 'offer_ready', label: 'Offer' },
]

export function StatusAndFlagsCard({
  visit,
  hasHakPhoto,
  isRerunning,
  onChangeReviewStatus,
  onChangeOwner,
  onChangeWorkflowStage,
  onResolveHotWaterWithPhoto,
  onSimulateHakPhoto,
  onRequestRetake,
  onPatchFlagStatus,
  onInspectEvidence,
  onJumpToItem,
}: StatusAndFlagsCardProps) {
  const [ctaMenuOpen, setCtaMenuOpen] = useState(false)
  const [showSecondaryFlags, setShowSecondaryFlags] = useState(false)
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

  const currentStageIdx = STAGES.findIndex((s) => s.id === visit.workflowStage)
  const primaryFlags = visit.flags.filter((f) => !f.resolved && f.level !== 'info')
  const secondaryFlags = visit.flags.filter((f) => f.resolved || f.level === 'info')
  const isApproved = visit.reviewStatus === 'approved'

  return (
    <section className="space-y-4">
      {/* Ultra-calm 1-row workflow progress + owner bar */}
      <div className="shopify-card px-5 py-4 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Minimal 5-step stepper */}
          <nav className="flex flex-wrap items-center gap-1.5" aria-label="Workflow stage">
            {STAGES.map((stage, idx) => {
              const isSkipped =
                stage.id === 'cs_clarification' &&
                visit.submissionCompleteness === 'complete' &&
                currentStageIdx > idx
              const isDone = idx < currentStageIdx && !isSkipped
              const isCurrent = idx === currentStageIdx

              return (
                <div key={stage.id} className="inline-flex items-center gap-1.5">
                  <PlannerOnly>
                  <button
                    type="button"
                    onClick={() => onChangeWorkflowStage(stage.id)}
                    className={cn(
                      'inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[12px] transition-colors cursor-pointer',
                      isCurrent && 'bg-[#EEF5FF] font-semibold text-[#1C71EF]',
                      isDone && 'font-medium text-[#1B1D20] hover:bg-[#F7F5EF]',
                      isSkipped && 'text-[#A1A1AA] line-through',
                      !isCurrent && !isDone && !isSkipped && 'text-[#8A8A8A] hover:bg-[#F7F5EF]',
                    )}
                  >
                    <span
                      className={cn(
                        'h-1.5 w-1.5 rounded-full',
                        isCurrent && 'bg-[#1C71EF]',
                        isDone && 'bg-[#10B981]',
                        !isCurrent && !isDone && 'bg-[#D4D4D8]',
                      )}
                    />
                    <span>{stage.label}</span>
                  </button>
                  </PlannerOnly>
                  {idx < STAGES.length - 1 && (
                    <ChevronRight className="h-3 w-3 text-[#D4D1C9]" aria-hidden="true" />
                  )}
                </div>
              )
            })}
          </nav>

          {/* Quiet owner selector */}
          <div className="flex items-center gap-2 text-[12.5px]">
            <span className="text-[#71717A]">Owner:</span>
            <PlannerOnly>
            <select
              value={visit.currentOwnerId}
              onChange={(e) => onChangeOwner(e.target.value)}
              aria-label="Responsible person"
              className="rounded-full border border-[#E6E3DC] bg-[#FBFAF7] px-3 py-1 text-[12.5px] font-medium text-[#1B1D20] focus:border-[#1C71EF] focus:outline-none cursor-pointer"
            >
              {TEAM_OWNERS.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name} ({o.roleLabel})
                </option>
              ))}
            </select>
            </PlannerOnly>
          </div>
        </div>

        {/* Single calm line explaining current status / exception */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#F0EDE6] pt-3 text-[13px] text-[#52525B]">
          <p className="min-w-0">
            {visit.submissionCompleteness === 'exception' && visit.exceptionReason ? (
              <>
                <span className="font-medium text-[#92400E]">Field exception:</span>{' '}
                {visit.exceptionReason}
              </>
            ) : (
              visit.nextActionSummary
            )}
          </p>
          {isRerunning && (
            <span className="inline-flex items-center gap-1.5 text-[12px] font-medium text-[#1C71EF]">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Updating evidence…
            </span>
          )}
        </div>
      </div>

      {/* Shopify-style action row: calm heading left, single Reonic primary pill right */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
        <div className="flex items-center gap-2.5">
          <span
            className={cn(
              'h-2.5 w-2.5 rounded-full',
              isApproved
                ? 'bg-[#10B981]'
                : primaryFlags.length > 0
                  ? 'bg-[#F59E0B]'
                  : 'bg-[#1C71EF]',
            )}
          />
          <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1B1D20]">
            {isApproved
              ? 'Reviewed & approved'
              : primaryFlags.length > 0
                ? `${primaryFlags.length} open points before offer`
                : 'All clear — ready for approval'}
          </h2>
        </div>

        <PlannerOnly>
<div className="relative flex items-center" ref={ctaRef}>
          <button
            type="button"
            onClick={() => onChangeReviewStatus(isApproved ? 'needs_review' : 'approved')}
            className="shopify-primary-pill rounded-r-none pr-3"
          >
            {isApproved ? (
              <>
                <Check className="h-3.5 w-3.5" />
                <span>Approved</span>
              </>
            ) : (
              <span>Mark as "reviewed"</span>
            )}
          </button>
          <button
            type="button"
            onClick={() => setCtaMenuOpen((p) => !p)}
            className="shopify-primary-pill rounded-l-none border-l border-white/20 pl-2.5 pr-3"
            aria-label="More status options"
          >
            <ChevronDown className="h-3.5 w-3.5" />
          </button>

          {ctaMenuOpen && (
            <div className="absolute right-0 top-full z-20 mt-2 w-56 rounded-2xl border border-[#E6E3DC] bg-white p-1.5 shadow-lg shadow-black/8">
              <button
                type="button"
                onClick={() => {
                  onChangeReviewStatus('approved')
                  setCtaMenuOpen(false)
                }}
                className="flex w-full items-center gap-2 rounded-xl px-2.5 py-2 text-left text-[13px] text-[#1B1D20] hover:bg-[#F7F5EF] cursor-pointer"
              >
                <CheckCircle2 className="h-4 w-4 text-[#10B981]" />
                <span>Approve for offer</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  onChangeReviewStatus('in_clarification')
                  setCtaMenuOpen(false)
                }}
                className="flex w-full items-center gap-2 rounded-xl px-2.5 py-2 text-left text-[13px] text-[#1B1D20] hover:bg-[#F7F5EF] cursor-pointer"
              >
                <Circle className="h-3.5 w-3.5 text-[#1C71EF]" />
                <span>Hand over to customer support</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  onChangeReviewStatus('needs_review')
                  setCtaMenuOpen(false)
                }}
                className="flex w-full items-center gap-2 rounded-xl px-2.5 py-2 text-left text-[13px] text-[#52525B] hover:bg-[#F7F5EF] cursor-pointer"
              >
                <Circle className="h-3.5 w-3.5 text-[#A1A1AA]" />
                <span>Reopen</span>
              </button>
            </div>
          )}
        </div>
        </PlannerOnly>
      </div>

      {/* Calm, airy list of open items (1 thumbnail, 1 title, 1 line, contract actions) */}
      <div className="shopify-card overflow-hidden">
        {primaryFlags.length === 0 ? (
          <div className="flex items-center gap-3 px-5 py-5 text-[13.5px] text-[#52525B]">
            <CheckCircle2 className="h-5 w-5 shrink-0 text-[#10B981]" />
            <span>
              No open blockers. All required answers are backed by photos or the conversation.
            </span>
          </div>
        ) : (
          <ul className="divide-y divide-[#F0EDE6]">
            {primaryFlags.map((flag) => {
              const photoEv = flag.evidence.find((e) => e.type === 'photo')
              const transcriptEv = flag.evidence.find((e) => e.type === 'transcript')

              return (
                <li
                  key={flag.id}
                  className="flex flex-col gap-3 px-5 py-4 transition-colors hover:bg-[#FDFCF9] sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="flex items-center gap-3.5 min-w-0">
                    {photoEv?.url ? (
                      <button
                        type="button"
                        onClick={() => onInspectEvidence(photoEv, flag.title, transcriptEv)}
                        className="group h-12 w-12 shrink-0 overflow-hidden rounded-[14px] bg-[#F7F5EF] ring-1 ring-black/6 cursor-pointer"
                        title="Open evidence photo"
                      >
                        <AuthedImg
                          src={photoEv.url}
                          alt={flag.title}
                          className="h-full w-full object-cover transition-transform duration-200 group-hover:scale-105"
                        />
                      </button>
                    ) : (
                      <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-[14px] border border-dashed border-[#D5D1C8] bg-[#FBFAF7] text-[#71717A]">
                        <Camera className="h-4 w-4" />
                      </div>
                    )}

                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={cn(
                            'h-2 w-2 shrink-0 rounded-full',
                            flag.level === 'high' ? 'bg-[#E11D48]' : 'bg-[#F59E0B]',
                          )}
                        />
                        <button
                          type="button"
                          onClick={() => flag.itemId && onJumpToItem(flag.itemId)}
                          className="truncate text-left text-[14px] font-medium text-[#1B1D20] hover:text-[#1C71EF] cursor-pointer"
                        >
                          {flag.title}
                        </button>
                      </div>
                      <p className="mt-0.5 text-[12.5px] text-[#71717A]">
                        {flag.recommendedAction}
                      </p>
                    </div>
                  </div>

                  {/* Contract-compliant disposition actions */}
                  <PlannerOnly>
<div className="flex shrink-0 items-center gap-1.5 pl-15 sm:pl-0">
                    {isHotWaterConflictFlag(flag) || flag.id === DEMO_IDS.flagHotWater ? (
                      <button
                        type="button"
                        onClick={onResolveHotWaterWithPhoto}
                        className="shopify-pill-btn text-[12px] font-medium text-[#1C71EF] border-[#BFDBFE] bg-[#EEF5FF]/60 hover:bg-[#EEF5FF]"
                      >
                        <Check className="h-3.5 w-3.5" />
                        <span>Accept photo</span>
                      </button>
                    ) : (isHakMissingFlag(flag) || flag.id === DEMO_IDS.flagHakMissing) && !hasHakPhoto ? (
                      <button
                        type="button"
                        onClick={onSimulateHakPhoto}
                        className="shopify-pill-btn text-[12px] font-medium text-[#1C71EF] border-[#BFDBFE] bg-[#EEF5FF]/60 hover:bg-[#EEF5FF]"
                      >
                        <Camera className="h-3.5 w-3.5" />
                        <span>Demo: HAK photo</span>
                      </button>
                    ) : flag.kind === 'quality' ? (
                      <button
                        type="button"
                        onClick={() => onRequestRetake(flag)}
                        className="shopify-pill-btn text-[12px]"
                      >
                        <Send className="h-3 w-3 text-[#71717A]" />
                        <span>Request again</span>
                      </button>
                    ) : (
                      <>
                        <button
                          type="button"
                          onClick={() =>
                            onPatchFlagStatus(
                              flag.id,
                              'confirmed',
                              `Confirmed by planning (${flag.title}).`,
                            )
                          }
                          className="shopify-pill-btn text-[12px] font-medium text-[#1C71EF] border-[#BFDBFE] bg-[#EEF5FF]/60 hover:bg-[#EEF5FF]"
                          title="Confirm finding & update ClickHouse Bayesian flywheel"
                        >
                          <Check className="h-3.5 w-3.5" />
                          <span>Confirm</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => onPatchFlagStatus(flag.id, 'dismissed')}
                          className="flex h-8 w-8 items-center justify-center rounded-full border border-[#E6E3DC] bg-white text-[#71717A] hover:bg-[#F7F5EF] hover:text-[#1B1D20] cursor-pointer"
                          title="Dismiss flag"
                          aria-label="Dismiss"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </>
                    )}
                  </div>
                  </PlannerOnly>
                </li>
              )
            })}
          </ul>
        )}

        {/* Quiet disclosure for resolved / info items */}
        {secondaryFlags.length > 0 && (
          <div className="border-t border-[#F0EDE6] bg-[#FBFAF7] px-5 py-2.5">
            <button
              type="button"
              onClick={() => setShowSecondaryFlags((p) => !p)}
              className="inline-flex items-center gap-1.5 text-[12px] font-medium text-[#71717A] hover:text-[#1B1D20] cursor-pointer"
            >
              <span>
                {showSecondaryFlags
                  ? 'Hide other flags'
                  : `Show ${secondaryFlags.length} other / resolved flags`}
              </span>
              <ChevronDown
                className={cn(
                  'h-3.5 w-3.5 transition-transform',
                  showSecondaryFlags && 'rotate-180',
                )}
              />
            </button>

            {showSecondaryFlags && (
              <ul className="mt-2.5 space-y-2 border-t border-[#ECE9E1] pt-2.5">
                {secondaryFlags.map((flag) => (
                  <li
                    key={flag.id}
                    className="flex items-center justify-between gap-2 text-[12.5px] text-[#52525B]"
                  >
                    <span className={cn(flag.resolved && 'line-through text-[#A1A1AA]')}>
                      {flag.title} — {flag.recommendedAction}
                      {flag.flagStatus && flag.flagStatus !== 'open' && (
                        <span className="ml-1.5 rounded-full bg-[#ECE9E1] px-1.5 py-0.5 text-[10px] font-medium uppercase text-[#52525B] no-underline">
                          {flag.flagStatus}
                        </span>
                      )}
                    </span>
                    <PlannerOnly>
                    <button
                      type="button"
                      onClick={() =>
                        onPatchFlagStatus(flag.id, flag.resolved ? 'resolved' : 'confirmed')
                      }
                      className="shrink-0 text-[12px] font-medium text-[#1C71EF] hover:underline cursor-pointer"
                    >
                      {flag.resolved ? 'Done' : 'Confirm'}
                    </button>
                    </PlannerOnly>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </section>
  )
}
