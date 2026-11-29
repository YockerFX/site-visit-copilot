import { useEffect, useState, type ImgHTMLAttributes } from 'react'
import { fetchAuthedBlobUrl, isBackendUrl } from '@/lib/api'

// <img> cannot send the bearer header, so backend photo URLs are fetched with it and shown as blob URLs.
export function AuthedImg({ src, ...rest }: ImgHTMLAttributes<HTMLImageElement>) {
  const needsAuth = typeof src === 'string' && isBackendUrl(src)
  const [blobSrc, setBlobSrc] = useState<string | undefined>(undefined)

  useEffect(() => {
    if (!needsAuth || typeof src !== 'string') return
    let cancelled = false
    fetchAuthedBlobUrl(src)
      .then((url) => {
        if (!cancelled) setBlobSrc(url)
      })
      .catch((err: unknown) => {
        console.warn('photo load failed', err instanceof Error ? err.message : err)
      })
    return () => {
      cancelled = true
    }
  }, [needsAuth, src])

  return <img {...rest} src={needsAuth ? blobSrc : src} />
}
