import { useEffect, useState } from 'react'
import type { ImgHTMLAttributes } from 'react'
import { fetchPhotoBlob } from '@/lib/api'
import { parseBackendPhotoRef } from '@/lib/checklistAdapter'

// Blobs are cached per photo so thumbnails and the lightbox do not refetch on every poll.
const blobCache = new Map<string, Promise<Blob>>()

function loadBlob(visitId: string, photoId: string): Promise<Blob> {
  const key = `${visitId}/${photoId}`
  let pending = blobCache.get(key)
  if (!pending) {
    pending = fetchPhotoBlob(visitId, photoId)
    // A failed fetch must not stay cached, otherwise a corrected token never retries.
    pending.catch(() => blobCache.delete(key))
    blobCache.set(key, pending)
  }
  return pending
}

type Props = Omit<ImgHTMLAttributes<HTMLImageElement>, 'src'> & { src: string }

/** <img> that also understands backend photo refs by fetching them with the bearer header. */
export function AuthImage({ src, alt, ...rest }: Props) {
  const ref = parseBackendPhotoRef(src)
  const visitId = ref?.visitId
  const photoId = ref?.photoId
  const [blobUrl, setBlobUrl] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!visitId || !photoId) return
    let cancelled = false
    let created: string | null = null
    loadBlob(visitId, photoId)
      .then((blob) => {
        if (cancelled) return
        created = URL.createObjectURL(blob)
        setBlobUrl(created)
        setError(null)
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Foto nicht ladbar')
      })
    return () => {
      cancelled = true
      if (created) URL.revokeObjectURL(created)
      setBlobUrl(null)
    }
  }, [visitId, photoId])

  if (!ref) return <img src={src} alt={alt} {...rest} />
  if (error) {
    return (
      <div
        role="img"
        aria-label={alt}
        title={error}
        className={`flex items-center justify-center bg-[#FEF2F2] p-1 text-center text-[10px] text-[#B91C1C] ${rest.className ?? ''}`}
      >
        Foto nicht ladbar
      </div>
    )
  }
  if (!blobUrl) {
    return <div role="img" aria-label={alt} className={`animate-pulse bg-[#ECE9E1] ${rest.className ?? ''}`} />
  }
  return <img src={blobUrl} alt={alt} {...rest} />
}
