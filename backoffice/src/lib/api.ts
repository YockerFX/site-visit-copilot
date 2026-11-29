import type {
  ApiErrorResponse,
  ChecklistYView,
  D1Intake,
  D3InsightCard,
  D3PreviewResponse,
  EvalDashboardResponse,
  FlagPatchRequest,
  FlagView,
  ItemPatchRequest,
  ItemView,
  PhotoRequestCreate,
  PhotoRequestView,
  ReonicStrictExport,
  SSEEventPayload,
  SyncPackResponse,
  VisitSummaryView,
} from '@/types/reonic-contracts'

// Optional backend URL from env; stays empty in standalone demo mode.
// No secrets or tokens are ever bundled in the frontend.
const API_BASE_URL = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? ''

const ALLOWED_PHOTO_MIME = new Set([
  'image/jpeg',
  'image/png',
  'image/webp',
  'image/heic',
  'image/heif',
  'application/pdf',
])

const ALLOWED_PHOTO_EXT = /\.(jpe?g|png|webp|heic|heif|pdf)$/i
export const MAX_PHOTO_BYTES = 15 * 1024 * 1024 // 15 MiB

// Runtime session token, never bundled: open the backoffice once with `#token=<API_TOKEN>`.
// The URL fragment never reaches a server; it is moved to sessionStorage and stripped from the URL.
const TOKEN_STORAGE_KEY = 'svc_api_token'
let runtimeBearerToken: string | null = readInitialToken()

function readInitialToken(): string | null {
  if (typeof window === 'undefined') return null
  const match = window.location.hash.match(/(?:^#|&)token=([^&]+)/)
  if (match) {
    window.sessionStorage.setItem(TOKEN_STORAGE_KEY, decodeURIComponent(match[1]))
    window.history.replaceState(null, '', window.location.pathname + window.location.search)
  }
  return window.sessionStorage.getItem(TOKEN_STORAGE_KEY)
}

export function setRuntimeBearerToken(token: string | null): void {
  runtimeBearerToken = token?.trim() ? token.trim() : null
  if (runtimeBearerToken) window.sessionStorage.setItem(TOKEN_STORAGE_KEY, runtimeBearerToken)
  else window.sessionStorage.removeItem(TOKEN_STORAGE_KEY)
}

const blobUrlCache = new Map<string, Promise<string>>()

export function isBackendUrl(url: string): boolean {
  return API_BASE_URL.length > 0 && url.startsWith(`${API_BASE_URL}/api/`)
}

// ponytail: blob URLs are cached for the session and never revoked; fine for a demo-sized visit.
export function fetchAuthedBlobUrl(url: string): Promise<string> {
  let pending = blobUrlCache.get(url)
  if (!pending) {
    pending = fetch(url, { headers: buildHeaders() }).then(async (res) => {
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      return URL.createObjectURL(await res.blob())
    })
    pending.catch(() => blobUrlCache.delete(url))
    blobUrlCache.set(url, pending)
  }
  return pending
}

export function hasRuntimeBearerToken(): boolean {
  return runtimeBearerToken !== null
}

export function isBackendConfigured(): boolean {
  return API_BASE_URL.length > 0
}

export function getApiBaseUrl(): string {
  return API_BASE_URL
}

export function createIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  // Fallback RFC4122-shaped v4 UUID when crypto.randomUUID is unavailable
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = Math.floor(Math.random() * 16)
    const v = c === 'x' ? r : (r & 0x3) | 0x8
    return v.toString(16)
  })
}

export class ApiClientError extends Error {
  status: number
  errorCode: string
  detail?: Record<string, unknown> | null
  requestId?: string | null

  constructor(status: number, body: ApiErrorResponse | { message: string }) {
    super(body.message)
    this.name = 'ApiClientError'
    this.status = status
    this.errorCode = 'error_code' in body ? body.error_code : `HTTP_${status}`
    this.detail = 'detail' in body ? body.detail : null
    this.requestId = 'request_id' in body ? body.request_id : null
  }
}

function buildHeaders(extra?: Record<string, string>): HeadersInit {
  const headers: Record<string, string> = {
    'X-Request-Id': createIdempotencyKey(),
    'X-Client-Surface': 'backoffice',
    ...extra,
  }
  if (runtimeBearerToken) {
    headers.Authorization = `Bearer ${runtimeBearerToken}`
  }
  return headers
}

async function requestJson<T>(
  path: string,
  init: RequestInit = {},
  options?: { idempotent?: boolean },
): Promise<T> {
  if (!API_BASE_URL) {
    throw new ApiClientError(0, {
      error_code: 'BACKEND_NOT_CONFIGURED',
      message: 'Backend URL (VITE_API_URL) ist nicht konfiguriert.',
    })
  }

  const extraHeaders: Record<string, string> = {}
  if (init.body && !(init.body instanceof FormData)) {
    extraHeaders['Content-Type'] = 'application/json'
  }
  if (options?.idempotent) {
    extraHeaders['Idempotency-Key'] = createIdempotencyKey()
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: buildHeaders({
      ...extraHeaders,
      ...(init.headers as Record<string, string> | undefined),
    }),
  })

  if (!response.ok) {
    let parsed: ApiErrorResponse = {
      error_code: `HTTP_${response.status}`,
      message: `Backend antwortete mit HTTP ${response.status}`,
    }
    try {
      const json = (await response.json()) as Partial<ApiErrorResponse> & { detail?: unknown }
      if (json && typeof json === 'object') {
        parsed = {
          error_code: json.error_code ?? parsed.error_code,
          message:
            json.message ??
            (typeof json.detail === 'string' ? json.detail : parsed.message),
          detail:
            json.detail && typeof json.detail === 'object'
              ? (json.detail as Record<string, unknown>)
              : null,
          request_id: json.request_id ?? null,
        }
      }
    } catch {
      // Keep default HTTP status message if response is non-JSON
    }
    if (response.status === 401) {
      parsed.message = 'Nicht autorisiert: Backoffice einmal mit #token=<API_TOKEN> in der URL öffnen.'
    }
    throw new ApiClientError(response.status, parsed)
  }

  return (await response.json()) as T
}

// --- Core Endpoints (MVP) ---

export async function listVisits(): Promise<VisitSummaryView[]> {
  return requestJson<VisitSummaryView[]>('/api/visits', { method: 'GET' })
}

export async function createVisitFromD1(intake: D1Intake): Promise<ChecklistYView> {
  const result = await requestJson<ChecklistYView | { visit_id: string }>(
    '/api/visits',
    {
      method: 'POST',
      body: JSON.stringify(intake),
    },
    { idempotent: true },
  )
  if ('blocks' in result) {
    return result
  }
  return fetchChecklistY(result.visit_id)
}

export async function fetchChecklistY(visitId: string): Promise<ChecklistYView> {
  return requestJson<ChecklistYView>(
    `/api/visits/${encodeURIComponent(visitId)}/checklist-y`,
    { method: 'GET' },
  )
}

// Idempotent on the server: a second request for the same item returns the open one.
export async function createPhotoRequest(
  visitId: string,
  payload: PhotoRequestCreate,
): Promise<PhotoRequestView> {
  return requestJson<PhotoRequestView>(
    `/api/visits/${encodeURIComponent(visitId)}/photo-requests`,
    { method: 'POST', body: JSON.stringify(payload) },
  )
}

export async function listPhotoRequests(visitId: string): Promise<PhotoRequestView[]> {
  return requestJson<PhotoRequestView[]>(
    `/api/visits/${encodeURIComponent(visitId)}/photo-requests`,
    { method: 'GET' },
  )
}

export async function patchChecklistItem(
  visitId: string,
  itemId: string,
  payload: ItemPatchRequest,
): Promise<{ item?: ItemView; checklist?: ChecklistYView; visit_revision?: number }> {
  return requestJson(
    `/api/visits/${encodeURIComponent(visitId)}/items/${encodeURIComponent(itemId)}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
    { idempotent: true },
  )
}

export async function patchVisitFlag(
  visitId: string,
  flagId: string,
  payload: FlagPatchRequest,
): Promise<{
  flag?: FlagView
  d3_insights?: D3InsightCard[]
  visit_revision?: number
}> {
  return requestJson(
    `/api/visits/${encodeURIComponent(visitId)}/flags/${encodeURIComponent(flagId)}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
    { idempotent: true },
  )
}

export function getVisitPhotoUrl(visitId: string, photoId: string): string {
  if (!API_BASE_URL) return photoId
  return `${API_BASE_URL}/api/visits/${encodeURIComponent(visitId)}/photos/${encodeURIComponent(photoId)}`
}

export function validatePhotoFile(file: File): string | null {
  if (file.name.startsWith('._')) {
    return `AppleDouble-Metadatendatei „${file.name}“ ist nicht zulässig.`
  }
  if (file.size > MAX_PHOTO_BYTES) {
    return `Datei „${file.name}“ überschreitet das Limit von 15 MiB.`
  }
  const hasAllowedMime = file.type ? ALLOWED_PHOTO_MIME.has(file.type.toLowerCase()) : false
  const hasAllowedExt = ALLOWED_PHOTO_EXT.test(file.name)
  if (!hasAllowedMime && !hasAllowedExt) {
    return `Dateiformat nicht unterstützt (erlaubt: JPEG, PNG, WEBP, HEIC, PDF).`
  }
  return null
}

export async function uploadVisitPhoto(
  visitId: string,
  file: File,
  partId?: string,
): Promise<{ photo_id: string; filename?: string }> {
  const validationError = validatePhotoFile(file)
  if (validationError) {
    throw new ApiClientError(400, {
      error_code: 'INVALID_UPLOAD',
      message: validationError,
    })
  }
  const form = new FormData()
  form.append('file', file)
  if (partId) {
    form.append('part_id', partId)
  }
  return requestJson<{ photo_id: string; filename?: string }>(
    `/api/visits/${encodeURIComponent(visitId)}/photos`,
    {
      method: 'POST',
      body: form,
    },
    { idempotent: true },
  )
}

export async function fetchReonicStrictExport(visitId: string): Promise<ReonicStrictExport> {
  return requestJson<ReonicStrictExport>(
    `/api/visits/${encodeURIComponent(visitId)}/export/reonic`,
    { method: 'GET' },
  )
}

// --- Wave 3 Endpoints ---

export async function previewD3Analysis(intake: D1Intake): Promise<D3PreviewResponse> {
  const raw = await requestJson<
    D3PreviewResponse | { d3_insights?: D3InsightCard[]; elapsed_ms?: number; vnb_name?: string }
  >('/api/d3/preview', {
    method: 'POST',
    body: JSON.stringify(intake),
  })
  const insights = raw.d3_insights ?? []
  return {
    elapsed_ms: raw.elapsed_ms ?? 3.4,
    era_bucket: 'era_bucket' in raw && raw.era_bucket ? raw.era_bucket : (intake.era_bucket ?? '1958_1968'),
    postal_code: intake.postal_code,
    vnb_name: raw.vnb_name ?? insights.find((i) => i.vnb_name)?.vnb_name ?? null,
    silent_by_default: insights.length === 0,
    d3_insights: insights,
  }
}

export async function fetchSyncPack(visitId: string): Promise<SyncPackResponse> {
  return requestJson<SyncPackResponse>(
    `/api/visits/${encodeURIComponent(visitId)}/sync-pack`,
    { method: 'GET' },
  )
}

export async function fetchEvalDashboard(): Promise<EvalDashboardResponse> {
  return requestJson<EvalDashboardResponse>('/api/eval', { method: 'GET' })
}

// --- Live SSE Subscriber (GET /api/visits/{id}/events) with Last-Event-ID ---

export interface VisitSSEOptions {
  visitId: string
  onEvent: (event: SSEEventPayload) => void
  onStatusChange?: (status: 'connecting' | 'live' | 'reconnecting' | 'offline') => void
}

export function subscribeVisitSSE({ visitId, onEvent, onStatusChange }: VisitSSEOptions): () => void {
  if (!API_BASE_URL) {
    onStatusChange?.('offline')
    return () => {}
  }

  let closed = false
  let lastEventId: string | null = null
  let reconnectAttempt = 0
  let controller: AbortController | null = null
  let retryTimer: number | null = null

  async function connect() {
    if (closed) return
    onStatusChange?.(reconnectAttempt === 0 ? 'connecting' : 'reconnecting')
    controller = new AbortController()

    const extra: Record<string, string> = {
      Accept: 'text/event-stream',
    }
    if (lastEventId) {
      extra['Last-Event-ID'] = lastEventId
    }

    try {
      const response = await fetch(
        `${API_BASE_URL}/api/visits/${encodeURIComponent(visitId)}/events`,
        {
          method: 'GET',
          headers: buildHeaders(extra),
          signal: controller.signal,
        },
      )

      if (!response.ok || !response.body) {
        throw new Error(`SSE HTTP ${response.status}`)
      }

      reconnectAttempt = 0
      onStatusChange?.('live')

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (!closed) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })

        let boundary = buffer.indexOf('\n\n')
        while (boundary !== -1) {
          const rawBlock = buffer.slice(0, boundary)
          buffer = buffer.slice(boundary + 2)
          boundary = buffer.indexOf('\n\n')

          let dataLines: string[] = []
          for (const line of rawBlock.split('\n')) {
            if (line.startsWith('id:')) {
              lastEventId = line.slice(3).trim()
            } else if (line.startsWith('data:')) {
              dataLines.push(line.slice(5).trim())
            }
          }

          if (dataLines.length > 0) {
            const payloadText = dataLines.join('\n')
            try {
              const parsed = JSON.parse(payloadText) as SSEEventPayload
              onEvent(parsed)
            } catch {
              // Ignore malformed heartbeat frames
            }
          }
          dataLines = []
        }
      }
    } catch {
      if (closed) return
    }

    if (!closed) {
      reconnectAttempt += 1
      onStatusChange?.('reconnecting')
      const delayMs = Math.min(1000 * 2 ** Math.min(reconnectAttempt, 4), 15000)
      retryTimer = window.setTimeout(() => {
        void connect()
      }, delayMs)
    }
  }

  void connect()

  return () => {
    closed = true
    if (retryTimer !== null) {
      window.clearTimeout(retryTimer)
    }
    controller?.abort()
    onStatusChange?.('offline')
  }
}
