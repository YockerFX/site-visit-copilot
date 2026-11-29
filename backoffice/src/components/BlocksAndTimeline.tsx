import { useState } from 'react'
import {
  AtSign,
  Check,
  ChevronDown,
  ChevronUp,
  Hash,
  Paperclip,
  Plus,
  Smile,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import type { ChecklistBlock, TeamRole, TimelineEvent } from '@/types/visit'

interface BlocksAndTimelineProps {
  availableExtraBlocks: ChecklistBlock[]
  timeline: TimelineEvent[]
  onAddExtraBlock: (blockId: string) => void
  onAddComment: (text: string, role: 'planner' | 'support') => void
}

const QUICK_SNIPPETS = [
  '@Lisa (CS) Bitte HAK-Upload-Link per SMS an Familie Weber schicken.',
  '@Christoph (Planung) Kunde hat Warmwasserspeicher telefonisch bestätigt — bereit zur technischen Freigabe.',
  'Zählerschrank-Tausch (VDE-AR-N 4100) als Pflichtposition im Angebot vorgemerkt.',
]

const ROLE_META: Record<TeamRole, { label: string; badgeClass: string; dotClass: string }> = {
  field: {
    label: 'Vor-Ort (Uwe)',
    badgeClass: 'bg-[#F4F4F5] text-[#047857]',
    dotClass: 'bg-[#047857]',
  },
  support: {
    label: 'Customer Support',
    badgeClass: 'bg-[#F4F4F5] text-[#3F3F46]',
    dotClass: 'bg-[#3F3F46]',
  },
  planner: {
    label: 'Techn. Planung',
    badgeClass: 'bg-[#F4F4F5] text-[#92400E]',
    dotClass: 'bg-[#D97706]',
  },
  sales: {
    label: 'Angebots-Team',
    badgeClass: 'bg-[#F4F4F5] text-[#075985]',
    dotClass: 'bg-[#0369A1]',
  },
  system: {
    label: 'KI / System',
    badgeClass: 'bg-[#E4E4E7] text-[#3F3F46]',
    dotClass: 'bg-[#1B1D20]',
  },
}

type TimelineFilter = 'all' | 'planner' | 'support' | 'field' | 'system'

export function BlocksAndTimeline({
  availableExtraBlocks,
  timeline,
  onAddExtraBlock,
  onAddComment,
}: BlocksAndTimelineProps) {
  const [blockPickerOpen, setBlockPickerOpen] = useState(false)
  const [commentText, setCommentText] = useState('')
  const [commentRole, setCommentRole] = useState<'planner' | 'support'>('planner')
  const [roleFilter, setRoleFilter] = useState<TimelineFilter>('all')
  const [expandedEvents, setExpandedEvents] = useState<Record<string, boolean>>({})

  const remainingExtraBlocks = availableExtraBlocks.filter((b) => !b.active)

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!commentText.trim()) return
    onAddComment(commentText.trim(), commentRole)
    setCommentText('')
  }

  function toggleEventDetail(id: string) {
    setExpandedEvents((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  const visibleEvents = timeline.filter((ev) =>
    roleFilter === 'all' ? true : ev.role === roleFilter,
  )

  const groupedEvents: Array<{ dateGroup: string; events: TimelineEvent[] }> = []
  for (const ev of visibleEvents) {
    const last = groupedEvents[groupedEvents.length - 1]
    if (last && last.dateGroup === ev.dateGroup) {
      last.events.push(ev)
    } else {
      groupedEvents.push({ dateGroup: ev.dateGroup, events: [ev] })
    }
  }

  return (
    <div className="space-y-7">
      {/* Blöcke section mirroring Shopify Screenshot 1 */}
      <section className="space-y-2.5">
        <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1B1D20]">
          Checklisten-Blöcke
        </h2>

        <div className="rounded-[10px] border border-dashed border-[#D4D4D8] bg-[#FAFAFA] p-4">
          {!blockPickerOpen ? (
            <div className="flex flex-col items-center justify-center gap-2 py-2">
              <button
                type="button"
                onClick={() => setBlockPickerOpen(true)}
                disabled={remainingExtraBlocks.length === 0}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#E4E4E7] px-3.5 py-1.5 text-[13px] font-medium text-[#1B1D20] transition-colors hover:bg-[#A1A1AA] disabled:opacity-50 cursor-pointer"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>
                  {remainingExtraBlocks.length > 0
                    ? 'Block hinzufügen'
                    : 'Alle verfügbaren Blöcke aktiv'}
                </span>
              </button>
              <span className="text-[12px] text-[#6B6B73]">
                Dynamische Reonic-Blöcke (z. B. Wallbox, Gerüstbau-Sonderprüfung)
              </span>
            </div>
          ) : (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="text-[12px] font-semibold text-[#3F3F46]">
                  Zusätzlichen Reonic-Block zu diesem Besuch aktivieren:
                </span>
                <button
                  type="button"
                  onClick={() => setBlockPickerOpen(false)}
                  className="text-[12px] font-medium text-[#6B6B73] hover:text-[#1B1D20] cursor-pointer"
                >
                  Schließen
                </button>
              </div>
              <div className="grid gap-2 sm:grid-cols-2">
                {remainingExtraBlocks.map((block) => (
                  <button
                    key={block.id}
                    type="button"
                    onClick={() => {
                      onAddExtraBlock(block.id)
                      setBlockPickerOpen(false)
                    }}
                    className="flex items-start justify-between gap-2 rounded-[10px] border border-[#E4E4E7] bg-white p-3 text-left transition-colors hover:border-[#1B1D20] cursor-pointer"
                  >
                    <div>
                      <div className="flex items-center gap-1.5">
                        <span className="rounded bg-[#E4E4E7] px-1.5 py-0.5 text-[10.5px] font-semibold text-[#1B1D20]">
                          {block.shortCode}
                        </span>
                        <span className="text-[13px] font-semibold text-[#1B1D20]">
                          {block.name}
                        </span>
                      </div>
                      <p className="mt-1 text-[12px] text-[#6B6B73]">{block.description}</p>
                    </div>
                    <Plus className="mt-0.5 h-4 w-4 shrink-0 text-[#3F3F46]" />
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Chronik / Aktivitäten-Protokoll with Role Tags & Filters */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1B1D20]">
              Chronik & Übergabe-Verlauf
            </h2>
            <p className="text-[12px] text-[#6B6B73]">
              Lückenloses Protokoll: Wer hat wann was geprüft, angefordert oder entschieden
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-1">
            {(
              [
                { id: 'all', label: `Alle (${timeline.length})` },
                { id: 'support', label: 'CS' },
                { id: 'planner', label: 'Planung' },
                { id: 'field', label: 'Vor-Ort' },
                { id: 'system', label: 'KI / System' },
              ] as Array<{ id: TimelineFilter; label: string }>
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setRoleFilter(tab.id)}
                className={cn(
                  'rounded-full px-2.5 py-1 text-[11.5px] font-medium transition-colors cursor-pointer',
                  roleFilter === tab.id
                    ? 'bg-[#1B1D20] text-[#FDFDFB]'
                    : 'bg-white border border-[#E4E4E7] text-[#6B6B73] hover:text-[#1B1D20]',
                )}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {/* Comment composer card */}
        <form onSubmit={handleSubmit} className="shopify-card overflow-hidden">
          <div className="flex items-start gap-3 p-4">
            <div
              className={cn(
                'flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] text-[13px] font-semibold text-[#FDFDFB]',
                commentRole === 'planner' ? 'bg-[#1B1D20]' : 'bg-[#2D1800]',
              )}
            >
              {commentRole === 'planner' ? 'CT' : 'LM'}
            </div>
            <div className="w-full space-y-1.5">
              <div className="flex items-center gap-2 text-[11.5px]">
                <span className="text-[#6B6B73]">Schreiben als:</span>
                <button
                  type="button"
                  onClick={() => setCommentRole('planner')}
                  className={cn(
                    'rounded-full px-2 py-0.5 font-medium cursor-pointer',
                    commentRole === 'planner'
                      ? 'bg-[#F4F4F5] text-[#92400E]'
                      : 'text-[#6B6B73] hover:bg-[#E4E4E7]',
                  )}
                >
                  Christoph (Planung)
                </button>
                <button
                  type="button"
                  onClick={() => setCommentRole('support')}
                  className={cn(
                    'rounded-full px-2 py-0.5 font-medium cursor-pointer',
                    commentRole === 'support'
                      ? 'bg-[#F4F4F5] text-[#3F3F46]'
                      : 'text-[#6B6B73] hover:bg-[#E4E4E7]',
                  )}
                >
                  Lisa (Customer Support)
                </button>
              </div>
              <textarea
                rows={2}
                value={commentText}
                onChange={(e) => setCommentText(e.target.value)}
                placeholder="Übergabe-Notiz, Kunden-Rückmeldung oder Rückfrage an @Uwe / @Planung ..."
                className="w-full resize-none bg-transparent text-[13.5px] text-[#1B1D20] placeholder:text-[#6B6B73]"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#E4E4E7] bg-[#FAFAFA] px-4 py-2.5">
            <div className="flex items-center gap-1 text-[#6B6B73]">
              <button
                type="button"
                onClick={() => setCommentText(QUICK_SNIPPETS[0])}
                className="flex h-7 w-7 items-center justify-center rounded-lg hover:bg-[#E4E4E7] cursor-pointer"
                title="Übergabe-Baustein an CS einfügen"
                aria-label="Übergabe-Baustein einfügen"
              >
                <Smile className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setCommentText((prev) => `${prev}${prev ? ' ' : ''}@Uwe `)}
                className="flex h-7 w-7 items-center justify-center rounded-lg hover:bg-[#E4E4E7] cursor-pointer"
                title="Person erwähnen"
                aria-label="Person erwähnen"
              >
                <AtSign className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setCommentText(QUICK_SNIPPETS[1])}
                className="flex h-7 w-7 items-center justify-center rounded-lg hover:bg-[#E4E4E7] cursor-pointer"
                title="CS-Rückmeldung an Planung einfügen"
                aria-label="CS-Rückmeldung einfügen"
              >
                <Hash className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setCommentText(QUICK_SNIPPETS[2])}
                className="flex h-7 w-7 items-center justify-center rounded-lg hover:bg-[#E4E4E7] cursor-pointer"
                title="Angebots-Hinweis einfügen"
                aria-label="Angebots-Hinweis einfügen"
              >
                <Paperclip className="h-4 w-4" />
              </button>
            </div>

            <button
              type="submit"
              disabled={!commentText.trim()}
              className={cn(
                'rounded-full px-4 py-1.5 text-[13px] font-medium transition-colors',
                commentText.trim()
                  ? 'bg-[#1B1D20] text-[#FDFDFB] hover:bg-[#3F3F46] cursor-pointer'
                  : 'bg-[#E4E4E7] text-[#6B6B73] cursor-not-allowed',
              )}
            >
              Posten
            </button>
          </div>
        </form>

        <p className="text-right text-[11.5px] text-[#6B6B73]">
          Sichtbar für Planung, Customer Support und Außendienst
        </p>

        {/* Vertical Timeline */}
        <div className="relative pl-7 pt-2">
          <div
            className="absolute bottom-2 left-[11px] top-0 w-px bg-[#A1A1AA]"
            aria-hidden="true"
          />

          {groupedEvents.length === 0 ? (
            <p className="py-4 text-[13px] text-[#6B6B73]">
              Keine Einträge für diesen Rollen-Filter vorhanden.
            </p>
          ) : (
            <div className="space-y-6">
              {groupedEvents.map((group) => (
                <div key={group.dateGroup} className="space-y-4">
                  <div className="text-[12px] font-medium text-[#6B6B73]">
                    {group.dateGroup}
                  </div>

                  <ul className="space-y-4">
                    {group.events.map((ev) => {
                      const isExpanded = Boolean(expandedEvents[ev.id])
                      const roleMeta = ROLE_META[ev.role]
                      return (
                        <li key={ev.id} className="relative flex items-start justify-between gap-4">
                          <span
                            className="absolute -left-[22px] top-[3px] flex h-[14px] w-[14px] items-center justify-center rounded-[4px] border border-[#A1A1AA] bg-white"
                            aria-hidden="true"
                          >
                            <span className={cn('h-[6px] w-[6px] rounded-[1.5px]', roleMeta.dotClass)} />
                          </span>

                          <div className="min-w-0 flex-1 space-y-1.5">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span
                                className={cn(
                                  'rounded-full px-2 py-0.5 text-[10.5px] font-semibold',
                                  roleMeta.badgeClass,
                                )}
                              >
                                {roleMeta.label}
                              </span>
                              {ev.author && (
                                <span className="text-[12.5px] font-semibold text-[#1B1D20]">
                                  {ev.author}
                                </span>
                              )}
                              {ev.badge && (
                                <span className="inline-flex items-center gap-1 rounded-md border border-[#E4E4E7] bg-[#E4E4E7] px-2 py-0.5 font-mono text-[11px] font-medium text-[#3F3F46]">
                                  {ev.kind === 'action' && <Check className="h-3 w-3 text-[#047857]" />}
                                  {ev.badge}
                                </span>
                              )}
                            </div>

                            <p className="text-[13.5px] leading-relaxed text-[#1B1D20]">
                              {ev.text}
                            </p>

                            {ev.detailLabel && ev.detailContent && (
                              <div>
                                <button
                                  type="button"
                                  onClick={() => toggleEventDetail(ev.id)}
                                  className="inline-flex items-center gap-1.5 rounded-full bg-[#E4E4E7] px-3 py-1 text-[12px] font-medium text-[#1B1D20] transition-colors hover:bg-[#A1A1AA] cursor-pointer"
                                >
                                  <span>{ev.detailLabel}</span>
                                  {isExpanded ? (
                                    <ChevronUp className="h-3.5 w-3.5" />
                                  ) : (
                                    <ChevronDown className="h-3.5 w-3.5" />
                                  )}
                                </button>

                                {isExpanded && (
                                  <div className="mt-2 rounded-[10px] border border-[#E4E4E7] bg-white p-3 text-[12.5px] leading-relaxed text-[#3F3F46] whitespace-pre-line">
                                    {ev.detailContent}
                                  </div>
                                )}
                              </div>
                            )}
                          </div>

                          <span className="shrink-0 pt-0.5 text-[12px] text-[#6B6B73] tabular-nums">
                            {ev.time}
                          </span>
                        </li>
                      )
                    })}
                  </ul>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>
    </div>
  )
}
