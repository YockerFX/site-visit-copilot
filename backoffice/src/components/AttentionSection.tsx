import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertTriangle, CheckCircle2, Info, Loader2, Send, ShieldAlert, ShieldCheck } from 'lucide-react'
import { ConflictCard } from '@/components/ConflictCard'
import type { ConflictSource } from '@/components/ConflictCard'
import { EvidenceThumb } from '@/components/EvidenceThumb'
import { ConfidenceChip, StatusChip } from '@/components/ReviewChips'
import {
  buildAttention,
  entryEvidence,
  entryTitle,
  formatValue,
  isFlagHandled,
  primaryEvidence,
} from '@/lib/attention'
import type { AttentionEntry } from '@/lib/attention'
import { cn } from '@/lib/utils'
import type { ChecklistItem, EvidenceItem, VisitFlag, VisitRecord, VisitReviewStatus } from '@/types/visit'

interface Props {
  visit: VisitRecord
  onInspect: (primary: EvidenceItem, title: string, secondary?: EvidenceItem) => void
  onCloseEvidence: () => void
  onResolveConflict: (item: ChecklistItem, value: string | string[], source: ConflictSource, reason?: string) => void
  onConfirmItem: (item: ChecklistItem) => void
  onRequestPhoto: (item: ChecklistItem, note: string) => Promise<boolean>
  onAcknowledgeFlag: (flag: VisitFlag, note: string) => void
  isRerunning: boolean
  /** Consultants may read but not act on planner-only items. */
  readOnly?: boolean
  /** Demo mode only: stands in for Uwe adding the missing photo. */
  onSimulatePhoto?: () => void
}

const BTN = 'cursor-pointer rounded-full px-3.5 py-1.5 text-[13px] font-medium transition-colors disabled:cursor-not-allowed disabled:bg-[#F4F4F5] disabled:text-[#6B6B73]'
const DARK = `${BTN} bg-[#1B1D20] text-[#FDFDFB] hover:bg-[#2E3136]`
const LIGHT = `${BTN} bg-[#F4F4F5] text-[#3F3F46] hover:bg-[#E4E4E7] hover:text-[#1B1D20]`

function isTypingTarget(t: EventTarget | null): boolean {
  const el = t as HTMLElement | null
  return Boolean(el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT' || el.isContentEditable))
}

function RequestControl({
  item,
  visit,
  onRequestPhoto,
}: {
  item: ChecklistItem
  visit: VisitRecord
  onRequestPhoto: Props['onRequestPhoto']
}) {
  const [open, setOpen] = useState(false)
  const [note, setNote] = useState(`Bitte ${item.label} fotografieren.`)
  const [busy, setBusy] = useState(false)
  const partIds = item.partIds ?? []
  const request = visit.requests?.find((r) => r.partId !== undefined && partIds.includes(r.partId))

  if (request?.status === 'requested') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-[#E4E4E7] bg-[#F4F4F5] px-2 py-0.5 text-[12px] font-medium text-[#3F3F46]">
        <Send className="h-3.5 w-3.5" aria-hidden />
        Angefordert
      </span>
    )
  }
  if (request?.status === 'received' && item.status === 'missing') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-[#E4E4E7] bg-[#F4F4F5] px-2 py-0.5 text-[12px] font-medium text-[#047857]">
        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
        Foto erhalten, wird verarbeitet
      </span>
    )
  }
  if (!open) {
    return (
      <button type="button" className={LIGHT} onClick={() => setOpen(true)}>
        Bei Uwe anfordern
      </button>
    )
  }
  return (
    <div className="flex w-full flex-wrap items-center gap-2">
      <input
        aria-label="Hinweis an Uwe"
        value={note}
        maxLength={300}
        onChange={(e) => setNote(e.target.value)}
        className="min-w-[220px] flex-1 rounded-lg border border-[#D4D4D8] bg-white px-2 py-1.5 text-[13px]"
      />
      <button
        type="button"
        disabled={busy}
        className={DARK}
        onClick={async () => {
          setBusy(true)
          const ok = await onRequestPhoto(item, note)
          setBusy(false)
          if (ok) setOpen(false)
        }}
      >
        Senden
      </button>
      <button type="button" className={LIGHT} onClick={() => setOpen(false)}>
        Abbrechen
      </button>
    </div>
  )
}

function FlagLevelChip({ flag }: { flag: VisitFlag }) {
  const cfg =
    flag.level === 'high'
      ? { cls: 'text-[#C2371F]', icon: <ShieldAlert className="h-3.5 w-3.5 text-[#E5533F]" aria-hidden />, word: 'Kritisch' }
      : flag.level === 'medium'
        ? { cls: 'text-[#3F3F46]', icon: <AlertTriangle className="h-3.5 w-3.5 text-[#D97706]" aria-hidden />, word: 'Warnung' }
        : { cls: 'text-[#3F3F46]', icon: <Info className="h-3.5 w-3.5 text-[#0284C7]" aria-hidden />, word: 'Hinweis' }
  return (
    <span className={cn('inline-flex items-center gap-1 rounded-full border border-[#E4E4E7] bg-[#F4F4F5] px-2 py-0.5 text-[12px] font-medium', cfg.cls)}>
      {cfg.icon}
      {cfg.word}
    </span>
  )
}

const STEPS: Array<{ key: keyof VisitRecord['progress']; label: string }> = [
  { key: 'triage', label: 'Foto-Triage' },
  { key: 'facts', label: 'Fakten' },
  { key: 'fill', label: 'Befüllung' },
  { key: 'crosscheck', label: 'Cross-Check' },
]
const STATE_WORD = { done: 'fertig', running: 'läuft', pending: 'wartet', error: 'Fehler' } as const

function PipelineStrip({ visit, isRerunning }: { visit: VisitRecord; isRerunning: boolean }) {
  return (
    <ol aria-label="Pipeline" className="flex flex-wrap items-center gap-1.5 text-[12px] text-[#1B1D20]">
      {STEPS.map((s) => {
        const state = visit.progress[s.key]
        return (
          <li key={s.key} className="inline-flex items-center gap-1 rounded-full border border-[#E4E4E7] bg-[#F4F4F5] px-2 py-0.5 font-medium tabular-nums">
            {state === 'done' ? (
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden />
            ) : state === 'error' ? (
              <AlertTriangle className="h-3.5 w-3.5" aria-hidden />
            ) : (
              <Loader2 className={cn('h-3.5 w-3.5', state === 'running' && 'animate-spin')} aria-hidden />
            )}
            {s.label}: {STATE_WORD[state]}
          </li>
        )
      })}
      {isRerunning && <li className="font-semibold">Neuberechnung läuft …</li>}
    </ol>
  )
}

/** Approve gate; lives in the page header so it is always visible. Disabled while regulatory flags are unacknowledged. */
export function ApproveControl({ visit, onChangeReviewStatus, readOnly }: { visit: VisitRecord; onChangeReviewStatus: (status: VisitReviewStatus) => void; readOnly?: boolean }) {
  const regulatory = visit.flags.filter((f) => (f.regulatory ?? f.level === 'high') && f.status !== 'dismissed' && !(f.resolved && f.status === undefined))
  const blocking = regulatory.filter((f) => !isFlagHandled(f))
  if (visit.reviewStatus === 'approved') {
    return (
      <div className="flex items-center gap-2">
        <span className="inline-flex items-center gap-1 rounded-full border border-[#E4E4E7] bg-[#F4F4F5] px-2.5 py-1 text-[13px] font-medium text-[#047857]">
          <ShieldCheck className="h-4 w-4" aria-hidden />
          Freigegeben
        </span>
        <button type="button" className={LIGHT} disabled={readOnly} onClick={() => onChangeReviewStatus('needs_review')}>
          Freigabe zurücknehmen
        </button>
      </div>
    )
  }
  const blocked = blocking.length > 0
  return (
    <div className="flex flex-col items-end gap-1">
      <button
        type="button"
        disabled={blocked || readOnly}
        title={readOnly ? 'Nur Planer dürfen Besuche freigeben.' : undefined}
        onClick={() => onChangeReviewStatus('approved')}
        className={cn(DARK, (blocked || readOnly) && 'cursor-not-allowed border border-[#E4E4E7] bg-[#F4F4F5] text-[#A1A1AA] hover:bg-[#F4F4F5]')}
      >
        Besuch freigeben
      </button>
      {blocked && (
        <p role="status" className="text-[12px] font-medium text-[#C2371F]">
          {blocking.length === 1
            ? '1 regulatorischer Hinweis ist noch nicht quittiert.'
            : `${blocking.length} regulatorische Hinweise sind noch nicht quittiert.`}
        </p>
      )}
    </div>
  )
}

export function AttentionSection(props: Props) {
  const { visit, onInspect, onCloseEvidence, onResolveConflict, onConfirmItem, onRequestPhoto, onAcknowledgeFlag, onSimulatePhoto, isRerunning, readOnly } = props
  const entries = useMemo(() => buildAttention(visit), [visit])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [ackOpenId, setAckOpenId] = useState<string | null>(null)
  const [ackNote, setAckNote] = useState('')


  const openEvidence = useCallback(
    (entry: AttentionEntry) => {
      const evidence = entryEvidence(entry)
      const primary = primaryEvidence(evidence)
      if (!primary) return
      const secondary =
        entry.kind === 'conflict'
          ? evidence.find((e) => e.type !== primary.type)
          : undefined
      onInspect(primary, entryTitle(entry), secondary)
    },
    [onInspect],
  )

  // j/k move through the attention list, Enter opens the evidence, Esc closes it.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.metaKey || e.ctrlKey || e.altKey) return
      if (e.key === 'Escape') {
        onCloseEvidence()
        setSelectedId(null)
        return
      }
      if (isTypingTarget(e.target)) return
      const idx = entries.findIndex((en) => en.id === selectedId)
      if (e.key === 'j' || e.key === 'k') {
        if (entries.length === 0) return
        const next = e.key === 'j' ? Math.min(entries.length - 1, idx + 1) : Math.max(0, idx < 0 ? 0 : idx - 1)
        setSelectedId(entries[next].id)
        document.getElementById(`attention-${entries[next].id}`)?.scrollIntoView({ block: 'center', behavior: 'smooth' })
        e.preventDefault()
      } else if (e.key === 'Enter' && idx >= 0) {
        const target = e.target as HTMLElement
        if (target.closest('button, a, input, select, textarea')) return
        openEvidence(entries[idx])
        e.preventDefault()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [entries, selectedId, openEvidence, onCloseEvidence])

  function renderEntry(entry: AttentionEntry) {
    const evidence = entryEvidence(entry)
    const primary = primaryEvidence(evidence)
    const selected = entry.id === selectedId
    const linkedItem = entry.kind === 'flag' ? visit.items.find((i) => i.id === entry.flag.itemId) : entry.item
    const canRequest = linkedItem?.type === 'Image' && (entry.kind === 'missing' || (entry.kind === 'flag' && !evidence.some((e) => e.type === 'photo')))

    return (
      <li
        key={entry.id}
        id={`attention-${entry.id}`}
        data-attention-row
        tabIndex={0}
        aria-current={selected ? 'true' : undefined}
        onFocus={() => setSelectedId(entry.id)}
        onClick={() => setSelectedId(entry.id)}
        className={cn(
          'relative px-4 py-3 focus-visible:outline-offset-[-2px]',
          entry.kind === 'flag' && entry.flag.level === 'high' && 'border-l-[3px] border-l-[#E5533F] pl-[13px]',
          selected
            ? 'bg-[#FAFAFA] before:absolute before:inset-y-0 before:-left-px before:w-[3px] before:bg-[#1B1D20]'
            : 'bg-white hover:bg-[#FAFAFA]',
        )}
      >
        <div className="flex gap-3">
          {/* An empty required slot has nothing to prove; every other row shows its evidence or "Kein Beleg". */}
          {!(entry.kind === 'missing' && !primary) && (
            <div className="shrink-0">
              <EvidenceThumb
                evidence={primary}
                sourceNote={entry.kind !== 'flag' ? entry.item.note : undefined}
                onOpen={() => openEvidence(entry)}
              />
            </div>
          )}
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex flex-wrap items-center gap-1.5">
              {entry.kind === 'flag' ? (
                <>
                  <FlagLevelChip flag={entry.flag} />
                  {entry.regulatory && (
                    <span className="rounded-full border border-[#D4D4D8] px-2 py-0.5 text-[12px] font-medium text-[#1B1D20]">
                      Regulatorisch{entry.flag.ruleCode ? ` · ${entry.flag.ruleCode}` : ''}
                    </span>
                  )}
                  {isFlagHandled(entry.flag) && (
                    <span className="inline-flex items-center gap-1 rounded-full border border-[#E4E4E7] bg-[#F4F4F5] px-2 py-0.5 text-[12px] font-medium text-[#047857]">
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden />
                      Quittiert
                    </span>
                  )}
                </>
              ) : (
                <>
                  <StatusChip status={entry.item.status} />
                  <ConfidenceChip confidence={entry.item.confidence} />
                </>
              )}
              {linkedItem && canRequest && !readOnly && linkedItem.status !== 'filled' && (
                <RequestControl item={linkedItem} visit={visit} onRequestPhoto={onRequestPhoto} />
              )}
            </div>
            <h3 className="text-[14px] font-semibold tracking-[-0.01em] text-[#1B1D20]">{entryTitle(entry)}</h3>
            {entry.kind === 'flag' ? (
              <p className="text-[13px] text-[#1B1D20]">{entry.flag.text}</p>
            ) : (
              formatValue(entry.item) && <p className="text-[14px] text-[#1B1D20]">{formatValue(entry.item)}</p>
            )}
            {entry.kind === 'flag' && entry.flag.acknowledgedBy && (
              <p className="text-[12px] text-[#3F3F46]">
                Quittiert von {entry.flag.acknowledgedBy}
                {entry.flag.acknowledgedAt ? ` um ${entry.flag.acknowledgedAt}` : ''}
                {entry.flag.acknowledgeNote ? `: ${entry.flag.acknowledgeNote}` : ''}
              </p>
            )}

            {entry.kind === 'flag' && !isFlagHandled(entry.flag) && (
              <div className="flex flex-wrap items-center gap-2 pt-1">
                {ackOpenId === entry.id ? (
                  <>
                    <input
                      aria-label="Notiz zur Quittierung"
                      value={ackNote}
                      maxLength={300}
                      onChange={(e) => setAckNote(e.target.value)}
                      placeholder="Notiz (optional)"
                      className="min-w-[200px] flex-1 rounded-lg border border-[#D4D4D8] bg-white px-2 py-1.5 text-[13px]"
                    />
                    <button
                      type="button"
                      className={DARK}
                      disabled={readOnly}
                      title={readOnly ? 'Nur Planer dürfen Hinweise quittieren.' : undefined}
                      onClick={() => {
                        onAcknowledgeFlag(entry.flag, ackNote)
                        setAckOpenId(null)
                        setAckNote('')
                      }}
                    >
                      Quittieren
                    </button>
                    <button type="button" className={LIGHT} onClick={() => setAckOpenId(null)}>
                      Abbrechen
                    </button>
                  </>
                ) : (
                  <button type="button" className={LIGHT} onClick={() => setAckOpenId(entry.id)}>
                    Zur Kenntnis nehmen
                  </button>
                )}
              </div>
            )}

            {entry.kind === 'needs_human' && entry.item.value !== null && !entry.item.lockedByUser && (
              <div className="pt-1">
                <button type="button" className={LIGHT} onClick={() => onConfirmItem(entry.item)}>
                  Wert bestätigen
                </button>
              </div>
            )}
            {entry.kind === 'missing' && onSimulatePhoto && entry.item.type === 'Image' && (
              <div className="pt-1">
                <button type="button" className={LIGHT} onClick={onSimulatePhoto}>
                  Foto von Uwe simulieren (Demo)
                </button>
              </div>
            )}
          </div>
        </div>
        {entry.kind === 'conflict' && (
          <ConflictCard
            item={entry.item}
            onInspect={(p, s) => onInspect(p, entry.item.label, s)}
            onResolve={onResolveConflict}
          />
        )}
      </li>
    )
  }

  return (
    <section aria-label="Zu prüfen" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-[18px] font-semibold tracking-[-0.02em] text-[#1B1D20]">Zu prüfen <span className="tabular-nums text-[#6B6B73]">({entries.length})</span></h2>
          <p className="mt-0.5 text-[12px] text-[#6B6B73]">
            Reihenfolge: Regulatorisches, Konflikte, fehlende Pflichtangaben, Prüfungen. Tasten: j/k wählen, Enter Beleg, Esc schließen.
          </p>
        </div>
      </div>

      {entries.length === 0 ? (
        <p className="rounded-[10px] border border-[#E4E4E7] bg-white p-4 text-[14px] font-medium text-[#047857]">
          Nichts zu prüfen. Alle Pflichtangaben sind belegt.
        </p>
      ) : (
        <ul className="shopify-card divide-y divide-[#E4E4E7] overflow-hidden">{entries.map(renderEntry)}</ul>
      )}

      <PipelineStrip visit={visit} isRerunning={isRerunning} />
    </section>
  )
}
