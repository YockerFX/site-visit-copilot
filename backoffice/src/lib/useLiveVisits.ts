import { useCallback, useEffect, useRef, useState } from 'react'
import type { Dispatch, SetStateAction } from 'react'
import type { VisitRecord } from '@/types/visit'
import {
  ApiError,
  fetchAuditEvents,
  fetchChecklistY,
  fetchPhotoRequests,
  fetchVisits,
  getApiToken,
  isBackendConfigured,
  onAuthRequired,
  setApiToken,
  AUTH_ERROR_MESSAGE,
} from '@/lib/api'
import {
  adaptAuditEvents,
  adaptChecklistY,
  adaptPhotoRequests,
  adaptSummary,
  mergeLive,
} from '@/lib/checklistAdapter'

export const POLL_INTERVAL_MS = 3000

/** The side data (audit log, requests) must not take the whole page down; auth errors still surface. */
async function optional<T>(load: Promise<T>, fallback: T): Promise<T> {
  try {
    return await load
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) throw err
    return fallback
  }
}
const LIST_EVERY_N_TICKS = 5

interface Options {
  activeVisitId: string
  setActiveVisitId: Dispatch<SetStateAction<string>>
  setVisits: Dispatch<SetStateAction<VisitRecord[]>>
}

/**
 * Loads visits from the backend and polls the open visit every 3 s. Polling instead of
 * EventSource because EventSource cannot send the Authorization header. Pauses while the
 * tab is hidden.
 */
export function useLiveVisits({ activeVisitId, setActiveVisitId, setVisits }: Options) {
  const live = isBackendConfigured()
  const [authOpen, setAuthOpen] = useState(live && !getApiToken())
  const [authMessage, setAuthMessage] = useState<string | null>(null)
  const [tokenVersion, setTokenVersion] = useState(0)
  const [loading, setLoading] = useState(live)
  const [error, setError] = useState<string | null>(null)
  const refreshRef = useRef<() => Promise<void>>(async () => {})

  useEffect(
    () =>
      onAuthRequired(() => {
        setAuthMessage(AUTH_ERROR_MESSAGE)
        setAuthOpen(true)
      }),
    [],
  )

  const submitToken = useCallback((token: string) => {
    setApiToken(token)
    setAuthMessage(null)
    setAuthOpen(false)
    setTokenVersion((v) => v + 1)
  }, [])

  useEffect(() => {
    if (!live || authOpen) return
    let stopped = false
    let inFlight = false
    let tick = 0
    let timer: number | undefined

    const loadList = async () => {
      const summaries = await fetchVisits()
      if (stopped) return
      setVisits((prev) => {
        const known = new Set(prev.map((v) => v.id))
        return [...prev, ...summaries.filter((s) => !known.has(s.visit_id)).map(adaptSummary)]
      })
      setActiveVisitId((cur) => cur || summaries[0]?.visit_id || '')
    }

    const loadActive = async () => {
      if (!activeVisitId) return
      const [y, audit, requests] = await Promise.all([
        fetchChecklistY(activeVisitId),
        optional(fetchAuditEvents(activeVisitId), []),
        optional(fetchPhotoRequests(activeVisitId), []),
      ])
      if (stopped) return
      const next = adaptChecklistY(y)
      next.timeline = adaptAuditEvents(audit, next)
      next.requests = adaptPhotoRequests(requests)
      setVisits((prev) =>
        prev.some((v) => v.id === next.id)
          ? prev.map((v) => (v.id === next.id ? mergeLive(v, next) : v))
          : [...prev, next],
      )
    }

    const run = async () => {
      if (inFlight || stopped) return
      inFlight = true
      try {
        if (tick % LIST_EVERY_N_TICKS === 0 || !activeVisitId) await loadList()
        await loadActive()
        if (!stopped) setError(null)
      } catch (err) {
        // 401 is surfaced through the token dialog; everything else stays visible in the banner.
        if (!stopped) setError(err instanceof Error ? err.message : 'Unbekannter Fehler')
      } finally {
        inFlight = false
        tick += 1
        if (!stopped) setLoading(false)
      }
    }
    refreshRef.current = run

    const schedule = () => {
      window.clearInterval(timer)
      timer = window.setInterval(() => void run(), POLL_INTERVAL_MS)
    }
    const onVisibility = () => {
      if (document.hidden) {
        window.clearInterval(timer)
        timer = undefined
      } else {
        void run()
        schedule()
      }
    }

    void run()
    if (!document.hidden) schedule()
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      stopped = true
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [live, authOpen, tokenVersion, activeVisitId, setVisits, setActiveVisitId])

  const refreshNow = useCallback(() => {
    void refreshRef.current()
  }, [])

  return { live, authOpen, authMessage, submitToken, openAuth: () => setAuthOpen(true), loading, error, refreshNow }
}
