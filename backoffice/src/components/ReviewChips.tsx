import { AlertTriangle, CheckCircle2, Eye, FileX, GitCompareArrows, HelpCircle, ShieldCheck } from 'lucide-react'
import type { ReactNode } from 'react'
import { CONFIDENCE_WORDS, confidenceBand } from '@/lib/attention'
import { cn } from '@/lib/utils'
import type { ItemStatus } from '@/types/visit'

const CHIP = 'inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-[12px] font-bold leading-5'

/** Status is always icon plus word, never colour alone. */
export function StatusChip({ status, noEvidence }: { status: ItemStatus; noEvidence?: boolean }) {
  if (status === 'filled' && noEvidence) {
    return (
      <span className={cn(CHIP, 'border-[#991B1B] bg-white text-[#991B1B]')}>
        <FileX className="h-3.5 w-3.5" aria-hidden />
        Ohne Beleg
      </span>
    )
  }
  const map: Record<ItemStatus, { cls: string; icon: ReactNode; word: string }> = {
    filled: { cls: 'border-[#14532D] bg-[#DCFCE7] text-[#14532D]', icon: <CheckCircle2 className="h-3.5 w-3.5" aria-hidden />, word: 'Ausgefüllt' },
    missing: { cls: 'border-[#78350F] bg-[#FEF3C7] text-[#78350F]', icon: <HelpCircle className="h-3.5 w-3.5" aria-hidden />, word: 'Fehlt' },
    conflict: { cls: 'border-[#991B1B] bg-[#FEE2E2] text-[#991B1B]', icon: <GitCompareArrows className="h-3.5 w-3.5" aria-hidden />, word: 'Konflikt' },
    needs_human: { cls: 'border-[#1E3A8A] bg-[#DBEAFE] text-[#1E3A8A]', icon: <Eye className="h-3.5 w-3.5" aria-hidden />, word: 'Prüfung nötig' },
  }
  const m = map[status]
  return (
    <span className={cn(CHIP, m.cls)}>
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
  const cls = {
    sure: 'border-[#14532D] text-[#14532D]',
    check: 'border-[#78350F] text-[#78350F]',
    unsure: 'border-[#991B1B] text-[#991B1B]',
  }[band]
  const Icon = band === 'sure' ? ShieldCheck : band === 'check' ? Eye : AlertTriangle
  return (
    <span
      className={cn(CHIP, 'bg-white', cls)}
      title={`Konfidenz ${Math.round(confidence * 100)} %`}
      aria-label={`Konfidenz: ${word}`}
    >
      <Icon className="h-3.5 w-3.5" aria-hidden />
      {word}
    </span>
  )
}
