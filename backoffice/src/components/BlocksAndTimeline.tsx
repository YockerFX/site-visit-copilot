import { useState } from 'react'
import {
  AtSign,
  ChevronDown,
  ChevronUp,
  Hash,
  Paperclip,
  Plus,
  Smile,
  Check,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import type { ChecklistBlock, TimelineEvent } from '@/types/visit'

interface BlocksAndTimelineProps {
  availableExtraBlocks: ChecklistBlock[]
  timeline: TimelineEvent[]
  onAddExtraBlock: (blockId: string) => void
  onAddComment: (text: string) => void
}

const QUICK_SNIPPETS = [
  '@Uwe Bitte HAK-Foto noch kurz vor Abfahrt nachreichen.',
  'Kunde telefonisch informiert: Garagendach wird erst nach Asbest-Test belegt.',
  'Zählerschrank-Tausch (VDE-AR-N 4100) als Pflichtposition im Angebot vormerken.',
]

export function BlocksAndTimeline({
  availableExtraBlocks,
  timeline,
  onAddExtraBlock,
  onAddComment,
}: BlocksAndTimelineProps) {
  const [blockPickerOpen, setBlockPickerOpen] = useState(false)
  const [commentText, setCommentText] = useState('')
  const [expandedEvents, setExpandedEvents] = useState<Record<string, boolean>>({})

  const remainingExtraBlocks = availableExtraBlocks.filter((b) => !b.active)

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!commentText.trim()) return
    onAddComment(commentText.trim())
    setCommentText('')
  }

  function toggleEventDetail(id: string) {
    setExpandedEvents((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  // Group timeline events by dateGroup while preserving order
  const groupedEvents: Array<{ dateGroup: string; events: TimelineEvent[] }> = []
  for (const ev of timeline) {
    const last = groupedEvents[groupedEvents.length - 1]
    if (last && last.dateGroup === ev.dateGroup) {
      last.events.push(ev)
    } else {
      groupedEvents.push({ dateGroup: ev.dateGroup, events: [ev] })
    }
  }

  return (
    <div className="space-y-7">
      {/* Blöcke section mirroring Shopify Screenshot 1 ("Blöcke" + dashed container + "+ Block") */}
      <section className="space-y-2.5">
        <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1A1A1A]">
          Checklisten-Blöcke
        </h2>

        <div className="rounded-2xl border border-dashed border-[#D8D8D8] bg-white/60 p-4">
          {!blockPickerOpen ? (
            <div className="flex flex-col items-center justify-center gap-2 py-2">
              <button
                type="button"
                onClick={() => setBlockPickerOpen(true)}
                disabled={remainingExtraBlocks.length === 0}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#EBEBEB] px-3.5 py-1.5 text-[13px] font-medium text-[#1A1A1A] transition-colors hover:bg-[#E0E0E0] disabled:opacity-50 cursor-pointer"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>
                  {remainingExtraBlocks.length > 0
                    ? 'Block hinzufügen'
                    : 'Alle verfügbaren Blöcke aktiv'}
                </span>
              </button>
              <span className="text-[12px] text-[#8A8A8A]">
                Dynamische Reonic-Blöcke (z. B. Wallbox, Gerüstbau-Sonderprüfung)
              </span>
            </div>
          ) : (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="text-[12px] font-semibold text-[#4A4A4A]">
                  Zusätzlichen Reonic-Block zu diesem Besuch aktivieren:
                </span>
                <button
                  type="button"
                  onClick={() => setBlockPickerOpen(false)}
                  className="text-[12px] font-medium text-[#616161] hover:text-[#1A1A1A] cursor-pointer"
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
                    className="flex items-start justify-between gap-2 rounded-xl border border-[#E5E5E5] bg-white p-3 text-left transition-colors hover:border-[#1A1A1A] cursor-pointer"
                  >
                    <div>
                      <div className="flex items-center gap-1.5">
                        <span className="rounded bg-[#F3F3F3] px-1.5 py-0.5 text-[10.5px] font-bold text-[#1A1A1A]">
                          {block.shortCode}
                        </span>
                        <span className="text-[13px] font-semibold text-[#1A1A1A]">
                          {block.name}
                        </span>
                      </div>
                      <p className="mt-1 text-[12px] text-[#616161]">{block.description}</p>
                    </div>
                    <Plus className="mt-0.5 h-4 w-4 shrink-0 text-[#4A4A4A]" />
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Chronik section mirroring Shopify Screenshot 1 */}
      <section className="space-y-2.5">
        <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1A1A1A]">
          Chronik
        </h2>

        {/* Comment composer card */}
        <form onSubmit={handleSubmit} className="shopify-card overflow-hidden">
          <div className="flex items-start gap-3 p-4">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#0086BF] text-[13px] font-semibold text-white">
              CT
            </div>
            <textarea
              rows={2}
              value={commentText}
              onChange={(e) => setCommentText(e.target.value)}
              placeholder="Hinterlasse einen Kommentar oder eine Rückfrage für Uwe ..."
              className="w-full resize-none bg-transparent pt-1 text-[13.5px] text-[#1A1A1A] placeholder:text-[#8A8A8A] focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#F0F0F0] bg-[#FAFAFA] px-4 py-2.5">
            <div className="flex items-center gap-1 text-[#616161]">
              <button
                type="button"
                onClick={() => setCommentText(QUICK_SNIPPETS[0])}
                className="flex h-7 w-7 items-center justify-center rounded-lg hover:bg-[#EAEAEA] cursor-pointer"
                title="Textbaustein einfügen"
                aria-label="Textbaustein einfügen"
              >
                <Smile className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setCommentText((prev) => `${prev}${prev ? ' ' : ''}@Uwe `)}
                className="flex h-7 w-7 items-center justify-center rounded-lg hover:bg-[#EAEAEA] cursor-pointer"
                title="Berater erwähnen"
                aria-label="Berater erwähnen"
              >
                <AtSign className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setCommentText((prev) => `${prev}${prev ? ' ' : ''}#Asbest `)}
                className="flex h-7 w-7 items-center justify-center rounded-lg hover:bg-[#EAEAEA] cursor-pointer"
                title="Risiko-Tag einfügen"
                aria-label="Risiko-Tag einfügen"
              >
                <Hash className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setCommentText(QUICK_SNIPPETS[2])}
                className="flex h-7 w-7 items-center justify-center rounded-lg hover:bg-[#EAEAEA] cursor-pointer"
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
                  ? 'bg-[#1A1A1A] text-white hover:bg-[#333333] cursor-pointer'
                  : 'bg-[#E5E5E5] text-[#9A9A9A] cursor-not-allowed',
              )}
            >
              Posten
            </button>
          </div>
        </form>

        <p className="text-right text-[11.5px] text-[#737373]">
          Nur du und andere Mitarbeiter im Backoffice können Kommentare sehen
        </p>

        {/* Vertical Timeline matching Shopify's square-in-square bullets & right timestamps */}
        <div className="relative pl-7 pt-2">
          {/* Vertical rail */}
          <div
            className="absolute bottom-2 left-[11px] top-0 w-px bg-[#E0E0E0]"
            aria-hidden="true"
          />

          <div className="space-y-6">
            {groupedEvents.map((group) => (
              <div key={group.dateGroup} className="space-y-4">
                <div className="text-[12px] font-medium text-[#737373]">
                  {group.dateGroup}
                </div>

                <ul className="space-y-4">
                  {group.events.map((ev) => {
                    const isExpanded = Boolean(expandedEvents[ev.id])
                    return (
                      <li key={ev.id} className="relative flex items-start justify-between gap-4">
                        {/* Shopify square-in-square timeline node */}
                        <span
                          className="absolute -left-[22px] top-[3px] flex h-[14px] w-[14px] items-center justify-center rounded-[4px] border border-[#D4D4D4] bg-white"
                          aria-hidden="true"
                        >
                          <span
                            className={cn(
                              'h-[6px] w-[6px] rounded-[1.5px]',
                              ev.kind === 'flag' && 'bg-[#DC2626]',
                              ev.kind === 'comment' && 'bg-[#0086BF]',
                              ev.kind === 'action' && 'bg-[#15803D]',
                              ev.kind !== 'flag' &&
                                ev.kind !== 'comment' &&
                                ev.kind !== 'action' &&
                                'bg-[#1A1A1A]',
                            )}
                          />
                        </span>

                        <div className="min-w-0 flex-1 space-y-2">
                          <div className="text-[13.5px] leading-relaxed text-[#1A1A1A]">
                            {ev.author && (
                              <span className="mr-1.5 font-semibold text-[#1A1A1A]">
                                {ev.author}:
                              </span>
                            )}
                            <span>{ev.text}</span>
                            {ev.badge && (
                              <span className="ml-2 inline-flex items-center gap-1 rounded-md border border-[#E5E5E5] bg-[#F3F3F3] px-2 py-0.5 font-mono text-[11.5px] font-medium text-[#303030] align-baseline">
                                {ev.kind === 'action' && <Check className="h-3 w-3 text-[#15803D]" />}
                                {ev.badge}
                              </span>
                            )}
                          </div>

                          {ev.detailLabel && ev.detailContent && (
                            <div>
                              <button
                                type="button"
                                onClick={() => toggleEventDetail(ev.id)}
                                className="inline-flex items-center gap-1.5 rounded-full bg-[#EBEBEB] px-3 py-1 text-[12px] font-medium text-[#1A1A1A] transition-colors hover:bg-[#E0E0E0] cursor-pointer"
                              >
                                <span>{ev.detailLabel}</span>
                                {isExpanded ? (
                                  <ChevronUp className="h-3.5 w-3.5" />
                                ) : (
                                  <ChevronDown className="h-3.5 w-3.5" />
                                )}
                              </button>

                              {isExpanded && (
                                <div className="mt-2 rounded-xl border border-[#E5E5E5] bg-white p-3 text-[12.5px] leading-relaxed text-[#303030] whitespace-pre-line">
                                  {ev.detailContent}
                                </div>
                              )}
                            </div>
                          )}
                        </div>

                        <span className="shrink-0 pt-0.5 text-[12px] text-[#737373] tabular-nums">
                          {ev.time}
                        </span>
                      </li>
                    )
                  })}
                </ul>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  )
}
