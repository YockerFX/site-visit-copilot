import { useState } from 'react'
import {
  Camera,
  Check,
  CheckCircle2,
  ClipboardCheck,
  Edit3,
  FileSignature,
  GitCompareArrows,
  HelpCircle,
  Lock,
  Mic,
  Search,
  X,
} from 'lucide-react'
import { AuthImage } from '@/components/AuthImage'
import { cn } from '@/lib/utils'
import type { ChecklistBlock, ChecklistItem, EvidenceItem, ItemStatus } from '@/types/visit'

interface ChecklistCardProps {
  blocks: ChecklistBlock[]
  items: ChecklistItem[]
  editMode: boolean
  highlightedItemId: string | null
  onUpdateItem: (itemId: string, value: string | string[] | null, note?: string) => void
  onResolveConflict: (itemId: string, value: string | string[], label: string) => void
  onInspectEvidence: (evidence: EvidenceItem, title: string, secondary?: EvidenceItem) => void
  onSimulateHakPhoto: () => void
}

type FilterTab = 'all' | 'issues' | 'filled' | 'missing'

const NEUTRAL_BLOCK = { bar: 'bg-[#A1A1AA]', pill: 'bg-[#F4F4F5] text-[#3F3F46]', dot: 'bg-[#6B6B73]' }

// Block colour is not used for meaning: every block renders the same neutral bar/pill.
const BLOCK_STYLES: Record<
  ChecklistBlock['color'],
  { bar: string; pill: string; dot: string }
> = {
  amber: NEUTRAL_BLOCK,
  sky: NEUTRAL_BLOCK,
  emerald: NEUTRAL_BLOCK,
  violet: NEUTRAL_BLOCK,
  slate: NEUTRAL_BLOCK,
}

function StatusBadge({ status }: { status: ItemStatus }) {
  switch (status) {
    case 'filled':
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-[#F4F4F5] px-2 py-0.5 text-[11px] font-semibold text-[#047857]">
          <CheckCircle2 className="h-3 w-3" />
          Ausgefüllt
        </span>
      )
    case 'conflict':
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-[#F4F4F5] px-2 py-0.5 text-[11px] font-semibold text-[#C2371F]">
          <GitCompareArrows className="h-3 w-3" />
          Konflikt
        </span>
      )
    case 'missing':
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-[#F4F4F5] px-2 py-0.5 text-[11px] font-semibold text-[#92400E]">
          <HelpCircle className="h-3 w-3" />
          Fehlt
        </span>
      )
    case 'needs_human':
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-[#E4E4E7] px-2 py-0.5 text-[11px] font-semibold text-[#3F3F46]">
          <FileSignature className="h-3 w-3" />
          Prüfung / Mensch
        </span>
      )
  }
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
  const [editingItemId, setEditingItemId] = useState<string | null>(null)
  const [draftText, setDraftText] = useState('')

  const filledCount = items.filter((i) => i.status === 'filled').length
  const issueCount = items.filter((i) => i.status === 'conflict' || i.status === 'missing' || i.status === 'needs_human').length
  const missingCount = items.filter((i) => i.status === 'missing').length
  const groundedFilledCount = items.filter(
    (i) => i.status === 'filled' && (i.evidence.length > 0 || i.source === 'user'),
  ).length
  const groundingRate = filledCount > 0 ? Math.round((groundedFilledCount / filledCount) * 100) : 100

  const filteredItems = items.filter((item) => {
    if (filter === 'issues' && item.status === 'filled') return false
    if (filter === 'filled' && item.status !== 'filled') return false
    if (filter === 'missing' && item.status !== 'missing') return false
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
    if (item.value === null) return '— noch nicht erfasst'
    if (Array.isArray(item.value)) {
      return item.value.length > 0 ? item.value.join(', ') : '— kein Foto zugeordnet'
    }
    return item.value
  }

  return (
    <section className="space-y-3">
      {/* Section heading mirroring Shopify's "Bezahlt" header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-[#E4E4E7] bg-white text-[#1B1D20]">
            <ClipboardCheck className="h-4 w-4" />
          </span>
          <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1B1D20]">
            Reonic-Checkliste
          </h2>
          <span className="rounded-full bg-[#E4E4E7] px-2.5 py-0.5 text-[12px] font-medium text-[#3F3F46] tabular-nums">
            {filledCount}/{items.length} ausgefüllt
          </span>
        </div>

        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#6B6B73]" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Feld suchen..."
            className="h-8 w-44 rounded-full border border-[#E4E4E7] bg-white pl-8 pr-3 text-[12px] text-[#1B1D20] placeholder:text-[#6B6B73] focus:border-[#1B1D20] sm:w-52"
          />
        </div>
      </div>

      <div className="shopify-card overflow-hidden">
        {/* Filter tabs */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E4E4E7] bg-[#FAFAFA] px-4 py-2.5">
          <div className="flex flex-wrap items-center gap-1">
            {(
              [
                { id: 'all', label: `Alle (${items.length})` },
                { id: 'issues', label: `Offen / Konflikt (${issueCount})` },
                { id: 'filled', label: `Ausgefüllt (${filledCount})` },
                { id: 'missing', label: `Fehlt (${missingCount})` },
              ] as Array<{ id: FilterTab; label: string }>
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilter(tab.id)}
                className={cn(
                  'rounded-full px-3 py-1 text-[12px] font-medium transition-colors cursor-pointer',
                  filter === tab.id
                    ? 'bg-[#1B1D20] text-[#FDFDFB]'
                    : 'text-[#3F3F46] hover:bg-[#E4E4E7] hover:text-[#1B1D20]',
                )}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <span className="hidden sm:inline-flex items-center gap-1 text-[11px] text-[#6B6B73]">
            Klick auf Beleg öffnet Originalfoto / Zitat
          </span>
        </div>

        {/* Grouped Reonic blocks */}
        <div className="divide-y divide-[#E4E4E7]">
          {activeBlocks.map((block) => {
            const blockItems = filteredItems.filter((item) => item.blockId === block.id)
            if (blockItems.length === 0) return null
            const style = BLOCK_STYLES[block.color]

            return (
              <div key={block.id}>
                {/* Block band */}
                <div className="flex items-center justify-between bg-[#FAFAFA] px-4 py-2 border-b border-[#E4E4E7]">
                  <div className="flex items-center gap-2">
                    <span className={cn('h-4 w-1 rounded-full', style.bar)} />
                    <span
                      className={cn(
                        'rounded-md px-1.5 py-0.5 text-[11px] font-semibold tracking-wide',
                        style.pill,
                      )}
                    >
                      {block.shortCode}
                    </span>
                    <span className="text-[13px] font-semibold text-[#1B1D20]">
                      {block.name}
                    </span>
                    <span className="hidden md:inline text-[12px] text-[#6B6B73]">
                      · {block.description}
                    </span>
                  </div>
                  <span className="text-[11px] font-medium text-[#6B6B73] tabular-nums">
                    {blockItems.filter((i) => i.status === 'filled').length}/{blockItems.length}
                  </span>
                </div>

                {/* Items inside block */}
                <ul className="divide-y divide-[#E4E4E7]">
                  {blockItems.map((item) => {
                    const isEditing = editingItemId === item.id || (editMode && item.type !== 'Signature' && item.type !== 'Image')
                    const isHighlighted = highlightedItemId === item.id
                    const photoEv = item.evidence.find((e) => e.type === 'photo')
                    const transcriptEv = item.evidence.find((e) => e.type === 'transcript')

                    return (
                      <li
                        id={`checklist-item-${item.id}`}
                        key={item.id}
                        className={cn(
                          'px-4 py-3.5 transition-colors',
                          isHighlighted ? 'bg-[#F4F4F5]' : 'hover:bg-[#FAFAFA]',
                        )}
                      >
                        <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                          <div className="min-w-0 flex-1 space-y-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="text-[11px] font-medium text-[#6B6B73]">
                                {item.segment}
                              </span>
                              <StatusBadge status={item.status} />
                              {item.lockedByUser ? (
                                <span className="inline-flex items-center gap-1 rounded-full bg-[#F4F4F5] px-2 py-0.5 text-[11px] font-medium text-[#3F3F46]">
                                  <Lock className="h-2.5 w-2.5" />
                                  Planer · Gesperrt
                                </span>
                              ) : item.confidence !== null ? (
                                <span className="text-[11px] text-[#6B6B73] tabular-nums">
                                  KI · {Math.round(item.confidence * 100)} %
                                </span>
                              ) : null}
                            </div>

                            <div className="flex flex-wrap items-baseline justify-between gap-2">
                              <p className="text-[14px] font-medium text-[#1B1D20]">
                                {item.label}
                              </p>
                            </div>

                            {/* Value display or inline editor */}
                            {isEditing && item.options && item.type === 'Radio' ? (
                              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                                {item.options.map((opt) => {
                                  const selected = item.value === opt
                                  return (
                                    <button
                                      key={opt}
                                      type="button"
                                      onClick={() => {
                                        onUpdateItem(item.id, opt)
                                        setEditingItemId(null)
                                      }}
                                      className={cn(
                                        'rounded-full border px-3 py-1 text-[12px] font-medium transition-colors cursor-pointer',
                                        selected
                                          ? 'border-[#1B1D20] bg-[#1B1D20] text-[#FDFDFB]'
                                          : 'border-[#E4E4E7] bg-white text-[#1B1D20] hover:bg-[#F4F4F5]',
                                      )}
                                    >
                                      {opt}
                                    </button>
                                  )
                                })}
                                {!editMode && (
                                  <button
                                    type="button"
                                    onClick={() => setEditingItemId(null)}
                                    className="rounded-full p-1 text-[#6B6B73] hover:bg-[#E4E4E7] cursor-pointer"
                                    aria-label="Abbrechen"
                                  >
                                    <X className="h-3.5 w-3.5" />
                                  </button>
                                )}
                              </div>
                            ) : isEditing && item.type === 'Freetext' ? (
                              <div className="mt-2 flex items-center gap-2">
                                <input
                                  type="text"
                                  value={draftText}
                                  onChange={(e) => setDraftText(e.target.value)}
                                  placeholder="Antwort manuell eingeben..."
                                  className="h-8 flex-1 rounded-lg border border-[#A1A1AA] px-2.5 text-[13px] focus:border-[#1B1D20]"
                                />
                                <button
                                  type="button"
                                  onClick={() => {
                                    if (draftText.trim()) {
                                      onUpdateItem(item.id, draftText.trim())
                                    }
                                    setEditingItemId(null)
                                  }}
                                  className="shopify-primary-pill px-3 py-1 text-[12px]"
                                >
                                  <Check className="h-3.5 w-3.5" />
                                  Speichern
                                </button>
                              </div>
                            ) : (
                              <div className="flex flex-wrap items-center gap-2 pt-0.5">
                                <span
                                  className={cn(
                                    'text-[13px] font-semibold',
                                    item.value === null || (Array.isArray(item.value) && item.value.length === 0)
                                      ? 'font-normal italic text-[#6B6B73]'
                                      : 'text-[#1B1D20]',
                                  )}
                                >
                                  {formatDisplayValue(item)}
                                </span>

                                {item.type === 'Image' && item.status === 'missing' && (
                                  <button
                                    type="button"
                                    onClick={onSimulateHakPhoto}
                                    className="inline-flex items-center gap-1 rounded-full bg-[#1B1D20] px-2.5 py-0.5 text-[11px] font-medium text-[#FDFDFB] hover:bg-[#3F3F46] cursor-pointer"
                                  >
                                    <Camera className="h-3 w-3" />
                                    Demo: HAK-Foto zuordnen
                                  </button>
                                )}
                              </div>
                            )}

                            {/* Optional explanation note */}
                            {item.note && (
                              <p className="text-[12px] leading-relaxed text-[#6B6B73]">
                                {item.note}
                              </p>
                            )}

                            {/* Evidence pills */}
                            {item.evidence.length > 0 && (
                              <div className="flex flex-wrap items-center gap-1.5 pt-1">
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
                                    className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-1 text-[11px] font-medium text-[#3F3F46] transition-colors hover:border-[#A1A1AA] hover:bg-[#E4E4E7] cursor-pointer"
                                  >
                                    {ev.type === 'photo' ? (
                                      <>
                                        <Camera className="h-3 w-3 text-[#1B1D20]" />
                                        <span className="max-w-[180px] truncate">{ev.file}</span>
                                      </>
                                    ) : (
                                      <>
                                        <Mic className="h-3 w-3 text-[#3F3F46]" />
                                        <span className="max-w-[230px] truncate">
                                          {ev.timestamp} „{ev.quote}“
                                        </span>
                                      </>
                                    )}
                                  </button>
                                ))}
                              </div>
                            )}

                            {/* Inline side-by-side Conflict Resolver */}
                            {item.status === 'conflict' && item.conflictOptions && (
                              <div className="mt-2.5 rounded-[10px] border border-[#E5533F]/40 bg-white p-3">
                                <div className="mb-2 flex items-center justify-between gap-2">
                                  <span className="text-[12px] font-semibold text-[#C2371F]">
                                    Belege widersprechen sich — bitte Entscheidung wählen:
                                  </span>
                                  <span className="text-[11px] text-[#C2371F]">
                                    Regel: Foto &gt; Schätzung
                                  </span>
                                </div>
                                <div className="grid gap-2 sm:grid-cols-2">
                                  {photoEv && (
                                    <button
                                      type="button"
                                      onClick={() =>
                                        onInspectEvidence(photoEv, item.label, transcriptEv)
                                      }
                                      className="flex items-center gap-2.5 rounded-lg border border-[#E4E4E7] bg-white p-2 text-left hover:border-[#A1A1AA] cursor-pointer"
                                    >
                                      {photoEv.url && (
                                        <AuthImage
                                          src={photoEv.url}
                                          alt={photoEv.file ?? 'Foto'}
                                          className="h-11 w-11 rounded-md object-cover shrink-0"
                                        />
                                      )}
                                      <div className="min-w-0">
                                        <div className="text-[11px] font-semibold text-[#1B1D20]">
                                          Foto-Beleg
                                        </div>
                                        <div className="truncate text-[12px] text-[#1B1D20]">
                                          {photoEv.text}
                                        </div>
                                      </div>
                                    </button>
                                  )}
                                  {transcriptEv && (
                                    <div className="rounded-lg border border-[#E4E4E7] bg-white p-2">
                                      <div className="text-[11px] font-semibold text-[#3F3F46]">
                                        Gespräch ({transcriptEv.timestamp})
                                      </div>
                                      <div className="text-[12px] italic text-[#1B1D20]">
                                        „{transcriptEv.quote}“
                                      </div>
                                    </div>
                                  )}
                                </div>
                                <div className="mt-2.5 flex flex-wrap gap-1.5">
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
                                      title={option.rationale}
                                    >
                                      {idx === 0 && <Check className="h-3.5 w-3.5" />}
                                      <span>{option.label}</span>
                                    </button>
                                  ))}
                                </div>
                              </div>
                            )}
                          </div>

                          {/* Right quick edit trigger */}
                          <div className="flex shrink-0 items-center gap-1 self-start">
                            {item.type !== 'Signature' && item.type !== 'Image' && !editMode && (
                              <button
                                type="button"
                                onClick={() => {
                                  if (editingItemId === item.id) {
                                    setEditingItemId(null)
                                  } else {
                                    setEditingItemId(item.id)
                                    setDraftText(
                                      typeof item.value === 'string' ? item.value : '',
                                    )
                                  }
                                }}
                                className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[12px] font-medium text-[#6B6B73] transition-colors hover:bg-[#E4E4E7] hover:text-[#1B1D20] cursor-pointer"
                                title="Wert korrigieren"
                              >
                                <Edit3 className="h-3.5 w-3.5" />
                                <span className="hidden sm:inline">Ändern</span>
                              </button>
                            )}
                            {item.type === 'Signature' && (
                              <span className="inline-flex items-center gap-1 rounded-full bg-[#F4F4F5] px-2.5 py-1 text-[11px] font-medium text-[#6B6B73]">
                                <Lock className="h-3 w-3" />
                                KI gesperrt
                              </span>
                            )}
                          </div>
                        </div>
                      </li>
                    )
                  })}
                </ul>
              </div>
            )
          })}
        </div>

        {/* Bottom summary table echoing Shopify's 'Zwischensumme / Steuern / Gesamt / Bezahlt' */}
        <div className="border-t border-[#E4E4E7] bg-white px-4 py-3.5 text-[13px]">
          <div className="space-y-2">
            <div className="flex items-center justify-between text-[#3F3F46]">
              <span>Ausgefüllte Felder</span>
              <span className="text-[#6B6B73]">{activeBlocks.length} aktive Blöcke</span>
              <span className="font-medium text-[#1B1D20] tabular-nums">
                {filledCount} / {items.length}
              </span>
            </div>
            <div className="flex items-center justify-between text-[#3F3F46]">
              <span>Belegquote (Grounding-Check)</span>
              <span className="hidden sm:inline text-[#6B6B73]">
                Jede KI-Antwort an fact_id gebunden
              </span>
              <span className="font-medium text-[#047857] tabular-nums">
                {groundingRate} % belegt
              </span>
            </div>
            <div className="flex items-center justify-between border-t border-[#E4E4E7] pt-2.5 font-semibold text-[#1B1D20]">
              <span>Angebotsreife</span>
              <span
                className={cn(
                  'tabular-nums',
                  issueCount === 0 ? 'text-[#047857]' : 'text-[#92400E]',
                )}
              >
                {issueCount === 0
                  ? 'Vollständig & planungsbereit'
                  : `${issueCount} Punkte vor Angebot klären`}
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
