import { useState } from 'react'
import { PlannerOnly } from '@/components/PlannerOnly'
import {
  AlertTriangle,
  Ban,
  Camera,
  Check,
  ChevronDown,
  CloudOff,
  Lock,
  Mic,
  PenTool,
  RefreshCw,
  Search,
  Send,
  Sparkles,
  Unlock,
  X,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { ConflictSideBySide } from '@/components/ConflictSideBySide'
import { isHakItem } from '@/lib/checklistYAdapter'
import {
  conflictChoiceFor,
  evidenceSourceLabel,
  isSpokenEvidence,
  type ConflictSide,
} from '@/lib/conflictChoice'
import type { ItemPatchRequest, ReviewReason } from '@/types/reonic-contracts'
import type { ChecklistBlock, ChecklistItem, EvidenceItem, ItemStatus } from '@/types/visit'

interface ChecklistCardProps {
  blocks: ChecklistBlock[]
  items: ChecklistItem[]
  editMode: boolean
  highlightedItemId: string | null
  onPatchItem: (
    item: ChecklistItem,
    patch: Omit<ItemPatchRequest, 'expected_item_revision'>,
    displayValue?: string | string[] | null,
  ) => void
  onResolveConflict: (
    itemId: string,
    value: string | string[],
    label: string,
    selectedPartId?: string | null,
  ) => void
  onInspectEvidence: (
    evidence: EvidenceItem,
    title: string,
    secondary?: EvidenceItem,
    factId?: string | null,
  ) => void
  onSimulateHakPhoto: () => void
  requestedPhotoItemIds: string[]
  onRequestPhoto: (item: ChecklistItem) => void
}

type FilterTab = 'all' | 'issues' | 'filled'

const REVIEW_REASON_LABELS: Record<ReviewReason, { label: string; tone: 'danger' | 'warn' | 'info' }> = {
  conflict: { label: 'Widerspruch', tone: 'danger' },
  post_edit_evidence_conflict: { label: 'Neuer Beleg vs. Sperre', tone: 'danger' },
  hazard: { label: 'Gefahr / Norm', tone: 'danger' },
  low_confidence: { label: 'Niedrige Konfidenz', tone: 'warn' },
  signature_required: { label: 'Unterschrift nötig', tone: 'info' },
  door_closed: { label: 'Raum verschlossen', tone: 'warn' },
  d3_supposition: { label: 'D3 Prior (prüfen)', tone: 'info' },
  retake_recommended: { label: 'Foto wiederholen', tone: 'warn' },
  missing_photo: { label: 'Foto fehlt', tone: 'warn' },
}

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
              : status === 'not_applicable'
                ? 'Nicht zutreffend'
                : 'Prüfung nötig'
      }
      className={cn(
        'h-2 w-2 shrink-0 rounded-full',
        status === 'filled' && 'bg-[#10B981]',
        status === 'conflict' && 'bg-[#E11D48]',
        status === 'missing' && 'bg-[#F59E0B]',
        status === 'needs_human' && 'bg-[#A1A1AA]',
        status === 'not_applicable' && 'bg-[#D4D4D8]',
      )}
    />
  )
}

export function ChecklistCard({
  blocks,
  items,
  editMode,
  highlightedItemId,
  onPatchItem,
  onResolveConflict,
  onInspectEvidence,
  onSimulateHakPhoto,
  requestedPhotoItemIds,
  onRequestPhoto,
}: ChecklistCardProps) {
  const [filter, setFilter] = useState<FilterTab>('all')
  const [query, setQuery] = useState('')
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [draftText, setDraftText] = useState('')
  const [signerDraft, setSignerDraft] = useState('')

  // Hidden Items Rule: when visible === false or status === "hidden", hide AND never count as missing!
  const visibleItems = items.filter((item) => item.visible !== false && item.status !== 'hidden')

  const filledCount = visibleItems.filter(
    (i) => i.status === 'filled' || i.status === 'not_applicable',
  ).length
  const issueCount = visibleItems.filter(
    (i) => i.status !== 'filled' && i.status !== 'not_applicable',
  ).length

  const filteredItems = visibleItems.filter((item) => {
    if (filter === 'issues' && (item.status === 'filled' || item.status === 'not_applicable')) {
      return false
    }
    if (filter === 'filled' && item.status !== 'filled' && item.status !== 'not_applicable') {
      return false
    }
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
    if (item.status === 'not_applicable') return 'Nicht zutreffend'
    if (item.type === 'Signature') {
      return item.signerName || (typeof item.value === 'string' && item.value)
        ? `Signiert: ${item.signerName ?? item.value}`
        : 'Unterschrift offen'
    }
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
            Checkliste Y
          </h2>
          <span className="text-[13px] text-[#71717A] tabular-nums">
            {filledCount} von {visibleItems.length} belegt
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

            // Group by Segment inside each Block (Block -> Segment -> Item -> Part)
            const segmentsMap = new Map<string, ChecklistItem[]>()
            for (const item of blockItems) {
              const seg = item.segment || block.name
              const existing = segmentsMap.get(seg) ?? []
              existing.push(item)
              segmentsMap.set(seg, existing)
            }

            return (
              <div key={block.id}>
                <div className="flex items-center justify-between bg-[#FBFAF7] px-5 py-2 border-b border-[#F0EDE6]">
                  <span className="text-[12px] font-semibold text-[#52525B]">{block.name}</span>
                  <span className="text-[11.5px] text-[#A1A1AA] tabular-nums">
                    {blockItems.filter((i) => i.status === 'filled' || i.status === 'not_applicable').length}/
                    {blockItems.length}
                  </span>
                </div>

                {Array.from(segmentsMap.entries()).map(([segmentName, segItems]) => (
                  <div key={`${block.id}-${segmentName}`}>
                    {segmentsMap.size > 1 && (
                      <div className="bg-[#FDFCF9] px-5 py-1 text-[11px] font-medium text-[#8A8A8A] border-b border-[#F4F2EC]">
                        {segmentName}
                      </div>
                    )}

                    <ul className="divide-y divide-[#F4F2EC]">
                      {segItems.map((item) => {
                        const isOpen =
                          expandedId === item.id ||
                          highlightedItemId === item.id ||
                          item.status === 'conflict' ||
                          (editMode && item.type !== 'Image')
                        const photoEv = item.evidence.find((e) => e.type === 'photo')
                        const transcriptEv = item.evidence.find((e) => e.type === 'transcript')
                        const primaryEv = photoEv ?? transcriptEv
                        const reasons = item.reviewReasons ?? []
                        const hasPostEditConflict = reasons.includes('post_edit_evidence_conflict')

                        return (
                          <li
                            id={`checklist-item-${item.id}`}
                            key={item.id}
                            className={cn(
                              'px-5 py-3 transition-colors',
                              highlightedItemId === item.id
                                ? 'bg-[#EEF5FF]/50'
                                : hasPostEditConflict
                                  ? 'bg-[#FFF1F2]/60'
                                  : 'hover:bg-[#FDFCF9]',
                            )}
                          >
                            {/* Clean 1-line summary row */}
                            <div className="flex items-center justify-between gap-3">
                              <button
                                type="button"
                                onClick={() => {
                                  setExpandedId((cur) => (cur === item.id ? null : item.id))
                                  setDraftText(typeof item.value === 'string' ? item.value : '')
                                  setSignerDraft(item.signerName ?? '')
                                }}
                                className="flex min-w-0 flex-1 items-center gap-2 text-left cursor-pointer"
                              >
                                <StatusDot status={item.status} />
                                <span
                                  className={cn(
                                    'truncate text-[13.5px]',
                                    item.status === 'not_applicable'
                                      ? 'text-[#A1A1AA] line-through'
                                      : 'text-[#3F3F46]',
                                  )}
                                >
                                  {item.label}
                                </span>

                                {item.lockedByUser && (
                                  <span
                                    title="Vom Nutzer gesperrt — KI überschreibt diesen Wert nicht"
                                    className="inline-flex items-center gap-0.5 rounded-full bg-[#EEF5FF] px-1.5 py-0.5 text-[10px] font-semibold text-[#1C71EF]"
                                  >
                                    <Lock className="h-2.5 w-2.5" />
                                    Gesperrt
                                  </span>
                                )}

                                {item.origin === 'd3_injected' && (
                                  <span className="inline-flex items-center gap-0.5 rounded-full bg-[#FEF3C7] px-1.5 py-0.5 text-[10px] font-semibold text-[#92400E]">
                                    <Sparkles className="h-2.5 w-2.5" />
                                    D3
                                  </span>
                                )}

                                {item.syncState && item.syncState !== 'synced' && (
                                  <span className="inline-flex items-center gap-0.5 rounded-full bg-[#FEF3C7] px-1.5 py-0.5 text-[10px] font-medium text-[#92400E]">
                                    {item.syncState === 'captured_offline' ? (
                                      <CloudOff className="h-2.5 w-2.5" />
                                    ) : (
                                      <RefreshCw className="h-2.5 w-2.5 animate-spin" />
                                    )}
                                    {item.syncState === 'captured_offline' ? 'Offline' : 'Sync…'}
                                  </span>
                                )}
                              </button>

                              <div className="flex shrink-0 items-center gap-2.5">
                                <button
                                  type="button"
                                  onClick={() => {
                                    setExpandedId((cur) => (cur === item.id ? null : item.id))
                                    setDraftText(typeof item.value === 'string' ? item.value : '')
                                    setSignerDraft(item.signerName ?? '')
                                  }}
                                  className={cn(
                                    'text-right text-[13px] cursor-pointer',
                                    item.status === 'conflict'
                                      ? 'font-semibold text-[#E11D48]'
                                      : item.status === 'not_applicable'
                                        ? 'text-[#A1A1AA]'
                                        : item.value === null ||
                                            (Array.isArray(item.value) && item.value.length === 0)
                                          ? 'text-[#A1A1AA]'
                                          : 'font-medium text-[#1B1D20]',
                                  )}
                                >
                                  {formatDisplayValue(item)}
                                </button>

                                {item.type === 'Image' &&
                                  item.status === 'missing' &&
                                  item.required !== false &&
                                  (requestedPhotoItemIds.includes(item.id) ? (
                                    <span
                                      className="inline-flex items-center gap-1 rounded-full bg-[#EEF5FF] px-2 py-0.5 text-[11px] font-semibold text-[#1C71EF]"
                                      title="Der Berater sieht die Anfrage in seiner App"
                                    >
                                      <Send className="h-3 w-3" />
                                      Beim Berater angefragt
                                    </span>
                                  ) : (
                                    <PlannerOnly>
                                    <button
                                      type="button"
                                      onClick={() => onRequestPhoto(item)}
                                      className="shopify-pill-btn px-2.5 py-1 text-[11.5px] text-[#1C71EF] border-[#BFDBFE] bg-[#EEF5FF]/60"
                                      title="Fehlendes Foto beim Berater anfordern, ohne anzurufen"
                                    >
                                      <Camera className="h-3 w-3" />
                                      <span>Beim Berater anfordern</span>
                                    </button>
                                    </PlannerOnly>
                                  ))}

                                {/* Quiet 1-click evidence button */}
                                {primaryEv && (
                                  <button
                                    type="button"
                                    onClick={() =>
                                      onInspectEvidence(
                                        primaryEv,
                                        item.label,
                                        primaryEv.type === 'photo' ? transcriptEv : photoEv,
                                        item.factId,
                                      )
                                    }
                                    className="flex h-7 w-7 items-center justify-center rounded-full text-[#71717A] hover:bg-[#EEF5FF] hover:text-[#1C71EF] cursor-pointer"
                                    title={
                                      primaryEv.type === 'photo'
                                        ? `Foto-Beleg öffnen (${primaryEv.file ?? 'Foto'})`
                                        : isSpokenEvidence(primaryEv)
                                          ? `Gesprächszitat öffnen (${primaryEv.timestamp ?? 'Transkript'})`
                                          : `Beleg öffnen (${evidenceSourceLabel(primaryEv)})`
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
                                    setSignerDraft(item.signerName ?? '')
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

                            {/* Progressive disclosure */}
                            {isOpen && (
                              <div className="mt-3 space-y-2.5 border-t border-[#F4F2EC] pl-4.5 pt-3">
                                {/* Review reasons badges + revision */}
                                {(reasons.length > 0 || item.itemRevision) && (
                                  <div className="flex flex-wrap items-center gap-1.5">
                                    {reasons.map((r) => {
                                      const cfg = REVIEW_REASON_LABELS[r]
                                      return (
                                        <span
                                          key={r}
                                          className={cn(
                                            'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10.5px] font-semibold',
                                            cfg.tone === 'danger' &&
                                              'bg-[#FEE2E2] text-[#B91C1C]',
                                            cfg.tone === 'warn' &&
                                              'bg-[#FEF3C7] text-[#92400E]',
                                            cfg.tone === 'info' &&
                                              'bg-[#EEF5FF] text-[#1C71EF]',
                                          )}
                                        >
                                          {cfg.tone === 'danger' && (
                                            <AlertTriangle className="h-3 w-3" />
                                          )}
                                          {cfg.label}
                                        </span>
                                      )
                                    })}
                                    {typeof item.confidence === 'number' && (
                                      <span className="rounded-full bg-[#F4F2EC] px-2 py-0.5 text-[10.5px] text-[#52525B] tabular-nums">
                                        Konfidenz {Math.round(item.confidence * 100)} %
                                      </span>
                                    )}
                                    <span className="text-[10.5px] text-[#A1A1AA] tabular-nums">
                                      rev {item.itemRevision ?? 1}
                                    </span>
                                  </div>
                                )}

                                {item.note && (
                                  <p className="text-[12.5px] leading-relaxed text-[#52525B]">
                                    {item.note}
                                  </p>
                                )}

                                {/* Evidence chips */}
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
                                            item.factId,
                                          )
                                        }
                                        className="inline-flex items-center gap-1.5 rounded-full border border-[#E6E3DC] bg-[#FBFAF7] px-2.5 py-1 text-[11.5px] text-[#3F3F46] hover:border-[#1C71EF] hover:text-[#1C71EF] cursor-pointer"
                                      >
                                        {ev.type === 'photo' ? (
                                          <>
                                            <Camera className="h-3 w-3 text-[#1C71EF]" />
                                            <span className="max-w-[190px] truncate">
                                              {ev.file ?? ev.text ?? 'Belegfoto'}
                                            </span>
                                          </>
                                        ) : (
                                          <>
                                            <Mic className="h-3 w-3 text-[#1C71EF]" />
                                            <span className="max-w-[230px] truncate">
                                              {ev.timestamp ? `${ev.timestamp} ` : ''}
                                              {ev.quote ? `„${ev.quote}“` : ev.text}
                                            </span>
                                          </>
                                        )}
                                      </button>
                                    ))}
                                  </div>
                                )}

                                <PlannerOnly block className="space-y-2.5">
                                {/* Image item: show attachment slots & max_attachments */}
                                {item.type === 'Image' && (
                                  <div className="space-y-1.5">
                                    {item.parts && item.parts.length > 0 ? (
                                      item.parts.map((part) => (
                                        <div
                                          key={part.part_id}
                                          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#ECE9E1] bg-[#FBFAF7] px-3 py-2 text-[12px]"
                                        >
                                          <span className="font-medium text-[#3F3F46]">
                                            {part.label}
                                          </span>
                                          <span className="text-[#71717A] tabular-nums">
                                            {part.attachment_ids.length}
                                            {part.max_attachments ? ` / ${part.max_attachments}` : ''}{' '}
                                            Anhänge
                                          </span>
                                        </div>
                                      ))
                                    ) : null}
                                    {item.status === 'missing' && isHakItem(item) && (
                                        <button
                                          type="button"
                                          onClick={onSimulateHakPhoto}
                                          className="shopify-pill-btn text-[12px] text-[#1C71EF] border-[#BFDBFE] bg-[#EEF5FF]/60"
                                        >
                                          <Camera className="h-3.5 w-3.5" />
                                          <span>Demo: HAK-Foto zuordnen</span>
                                        </button>
                                      )}
                                  </div>
                                )}

                                {/* Radio editor: sends exact selected_part_id UUID (never display text!) */}
                                {item.type === 'Radio' &&
                                  (item.parts && item.parts.length > 0 ? (
                                    <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                                      {item.parts.map((part) => {
                                        const isSelected =
                                          item.selectedPartId === part.part_id ||
                                          item.value === part.label
                                        return (
                                          <button
                                            key={part.part_id}
                                            type="button"
                                            onClick={() => {
                                              onPatchItem(
                                                item,
                                                {
                                                  action: 'set_value',
                                                  actor: 'planner',
                                                  selected_part_id: part.part_id,
                                                },
                                                part.label,
                                              )
                                              setExpandedId(null)
                                            }}
                                            className={cn(
                                              'rounded-full border px-2.5 py-1 text-[12px] transition-colors cursor-pointer',
                                              isSelected
                                                ? 'border-[#1C71EF] bg-[#1C71EF] font-medium text-white'
                                                : 'border-[#E6E3DC] bg-white text-[#3F3F46] hover:border-[#1C71EF]',
                                            )}
                                          >
                                            {part.label}
                                          </button>
                                        )
                                      })}
                                    </div>
                                  ) : item.options ? (
                                    <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                                      {item.options.map((opt) => (
                                        <button
                                          key={opt}
                                          type="button"
                                          onClick={() => {
                                            onPatchItem(
                                              item,
                                              {
                                                action: 'set_value',
                                                actor: 'planner',
                                                text_value: opt,
                                              },
                                              opt,
                                            )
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
                                  ) : null)}

                                {/* Checkbox editor: sends exact part_id UUID + checked boolean */}
                                {item.type === 'Checkbox' && item.parts && item.parts.length > 0 && (
                                  <div className="flex flex-wrap items-center gap-2 pt-0.5">
                                    {item.parts.map((part) => {
                                      const checked = Boolean(part.checked)
                                      return (
                                        <button
                                          key={part.part_id}
                                          type="button"
                                          onClick={() => {
                                            const nextChecked = !checked
                                            const nextLabels = (item.parts ?? [])
                                              .map((p) =>
                                                p.part_id === part.part_id
                                                  ? { ...p, checked: nextChecked }
                                                  : p,
                                              )
                                              .filter((p) => p.checked)
                                              .map((p) => p.label)
                                            onPatchItem(
                                              item,
                                              {
                                                action: 'set_value',
                                                actor: 'planner',
                                                part_id: part.part_id,
                                                checked: nextChecked,
                                              },
                                              nextLabels.length > 0 ? nextLabels : null,
                                            )
                                          }}
                                          className={cn(
                                            'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[12px] transition-colors cursor-pointer',
                                            checked
                                              ? 'border-[#1C71EF] bg-[#EEF5FF] font-medium text-[#1C71EF]'
                                              : 'border-[#E6E3DC] bg-white text-[#3F3F46] hover:border-[#1C71EF]',
                                          )}
                                        >
                                          <span
                                            className={cn(
                                              'flex h-3.5 w-3.5 items-center justify-center rounded border',
                                              checked
                                                ? 'border-[#1C71EF] bg-[#1C71EF] text-white'
                                                : 'border-[#C8C4BC]',
                                            )}
                                          >
                                            {checked && <Check className="h-2.5 w-2.5" />}
                                          </span>
                                          <span>{part.label}</span>
                                        </button>
                                      )
                                    })}
                                  </div>
                                )}

                                {/* Freetext editor */}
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
                                        if (draftText.trim()) {
                                          onPatchItem(
                                            item,
                                            {
                                              action: 'set_value',
                                              actor: 'planner',
                                              text_value: draftText.trim(),
                                            },
                                            draftText.trim(),
                                          )
                                        }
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

                                {/* Signature editor: ONLY action: "sign" with signer_name — NEVER an AI auto-fill button! */}
                                {item.type === 'Signature' && (
                                  <div className="rounded-xl border border-[#ECE9E1] bg-[#FBFAF7] p-3 space-y-2">
                                    <div className="flex items-center justify-between text-[11.5px] text-[#52525B]">
                                      <span className="inline-flex items-center gap-1.5 font-medium text-[#1B1D20]">
                                        <PenTool className="h-3.5 w-3.5 text-[#1C71EF]" />
                                        Manuelle Signatur ({item.signingPersonType ?? 'Customer'})
                                      </span>
                                      <span className="text-[#8A8A8A]">Kein KI Auto-Fill</span>
                                    </div>
                                    <div className="flex items-center gap-2">
                                      <input
                                        type="text"
                                        value={signerDraft}
                                        onChange={(e) => setSignerDraft(e.target.value)}
                                        placeholder="Vor- und Nachname Unterzeichner…"
                                        className="h-8 flex-1 rounded-full border border-[#E6E3DC] bg-white px-3 text-[12.5px] focus:border-[#1C71EF] focus:outline-none"
                                      />
                                      <button
                                        type="button"
                                        disabled={!signerDraft.trim()}
                                        onClick={() => {
                                          const name = signerDraft.trim()
                                          if (!name) return
                                          onPatchItem(
                                            item,
                                            {
                                              action: 'sign',
                                              actor:
                                                item.signingPersonType === 'Customer'
                                                  ? 'homeowner'
                                                  : 'planner',
                                              signer_name: name,
                                            },
                                            name,
                                          )
                                          setExpandedId(null)
                                        }}
                                        className="shopify-primary-pill px-3 py-1 text-[12px] disabled:opacity-45"
                                      >
                                        <Check className="h-3.5 w-3.5" />
                                        Signieren
                                      </button>
                                    </div>
                                  </div>
                                )}

                                </PlannerOnly>

                                {/* 1-click conflict resolution: photo | transcript side by side.
                                    Outside PlannerOnly so consultants can still open the evidence;
                                    the pick buttons gate themselves. */}
                                {item.status === 'conflict' && (
                                  <ConflictSideBySide
                                    item={item}
                                    onPickSide={(target, side: ConflictSide) => {
                                      const choice = conflictChoiceFor(target, side)
                                      if (!choice) return
                                      onResolveConflict(
                                        target.id,
                                        choice.value,
                                        choice.label,
                                        choice.selectedPartId,
                                      )
                                    }}
                                    onInspectEvidence={(ev, secondary) =>
                                      onInspectEvidence(ev, item.label, secondary, item.factId)
                                    }
                                  />
                                )}
                                <PlannerOnly block className="space-y-2.5">
                                {item.status === 'conflict' && item.conflictOptions && (
                                  <div className="flex flex-wrap items-center gap-1.5 pt-1">
                                    {item.conflictOptions
                                      .filter(
                                        (option) =>
                                          option.label !== conflictChoiceFor(item, 'photo')?.label &&
                                          option.label !==
                                            conflictChoiceFor(item, 'transcript')?.label,
                                      )
                                      .map((option) => (
                                        <button
                                          key={option.label}
                                          type="button"
                                          onClick={() =>
                                            onResolveConflict(
                                              item.id,
                                              option.value,
                                              option.label,
                                              option.selectedPartId,
                                            )
                                          }
                                          className="shopify-pill-btn px-3 py-1 text-[12px]"
                                        >
                                          <span>{option.label}</span>
                                        </button>
                                      ))}
                                  </div>
                                )}

                                {/* Item-scoped Lock / Unlock & Mark N/A controls */}
                                {item.type !== 'Signature' && (
                                  <div className="flex flex-wrap items-center gap-2 pt-1 text-[11.5px]">
                                    {item.lockedByUser && (
                                      <button
                                        type="button"
                                        onClick={() =>
                                          onPatchItem(item, {
                                            action: 'unlock',
                                            actor: 'planner',
                                          })
                                        }
                                        className="inline-flex items-center gap-1 text-[#52525B] hover:text-[#1C71EF] cursor-pointer"
                                      >
                                        <Unlock className="h-3 w-3" />
                                        <span>Entsperren (KI erlauben)</span>
                                      </button>
                                    )}
                                    {item.status !== 'not_applicable' && (
                                      <button
                                        type="button"
                                        onClick={() => {
                                          onPatchItem(
                                            item,
                                            {
                                              action: 'mark_not_applicable',
                                              actor: 'planner',
                                            },
                                            null,
                                          )
                                          setExpandedId(null)
                                        }}
                                        className="inline-flex items-center gap-1 text-[#71717A] hover:text-[#1B1D20] cursor-pointer"
                                      >
                                        <Ban className="h-3 w-3" />
                                        <span>Nicht zutreffend</span>
                                      </button>
                                    )}
                                  </div>
                                )}
                                </PlannerOnly>
                              </div>
                            )}
                          </li>
                        )
                      })}
                    </ul>
                  </div>
                ))}
              </div>
            )
          })}
        </div>

        {/* Calm Shopify ledger footer */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#ECE9E1] bg-[#FBFAF7] px-5 py-3 text-[12.5px] text-[#52525B]">
          <span>100 % Belegquote (Zero False Prefills · D3 setzt kein „filled“)</span>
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
