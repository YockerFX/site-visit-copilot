import { useState } from 'react'
import {
  Activity,
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Copy,
  FileText,
  Mail,
  MoreHorizontal,
  Pencil,
  Phone,
  Plus,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  X,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { TEAM_OWNERS } from '@/data/demoVisits'
import type { VisitRecord } from '@/types/visit'

interface RightSidebarProps {
  visit: VisitRecord
  onChangeOwner: (ownerId: string) => void
  onUpdateNotes: (notes: string) => void
  onAddTag: (tag: string) => void
  onRemoveTag: (tag: string) => void
  onOpenFollowUpModal: () => void
  onSwitchToSupport: () => void
  onExportJson: () => void
  onOpenHouseBrief: () => void
  onNotify: (message: string) => void
}

export function RightSidebar({
  visit,
  onChangeOwner,
  onUpdateNotes,
  onAddTag,
  onRemoveTag,
  onOpenFollowUpModal,
  onSwitchToSupport,
  onExportJson,
  onOpenHouseBrief,
  onNotify,
}: RightSidebarProps) {
  const [editingNotes, setEditingNotes] = useState(false)
  const [draftNotes, setDraftNotes] = useState(visit.notes)
  const [tagInput, setTagInput] = useState('')
  const [showBriefDetails, setShowBriefDetails] = useState(false)

  const currentOwner =
    TEAM_OWNERS.find((o) => o.id === visit.currentOwnerId) ?? TEAM_OWNERS[0]
  const openFlags = visit.flags.filter((f) => !f.resolved)
  const highFlags = openFlags.filter((f) => f.level === 'high').length
  const filledCount = visit.items.filter((i) => i.status === 'filled').length
  const completionPct = Math.round((filledCount / Math.max(visit.items.length, 1)) * 100)

  function handleSaveNotes() {
    onUpdateNotes(draftNotes.trim())
    setEditingNotes(false)
  }

  function handleTagKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter' && tagInput.trim()) {
      e.preventDefault()
      onAddTag(tagInput.trim())
      setTagInput('')
    }
  }

  function copyAddress() {
    const full = `${visit.customer.street}, ${visit.customer.postalCode} ${visit.customer.city}`
    navigator.clipboard
      ?.writeText(full)
      .then(() => onNotify(`Objektadresse kopiert: ${full}`))
      .catch(() => onNotify('Kopieren fehlgeschlagen: Zwischenablage nicht verfügbar'))
  }

  return (
    <aside className="space-y-6 lg:pl-2">
      {/* 0. Zuständigkeit & Übergabe (Instant clarity on WHO owns this visit & HOW it entered) */}
      <div className="space-y-2.5 border-b border-[#E4E4E7] pb-5">
        <div className="flex items-center justify-between">
          <h3 className="text-[13.5px] font-semibold text-[#1B1D20]">Zuständigkeit & Stand</h3>
          {visit.submissionCompleteness === 'exception' ? (
            <span className="inline-flex items-center gap-1 rounded-full bg-[#F4F4F5] px-2 py-0.5 text-[11px] font-semibold text-[#92400E]">
              <AlertCircle className="h-3 w-3" />
              Praxis-Ausnahme
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 rounded-full bg-[#F4F4F5] px-2 py-0.5 text-[11px] font-semibold text-[#047857]">
              <ShieldCheck className="h-3 w-3" />
              Vollständig
            </span>
          )}
        </div>

        <div className="rounded-[10px] border border-[#E4E4E7] bg-white p-3.5 space-y-2.5">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#1B1D20] text-[11.5px] font-semibold text-[#FDFDFB]">
              {currentOwner.initials}
            </span>
            <div className="min-w-0">
              <p className="text-[11px] font-medium text-[#6B6B73]">Aktueller Besitzer</p>
              <p className="truncate text-[13px] font-semibold text-[#1B1D20]">
                {currentOwner.name} · {currentOwner.roleLabel}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap gap-1.5 pt-1 border-t border-[#E4E4E7]">
            <button
              type="button"
              onClick={() => onChangeOwner('cs-lisa')}
              className={cn(
                'rounded-full px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer',
                visit.currentOwnerId === 'cs-lisa'
                  ? 'bg-[#F4F4F5] text-[#3F3F46]'
                  : 'bg-[#F4F4F5] text-[#3F3F46] hover:bg-[#E4E4E7]',
              )}
            >
              → CS (Lisa)
            </button>
            <button
              type="button"
              onClick={() => onChangeOwner('planner-christoph')}
              className={cn(
                'rounded-full px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer',
                visit.currentOwnerId === 'planner-christoph'
                  ? 'bg-[#F4F4F5] text-[#92400E]'
                  : 'bg-[#F4F4F5] text-[#3F3F46] hover:bg-[#E4E4E7]',
              )}
            >
              → Planung (Christoph)
            </button>
            <button
              type="button"
              onClick={() => onChangeOwner('sales-jonas')}
              className={cn(
                'rounded-full px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer',
                visit.currentOwnerId === 'sales-jonas'
                  ? 'bg-[#F4F4F5] text-[#075985]'
                  : 'bg-[#F4F4F5] text-[#3F3F46] hover:bg-[#E4E4E7]',
              )}
            >
              → Angebot (Jonas)
            </button>
          </div>
        </div>
      </div>

      {/* 1. Notizen */}
      <div className="space-y-2 border-b border-[#E4E4E7] pb-5">
        <div className="flex items-center justify-between">
          <h3 className="text-[13.5px] font-semibold text-[#1B1D20]">Interne Notizen</h3>
          <button
            type="button"
            onClick={() => {
              setDraftNotes(visit.notes)
              setEditingNotes((p) => !p)
            }}
            className="flex h-7 w-7 items-center justify-center rounded-full text-[#6B6B73] hover:bg-[#E4E4E7] hover:text-[#1B1D20] cursor-pointer"
            title="Notiz bearbeiten"
            aria-label="Notiz bearbeiten"
          >
            {visit.notes ? <Pencil className="h-3.5 w-3.5" /> : <Plus className="h-4 w-4" />}
          </button>
        </div>

        {editingNotes ? (
          <div className="space-y-2">
            <textarea
              rows={3}
              value={draftNotes}
              onChange={(e) => setDraftNotes(e.target.value)}
              className="w-full rounded-[10px] border border-[#A1A1AA] bg-white p-2.5 text-[13px] text-[#1B1D20] focus:border-[#1B1D20]"
              placeholder="Interne Übergabe-Notiz..."
            />
            <div className="flex justify-end gap-1.5">
              <button
                type="button"
                onClick={() => setEditingNotes(false)}
                className="shopify-pill-btn px-3 py-1 text-[12px]"
              >
                Abbrechen
              </button>
              <button
                type="button"
                onClick={handleSaveNotes}
                className="shopify-primary-pill px-3 py-1 text-[12px]"
              >
                <Check className="h-3.5 w-3.5" />
                Speichern
              </button>
            </div>
          </div>
        ) : (
          <p className="text-[13px] leading-relaxed text-[#3F3F46]">
            {visit.notes || 'Keine internen Notizen hinterlegt.'}
          </p>
        )}
      </div>

      {/* 2. Kunde */}
      <div className="space-y-2.5 border-b border-[#E4E4E7] pb-5">
        <div className="flex items-center justify-between">
          <h3 className="text-[13.5px] font-semibold text-[#1B1D20]">Kunde</h3>
          <button
            type="button"
            onClick={onOpenFollowUpModal}
            className="flex h-7 w-7 items-center justify-center rounded-full text-[#6B6B73] hover:bg-[#E4E4E7] hover:text-[#1B1D20] cursor-pointer"
            title="Kunden-Aktionen"
            aria-label="Kunden-Aktionen"
          >
            <MoreHorizontal className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-0.5 text-[13px]">
          <button
            type="button"
            onClick={() => onNotify(`Kundenakte ${visit.customer.projectCode} (${visit.customer.name})`)}
            className="block text-left font-medium text-[#1B1D20] hover:underline cursor-pointer"
          >
            {visit.customer.name}
          </button>
          <p className="text-[#1B1D20]">{visit.customer.visitCountLabel}</p>
        </div>

        <div className="space-y-1 pt-1 text-[13px]">
          <a
            href={`mailto:${visit.customer.email}`}
            className="flex items-center gap-1.5 text-[#1B1D20] hover:underline"
          >
            <Mail className="h-3.5 w-3.5 shrink-0 text-[#6B6B73]" />
            <span className="truncate">{visit.customer.email}</span>
          </a>
          <a
            href={`tel:${visit.customer.phone.replace(/\s+/g, '')}`}
            className="flex items-center gap-1.5 text-[#3F3F46] hover:text-[#1B1D20]"
          >
            <Phone className="h-3.5 w-3.5 shrink-0 text-[#6B6B73]" />
            <span>{visit.customer.phone}</span>
          </a>
          <p className="pt-0.5 text-[12px] text-[#6B6B73]">
            Letzter Kontakt: <span className="font-medium text-[#3F3F46]">{visit.customer.lastContactedLabel}</span>
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5 pt-1">
          <button
            type="button"
            onClick={onSwitchToSupport}
            className="rounded-full border border-[#E4E4E7] bg-white px-2.5 py-1 text-[11.5px] font-medium text-[#3F3F46] hover:bg-[#F4F4F5] cursor-pointer"
          >
            CS-Klärung öffnen
          </button>
          <button
            type="button"
            onClick={onOpenFollowUpModal}
            className="rounded-full border border-[#E4E4E7] bg-white px-2.5 py-1 text-[11.5px] font-medium text-[#3F3F46] hover:bg-[#F4F4F5] cursor-pointer"
          >
            Foto-Link senden
          </button>
        </div>
      </div>

      {/* 3. Objektadresse & Gebäudedaten */}
      <div className="space-y-2 border-b border-[#E4E4E7] pb-5">
        <div className="flex items-center justify-between">
          <h3 className="text-[13.5px] font-semibold text-[#1B1D20]">Objektadresse</h3>
          <button
            type="button"
            onClick={copyAddress}
            className="flex h-7 w-7 items-center justify-center rounded-full text-[#6B6B73] hover:bg-[#E4E4E7] hover:text-[#1B1D20] cursor-pointer"
            title="Adresse kopieren"
            aria-label="Adresse kopieren"
          >
            <Copy className="h-3.5 w-3.5" />
          </button>
        </div>
        <div className="space-y-0.5 text-[13px] leading-snug text-[#3F3F46]">
          <p className="font-medium text-[#1B1D20]">{visit.customer.name}</p>
          <p>{visit.customer.street}</p>
          <p>
            {visit.customer.postalCode} {visit.customer.city}
          </p>
          <p>{visit.customer.country}</p>
        </div>

        <div className="mt-2.5 grid grid-cols-2 gap-1.5 rounded-[10px] bg-white p-2.5 border border-[#E4E4E7] text-[12px]">
          <div>
            <span className="text-[#6B6B73]">Baujahr</span>
            <p className="font-semibold text-[#1B1D20] tabular-nums">{visit.customer.buildingYear}</p>
          </div>
          <div>
            <span className="text-[#6B6B73]">Wohnfläche</span>
            <p className="font-semibold text-[#1B1D20] tabular-nums">
              {visit.customer.livingAreaSqm} m²
            </p>
          </div>
          <div className="col-span-2 pt-1 border-t border-[#E4E4E7]">
            <span className="text-[#6B6B73]">Objekt & Eigentum</span>
            <p className="font-medium text-[#1B1D20]">
              {visit.customer.buildingType} · {visit.customer.ownership}
            </p>
          </div>
        </div>
      </div>

      {/* 4. Zuständiger Berater (Vor Ort) */}
      <div className="space-y-2 border-b border-[#E4E4E7] pb-5">
        <h3 className="text-[13.5px] font-semibold text-[#1B1D20]">Berater vor Ort</h3>
        <div className="flex items-start justify-between gap-2 text-[13px]">
          <div className="flex items-start gap-2.5">
            <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#1B1D20] text-[11px] font-semibold text-[#FDFDFB]">
              UL
            </span>
            <div>
              <p className="font-medium text-[#1B1D20]">{visit.consultant.name}</p>
              <p className="text-[12px] text-[#6B6B73]">{visit.consultant.syncStatus}</p>
            </div>
          </div>
          <span className="inline-flex items-center gap-1 rounded-full bg-[#F4F4F5] px-2 py-0.5 text-[11px] font-medium text-[#047857]">
            <span className="h-1.5 w-1.5 rounded-full bg-[#047857]" />
            {visit.consultant.lastSync}
          </span>
        </div>
      </div>

      {/* 5. Analyse & Qualität */}
      <div className="space-y-3 border-b border-[#E4E4E7] pb-5">
        <h3 className="text-[13.5px] font-semibold text-[#1B1D20]">Analyse & Qualität</h3>

        <dl className="space-y-2.5 text-[13px]">
          <div className="flex items-center justify-between gap-2">
            <dt className="flex items-center gap-2 text-[#3F3F46]">
              {highFlags > 0 ? (
                <ShieldAlert className="h-4 w-4 text-[#C2371F]" />
              ) : (
                <ShieldCheck className="h-4 w-4 text-[#047857]" />
              )}
              <span>Risikostufe</span>
            </dt>
            <dd
              className={cn(
                'font-semibold',
                highFlags > 0 ? 'text-[#C2371F]' : 'text-[#047857]',
              )}
            >
              {highFlags > 0 ? `Hoch (${highFlags} kritisch)` : 'Niedrig'}
            </dd>
          </div>

          <div className="flex items-center justify-between gap-2">
            <dt className="flex items-center gap-2 text-[#3F3F46]">
              <CheckCircle2 className="h-4 w-4 text-[#6B6B73]" />
              <span>Vollständigkeit</span>
            </dt>
            <dd className="font-medium text-[#1B1D20] tabular-nums">
              {completionPct} % ({filledCount}/{visit.items.length})
            </dd>
          </div>

          <div className="flex items-center justify-between gap-2">
            <dt className="flex items-center gap-2 text-[#3F3F46]">
              <ShieldCheck className="h-4 w-4 text-[#6B6B73]" />
              <span>Belegquote</span>
            </dt>
            <dd className="font-medium text-[#047857]">100 % verifiziert</dd>
          </div>

          <div className="flex items-center justify-between gap-2">
            <dt className="flex items-center gap-2 text-[#3F3F46]">
              <Clock className="h-4 w-4 text-[#6B6B73]" />
              <span>Zeitersparnis</span>
            </dt>
            <dd className="font-medium text-[#1B1D20] tabular-nums">
              ~{visit.timeSavedMinutes} Min. / Besuch
            </dd>
          </div>

          <div className="flex items-center justify-between gap-2">
            <dt className="flex items-center gap-2 text-[#3F3F46]">
              <Activity className="h-4 w-4 text-[#6B6B73]" />
              <span>Pipeline-Modus</span>
            </dt>
            <dd className="text-[#3F3F46]">4-stufig (Gemini)</dd>
          </div>
        </dl>

        <button
          type="button"
          onClick={() => setShowBriefDetails((p) => !p)}
          className="inline-flex items-center gap-1 text-[13px] font-medium text-[#1B1D20] hover:underline cursor-pointer"
        >
          <span>5-Minuten-Objektbrief anzeigen</span>
          {showBriefDetails ? (
            <ChevronUp className="h-3.5 w-3.5" />
          ) : (
            <ChevronDown className="h-3.5 w-3.5" />
          )}
        </button>

        {showBriefDetails && (
          <div className="rounded-[10px] border border-[#E4E4E7] bg-white p-3 text-[12.5px] space-y-2">
            <p className="font-semibold text-[#1B1D20]">{visit.houseBrief.headline}</p>
            <ul className="list-disc space-y-1 pl-4 text-[#3F3F46]">
              {visit.houseBrief.topTakeaways.map((point) => (
                <li key={point}>{point}</li>
              ))}
            </ul>
            <button
              type="button"
              onClick={onOpenHouseBrief}
              className="inline-flex items-center gap-1 text-[12px] font-medium text-[#1B1D20] hover:underline cursor-pointer"
            >
              <UserCheck className="h-3.5 w-3.5" />
              <span>Vollständigen Brief öffnen</span>
            </button>
          </div>
        )}
      </div>

      {/* 6. Tags */}
      <div className="space-y-2.5 border-b border-[#E4E4E7] pb-5">
        <div className="flex items-center justify-between">
          <h3 className="text-[13.5px] font-semibold text-[#1B1D20]">Tags</h3>
          <Pencil className="h-3.5 w-3.5 text-[#6B6B73]" />
        </div>

        <input
          type="text"
          value={tagInput}
          onChange={(e) => setTagInput(e.target.value)}
          onKeyDown={handleTagKeyDown}
          placeholder="Tag hinzufügen + Enter..."
          className="h-9 w-full rounded-[10px] border border-[#A1A1AA] bg-white px-3 text-[13px] text-[#1B1D20] placeholder:text-[#6B6B73] focus:border-[#1B1D20]"
        />

        <div className="flex flex-wrap gap-1.5">
          {visit.tags.map((tag) => (
            <span
              key={tag}
              className="inline-flex items-center gap-1 rounded-lg bg-[#E4E4E7] px-2.5 py-1 text-[12px] font-medium text-[#3F3F46]"
            >
              <span>{tag}</span>
              <button
                type="button"
                onClick={() => onRemoveTag(tag)}
                className="rounded-full p-0.5 text-[#6B6B73] hover:bg-[#A1A1AA] hover:text-[#1B1D20] cursor-pointer"
                aria-label={`Tag ${tag} entfernen`}
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      </div>

      {/* 7. Dokumente & Exporte */}
      <div className="space-y-2.5">
        <h3 className="text-[13.5px] font-semibold text-[#1B1D20]">Dokumente & Exporte</h3>
        <ul className="space-y-2 text-[13px]">
          {visit.documents.map((doc) => (
            <li key={doc.code} className="flex items-center justify-between gap-2">
              <button
                type="button"
                onClick={() => {
                  if (doc.format === 'JSON') {
                    onExportJson()
                  } else if (doc.format === 'PDF') {
                    onOpenHouseBrief()
                  } else {
                    onNotify(`Reonic-Synchronisation (${doc.code}): Checkliste bereit zur Übergabe.`)
                  }
                }}
                className="inline-flex items-center gap-1.5 font-medium text-[#1B1D20] hover:underline cursor-pointer truncate"
                title={doc.title}
              >
                <FileText className="h-3.5 w-3.5 shrink-0 text-[#6B6B73]" />
                <span className="truncate">{doc.code}</span>
              </button>
              <span className="shrink-0 text-[12px] text-[#6B6B73]">{doc.date}</span>
            </li>
          ))}
        </ul>
      </div>
    </aside>
  )
}
