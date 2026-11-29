import { useState } from 'react'
import {
  AtSign,
  ChevronDown,
  ChevronUp,
  Hash,
  Paperclip,
  Plus,
  Smile,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import type { ChecklistBlock, TimelineEvent } from '@/types/visit'

interface BlocksAndTimelineProps {
  availableExtraBlocks: ChecklistBlock[]
  timeline: TimelineEvent[]
  onAddExtraBlock: (blockId: string) => void
  onAddComment: (text: string, role: 'planner' | 'support') => void
}

export function BlocksAndTimeline({
  availableExtraBlocks,
  timeline,
  onAddExtraBlock,
  onAddComment,
}: BlocksAndTimelineProps) {
  const [blockPickerOpen, setBlockPickerOpen] = useState(false)
  const [commentText, setCommentText] = useState('')
  const [showAllEvents, setShowAllEvents] = useState(false)
  const [expandedEvents, setExpandedEvents] = useState<Record<string, boolean>>({})

  const remainingExtraBlocks = availableExtraBlocks.filter((b) => !b.active)
  const visibleEvents = showAllEvents ? timeline : timeline.slice(0, 4)

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!commentText.trim()) return
    onAddComment(commentText.trim(), 'planner')
    setCommentText('')
  }

  return (
    <div className="space-y-8">
      {/* Blöcke section mirroring Shopify Screenshot 1 */}
      <section className="space-y-2.5">
        <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1B1D20]">
          Blöcke
        </h2>

        <div className="rounded-[24px] border border-dashed border-[#D5D1C8] bg-[#FBFAF7] p-4">
          {!blockPickerOpen ? (
            <div className="flex justify-center py-2">
              <button
                type="button"
                onClick={() => setBlockPickerOpen(true)}
                disabled={remainingExtraBlocks.length === 0}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#ECE9E1] px-4 py-1.5 text-[13px] font-medium text-[#1B1D20] transition-colors hover:bg-[#E2DED4] disabled:opacity-50 cursor-pointer"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>{remainingExtraBlocks.length > 0 ? 'Block' : 'Alle Blöcke aktiv'}</span>
              </button>
            </div>
          ) : (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between text-[12px] text-[#52525B]">
                <span className="font-medium">Reonic-Block hinzufügen</span>
                <button
                  type="button"
                  onClick={() => setBlockPickerOpen(false)}
                  className="hover:text-[#1B1D20] cursor-pointer"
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
                    className="flex items-center justify-between gap-2 rounded-2xl border border-[#E6E3DC] bg-white px-3.5 py-2.5 text-left hover:border-[#1C71EF] cursor-pointer"
                  >
                    <div>
                      <p className="text-[13px] font-medium text-[#1B1D20]">{block.name}</p>
                      <p className="text-[12px] text-[#71717A]">{block.description}</p>
                    </div>
                    <Plus className="h-4 w-4 shrink-0 text-[#71717A]" />
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Calm Shopify Chronik */}
      <section className="space-y-2.5">
        <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1B1D20]">
          Chronik
        </h2>

        <form onSubmit={handleSubmit} className="shopify-card overflow-hidden">
          <div className="flex items-start gap-3 p-4">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#1C71EF] text-[13px] font-semibold text-white">
              CT
            </div>
            <textarea
              rows={2}
              value={commentText}
              onChange={(e) => setCommentText(e.target.value)}
              placeholder="Hinterlasse einen Kommentar ..."
              className="w-full resize-none bg-transparent pt-1 text-[13.5px] text-[#1B1D20] placeholder:text-[#A1A1AA] focus:outline-none"
            />
          </div>

          <div className="flex items-center justify-between border-t border-[#F0EDE6] bg-[#FBFAF7] px-4 py-2.5">
            <div className="flex items-center gap-1 text-[#71717A]">
              <button
                type="button"
                onClick={() =>
                  setCommentText('@Lisa Bitte HAK-Upload-Link an den Kunden senden.')
                }
                className="flex h-7 w-7 items-center justify-center rounded-lg hover:bg-[#ECE9E1] cursor-pointer"
                aria-label="Vorlage einfügen"
              >
                <Smile className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setCommentText((p) => `${p}${p ? ' ' : ''}@Uwe `)}
                className="flex h-7 w-7 items-center justify-center rounded-lg hover:bg-[#ECE9E1] cursor-pointer"
                aria-label="Person erwähnen"
              >
                <AtSign className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setCommentText((p) => `${p}${p ? ' ' : ''}#Planung `)}
                className="flex h-7 w-7 items-center justify-center rounded-lg hover:bg-[#ECE9E1] cursor-pointer"
                aria-label="Tag einfügen"
              >
                <Hash className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() =>
                  setCommentText('Zählerschrank-Tausch im Angebot vorgemerkt.')
                }
                className="flex h-7 w-7 items-center justify-center rounded-lg hover:bg-[#ECE9E1] cursor-pointer"
                aria-label="Hinweis einfügen"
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
                  ? 'bg-[#1C71EF] text-white hover:bg-[#155FD0] cursor-pointer'
                  : 'bg-[#ECE9E1] text-[#A1A1AA] cursor-not-allowed',
              )}
            >
              Posten
            </button>
          </div>
        </form>

        <p className="text-right text-[11.5px] text-[#8A8A8A]">
          Nur du und andere Mitarbeiter können Kommentare sehen
        </p>

        {/* Quiet vertical timeline matching Shopify Screenshot 1 */}
        <div className="relative pl-7 pt-2">
          <div
            className="absolute bottom-2 left-[11px] top-0 w-px bg-[#E2DED4]"
            aria-hidden="true"
          />

          <div className="mb-3 text-[12px] text-[#8A8A8A]">Heute</div>

          <ul className="space-y-4">
            {visibleEvents.map((ev) => {
              const isExpanded = Boolean(expandedEvents[ev.id])
              return (
                <li key={ev.id} className="relative flex items-start justify-between gap-4">
                  <span
                    className="absolute -left-[22px] top-[4px] flex h-[14px] w-[14px] items-center justify-center rounded-[4px] border border-[#D5D1C8] bg-white"
                    aria-hidden="true"
                  >
                    <span className="h-[5px] w-[5px] rounded-[1px] bg-[#1B1D20]" />
                  </span>

                  <div className="min-w-0 flex-1 space-y-1.5">
                    <p className="text-[13.5px] leading-relaxed text-[#27272A]">
                      {ev.author && (
                        <span className="font-medium text-[#1B1D20]">{ev.author}: </span>
                      )}
                      <span>{ev.text}</span>
                    </p>

                    {ev.detailLabel && ev.detailContent && (
                      <div>
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedEvents((prev) => ({ ...prev, [ev.id]: !prev[ev.id] }))
                          }
                          className="inline-flex items-center gap-1 rounded-full bg-[#ECE9E1] px-3 py-1 text-[12px] font-medium text-[#1B1D20] hover:bg-[#E2DED4] cursor-pointer"
                        >
                          <span>{ev.detailLabel}</span>
                          {isExpanded ? (
                            <ChevronUp className="h-3.5 w-3.5" />
                          ) : (
                            <ChevronDown className="h-3.5 w-3.5" />
                          )}
                        </button>

                        {isExpanded && (
                          <div className="mt-2 rounded-2xl border border-[#E6E3DC] bg-white p-3 text-[12.5px] leading-relaxed text-[#3F3F46] whitespace-pre-line">
                            {ev.detailContent}
                          </div>
                        )}
                      </div>
                    )}
                  </div>

                  <span className="shrink-0 pt-0.5 text-[12px] text-[#8A8A8A] tabular-nums">
                    {ev.time}
                  </span>
                </li>
              )
            })}
          </ul>

          {timeline.length > 4 && (
            <button
              type="button"
              onClick={() => setShowAllEvents((p) => !p)}
              className="mt-4 text-[12.5px] font-medium text-[#71717A] hover:text-[#1B1D20] cursor-pointer"
            >
              {showAllEvents
                ? 'Weniger anzeigen'
                : `Alle ${timeline.length} Aktivitäten anzeigen`}
            </button>
          )}
        </div>
      </section>
    </div>
  )
}
