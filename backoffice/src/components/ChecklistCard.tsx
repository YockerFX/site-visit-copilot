import { useState } from 'react'
import {
  Camera,
  Check,
  ChevronDown,
  Lock,
  Mic,
  Search,
  X,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import type { ChecklistBlock, ChecklistItem, EvidenceItem, ItemStatus } from '@/types/visit'

interface ChecklistCardProps {
  blocks: ChecklistBlock[]
  items: ChecklistItem[]
  editMode: boolean
  highlightedItemId: string | null
  onUpdateItem: (itemId: string, value: string | string[] | null) => void
  onResolveConflict: (itemId: string, value: string | string[], label: string) => void
  onInspectEvidence: (evidence: EvidenceItem, title: string, secondary?: EvidenceItem) => void
  onSimulateHakPhoto: () => void
}

type FilterTab = 'all' | 'issues' | 'filled'

function StatusDot({ status }: { status: ItemStatus }) {
  return (
    <span
      title={
        status === 'filled'
          ? 'Ausgefüllt'
          : status === 'conflict'
            ? 'Konflikt'
            : status === 'missing'
              ? 'Fehlt'
              : 'Prüfung nötig'
      }
      className={cn(
        'h-2 w-2 shrink-0 rounded-full',
        status === 'filled' && 'bg-[#10B981]',
        status === 'conflict' && 'bg-[#E11D48]',
        status === 'missing' && 'bg-[#F59E0B]',
        status === 'needs_human' && 'bg-[#A1A1AA]',
      )}
    />
  )
}

export function ChecklistCard({
  blocks,
  items,
  editMode,
  highlightedItemId,
  onUpdateItem,
  onResolveConflict,
  onInspectEvidence,
  onSimulateHakPhoto,
}: ChecklistCardProps) {
  const [filter, setFilter] = useState<FilterTab>('all')
  const [query, setQuery] = useState('')
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [draftText, setDraftText] = useState('')

  const filledCount = items.filter((i) => i.status === 'filled').length
  const issueCount = items.filter((i) => i.status !== 'filled').length

  const filteredItems = items.filter((item) => {
    if (filter === 'issues' && item.status === 'filled') return false
    if (filter === 'filled' && item.status !== 'filled') return false
    if (query.trim()) {
      const q = query.toLowerCase()
      const valStr = Array.isArray(item.value) ? item.value.join(' ') : (item.value ?? '')
      return (
        item.label.toLowerCase().includes(q) ||
        item.segment.toLowerCase().includes(q) ||
        valStr.toLowerCase().includes(q)
      )
    }
    return true
  })

  const activeBlocks = blocks.filter((b) => b.active)

  function formatDisplayValue(item: ChecklistItem): string {
    if (item.value === null) return 'Offen'
    if (Array.isArray(item.value)) {
      return item.value.length > 0 ? item.value.join(', ') : 'Foto fehlt'
    }
    return item.value
  }

  return (
    <section className="space-y-3">
      {/* Calm section header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1B1D20]">
            Checkliste
          </h2>
          <span className="text-[13px] text-[#71717A] tabular-nums">
            {filledCount} von {items.length} belegt
          </span>
        </div>

        <div className="flex items-center gap-2">
          <div className="hidden sm:flex items-center gap-1 rounded-full bg-[#EFECE5] p-0.5 text-[12px]">
            {(
              [
                { id: 'all', label: 'Alle' },
                { id: 'issues', label: `Offen (${issueCount})` },
                { id: 'filled', label: 'Belegt' },
              ] as Array<{ id: FilterTab; label: string }>
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilter(tab.id)}
                className={cn(
                  'rounded-full px-2.5 py-0.5 font-medium transition-colors cursor-pointer',
                  filter === tab.id
                    ? 'bg-white text-[#1B1D20] shadow-2xs'
                    : 'text-[#71717A] hover:text-[#1B1D20]',
                )}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#A1A1AA]" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Suchen"
              className="h-7 w-32 rounded-full border border-[#E6E3DC] bg-white pl-7 pr-2.5 text-[12px] text-[#1B1D20] placeholder:text-[#A1A1AA] focus:w-44 focus:border-[#1C71EF] focus:outline-none transition-all"
            />
          </div>
        </div>
      </div>

      {/* Clean Shopify-ledger style checklist card */}
      <div className="shopify-card overflow-hidden">
        <div className="divide-y divide-[#ECE9E1]">
          {activeBlocks.map((block) => {
            const blockItems = filteredItems.filter((item) => item.blockId === block.id)
            if (blockItems.length === 0) return null

            return (
              <div key={block.id}>
                <div className="flex items-center justify-between bg-[#FBFAF7] px-5 py-2 border-b border-[#F0EDE6]">
                  <span className="text-[12px] font-semibold text-[#52525B]">{block.name}</span>
                  <span className="text-[11.5px] text-[#A1A1AA] tabular-nums">
                    {blockItems.filter((i) => i.status === 'filled').length}/{blockItems.length}
                  </span>
                </div>

                <ul className="divide-y divide-[#F4F2EC]">
                  {blockItems.map((item) => {
                    const isOpen =
                      expandedId === item.id ||
                      highlightedItemId === item.id ||
                      item.status === 'conflict' ||
                      (editMode && item.type !== 'Signature' && item.type !== 'Image')
                    const photoEv = item.evidence.find((e) => e.type === 'photo')
                    const transcriptEv = item.evidence.find((e) => e.type === 'transcript')
                    const primaryEv = photoEv ?? transcriptEv

                    return (
                      <li
                        id={`checklist-item-${item.id}`}
                        key={item.id}
                        className={cn(
                          'px-5 py-3 transition-colors',
                          highlightedItemId === item.id ? 'bg-[#EEF5FF]/50' : 'hover:bg-[#FDFCF9]',
                        )}
                      >
                        {/* Clean 1-line summary row */}
                        <div className="flex items-center justify-between gap-3">
                          <button
                            type="button"
                            onClick={() => {
                              setExpandedId((cur) => (cur === item.id ? null : item.id))
                              setDraftText(typeof item.value === 'string' ? item.value : '')
                            }}
                            className="flex min-w-0 flex-1 items-center gap-2.5 text-left cursor-pointer"
                          >
                            <StatusDot status={item.status} />
                            <span className="truncate text-[13.5px] text-[#3F3F46]">
                              {item.label}
                            </span>
                            {item.lockedByUser && (
                              <Lock className="h-3 w-3 shrink-0 text-[#1C71EF]" />
                            )}
                          </button>

                          <div className="flex shrink-0 items-center gap-2.5">
                            <button
                              type="button"
                              onClick={() => {
                                setExpandedId((cur) => (cur === item.id ? null : item.id))
                                setDraftText(typeof item.value === 'string' ? item.value : '')
                              }}
                              className={cn(
                                'text-right text-[13px] cursor-pointer',
                                item.status === 'conflict'
                                  ? 'font-semibold text-[#E11D48]'
                                  : item.value === null || (Array.isArray(item.value) && item.value.length === 0)
                                    ? 'text-[#A1A1AA]'
                                    : 'font-medium text-[#1B1D20]',
                              )}
                            >
                              {formatDisplayValue(item)}
                            </button>

                            {/* Quiet 1-click evidence button */}
                            {primaryEv && (
                              <button
                                type="button"
                                onClick={() =>
                                  onInspectEvidence(
                                    primaryEv,
                                    item.label,
                                    primaryEv.type === 'photo' ? transcriptEv : photoEv,
                                  )
                                }
                                className="flex h-7 w-7 items-center justify-center rounded-full text-[#71717A] hover:bg-[#EEF5FF] hover:text-[#1C71EF] cursor-pointer"
                                title={
                                  primaryEv.type === 'photo'
                                    ? `Foto-Beleg öffnen (${primaryEv.file})`
                                    : `Gesprächszitat öffnen (${primaryEv.timestamp})`
                                }
                              >
                                {primaryEv.type === 'photo' ? (
                                  <Camera className="h-3.5 w-3.5" />
                                ) : (
                                  <Mic className="h-3.5 w-3.5" />
                                )}
                              </button>
                            )}

                            <button
                              type="button"
                              onClick={() => {
                                setExpandedId((cur) => (cur === item.id ? null : item.id))
                                setDraftText(typeof item.value === 'string' ? item.value : '')
                              }}
                              className="text-[#A1A1AA] hover:text-[#1B1D20] cursor-pointer"
                              aria-label="Details umschalten"
                            >
                              <ChevronDown
                                className={cn(
                                  'h-3.5 w-3.5 transition-transform',
                                  isOpen && 'rotate-180',
                                )}
                              />
                            </button>
                          </div>
                        </div>

                        {/* Progressive disclosure: note, evidence chips, edit, conflict resolver */}
                        {isOpen && (
                          <div className="mt-3 space-y-2.5 border-t border-[#F4F2EC] pl-4.5 pt-3">
                            {item.note && (
                              <p className="text-[12.5px] leading-relaxed text-[#52525B]">
                                {item.note}
                              </p>
                            )}

                            {item.evidence.length > 0 && (
                              <div className="flex flex-wrap gap-1.5">
                                {item.evidence.map((ev) => (
                                  <button
                                    key={ev.fact_id}
                                    type="button"
                                    onClick={() =>
                                      onInspectEvidence(
                                        ev,
                                        item.label,
                                        ev.type === 'photo' ? transcriptEv : photoEv,
                                      )
                                    }
                                    className="inline-flex items-center gap-1.5 rounded-full border border-[#E6E3DC] bg-[#FBFAF7] px-2.5 py-1 text-[11.5px] text-[#3F3F46] hover:border-[#1C71EF] hover:text-[#1C71EF] cursor-pointer"
                                  >
                                    {ev.type === 'photo' ? (
                                      <>
                                        <Camera className="h-3 w-3 text-[#1C71EF]" />
                                        <span className="max-w-[190px] truncate">{ev.file}</span>
                                      </>
                                    ) : (
                                      <>
                                        <Mic className="h-3 w-3 text-[#1C71EF]" />
                                        <span className="max-w-[230px] truncate">
                                          {ev.timestamp} „{ev.quote}“
                                        </span>
                                      </>
                                    )}
                                  </button>
                                ))}
                              </div>
                            )}

                            {item.type === 'Image' && item.status === 'missing' && (
                              <button
                                type="button"
                                onClick={onSimulateHakPhoto}
                                className="shopify-pill-btn text-[12px] text-[#1C71EF] border-[#BFDBFE] bg-[#EEF5FF]/60"
                              >
                                <Camera className="h-3.5 w-3.5" />
                                <span>Demo: HAK-Foto zuordnen</span>
                              </button>
                            )}

                            {/* Inline Radio editor */}
                            {item.options && item.type === 'Radio' && (
                              <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                                {item.options.map((opt) => (
                                  <button
                                    key={opt}
                                    type="button"
                                    onClick={() => {
                                      onUpdateItem(item.id, opt)
                                      setExpandedId(null)
                                    }}
                                    className={cn(
                                      'rounded-full border px-2.5 py-1 text-[12px] transition-colors cursor-pointer',
                                      item.value === opt
                                        ? 'border-[#1C71EF] bg-[#1C71EF] font-medium text-white'
                                        : 'border-[#E6E3DC] bg-white text-[#3F3F46] hover:border-[#1C71EF]',
                                    )}
                                  >
                                    {opt}
                                  </button>
                                ))}
                              </div>
                            )}

                            {/* Inline Freetext editor */}
                            {item.type === 'Freetext' && (
                              <div className="flex items-center gap-2">
                                <input
                                  type="text"
                                  value={draftText}
                                  onChange={(e) => setDraftText(e.target.value)}
                                  placeholder="Antwort ergänzen…"
                                  className="h-8 flex-1 rounded-full border border-[#E6E3DC] bg-white px-3 text-[12.5px] focus:border-[#1C71EF] focus:outline-none"
                                />
                                <button
                                  type="button"
                                  onClick={() => {
                                    if (draftText.trim()) onUpdateItem(item.id, draftText.trim())
                                    setExpandedId(null)
                                  }}
                                  className="shopify-primary-pill px-3 py-1 text-[12px]"
                                >
                                  <Check className="h-3.5 w-3.5" />
                                  Speichern
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setExpandedId(null)}
                                  className="p-1 text-[#A1A1AA] hover:text-[#1B1D20] cursor-pointer"
                                  aria-label="Schließen"
                                >
                                  <X className="h-3.5 w-3.5" />
                                </button>
                              </div>
                            )}

                            {/* Calm inline conflict resolution */}
                            {item.status === 'conflict' && item.conflictOptions && (
                              <div className="flex flex-wrap items-center gap-1.5 pt-1">
                                {item.conflictOptions.map((option, idx) => (
                                  <button
                                    key={option.label}
                                    type="button"
                                    onClick={() =>
                                      onResolveConflict(item.id, option.value, option.label)
                                    }
                                    className={
                                      idx === 0
                                        ? 'shopify-primary-pill px-3 py-1 text-[12px]'
                                        : 'shopify-pill-btn px-3 py-1 text-[12px]'
                                    }
                                  >
                                    {idx === 0 && <Check className="h-3.5 w-3.5" />}
                                    <span>{option.label}</span>
                                  </button>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                      </li>
                    )
                  })}
                </ul>
              </div>
            )
          })}
        </div>

        {/* Calm Shopify ledger footer */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#ECE9E1] bg-[#FBFAF7] px-5 py-3 text-[12.5px] text-[#52525B]">
          <span>100 % Belegquote (jede KI-Antwort quellenbasiert)</span>
          <span className="font-semibold text-[#1B1D20] tabular-nums">
            {issueCount === 0
              ? 'Angebotsbereit'
              : `${issueCount} Feld${issueCount === 1 ? '' : 'er'} noch offen`}
          </span>
        </div>
      </div>
    </section>
  )
}
