import type { VisitRecord } from '@/types/visit'
import type {
  BackendAuditEvent,
  BackendChecklistY,
  BackendPhotoRequest,
  BackendVisitSummary,
} from '@/types/backend'

// Optional backend URL from env; stays empty in standalone demo mode.
// The API token is never bundled: the planner enters it at runtime and it lives in
// sessionStorage only (cleared when the tab closes).
const API_BASE_URL = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? ''
const TOKEN_KEY = 'svc_api_token'

export const AUTH_ERROR_MESSAGE = 'Token ungültig oder fehlt (Token invalid or missing)'

export function isBackendConfigured(): boolean {
  return API_BASE_URL.length > 0
}

export function getApiToken(): string {
  try {
    return sessionStorage.getItem(TOKEN_KEY) ?? ''
  } catch {
    return ''
  }
}

export function setApiToken(token: string): void {
  sessionStorage.setItem(TOKEN_KEY, token.trim())
}

export function clearApiToken(): void {
  sessionStorage.removeItem(TOKEN_KEY)
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

type AuthListener = () => void
const authListeners = new Set<AuthListener>()

/** Called whenever the backend answers 401 so the UI can reopen the token dialog. */
export function onAuthRequired(listener: AuthListener): () => void {
  authListeners.add(listener)
  return () => authListeners.delete(listener)
}

async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers)
  const token = getApiToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers })
  } catch (err) {
    throw new ApiError(0, err instanceof Error ? err.message : 'Netzwerkfehler')
  }
  if (response.status === 401) {
    clearApiToken()
    authListeners.forEach((listener) => listener())
    throw new ApiError(401, AUTH_ERROR_MESSAGE)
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
        body: JSON.stringify({ value, resolved_by: 'user', ...(note ? { note: note.slice(0, 300) } : {}) }),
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
          actor: 'planner',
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
