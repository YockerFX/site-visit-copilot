import { useState } from 'react'
import {
  Activity,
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
  Sparkles,
  UserCheck,
  X,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import type { VisitRecord } from '@/types/visit'

interface RightSidebarProps {
  visit: VisitRecord
  onUpdateNotes: (notes: string) => void
  onAddTag: (tag: string) => void
  onRemoveTag: (tag: string) => void
  onOpenFollowUpModal: () => void
  onExportJson: () => void
  onOpenHouseBrief: () => void
  onNotify: (message: string) => void
}

export function RightSidebar({
  visit,
  onUpdateNotes,
  onAddTag,
  onRemoveTag,
  onOpenFollowUpModal,
  onExportJson,
  onOpenHouseBrief,
  onNotify,
}: RightSidebarProps) {
  const [editingNotes, setEditingNotes] = useState(false)
  const [draftNotes, setDraftNotes] = useState(visit.notes)
  const [tagInput, setTagInput] = useState('')
  const [showBriefDetails, setShowBriefDetails] = useState(false)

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
    navigator.clipboard?.writeText(full).catch(() => {})
    onNotify(`Objektadresse kopiert: ${full}`)
  }

  return (
    <aside className="space-y-6 lg:pl-2">
      {/* 1. Notizen (mirrors Shopify top-right "Notizen +") */}
      <div className="space-y-2 border-b border-[#EAEAEA] pb-5">
        <div className="flex items-center justify-between">
          <h3 className="text-[13.5px] font-semibold text-[#1A1A1A]">Notizen</h3>
          <button
            type="button"
            onClick={() => {
              setDraftNotes(visit.notes)
              setEditingNotes((p) => !p)
            }}
            className="flex h-7 w-7 items-center justify-center rounded-full text-[#616161] hover:bg-[#EBEBEB] hover:text-[#1A1A1A] cursor-pointer"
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
              className="w-full rounded-xl border border-[#D4D4D4] bg-white p-2.5 text-[13px] text-[#1A1A1A] focus:border-[#1A1A1A] focus:outline-none"
              placeholder="Interne Planer-Notiz..."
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
          <p className="text-[13px] leading-relaxed text-[#4A4A4A]">
            {visit.notes || 'Keine internen Notizen hinterlegt.'}
          </p>
        )}
      </div>

      {/* 2. Kunde (mirrors Shopify "Kunde" with blue links) */}
      <div className="space-y-2.5 border-b border-[#EAEAEA] pb-5">
        <div className="flex items-center justify-between">
          <h3 className="text-[13.5px] font-semibold text-[#1A1A1A]">Kunde</h3>
          <button
            type="button"
            onClick={onOpenFollowUpModal}
            className="flex h-7 w-7 items-center justify-center rounded-full text-[#616161] hover:bg-[#EBEBEB] hover:text-[#1A1A1A] cursor-pointer"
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
            className="block text-left font-medium text-[#2563EB] hover:underline cursor-pointer"
          >
            {visit.customer.name}
          </button>
          <p className="text-[#2563EB]">{visit.customer.visitCountLabel}</p>
        </div>

        <div className="space-y-1 pt-1 text-[13px]">
          <a
            href={`mailto:${visit.customer.email}`}
            className="flex items-center gap-1.5 text-[#2563EB] hover:underline"
          >
            <Mail className="h-3.5 w-3.5 shrink-0 text-[#616161]" />
            <span className="truncate">{visit.customer.email}</span>
          </a>
          <a
            href={`tel:${visit.customer.phone.replace(/\s+/g, '')}`}
            className="flex items-center gap-1.5 text-[#4A4A4A] hover:text-[#1A1A1A]"
          >
            <Phone className="h-3.5 w-3.5 shrink-0 text-[#616161]" />
            <span>{visit.customer.phone}</span>
          </a>
        </div>

        <div className="flex flex-wrap gap-1.5 pt-1">
          <button
            type="button"
            onClick={onOpenFollowUpModal}
            className="rounded-full border border-[#E2E2E2] bg-white px-2.5 py-1 text-[11.5px] font-medium text-[#303030] hover:bg-[#F5F5F5] cursor-pointer"
          >
            Foto-Link senden
          </button>
          <button
            type="button"
            onClick={() => onNotify(`Rückruf-Erinnerung für ${visit.customer.name} erstellt.`)}
            className="rounded-full border border-[#E2E2E2] bg-white px-2.5 py-1 text-[11.5px] font-medium text-[#303030] hover:bg-[#F5F5F5] cursor-pointer"
          >
            Rückruf planen
          </button>
        </div>
      </div>

      {/* 3. Objektadresse & Gebäudedaten (mirrors Shopify "Lieferadresse / Rechnungsadresse") */}
      <div className="space-y-2 border-b border-[#EAEAEA] pb-5">
        <div className="flex items-center justify-between">
          <h3 className="text-[13.5px] font-semibold text-[#1A1A1A]">Objektadresse</h3>
          <button
            type="button"
            onClick={copyAddress}
            className="flex h-7 w-7 items-center justify-center rounded-full text-[#616161] hover:bg-[#EBEBEB] hover:text-[#1A1A1A] cursor-pointer"
            title="Adresse kopieren"
            aria-label="Adresse kopieren"
          >
            <Copy className="h-3.5 w-3.5" />
          </button>
        </div>
        <div className="space-y-0.5 text-[13px] leading-snug text-[#4A4A4A]">
          <p className="font-medium text-[#1A1A1A]">{visit.customer.name}</p>
          <p>{visit.customer.street}</p>
          <p>
            {visit.customer.postalCode} {visit.customer.city}
          </p>
          <p>{visit.customer.country}</p>
        </div>

        <div className="mt-2.5 grid grid-cols-2 gap-1.5 rounded-xl bg-white p-2.5 border border-[#EAEAEA] text-[12px]">
          <div>
            <span className="text-[#8A8A8A]">Baujahr</span>
            <p className="font-semibold text-[#1A1A1A] tabular-nums">{visit.customer.buildingYear}</p>
          </div>
          <div>
            <span className="text-[#8A8A8A]">Wohnfläche</span>
            <p className="font-semibold text-[#1A1A1A] tabular-nums">
              {visit.customer.livingAreaSqm} m²
            </p>
          </div>
          <div className="col-span-2 pt-1 border-t border-[#F2F2F2]">
            <span className="text-[#8A8A8A]">Objekt & Eigentum</span>
            <p className="font-medium text-[#1A1A1A]">
              {visit.customer.buildingType} · {visit.customer.ownership}
            </p>
          </div>
        </div>
      </div>

      {/* 4. Zuständiger Berater (Vor Ort) */}
      <div className="space-y-2 border-b border-[#EAEAEA] pb-5">
        <h3 className="text-[13.5px] font-semibold text-[#1A1A1A]">Berater vor Ort</h3>
        <div className="flex items-start justify-between gap-2 text-[13px]">
          <div className="flex items-start gap-2.5">
            <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#1A1A1A] text-[11px] font-semibold text-white">
              UL
            </span>
            <div>
              <p className="font-medium text-[#1A1A1A]">{visit.consultant.name}</p>
              <p className="text-[12px] text-[#616161]">{visit.consultant.device}</p>
            </div>
          </div>
          <span className="inline-flex items-center gap-1 rounded-full bg-[#ECFDF3] px-2 py-0.5 text-[11px] font-medium text-[#15803D]">
            <span className="h-1.5 w-1.5 rounded-full bg-[#16A34A]" />
            {visit.consultant.lastSync}
          </span>
        </div>
      </div>

      {/* 5. Projekt- & Risiko-Übersicht (mirrors Shopify "Conversion" metrics table!) */}
      <div className="space-y-3 border-b border-[#EAEAEA] pb-5">
        <h3 className="text-[13.5px] font-semibold text-[#1A1A1A]">Analyse & Qualität</h3>

        <dl className="space-y-2.5 text-[13px]">
          <div className="flex items-center justify-between gap-2">
            <dt className="flex items-center gap-2 text-[#4A4A4A]">
              {highFlags > 0 ? (
                <ShieldAlert className="h-4 w-4 text-[#B91C1C]" />
              ) : (
                <ShieldCheck className="h-4 w-4 text-[#15803D]" />
              )}
              <span>Risikostufe</span>
            </dt>
            <dd
              className={cn(
                'font-semibold',
                highFlags > 0 ? 'text-[#B91C1C]' : 'text-[#15803D]',
              )}
            >
              {highFlags > 0 ? `Hoch (${highFlags} kritisch)` : 'Niedrig'}
            </dd>
          </div>

          <div className="flex items-center justify-between gap-2">
            <dt className="flex items-center gap-2 text-[#4A4A4A]">
              <CheckCircle2 className="h-4 w-4 text-[#616161]" />
              <span>Vollständigkeit</span>
            </dt>
            <dd className="font-medium text-[#1A1A1A] tabular-nums">
              {completionPct} % ({filledCount}/{visit.items.length})
            </dd>
          </div>

          <div className="flex items-center justify-between gap-2">
            <dt className="flex items-center gap-2 text-[#4A4A4A]">
              <Sparkles className="h-4 w-4 text-[#616161]" />
              <span>Belegquote</span>
            </dt>
            <dd className="font-medium text-[#15803D]">100 % verifiziert</dd>
          </div>

          <div className="flex items-center justify-between gap-2">
            <dt className="flex items-center gap-2 text-[#4A4A4A]">
              <Clock className="h-4 w-4 text-[#616161]" />
              <span>Zeitersparnis</span>
            </dt>
            <dd className="font-medium text-[#1A1A1A] tabular-nums">
              ~{visit.timeSavedMinutes} Min. / Besuch
            </dd>
          </div>

          <div className="flex items-center justify-between gap-2">
            <dt className="flex items-center gap-2 text-[#4A4A4A]">
              <Activity className="h-4 w-4 text-[#616161]" />
              <span>Pipeline-Modus</span>
            </dt>
            <dd className="text-[#4A4A4A]">4-stufig (Gemini)</dd>
          </div>
        </dl>

        <button
          type="button"
          onClick={() => setShowBriefDetails((p) => !p)}
          className="inline-flex items-center gap-1 text-[13px] font-medium text-[#1A1A1A] hover:underline cursor-pointer"
        >
          <span>5-Minuten-Objektbrief anzeigen</span>
          {showBriefDetails ? (
            <ChevronUp className="h-3.5 w-3.5" />
          ) : (
            <ChevronDown className="h-3.5 w-3.5" />
          )}
        </button>

        {showBriefDetails && (
          <div className="rounded-xl border border-[#E5E5E5] bg-white p-3 text-[12.5px] space-y-2">
            <p className="font-semibold text-[#1A1A1A]">{visit.houseBrief.headline}</p>
            <ul className="list-disc space-y-1 pl-4 text-[#4A4A4A]">
              {visit.houseBrief.topTakeaways.map((point) => (
                <li key={point}>{point}</li>
              ))}
            </ul>
            <button
              type="button"
              onClick={onOpenHouseBrief}
              className="inline-flex items-center gap-1 text-[12px] font-medium text-[#2563EB] hover:underline cursor-pointer"
            >
              <UserCheck className="h-3.5 w-3.5" />
              <span>Vollständigen Brief öffnen</span>
            </button>
          </div>
        )}
      </div>

      {/* 6. Tags (mirrors Shopify "Tags" with pencil + input + pills) */}
      <div className="space-y-2.5 border-b border-[#EAEAEA] pb-5">
        <div className="flex items-center justify-between">
          <h3 className="text-[13.5px] font-semibold text-[#1A1A1A]">Tags</h3>
          <Pencil className="h-3.5 w-3.5 text-[#737373]" />
        </div>

        <input
          type="text"
          value={tagInput}
          onChange={(e) => setTagInput(e.target.value)}
          onKeyDown={handleTagKeyDown}
          placeholder="Tag hinzufügen + Enter..."
          className="h-9 w-full rounded-xl border border-[#DCDCDC] bg-white px-3 text-[13px] text-[#1A1A1A] placeholder:text-[#9A9A9A] focus:border-[#1A1A1A] focus:outline-none"
        />

        <div className="flex flex-wrap gap-1.5">
          {visit.tags.map((tag) => (
            <span
              key={tag}
              className="inline-flex items-center gap-1 rounded-lg bg-[#EAEAEA] px-2.5 py-1 text-[12px] font-medium text-[#303030]"
            >
              <span>{tag}</span>
              <button
                type="button"
                onClick={() => onRemoveTag(tag)}
                className="rounded-full p-0.5 text-[#737373] hover:bg-[#D8D8D8] hover:text-[#1A1A1A] cursor-pointer"
                aria-label={`Tag ${tag} entfernen`}
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      </div>

      {/* 7. Dokumente & Exporte (mirrors Shopify "MwSt.-Rechnungen INV-DE-386") */}
      <div className="space-y-2.5">
        <h3 className="text-[13.5px] font-semibold text-[#1A1A1A]">Dokumente & Exporte</h3>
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
                className="inline-flex items-center gap-1.5 font-medium text-[#2563EB] hover:underline cursor-pointer truncate"
                title={doc.title}
              >
                <FileText className="h-3.5 w-3.5 shrink-0 text-[#616161]" />
                <span className="truncate">{doc.code}</span>
              </button>
              <span className="shrink-0 text-[12px] text-[#616161]">{doc.date}</span>
            </li>
          ))}
        </ul>
      </div>
    </aside>
  )
}
