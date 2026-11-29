import type { VisitRecord } from '@/types/visit'
import type {
  BackendAuditEvent,
  BackendChecklistY,
  BackendPhotoRequest,
  BackendVisitSummary,
} from '@/types/backend'

// Optional backend URL from env; stays empty in standalone demo mode.
// No secret is bundled: planners sign in with username and password at runtime and the
// session token lives in sessionStorage only (cleared when the tab closes).
const API_BASE_URL = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? ''
const SESSION_KEY = 'svc_session'

export type UserRole = 'consultant' | 'planner' | 'admin'

export interface SessionUser {
  username: string
  display_name: string
  role: UserRole
}

export interface Session {
  token: string
  expires_at: string
  user: SessionUser
}

export const SESSION_EXPIRED_MESSAGE = 'Sitzung abgelaufen. Bitte erneut anmelden.'
export const FORBIDDEN_MESSAGE = 'Keine Berechtigung für diese Aktion.'

export function isBackendConfigured(): boolean {
  return API_BASE_URL.length > 0
}

export function roleLabel(role: UserRole): string {
  return { consultant: 'Berater', planner: 'Planer', admin: 'Admin' }[role]
}

export function canPlan(role: UserRole | undefined): boolean {
  return role === 'planner' || role === 'admin'
}

function isSession(value: unknown): value is Session {
  if (!value || typeof value !== 'object') return false
  const v = value as Record<string, unknown>
  const u = v.user as Record<string, unknown> | undefined
  return (
    typeof v.token === 'string' &&
    typeof v.expires_at === 'string' &&
    !!u &&
    typeof u.username === 'string' &&
    typeof u.display_name === 'string' &&
    (u.role === 'consultant' || u.role === 'planner' || u.role === 'admin')
  )
}

export function getSession(): Session | null {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY)
    if (!raw) return null
    const parsed: unknown = JSON.parse(raw)
    if (!isSession(parsed)) return null
    if (Date.parse(parsed.expires_at) <= Date.now()) {
      sessionStorage.removeItem(SESSION_KEY)
      return null
    }
    return parsed
  } catch {
    return null
  }
}

export function setSession(session: Session): void {
  sessionStorage.setItem(SESSION_KEY, JSON.stringify(session))
}

export function clearSession(): void {
  try {
    sessionStorage.removeItem(SESSION_KEY)
  } catch {
    // storage unavailable: nothing to clear
  }
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

type Listener = () => void
const authListeners = new Set<Listener>()
const forbiddenListeners = new Set<Listener>()

/** Called whenever the backend answers 401 so the UI can show the login again. */
export function onAuthRequired(listener: Listener): () => void {
  authListeners.add(listener)
  return () => authListeners.delete(listener)
}

/** Called whenever the backend answers 403 so the UI can show a toast. */
export function onForbidden(listener: Listener): () => void {
  forbiddenListeners.add(listener)
  return () => forbiddenListeners.delete(listener)
}

export async function login(username: string, password: string): Promise<Session> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    })
  } catch {
    throw new ApiError(0, 'Backend nicht erreichbar.')
  }
  if (response.status === 401) throw new ApiError(401, 'Benutzername oder Passwort ist falsch.')
  if (response.status === 429) throw new ApiError(429, 'Zu viele Versuche. Bitte kurz warten.')
  if (!response.ok) throw new ApiError(response.status, `Anmeldung fehlgeschlagen (HTTP ${response.status}).`)
  const body: unknown = await response.json()
  if (!isSession(body)) throw new ApiError(500, 'Unerwartete Antwort vom Backend.')
  const session: Session = { token: body.token, expires_at: body.expires_at, user: body.user }
  setSession(session)
  return session
}

/** Revokes the session on the server (best effort) and always clears it locally. */
export async function logout(): Promise<void> {
  const token = getSession()?.token
  clearSession()
  if (!token) return
  try {
    await fetch(`${API_BASE_URL}/api/auth/logout`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
    })
  } catch {
    // server unreachable: the token expires on its own
  }
}

async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers)
  const token = getSession()?.token
  if (token) headers.set('Authorization', `Bearer ${token}`)

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers })
  } catch (err) {
    throw new ApiError(0, err instanceof Error ? err.message : 'Netzwerkfehler')
  }
  if (response.status === 401) {
    clearSession()
    authListeners.forEach((listener) => listener())
    throw new ApiError(401, SESSION_EXPIRED_MESSAGE)
  }
  if (response.status === 403) {
    forbiddenListeners.forEach((listener) => listener())
    throw new ApiError(403, FORBIDDEN_MESSAGE)
  }
  if (!response.ok) {
    throw new ApiError(response.status, `Backend antwortete mit HTTP ${response.status}`)
  }
  return response
}

export async function fetchVisits(): Promise<BackendVisitSummary[]> {
  return (await apiFetch('/api/visits')).json()
}

export async function fetchChecklistY(visitId: string): Promise<BackendChecklistY> {
  return (await apiFetch(`/api/visits/${encodeURIComponent(visitId)}/checklist-y`)).json()
}

export async function fetchAuditEvents(visitId: string): Promise<BackendAuditEvent[]> {
  return (await apiFetch(`/api/visits/${encodeURIComponent(visitId)}/audit-events`)).json()
}

export async function fetchPhotoRequests(visitId: string): Promise<BackendPhotoRequest[]> {
  return (await apiFetch(`/api/visits/${encodeURIComponent(visitId)}/requests`)).json()
}

export async function createPhotoRequest(
  visitId: string,
  slotOrPartId: string,
  note: string,
): Promise<{ ok: boolean; error?: string }> {
  try {
    await apiFetch(`/api/visits/${encodeURIComponent(visitId)}/requests`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ slot_id: slotOrPartId, note: note.slice(0, 300) }),
    })
    return { ok: true }
  } catch (err) {
    return { ok: false, error: err instanceof Error ? err.message : 'Netzwerkfehler' }
  }
}

/** Photos need the bearer header, so they are fetched and rendered as blob URLs. */
export async function fetchPhotoBlob(visitId: string, photoId: string): Promise<Blob> {
  const response = await apiFetch(
    `/api/visits/${encodeURIComponent(visitId)}/photos/${encodeURIComponent(photoId)}`,
  )
  return response.blob()
}

export async function syncItemPatch(
  visitId: string,
  itemId: string,
  value: string | string[] | null,
  note?: string,
): Promise<{ synced: boolean; error?: string }> {
  if (!API_BASE_URL) {
    return { synced: false }
  }
  try {
    await apiFetch(
      `/api/visits/${encodeURIComponent(visitId)}/items/${encodeURIComponent(itemId)}`,
      {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ value, ...(note ? { note: note.slice(0, 300) } : {}) }),
      },
    )
    return { synced: true }
  } catch (err) {
    return { synced: false, error: err instanceof Error ? err.message : 'Netzwerkfehler' }
  }
}

export async function syncFlagPatch(
  visitId: string,
  flagId: string,
  resolved: boolean,
  options: { acknowledge?: boolean; note?: string } = {},
): Promise<{ synced: boolean; error?: string }> {
  if (!API_BASE_URL) {
    return { synced: false }
  }
  try {
    await apiFetch(
      `/api/visits/${encodeURIComponent(visitId)}/flags/${encodeURIComponent(flagId)}`,
      {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          status: options.acknowledge ? 'acknowledged' : resolved ? 'resolved' : 'confirmed',
          ...(options.note ? { resolution_note: options.note.slice(0, 2000) } : {}),
        }),
      },
    )
    return { synced: true }
  } catch (err) {
    return { synced: false, error: err instanceof Error ? err.message : 'Netzwerkfehler' }
  }
}

export function buildReonicExportPayload(visit: VisitRecord) {
  return {
    visit_id: visit.id,
    order_number: visit.orderNumber,
    project_code: visit.customer.projectCode,
    review_status: visit.reviewStatus,
    exported_at: new Date().toISOString(),
    items: Object.fromEntries(
      visit.items.map((item) => [
        item.id,
        {
          value: item.value,
          status: item.status,
          confidence: item.confidence,
          source: item.source,
          locked_by_user: Boolean(item.lockedByUser),
          evidence: item.evidence.map((ev) => ({
            type: ev.type,
            fact_id: ev.fact_id,
            file: ev.file,
            segment: ev.segment,
            quote: ev.quote,
          })),
        },
      ]),
    ),
    flags: visit.flags.map((flag) => ({
      id: flag.id,
      level: flag.level,
      kind: flag.kind,
      title: flag.title,
      item_id: flag.itemId,
      resolved: Boolean(flag.resolved),
    })),
  }
}
