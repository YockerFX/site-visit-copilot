import { useRef, useState } from 'react'
import { AlertCircle, Camera, Expand, Plus, Upload } from 'lucide-react'
import { validatePhotoFile } from '@/lib/api'
import { isHakSlot } from '@/lib/checklistYAdapter'
import type { EvidenceItem, PhotoRecord, PhotoSlotDef } from '@/types/visit'
import { AuthedImg } from '@/components/AuthedImg'

interface PhotoSlotsCardProps {
  slots: PhotoSlotDef[]
  photos: PhotoRecord[]
  hasHakPhoto: boolean
  onSimulateHakPhoto: () => void
  onUploadLocalPhoto: (file: File) => void
  onInspectEvidence: (evidence: EvidenceItem, title: string) => void
}

export function PhotoSlotsCard({
  slots,
  photos,
  hasHakPhoto,
  onSimulateHakPhoto,
  onUploadLocalPhoto,
  onInspectEvidence,
}: PhotoSlotsCardProps) {
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [uploadError, setUploadError] = useState<string | null>(null)

  const filledSlotIds = new Set(photos.map((p) => p.slotId))
  const missingSlots = slots.filter(
    (s) => (s.required || (isHakSlot(s) && !hasHakPhoto)) && !filledSlotIds.has(s.id),
  )

  function handleFileChange(file: File | undefined) {
    if (!file) return
    const err = validatePhotoFile(file)
    if (err) {
      setUploadError(err)
      return
    }
    setUploadError(null)
    onUploadLocalPhoto(file)
  }

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1B1D20]">
            Fotos
          </h2>
          <span className="text-[13px] text-[#71717A] tabular-nums">
            {photos.length} Aufnahmen
            {missingSlots.length > 0 ? ` · ${missingSlots.length} fehlt` : ''}
          </span>
        </div>

        <div>
          <input
            ref={fileInputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp,image/heic,image/heif,application/pdf,.heic,.heif,.pdf"
            className="hidden"
            onChange={(e) => {
              handleFileChange(e.target.files?.[0])
              e.target.value = ''
            }}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="shopify-pill-btn px-3 py-1 text-[12px]"
            title="JPEG, PNG, WEBP, HEIC oder PDF (max. 15 MiB, keine ._* Dateien)"
          >
            <Upload className="h-3.5 w-3.5 text-[#71717A]" />
            <span>Hinzufügen</span>
          </button>
        </div>
      </div>

      {uploadError && (
        <div className="flex items-center gap-2 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-2.5 text-[12.5px] text-[#B91C1C]">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{uploadError}</span>
        </div>
      )}

      <div className="shopify-card p-4">
        <div className="grid grid-cols-2 gap-3.5 sm:grid-cols-3 lg:grid-cols-4">
          {/* Missing required slot: quiet dashed tile */}
          {missingSlots.map((slot) => (
            <div
              key={slot.id}
              className="flex flex-col justify-between rounded-[20px] border border-dashed border-[#D5D1C8] bg-[#FBFAF7] p-3 text-center"
            >
              <div className="flex flex-1 flex-col items-center justify-center py-4 gap-1.5">
                <Camera className="h-5 w-5 text-[#A1A1AA]" />
                <p className="text-[12.5px] font-medium text-[#1B1D20]">{slot.label}</p>
                <span className="text-[11px] text-[#B45309]">Fehlt</span>
              </div>

              {isHakSlot(slot) && !hasHakPhoto ? (
                <button
                  type="button"
                  onClick={onSimulateHakPhoto}
                  className="inline-flex items-center justify-center gap-1 rounded-full bg-[#EEF5FF] px-2.5 py-1.5 text-[11.5px] font-medium text-[#1C71EF] hover:bg-[#DCEBFF] cursor-pointer"
                >
                  <Plus className="h-3 w-3" />
                  <span>Demo-Foto</span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="rounded-full bg-white border border-[#E6E3DC] px-2.5 py-1 text-[11.5px] font-medium text-[#52525B] hover:text-[#1B1D20] cursor-pointer"
                >
                  Hochladen
                </button>
              )}
            </div>
          ))}

          {/* Clean Reonic photo tiles */}
          {photos.map((photo) => {
            const subtleTag = !photo.quality.ok
              ? photo.quality.issues[0] ?? 'Unscharf'
              : photo.riskBadge

            return (
              <button
                key={`${photo.photoId ?? photo.file}-${photo.capturedAt}`}
                type="button"
                onClick={() =>
                  onInspectEvidence(
                    {
                      type: 'photo',
                      fact_id: photo.photoId ?? `photo-${photo.file}`,
                      file: photo.file,
                      url: photo.url,
                      photoId: photo.photoId,
                      sourceType: 'photo',
                      text: photo.aiSummary,
                      highlightLabel: subtleTag ?? photo.slotLabel,
                      bbox: photo.bbox ?? null,
                    },
                    `${photo.slotLabel} — ${photo.file}`,
                  )
                }
                className="group text-left space-y-1.5 cursor-pointer"
              >
                <div className="relative aspect-[4/3] w-full overflow-hidden rounded-[20px] bg-[#ECE9E1] ring-1 ring-black/6">
                  <AuthedImg
                    src={photo.url}
                    alt={photo.slotLabel}
                    loading="lazy"
                    className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-104"
                  />

                  {subtleTag && (
                    <span className="absolute left-2 top-2 rounded-full bg-[#1B1D20]/78 px-2 py-0.5 text-[10.5px] font-medium text-white backdrop-blur-xs">
                      {subtleTag}
                    </span>
                  )}

                  <span className="absolute bottom-2 right-2 flex h-7 w-7 items-center justify-center rounded-full bg-[#1B1D20]/65 text-white opacity-0 backdrop-blur-xs transition-opacity group-hover:opacity-100">
                    <Expand className="h-3 w-3" />
                  </span>
                </div>

                <div className="flex items-center justify-between gap-1 px-1">
                  <span className="truncate text-[12.5px] font-medium text-[#3F3F46] group-hover:text-[#1C71EF]">
                    {photo.slotLabel}
                  </span>
                  <span className="shrink-0 text-[11px] text-[#A1A1AA] tabular-nums">
                    {photo.capturedAt}
                  </span>
                </div>
              </button>
            )
          })}
        </div>
      </div>
    </section>
  )
}
