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
    Partial<D3PreviewResponse> & {
      insights?: D3InsightCard[]
      server_elapsed_ms?: number
      plz?: string
      street_twin?: Record<string, unknown> | null
    }
  >('/api/d3/preview', {
    method: 'POST',
    body: JSON.stringify(intake),
  })
  const insights = raw.d3_insights ?? raw.insights ?? []
  return {
    elapsed_ms: raw.elapsed_ms ?? raw.server_elapsed_ms ?? 0,
    era_bucket: raw.era_bucket ?? intake.era_bucket ?? '1958_1968',
    postal_code: raw.postal_code ?? raw.plz ?? intake.postal_code,
    vnb_name: raw.vnb_name ?? insights.find((i) => i.vnb_name)?.vnb_name ?? null,
    silent_by_default:
      typeof raw.silent_by_default === 'boolean' ? raw.silent_by_default : insights.length === 0,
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

interface RawBackendEvalLeaderboardRow {
  visit_id?: string
  label?: string
  suite_id?: string
  model_name?: string
  runs?: number
  field_accuracy?: number
  avg_field_accuracy?: number
  flag_recall?: number
  avg_flag_recall?: number
  false_positives?: number
  invented_answers?: number
  hallucinated_fields?: number
  avg_latency_ms?: number
  status?: 'pass' | 'warn'
  known_failure?: string | null
}

interface RawBackendEvalBin {
  bin?: number
  bin_index?: number
  range_label?: string
  sample_count?: number
  count?: number
  accuracy?: number
  empirical_accuracy?: number
  avg_confidence?: number
}

interface RawEvalResponse extends Omit<Partial<EvalDashboardResponse>, 'leaderboard'> {
  leaderboard?: RawBackendEvalLeaderboardRow[]
  calibration?: {
    ece_10bin?: number
    total_samples?: number
    bins?: RawBackendEvalBin[]
    total_cost_usd?: number
    total_baseline_cost_usd?: number
    cost_saved_pct?: number
  }
  server_elapsed_ms?: number
}

function toPercent(value: number): number {
  const pct = value <= 1 ? value * 100 : value
  return Math.round(pct * 10) / 10
}

export async function fetchEvalDashboard(): Promise<EvalDashboardResponse> {
  const raw = await requestJson<RawEvalResponse>('/api/eval', { method: 'GET' })

  // Backward-compatible fast path if payload already conforms to EvalDashboardResponse
  if (Array.isArray(raw.calibration_bins) && typeof raw.ece_10_bin === 'number') {
    return {
      source: raw.source ?? (raw.engine_mode === 'fallback_json' ? 'backend_seed' : 'clickhouse_live'),
      evaluated_visits: raw.evaluated_visits ?? raw.leaderboard?.length ?? 0,
      avg_field_accuracy: raw.avg_field_accuracy ?? 0,
      avg_flag_recall: raw.avg_flag_recall ?? 0,
      invented_answers_total: raw.invented_answers_total ?? 0,
      ece_10_bin: raw.ece_10_bin,
      cost_saved_pct: raw.cost_saved_pct ?? 0,
      cost_per_visit_eur: raw.cost_per_visit_eur ?? 0,
      all_llm_cost_per_visit_eur: raw.all_llm_cost_per_visit_eur ?? 0,
      d3_p50_latency_ms: raw.d3_p50_latency_ms ?? raw.server_elapsed_ms ?? 0,
      calibration_bins: raw.calibration_bins,
      leaderboard: (raw.leaderboard ?? []) as EvalDashboardResponse['leaderboard'],
      calibrated_thresholds: raw.calibrated_thresholds ?? null,
      engine_mode: raw.engine_mode,
      updated_at: raw.updated_at ?? new Date().toISOString(),
    }
  }

  const rawRows = Array.isArray(raw.leaderboard) ? raw.leaderboard : []
  let totalRuns = 0
  let weightedAccSum = 0
  let weightedRecallSum = 0
  let inventedTotal = 0

  const leaderboard: EvalDashboardResponse['leaderboard'] = rawRows.map((row, idx) => {
    const runs = typeof row.runs === 'number' && row.runs > 0 ? row.runs : 1
    const fieldAccuracy = toPercent(row.field_accuracy ?? row.avg_field_accuracy ?? 0)
    const flagRecall = toPercent(row.flag_recall ?? row.avg_flag_recall ?? 0)
    const falsePositives = Number(row.false_positives ?? 0)
    const inventedAnswers = Number(row.invented_answers ?? row.hallucinated_fields ?? 0)

    totalRuns += runs
    weightedAccSum += fieldAccuracy * runs
    weightedRecallSum += flagRecall * runs
    inventedTotal += inventedAnswers

    const defaultLabel = [
      row.model_name ?? `Run #${idx + 1}`,
      row.suite_id ? `· ${row.suite_id}` : '',
      typeof row.runs === 'number' ? `(${row.runs}x)` : '',
    ]
      .filter(Boolean)
      .join(' ')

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

  const rawBins = Array.isArray(raw.calibration?.bins) ? raw.calibration.bins : []
  const maxBinIdx = rawBins.reduce((max, b, i) => Math.max(max, b.bin ?? b.bin_index ?? i), 0)
  const isZeroIndexed = maxBinIdx <= 9

  const calibrationBins: EvalDashboardResponse['calibration_bins'] = rawBins
    .map((b, idx) => {
      const binNum = b.bin ?? b.bin_index ?? idx
      const upperTenths = isZeroIndexed ? binNum + 1 : binNum
      return {
        bin_index: binNum,
        range_label: b.range_label ?? (upperTenths / 10).toFixed(1),
        avg_confidence: Number(b.avg_confidence ?? 0),
        empirical_accuracy: Number(b.empirical_accuracy ?? b.accuracy ?? 0),
        count: Number(b.count ?? b.sample_count ?? 0),
      }
    })
    .sort((a, b) => a.bin_index - b.bin_index)

  const evaluatedVisits = raw.evaluated_visits ?? totalRuns
  const divisor = Math.max(evaluatedVisits, 1)
  const totalCost = Number(raw.calibration?.total_cost_usd ?? 0)
  const totalBaselineCost = Number(raw.calibration?.total_baseline_cost_usd ?? 0)

  return {
    source:
      raw.source ?? (raw.engine_mode === 'fallback_json' ? 'backend_seed' : 'clickhouse_live'),
    evaluated_visits: evaluatedVisits,
    avg_field_accuracy:
      raw.avg_field_accuracy ?? (totalRuns > 0 ? Math.round((weightedAccSum / totalRuns) * 10) / 10 : 0),
    avg_flag_recall:
      raw.avg_flag_recall ?? (totalRuns > 0 ? Math.round((weightedRecallSum / totalRuns) * 10) / 10 : 0),
    invented_answers_total: raw.invented_answers_total ?? inventedTotal,
    ece_10_bin: Number(raw.calibration?.ece_10bin ?? 0),
    cost_saved_pct: Number(raw.calibration?.cost_saved_pct ?? raw.cost_saved_pct ?? 0),
    cost_per_visit_eur: raw.cost_per_visit_eur ?? totalCost / divisor,
    all_llm_cost_per_visit_eur: raw.all_llm_cost_per_visit_eur ?? totalBaselineCost / divisor,
    d3_p50_latency_ms: Number(raw.d3_p50_latency_ms ?? raw.server_elapsed_ms ?? 0),
    calibration_bins: calibrationBins,
    leaderboard,
    calibrated_thresholds: raw.calibrated_thresholds ?? null,
    engine_mode: raw.engine_mode,
    updated_at: raw.updated_at ?? new Date().toISOString(),
  }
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
