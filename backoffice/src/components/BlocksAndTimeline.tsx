import { useState } from 'react'
import { ChevronDown, ChevronUp } from 'lucide-react'
import type { TimelineEvent } from '@/types/visit'

interface BlocksAndTimelineProps {
  timeline: TimelineEvent[]
}

export function BlocksAndTimeline({ timeline }: BlocksAndTimelineProps) {
  const [showAllEvents, setShowAllEvents] = useState(false)
  const [expandedEvents, setExpandedEvents] = useState<Record<string, boolean>>({})

  const visibleEvents = showAllEvents ? timeline : timeline.slice(0, 4)

  return (
    <div className="space-y-8">
      {/* Calm Shopify Chronik */}
      <section className="space-y-2.5">
        <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1B1D20]">
          Chronik
        </h2>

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
