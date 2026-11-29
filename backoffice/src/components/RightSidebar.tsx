import { useState } from 'react'
import { PlannerOnly } from '@/components/PlannerOnly'
import {
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Copy,
  Pencil,
  Plus,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import type { VisitRecord } from '@/types/visit'

interface RightSidebarProps {
  visit: VisitRecord
  onUpdateNotes: (notes: string) => void
  onAddTag: (tag: string) => void
  onRemoveTag: (tag: string) => void
  onExportJson: () => void
  onOpenHouseBrief: () => void
  onNotify: (message: string) => void
}

export function RightSidebar({
  visit,
  onUpdateNotes,
  onAddTag,
  onRemoveTag,
  onExportJson,
  onOpenHouseBrief,
  onNotify,
}: RightSidebarProps) {
  const [editingNotes, setEditingNotes] = useState(false)
  const [draftNotes, setDraftNotes] = useState(visit.notes)
  const [tagInput, setTagInput] = useState('')
  const [showDetails, setShowDetails] = useState(false)

  const visibleItems = visit.items.filter((i) => i.visible !== false && i.status !== 'hidden')
  const openFlags = visit.flags.filter((f) => !f.resolved && f.level !== 'info').length
  const filledCount = visibleItems.filter(
    (i) => i.status === 'filled' || i.status === 'not_applicable',
  ).length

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
    if (!navigator.clipboard) {
      onNotify('Kopieren fehlgeschlagen')
      return
    }
    navigator.clipboard.writeText(full).then(
      () => onNotify(`Adresse kopiert: ${full}`),
      () => onNotify('Kopieren fehlgeschlagen'),
    )
  }

  return (
    <aside className="space-y-6 lg:pl-4">
      {/* Notizen (exact Shopify right rail calm feel) */}
      <div className="space-y-2 border-b border-[#E6E3DC] pb-5">
        <div className="flex items-center justify-between">
          <h3 className="text-[13.5px] font-semibold text-[#1B1D20]">Notizen</h3>
          <button
            type="button"
            onClick={() => {
              setDraftNotes(visit.notes)
              setEditingNotes((p) => !p)
            }}
            className="flex h-7 w-7 items-center justify-center rounded-full text-[#71717A] hover:bg-[#ECE9E1] hover:text-[#1B1D20] cursor-pointer"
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
              className="w-full rounded-2xl border border-[#D5D1C8] bg-white p-2.5 text-[13px] text-[#1B1D20] focus:border-[#1C71EF] focus:outline-none"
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
          <p className="text-[13px] leading-relaxed text-[#52525B]">
            {visit.notes || 'Keine Notizen'}
          </p>
        )}
      </div>

      {/* Kunde */}
      <div className="space-y-1.5 border-b border-[#E6E3DC] pb-5 text-[13px]">
        <h3 className="pb-1 text-[13.5px] font-semibold text-[#1B1D20]">Kunde</h3>
        <button
          type="button"
          onClick={() => onNotify(`Projekt ${visit.customer.projectCode}`)}
          className="block font-medium text-[#1C71EF] hover:underline cursor-pointer"
        >
          {visit.customer.name}
        </button>
        <p className="text-[#71717A]">{visit.customer.visitCountLabel}</p>
        <a
          href={`mailto:${visit.customer.email}`}
          className="block pt-1 text-[#1C71EF] hover:underline truncate"
        >
          {visit.customer.email}
        </a>
        <a href={`tel:${visit.customer.phone.replace(/\s+/g, '')}`} className="block text-[#52525B]">
          {visit.customer.phone}
        </a>
      </div>

      {/* Objektadresse */}
      <div className="space-y-1 border-b border-[#E6E3DC] pb-5 text-[13px] text-[#52525B]">
        <div className="flex items-center justify-between pb-1">
          <h3 className="text-[13.5px] font-semibold text-[#1B1D20]">Objektadresse</h3>
          <button
            type="button"
            onClick={copyAddress}
            className="flex h-7 w-7 items-center justify-center rounded-full text-[#71717A] hover:bg-[#ECE9E1] cursor-pointer"
            aria-label="Adresse kopieren"
          >
            <Copy className="h-3.5 w-3.5" />
          </button>
        </div>
        <p className="text-[#1B1D20]">{visit.customer.street}</p>
        <p>
          {visit.customer.postalCode} {visit.customer.city}
        </p>
        <p className="pt-1 text-[12px] text-[#8A8A8A]">
          {visit.customer.buildingType} · Bj. {visit.customer.buildingYear} ·{' '}
          {visit.customer.livingAreaSqm} m²
        </p>
      </div>

      {/* Übersicht (mirrors Shopify "Conversion") */}
      <div className="space-y-3 border-b border-[#E6E3DC] pb-5 text-[13px]">
        <h3 className="text-[13.5px] font-semibold text-[#1B1D20]">Übersicht</h3>

        <dl className="space-y-2">
          <div className="flex items-center justify-between">
            <dt className="flex items-center gap-2 text-[#52525B]">
              <ShieldCheck className="h-4 w-4 text-[#71717A]" />
              <span>Offene Punkte</span>
            </dt>
            <dd className={cn('font-medium', openFlags > 0 ? 'text-[#B45309]' : 'text-[#10B981]')}>
              {openFlags > 0 ? `${openFlags} offen` : 'Keine'}
            </dd>
          </div>
          <div className="flex items-center justify-between">
            <dt className="flex items-center gap-2 text-[#52525B]">
              <Sparkles className="h-4 w-4 text-[#71717A]" />
              <span>Checkliste</span>
            </dt>
            <dd className="font-medium text-[#1B1D20] tabular-nums">
              {filledCount}/{visibleItems.length} belegt
            </dd>
          </div>
          <div className="flex items-center justify-between">
            <dt className="flex items-center gap-2 text-[#52525B]">
              <Clock className="h-4 w-4 text-[#71717A]" />
              <span>Zeitersparnis</span>
            </dt>
            <dd className="text-[#52525B] tabular-nums">~{visit.timeSavedMinutes} Min.</dd>
          </div>
        </dl>

        <button
          type="button"
          onClick={() => setShowDetails((p) => !p)}
          className="inline-flex items-center gap-1 text-[12.5px] font-medium text-[#52525B] hover:text-[#1B1D20] cursor-pointer"
        >
          <span>Alle Details anzeigen</span>
          {showDetails ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
        </button>

        {showDetails && (
          <div className="space-y-2 pt-1 text-[12.5px] text-[#52525B]">
            <p>
              <span className="text-[#8A8A8A]">Berater vor Ort:</span> {visit.consultant.name}
            </p>
            <p>
              <span className="text-[#8A8A8A]">Letzter Kontakt:</span>{' '}
              {visit.customer.lastContactedLabel}
            </p>
            <button
              type="button"
              onClick={onOpenHouseBrief}
              className="font-medium text-[#1C71EF] hover:underline cursor-pointer"
            >
              5-Minuten-Objektbrief öffnen →
            </button>
          </div>
        )}
      </div>

      {/* Tags */}
      <div className="space-y-2.5 border-b border-[#E6E3DC] pb-5">
        <h3 className="text-[13.5px] font-semibold text-[#1B1D20]">Tags</h3>
        <input
          type="text"
          value={tagInput}
          onChange={(e) => setTagInput(e.target.value)}
          onKeyDown={handleTagKeyDown}
          placeholder="Tag hinzufügen..."
          className="h-9 w-full rounded-xl border border-[#E6E3DC] bg-white px-3 text-[13px] text-[#1B1D20] placeholder:text-[#A1A1AA] focus:border-[#1C71EF] focus:outline-none"
        />
        <div className="flex flex-wrap gap-1.5">
          {visit.tags.map((tag) => (
            <span
              key={tag}
              className="inline-flex items-center gap-1 rounded-full bg-[#ECE9E1] px-2.5 py-0.5 text-[12px] text-[#3F3F46]"
            >
              <span>{tag}</span>
              <button
                type="button"
                onClick={() => onRemoveTag(tag)}
                className="text-[#8A8A8A] hover:text-[#1B1D20] cursor-pointer"
                aria-label={`Tag ${tag} entfernen`}
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      </div>

      {/* Dokumente */}
      <div className="space-y-2 text-[13px]">
        <h3 className="text-[13.5px] font-semibold text-[#1B1D20]">Dokumente</h3>
        <ul className="space-y-1.5">
          {visit.documents.map((doc) => (
            <li key={doc.code} className="flex items-center justify-between gap-2">
              <PlannerOnly>
              <button
                type="button"
                onClick={() => {
                  if (doc.format === 'JSON') onExportJson()
                  else if (doc.format === 'PDF') onOpenHouseBrief()
                  else onNotify(`${doc.code}: Bereit zur Übergabe an Reonic.`)
                }}
                className="font-medium text-[#1C71EF] hover:underline cursor-pointer"
              >
                {doc.code}
              </button>
              </PlannerOnly>
              <span className="text-[12px] text-[#8A8A8A]">{doc.date}</span>
            </li>
          ))}
        </ul>
      </div>
    </aside>
  )
}
