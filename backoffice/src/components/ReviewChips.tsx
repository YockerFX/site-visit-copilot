import { AlertTriangle, CheckCircle2, Eye, FileX, GitCompareArrows, HelpCircle, ShieldCheck } from 'lucide-react'
import type { ReactNode } from 'react'
import { CONFIDENCE_WORDS, confidenceBand } from '@/lib/attention'
import { cn } from '@/lib/utils'
import type { ItemStatus } from '@/types/visit'

const CHIP = 'inline-flex shrink-0 items-center gap-1 rounded-full border border-[#E4E4E7] bg-[#F4F4F5] px-2 py-0.5 text-[12px] font-medium leading-5'

/** Status is always icon plus word on a neutral chip, never colour alone. Only the icon carries colour. */
export function StatusChip({ status, noEvidence }: { status: ItemStatus; noEvidence?: boolean }) {
  if (status === 'filled' && noEvidence) {
    return (
      <span className={cn(CHIP, 'text-[#3F3F46]')}>
        <FileX className="h-3.5 w-3.5 text-[#E5533F]" aria-hidden />
        Ohne Beleg
      </span>
    )
  }
  const map: Record<ItemStatus, { icon: ReactNode; word: string }> = {
    filled: { icon: <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" aria-hidden />, word: 'Ausgefüllt' },
    missing: { icon: <HelpCircle className="h-3.5 w-3.5 text-[#D97706]" aria-hidden />, word: 'Fehlt' },
    conflict: { icon: <GitCompareArrows className="h-3.5 w-3.5 text-[#E5533F]" aria-hidden />, word: 'Konflikt' },
    needs_human: { icon: <Eye className="h-3.5 w-3.5 text-[#0284C7]" aria-hidden />, word: 'Prüfung nötig' },
  }
  const m = map[status]
  return (
    <span className={cn(CHIP, 'text-[#3F3F46]')}>
      {m.icon}
      {m.word}
    </span>
  )
}

/** Three bands with an action word; the exact number is only a tooltip. */
export function ConfidenceChip({ confidence }: { confidence: number | null }) {
  const band = confidenceBand(confidence)
  if (!band || confidence === null) return null
  const word = CONFIDENCE_WORDS[band]
  const iconCls = { sure: 'text-[#10B981]', check: 'text-[#D97706]', unsure: 'text-[#E5533F]' }[band]
  const Icon = band === 'sure' ? ShieldCheck : band === 'check' ? Eye : AlertTriangle
  return (
    <span
      className={cn(CHIP, 'bg-white text-[#6B6B73]')}
      title={`Konfidenz ${Math.round(confidence * 100)} %`}
      aria-label={`Konfidenz: ${word}`}
    >
      <Icon className={cn('h-3.5 w-3.5', iconCls)} aria-hidden />
      {word}
    </span>
  )
}
