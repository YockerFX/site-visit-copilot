import { useState, useRef } from 'react'
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Expand,
  Image as ImageIcon,
  Plus,
  Upload,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import type { EvidenceItem, PhotoRecord, PhotoSlotDef } from '@/types/visit'

interface PhotoSlotsCardProps {
  slots: PhotoSlotDef[]
  photos: PhotoRecord[]
  hasHakPhoto: boolean
  onSimulateHakPhoto: () => void
  onUploadLocalPhoto: (file: File) => void
  onInspectEvidence: (evidence: EvidenceItem, title: string) => void
}

type PhotoFilter = 'all' | 'flagged' | 'missing'

export function PhotoSlotsCard({
  slots,
  photos,
  hasHakPhoto,
  onSimulateHakPhoto,
  onUploadLocalPhoto,
  onInspectEvidence,
}: PhotoSlotsCardProps) {
  const [filter, setFilter] = useState<PhotoFilter>('all')
  const fileInputRef = useRef<HTMLInputElement>(null)

  const filledSlotIds = new Set(photos.map((p) => p.slotId))
  const missingSlots = slots.filter((s) => s.required && !filledSlotIds.has(s.id))
  const flaggedPhotos = photos.filter((p) => !p.quality.ok || Boolean(p.riskBadge))

  const visiblePhotos =
    filter === 'all'
      ? photos
      : filter === 'flagged'
        ? flaggedPhotos
        : []

  const showMissingSlots = filter === 'all' || filter === 'missing'

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-[#E5E5E5] bg-white text-[#1A1A1A] shadow-2xs">
            <ImageIcon className="h-4 w-4" />
          </span>
          <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1A1A1A]">
            Vor-Ort-Fotos & Checklisten-Slots
          </h2>
          <span className="rounded-full bg-[#EDEDED] px-2.5 py-0.5 text-[12px] font-medium text-[#4A4A4A] tabular-nums">
            {photos.length} Fotos · {slots.length - missingSlots.length}/{slots.length} Slots
          </span>
        </div>

        <div className="flex items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) {
                onUploadLocalPhoto(file)
                e.target.value = ''
              }
            }}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="shopify-pill-btn px-3 py-1 text-[12px]"
          >
            <Upload className="h-3.5 w-3.5 text-[#555555]" />
            <span>Foto hochladen</span>
          </button>
        </div>
      </div>

      <div className="shopify-card overflow-hidden">
        {/* Filter bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#EFEFEF] px-4 py-2.5">
          <div className="flex items-center gap-1">
            {(
              [
                { id: 'all', label: `Alle (${photos.length})` },
                { id: 'flagged', label: `Auffällig / Risiko (${flaggedPhotos.length})` },
                { id: 'missing', label: `Fehlende Slots (${missingSlots.length})` },
              ] as Array<{ id: PhotoFilter; label: string }>
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilter(tab.id)}
                className={cn(
                  'rounded-full px-3 py-1 text-[12px] font-medium transition-colors cursor-pointer',
                  filter === tab.id
                    ? 'bg-[#1A1A1A] text-white'
                    : 'text-[#616161] hover:bg-[#F3F3F3] hover:text-[#1A1A1A]',
                )}
              >
                {tab.label}
              </button>
            ))}
          </div>
          <span className="text-[11px] text-[#737373]">
            EXIF/GPS beim Upload automatisch entfernt
          </span>
        </div>

        <div className="p-4">
          <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
            {/* Missing required slots shown first so planner spots gaps immediately */}
            {showMissingSlots &&
              missingSlots.map((slot) => (
                <div
                  key={slot.id}
                  className="flex flex-col justify-between rounded-2xl border-2 border-dashed border-[#D8D8D8] bg-[#FAFAFA] p-4"
                >
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="rounded-md bg-[#FEF3C7] px-2 py-0.5 text-[11px] font-semibold text-[#92400E]">
                        Pflicht-Slot fehlt
                      </span>
                      <span className="text-[11px] text-[#8A8A8A]">{slot.blockName}</span>
                    </div>
                    <div className="flex h-24 items-center justify-center rounded-xl bg-white/80 border border-[#EAEAEA]">
                      <Camera className="h-7 w-7 text-[#A3A3A3]" />
                    </div>
                    <div>
                      <p className="text-[13px] font-semibold text-[#1A1A1A]">{slot.label}</p>
                      <p className="text-[12px] text-[#616161]">{slot.hint}</p>
                    </div>
                  </div>

                  <div className="mt-3 flex flex-col gap-1.5">
                    {slot.id === 'slot_hak' && !hasHakPhoto && (
                      <button
                        type="button"
                        onClick={onSimulateHakPhoto}
                        className="shopify-primary-pill justify-center py-1.5 text-[12px]"
                      >
                        <Plus className="h-3.5 w-3.5" />
                        <span>Demo: HAK-Foto von Uwe</span>
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => fileInputRef.current?.click()}
                      className="shopify-pill-btn justify-center py-1 text-[12px]"
                    >
                      <Upload className="h-3 w-3" />
                      <span>Manuell hochladen</span>
                    </button>
                  </div>
                </div>
              ))}

            {/* Captured photos */}
            {visiblePhotos.map((photo) => (
              <div
                key={photo.file}
                className="group flex flex-col overflow-hidden rounded-2xl border border-[#E6E6E6] bg-white transition-shadow hover:shadow-md"
              >
                <button
                  type="button"
                  onClick={() =>
                    onInspectEvidence(
                      {
                        type: 'photo',
                        fact_id: `photo-${photo.file}`,
                        file: photo.file,
                        url: photo.url,
                        text: photo.aiSummary,
                        highlightLabel: photo.riskBadge ?? photo.slotLabel,
                      },
                      `${photo.slotLabel} — ${photo.file}`,
                    )
                  }
                  className="relative aspect-[4/3] w-full overflow-hidden bg-[#F2F2F2] cursor-pointer"
                >
                  <img
                    src={photo.url}
                    alt={photo.slotLabel}
                    loading="lazy"
                    className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-103"
                  />

                  {/* Top overlay badges */}
                  <div className="absolute left-2.5 top-2.5 flex flex-wrap gap-1.5">
                    {photo.riskBadge && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#1A1A1A]/85 px-2.5 py-0.5 text-[11px] font-semibold text-white backdrop-blur-xs">
                        <AlertTriangle className="h-3 w-3 text-[#FBBF24]" />
                        {photo.riskBadge}
                      </span>
                    )}
                  </div>

                  {/* Quality badge top-right */}
                  <div className="absolute right-2.5 top-2.5">
                    {photo.quality.ok ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-white/92 px-2 py-0.5 text-[11px] font-semibold text-[#15803D] shadow-xs">
                        <CheckCircle2 className="h-3 w-3" />
                        OK
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#FEE2E2]/95 px-2 py-0.5 text-[11px] font-semibold text-[#B91C1C] shadow-xs">
                        <AlertTriangle className="h-3 w-3" />
                        {photo.quality.issues[0] ?? 'Qualität'}
                      </span>
                    )}
                  </div>

                  {/* Hover zoom indicator */}
                  <div className="absolute bottom-2 right-2 flex h-7 w-7 items-center justify-center rounded-full bg-black/55 text-white opacity-0 transition-opacity group-hover:opacity-100">
                    <Expand className="h-3.5 w-3.5" />
                  </div>
                </button>

                <div className="flex flex-1 flex-col justify-between p-3">
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-[13px] font-semibold text-[#1A1A1A]">
                        {photo.slotLabel}
                      </span>
                      <span className="shrink-0 text-[11px] text-[#8A8A8A] tabular-nums">
                        {photo.capturedAt}
                      </span>
                    </div>
                    <p className="mt-1 line-clamp-2 text-[12px] leading-snug text-[#616161]">
                      {photo.aiSummary}
                    </p>
                  </div>

                  <div className="mt-2.5 flex items-center justify-between border-t border-[#F3F3F3] pt-2 text-[11px] text-[#737373]">
                    <span className="truncate font-mono text-[10.5px]">{photo.file}</span>
                    <span className="shrink-0 font-medium text-[#4A4A4A]">
                      {photo.linkedItemIds.length} Feld{photo.linkedItemIds.length === 1 ? '' : 'er'}
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {filter === 'missing' && missingSlots.length === 0 && (
            <div className="py-6 text-center text-[13px] text-[#616161]">
              Alle Pflicht-Foto-Slots sind vollständig belegt.
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
