import { EvidenceThumb } from '@/components/EvidenceThumb'
import { ConfidenceChip, StatusChip } from '@/components/ReviewChips'
import { formatValue, groupFilledByBlock, primaryEvidence } from '@/lib/attention'
import type { ChecklistItem, EvidenceItem, VisitRecord } from '@/types/visit'

interface Props {
  visit: VisitRecord
  onInspect: (primary: EvidenceItem, title: string, secondary?: EvidenceItem) => void
}

/** Filled items stay collapsed, grouped by checklist block; spot-check one row at a time. */
export function FilledSection({ visit, onInspect }: Props) {
  const groups = groupFilledByBlock(visit)
  const total = groups.reduce((n, g) => n + g.items.length, 0)

  const row = (item: ChecklistItem) => {
    const primary = primaryEvidence(item.evidence)
    const noEvidence = !primary && !item.note && item.source !== 'user'
    return (
      <li key={item.id} className="flex items-start gap-3 border-t border-[#E4E4E7] py-2.5 first:border-t-0">
        <div className="shrink-0">
          <EvidenceThumb
            evidence={primary}
            sourceNote={item.source === 'user' ? 'Planer-Eingabe' : item.note}
            onOpen={() => primary && onInspect(primary, item.label)}
          />
        </div>
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <StatusChip status="filled" noEvidence={noEvidence} />
            <ConfidenceChip confidence={item.confidence} />
          </div>
          <p className="text-[14px] font-semibold text-[#1B1D20]">{item.label}</p>
          <p className="text-[14px] text-[#1B1D20]">{formatValue(item)}</p>
        </div>
      </li>
    )
  }

  return (
    <details className="shopify-card p-4">
      <summary className="cursor-pointer text-[15px] font-semibold tracking-[-0.01em] text-[#1B1D20]">
        Ausgefüllt <span className="tabular-nums text-[#6B6B73]">({total})</span>
      </summary>
      <div className="mt-3 space-y-2">
        {groups.map(({ block, items }) => (
          <details key={block.id} className="rounded-[10px] border border-[#E4E4E7] px-3 py-2">
            <summary className="cursor-pointer text-[14px] font-semibold text-[#1B1D20]">
              {block.name} ({items.length})
            </summary>
            <ul className="mt-2">{items.map(row)}</ul>
          </details>
        ))}
        {groups.length === 0 && <p className="text-[13px] text-[#3F3F46]">Noch nichts ausgefüllt.</p>}
      </div>
    </details>
  )
}
