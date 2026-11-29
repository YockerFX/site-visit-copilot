import type {
  ApiErrorResponse,
  ChecklistYView,
  D1Intake,
  D3InsightCard,
  D3PreviewResponse,
  EraBucket,
  EvalCalibrationBin,
  EvalDashboardResponse,
  EvalLeaderboardRow,
  FlagPatchRequest,
  FlagView,
  ItemPatchRequest,
  ItemView,
  PhotoRequestCreate,
  PhotoRequestView,
  RawBackendEvalResponse,
  ReonicStrictExport,
  SSEEventPayload,
  SyncPackResponse,
  VisitSummaryView,
} from '@/types/reonic-contracts'
import {
  FORBIDDEN_MESSAGE,
  SESSION_EXPIRED_MESSAGE,
  clearSession,
  emitForbidden,
  getSession,
  purgeIfExpired,
  type AuthUser,
} from '@/lib/session'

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
const MAX_PHOTO_BYTES = 15 * 1024 * 1024 // 15 MiB

// Runtime session token, never bundled: open the backoffice once with `#token=<API_TOKEN>`.
// The URL fragment never reaches a server; it is moved to sessionStorage and stripped from the URL.
const TOKEN_STORAGE_KEY = 'svc_api_token'
let serviceToken: string | null = readInitialToken()

function readInitialToken(): string | null {
  if (typeof window === 'undefined') return null
  const match = window.location.hash.match(/(?:^#|&)token=([^&]+)/)
  if (match) {
    window.sessionStorage.setItem(TOKEN_STORAGE_KEY, decodeURIComponent(match[1]))
    window.history.replaceState(null, '', window.location.pathname + window.location.search)
  }
  return window.sessionStorage.getItem(TOKEN_STORAGE_KEY)
}

export function hasServiceToken(): boolean {
  return serviceToken !== null
}

export function dropServiceToken(): void {
  serviceToken = null
  if (typeof window !== 'undefined') window.sessionStorage.removeItem(TOKEN_STORAGE_KEY)
}

const blobUrlCache = new Map<string, Promise<string>>()

// Token of the signed-in user wins; the #token= service token is the fallback.
function currentBearer(): string | null {
  purgeIfExpired()
  return getSession()?.token ?? serviceToken
}

export function clearBlobCache(): void {
  blobUrlCache.clear()
}

// 401: the session is gone or invalid. Back to the login screen with a notice.
function handleUnauthorized(): void {
  blobUrlCache.clear()
  dropServiceToken()
  clearSession(SESSION_EXPIRED_MESSAGE)
}

export function isBackendUrl(url: string): boolean {
  return API_BASE_URL.length > 0 && url.startsWith(`${API_BASE_URL}/api/`)
}

// NOTE: blob URLs are cached for the session and never revoked; fine for a demo-sized visit.
export function fetchAuthedBlobUrl(url: string): Promise<string> {
  let pending = blobUrlCache.get(url)
  if (!pending) {
    pending = fetch(url, { headers: buildHeaders() }).then(async (res) => {
      if (res.status === 401) handleUnauthorized()
      if (res.status === 403) emitForbidden()
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      return URL.createObjectURL(await res.blob())
    })
    pending.catch(() => blobUrlCache.delete(url))
    blobUrlCache.set(url, pending)
  }
  return pending
}

export function isBackendConfigured(): boolean {
  return API_BASE_URL.length > 0
}

function createIdempotencyKey(): string {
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
  const bearer = currentBearer()
  if (bearer) {
    headers.Authorization = `Bearer ${bearer}`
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
      parsed.message = SESSION_EXPIRED_MESSAGE
      handleUnauthorized()
    } else if (response.status === 403) {
      parsed.message = FORBIDDEN_MESSAGE
      emitForbidden()
    }
    throw new ApiClientError(response.status, parsed)
  }

  return (await response.json()) as T
}

// --- Auth endpoints (contract: POST /api/auth/login, POST /api/auth/logout, GET /api/auth/me) ---

export class LoginError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.name = 'LoginError'
    this.status = status
  }
}

export interface LoginResponse {
  token: string
  expires_at: string
  user: AuthUser
}

function loginErrorMessage(status: number): string {
  switch (status) {
    case 401:
      return 'Benutzername oder Passwort falsch.'
    case 429:
      return 'Zu viele Versuche. Bitte in ein paar Minuten erneut versuchen.'
    case 503:
      return 'Anmeldung ist auf dem Server nicht eingerichtet.'
    case 422:
      return 'Ungültige Eingabe.'
    default:
      return `Anmeldung fehlgeschlagen (HTTP ${status}).`
  }
}

export async function loginRequest(username: string, password: string): Promise<LoginResponse> {
  let res: Response
  try {
    res = await fetch(`${API_BASE_URL}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Client-Surface': 'backoffice' },
      body: JSON.stringify({ username, password }),
    })
  } catch {
    throw new LoginError(0, 'Server nicht erreichbar.')
  }
  if (!res.ok) throw new LoginError(res.status, loginErrorMessage(res.status))
  try {
    const body = (await res.json()) as LoginResponse
    if (typeof body.token !== 'string' || !body.user || typeof body.expires_at !== 'string') {
      throw new Error('shape')
    }
    return body
  } catch {
    throw new LoginError(res.status, 'Unerwartete Antwort des Servers.')
  }
}

// Stateless server: only tells it we are leaving. Callers clear the local session regardless.
export async function logoutRequest(): Promise<void> {
  const bearer = currentBearer()
  if (!bearer) return
  await fetch(`${API_BASE_URL}/api/auth/logout`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${bearer}`, 'X-Client-Surface': 'backoffice' },
  })
}

export async function fetchMe(): Promise<{ user: AuthUser; expires_at: string | null }> {
  return requestJson('/api/auth/me', { method: 'GET' })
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

type RawFlagPatchResponse =
  | FlagView
  | {
      flag?: FlagView
      d3_insights?: D3InsightCard[]
      visit_revision?: number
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
  const raw = await requestJson<RawFlagPatchResponse>(
    `/api/visits/${encodeURIComponent(visitId)}/flags/${encodeURIComponent(flagId)}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    },
    { idempotent: true },
  )
  // Backend PATCH /api/visits/{id}/flags/{flag_id} returns FlagView directly.
  if (raw && typeof raw === 'object' && 'flag_id' in raw) {
    return { flag: raw }
  }
  return raw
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
    form.append('hint_part_id', partId)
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

interface RawD3PreviewResponse {
  insights?: D3InsightCard[]
  d3_insights?: D3InsightCard[]
  server_elapsed_ms?: number
  elapsed_ms?: number
  era_bucket?: EraBucket
  plz?: string
  postal_code?: string
  vnb_name?: string | null
  silent_by_default?: boolean
  street_twin?: Record<string, unknown> | null
}

export async function previewD3Analysis(intake: D1Intake): Promise<D3PreviewResponse> {
  const raw = await requestJson<RawD3PreviewResponse>('/api/d3/preview', {
    method: 'POST',
    body: JSON.stringify(intake),
  })
  const insights = raw.insights ?? raw.d3_insights ?? []
  const elapsedMs = raw.server_elapsed_ms ?? raw.elapsed_ms ?? 0
  return {
    elapsed_ms: elapsedMs,
    era_bucket: raw.era_bucket ?? intake.era_bucket ?? '1958_1968',
    postal_code: raw.postal_code ?? raw.plz ?? intake.postal_code,
    vnb_name: raw.vnb_name ?? insights.find((i) => i.vnb_name)?.vnb_name ?? null,
    silent_by_default:
      typeof raw.silent_by_default === 'boolean'
        ? raw.silent_by_default
        : insights.length === 0,
    d3_insights: insights,
    street_twin: raw.street_twin ?? null,
  }
}

export async function fetchSyncPack(visitId: string): Promise<SyncPackResponse> {
  return requestJson<SyncPackResponse>(
    `/api/visits/${encodeURIComponent(visitId)}/sync-pack`,
    { method: 'GET' },
  )
}

function toFiniteNumber(value: unknown, fallback = 0): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback
}

function toPercent(value: unknown): number {
  const n = toFiniteNumber(value, 0)
  if (n >= 0 && n <= 1) return Number((n * 100).toFixed(1))
  return Number(n.toFixed(1))
}

function toUnit(value: unknown): number {
  const n = toFiniteNumber(value, 0)
  const scaled = n > 1 && n <= 100 ? n / 100 : n
  return Math.max(0, Math.min(1, scaled))
}

export function normalizeEvalDashboard(raw: RawBackendEvalResponse): EvalDashboardResponse {
  const rawRows = Array.isArray(raw.leaderboard) ? raw.leaderboard : []
  const leaderboard: EvalLeaderboardRow[] = rawRows.map((row, idx) => {
    const fieldAccuracy = toPercent(row.field_accuracy ?? row.avg_field_accuracy ?? 0)
    const flagRecall = toPercent(row.flag_recall ?? row.avg_flag_recall ?? 0)
    const falsePositives = Math.max(0, Math.round(toFiniteNumber(row.false_positives, 0)))
    const inventedAnswers = Math.max(
      0,
      Math.round(toFiniteNumber(row.invented_answers ?? row.hallucinated_fields, 0)),
    )
    const runsSuffix =
      typeof row.runs === 'number' && row.runs > 0 ? ` (${row.runs} Läufe)` : ''
    const defaultLabel =
      row.suite_id && row.model_name
        ? `${row.model_name} · ${row.suite_id}${runsSuffix}`
        : (row.model_name ?? row.suite_id ?? row.visit_id ?? `Eintrag ${idx + 1}`)
    return {
      visit_id: row.visit_id ?? `${row.suite_id ?? 'eval'}-${row.model_name ?? idx}`,
      label: row.label ?? defaultLabel,
      field_accuracy: fieldAccuracy,
      flag_recall: flagRecall,
      false_positives: falsePositives,
      invented_answers: inventedAnswers,
      status:
        row.status ??
        (fieldAccuracy >= 85 && flagRecall >= 85 && inventedAnswers === 0 ? 'pass' : 'warn'),
      known_failure: row.known_failure ?? null,
    }
  })

  let totalWeight = 0
  let weightedAcc = 0
  let weightedRec = 0
  for (let i = 0; i < rawRows.length; i += 1) {
    const runsVal = rawRows[i].runs
    const weight = typeof runsVal === 'number' && Number.isFinite(runsVal) && runsVal > 0 ? runsVal : 1
    totalWeight += weight
    weightedAcc += leaderboard[i].field_accuracy * weight
    weightedRec += (leaderboard[i].flag_recall ?? 0) * weight
  }

  const evaluatedVisits =
    typeof raw.evaluated_visits === 'number' && Number.isFinite(raw.evaluated_visits)
      ? raw.evaluated_visits
      : totalWeight || leaderboard.length

  const avgFieldAccuracy =
    typeof raw.avg_field_accuracy === 'number' && Number.isFinite(raw.avg_field_accuracy)
      ? toPercent(raw.avg_field_accuracy)
      : totalWeight > 0
        ? Number((weightedAcc / totalWeight).toFixed(1))
        : 0

  const avgFlagRecall =
    typeof raw.avg_flag_recall === 'number' && Number.isFinite(raw.avg_flag_recall)
      ? toPercent(raw.avg_flag_recall)
      : totalWeight > 0
        ? Number((weightedRec / totalWeight).toFixed(1))
        : 0

  const inventedAnswersTotal =
    typeof raw.invented_answers_total === 'number' && Number.isFinite(raw.invented_answers_total)
      ? raw.invented_answers_total
      : leaderboard.reduce((sum, row) => sum + row.invented_answers, 0)

  const rawBins = Array.isArray(raw.calibration_bins)
    ? raw.calibration_bins
    : Array.isArray(raw.calibration?.bins)
      ? raw.calibration.bins
      : []

  const usesZeroIndexedBackendBins =
    rawBins.some((b) => typeof b.bin === 'number' && b.bin === 0) ||
    rawBins.some((b) => typeof b.bin === 'number' && b.bin_index === undefined)

  const binByIndex = new Map<number, EvalCalibrationBin>()
  for (const b of rawBins) {
    const rawIdx =
      typeof b.bin_index === 'number'
        ? b.bin_index
        : typeof b.bin === 'number'
          ? usesZeroIndexedBackendBins
            ? b.bin + 1
            : b.bin
          : null
    if (rawIdx === null || !Number.isFinite(rawIdx)) continue
    const clampedIdx = Math.max(1, Math.min(10, Math.round(rawIdx)))
    binByIndex.set(clampedIdx, {
      bin_index: clampedIdx,
      range_label: b.range_label ?? (clampedIdx / 10).toFixed(1),
      avg_confidence: toUnit(b.avg_confidence),
      empirical_accuracy: toUnit(b.empirical_accuracy ?? b.accuracy),
      count: Math.max(0, Math.round(toFiniteNumber(b.count ?? b.sample_count, 0))),
    })
  }

  const calibrationBins: EvalCalibrationBin[] = Array.from({ length: 10 }, (_, idx) => {
    const binIndex = idx + 1
    return (
      binByIndex.get(binIndex) ?? {
        bin_index: binIndex,
        range_label: (binIndex / 10).toFixed(1),
        avg_confidence: 0,
        empirical_accuracy: 0,
        count: 0,
      }
    )
  })

  const ece10Bin = toFiniteNumber(
    raw.ece_10_bin ?? raw.calibration?.ece_10bin ?? raw.calibration?.ece_10_bin,
    0,
  )
  const costSavedPct = toFiniteNumber(
    raw.cost_saved_pct ?? raw.calibration?.cost_saved_pct,
    0,
  )
  const visitDenom = Math.max(1, evaluatedVisits)
  const costPerVisitEur = toFiniteNumber(
    raw.cost_per_visit_eur,
    raw.calibration?.total_cost_usd != null
      ? toFiniteNumber(raw.calibration.total_cost_usd, 0) / visitDenom
      : 0,
  )
  const allLlmCostPerVisitEur = toFiniteNumber(
    raw.all_llm_cost_per_visit_eur,
    raw.calibration?.total_baseline_cost_usd != null
      ? toFiniteNumber(raw.calibration.total_baseline_cost_usd, 0) / visitDenom
      : 0,
  )
  const d3P50LatencyMs = toFiniteNumber(
    raw.d3_p50_latency_ms ?? raw.server_elapsed_ms,
    0,
  )
  const source: EvalDashboardResponse['source'] =
    raw.source ??
    (raw.engine_mode === 'fallback_json' ? 'backend_seed' : 'clickhouse_live')

  return {
    source,
    evaluated_visits: evaluatedVisits,
    avg_field_accuracy: avgFieldAccuracy,
    avg_flag_recall: avgFlagRecall,
    invented_answers_total: inventedAnswersTotal,
    ece_10_bin: ece10Bin,
    cost_saved_pct: costSavedPct,
    cost_per_visit_eur: costPerVisitEur,
    all_llm_cost_per_visit_eur: allLlmCostPerVisitEur,
    d3_p50_latency_ms: d3P50LatencyMs,
    calibration_bins: calibrationBins,
    leaderboard,
    calibrated_thresholds: raw.calibrated_thresholds ?? null,
    engine_mode: raw.engine_mode,
    updated_at: raw.updated_at ?? new Date().toISOString(),
  }
}

export async function fetchEvalDashboard(): Promise<EvalDashboardResponse> {
  const raw = await requestJson<RawBackendEvalResponse>('/api/eval', { method: 'GET' })
  return normalizeEvalDashboard(raw)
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

      if (response.status === 401) {
        handleUnauthorized()
        closed = true
      }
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
