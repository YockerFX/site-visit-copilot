// Lightweight client for ThatCrispyToast/g2-claude-remote's `claude-remote-bridge` (port 8790).
// Locks onto a single pinned / auto-selected Claude Code Orchestrator `/rc` session.

export interface RcActiveSession {
  id: string
  title: string
  status: string
  workerStatus: string
  connectionStatus: string
  model: string | null
  pinned?: boolean
  context?: { usedTokens: number; maxTokens: number; percent: number } | null
  summary?: string | null
  needsAction?: string | null
}

export interface RcToolUse {
  name: string | null
  input: Record<string, unknown> | null
  id: string | null
}

export interface RcPermissionRequest {
  subtype: string | null
  toolName: string | null
  toolUseId: string | null
  input: Record<string, unknown> | null
  prompt: string | null
}

export interface RcEvent {
  type: string | null
  subtype: string | null
  role: 'user' | 'assistant' | null
  source: string | null
  text: string
  toolUses: RcToolUse[]
  sequenceNum: number | null
  id: string | null
  timestamp: string | null
  isBlockingControl: boolean
  requestId: string | null
  settlesPrompt?: boolean
  toolUseId: string | null
  permissionRequest: RcPermissionRequest | null
  taskSummary?: string | null
}

export interface RcBridgeConfig {
  url: string
  token: string
  pinnedSessionId: string
  orchestratorFilter: string
}

export interface RcLogLine {
  seq: number
  prefix: string
  text: string
}

export interface RcPendingPrompt {
  requestId: string
  toolUseId: string | null
  title: string
  detail: string
}

const RC_STORAGE_KEY = 'cyber_hud_rc_config_v1'

export function defaultBridgeUrl(): string {
  const host = typeof window !== 'undefined' && window.location.hostname
    ? window.location.hostname
    : '127.0.0.1'
  return `http://${host}:8790`
}

export function loadRcConfig(): RcBridgeConfig {
  const fallback: RcBridgeConfig = {
    url: defaultBridgeUrl(),
    token: '',
    pinnedSessionId: '',
    orchestratorFilter: 'orchestrator',
  }
  try {
    const raw = window.localStorage.getItem(RC_STORAGE_KEY)
    if (!raw) return fallback
    const parsed = JSON.parse(raw) as Partial<RcBridgeConfig>
    return {
      url: typeof parsed.url === 'string' && parsed.url.trim() ? parsed.url.trim() : fallback.url,
      token: typeof parsed.token === 'string' ? parsed.token.trim() : '',
      pinnedSessionId: typeof parsed.pinnedSessionId === 'string' ? parsed.pinnedSessionId : '',
      orchestratorFilter:
        typeof parsed.orchestratorFilter === 'string'
          ? parsed.orchestratorFilter
          : fallback.orchestratorFilter,
    }
  } catch {
    return fallback
  }
}

export function saveRcConfig(cfg: RcBridgeConfig): void {
  try {
    window.localStorage.setItem(RC_STORAGE_KEY, JSON.stringify(cfg))
  } catch {
    // Ignore storage quota errors
  }
}

function summarizeTool(tool: RcToolUse): string {
  const name = tool.name || 'Tool'
  const inp = tool.input ?? {}
  const hint =
    (typeof inp.command === 'string' && inp.command) ||
    (typeof inp.file_path === 'string' && inp.file_path) ||
    (typeof inp.path === 'string' && inp.path) ||
    (typeof inp.pattern === 'string' && inp.pattern) ||
    (typeof inp.description === 'string' && inp.description) ||
    ''
  const compact = hint.replace(/\s+/g, ' ').trim().slice(0, 64)
  return compact ? `${name}: ${compact}` : name
}

export function eventToLogLines(ev: RcEvent): RcLogLine[] {
  const seq = ev.sequenceNum ?? 0
  const lines: RcLogLine[] = []

  if (ev.isBlockingControl && ev.permissionRequest) {
    const pr = ev.permissionRequest
    const detail = pr.toolName
      ? summarizeTool({ name: pr.toolName, input: pr.input, id: pr.toolUseId })
      : pr.prompt || 'Action required'
    lines.push({ seq, prefix: '[!]', text: `ALLOW? ${detail}` })
    return lines
  }

  if (ev.role === 'user' && ev.text.trim()) {
    lines.push({ seq, prefix: '>', text: ev.text.trim() })
  } else if (ev.role === 'assistant') {
    if (ev.text.trim()) {
      lines.push({ seq, prefix: '', text: ev.text.trim() })
    }
    if (Array.isArray(ev.toolUses)) {
      for (const tool of ev.toolUses) {
        lines.push({ seq, prefix: '$', text: summarizeTool(tool) })
      }
    }
  } else if (ev.taskSummary && ev.taskSummary.trim()) {
    lines.push({ seq, prefix: '·', text: ev.taskSummary.trim() })
  }

  return lines
}

export function pickOrchestratorSession(
  sessions: RcActiveSession[],
  pinnedId: string,
  filterKeyword: string,
): RcActiveSession | null {
  if (sessions.length === 0) return null
  if (pinnedId) {
    const exact = sessions.find((s) => s.id === pinnedId)
    if (exact) return exact
  }
  const kw = filterKeyword.trim().toLowerCase()
  if (kw) {
    const byKeyword = sessions.find((s) => s.title.toLowerCase().includes(kw))
    if (byKeyword) return byKeyword
  }
  const pinnedInClaude = sessions.find((s) => s.pinned)
  if (pinnedInClaude) return pinnedInClaude
  return sessions[0] ?? null
}

export class RcBridgeClient {
  private readonly base: string
  private readonly token: string

  constructor(baseUrl: string, token: string) {
    this.base = baseUrl.replace(/\/+$/, '')
    this.token = token.trim()
  }

  private headers(json = false): Record<string, string> {
    const h: Record<string, string> = {}
    if (this.token) h.Authorization = `Bearer ${this.token}`
    if (json) h['Content-Type'] = 'application/json'
    return h
  }

  private async req<T>(path: string, init?: RequestInit, timeoutMs = 15_000): Promise<T> {
    const abort = new AbortController()
    const timer = window.setTimeout(() => abort.abort(), timeoutMs)
    try {
      const res = await fetch(`${this.base}${path}`, { ...init, signal: abort.signal })
      const text = await res.text()
      let data: unknown = null
      try {
        data = text ? JSON.parse(text) : null
      } catch {
        data = null
      }
      if (!res.ok) {
        const errField = (data as { error?: unknown } | null)?.error
        const msg =
          typeof errField === 'string'
            ? errField
            : res.status === 401
              ? 'Invalid token (401)'
              : `HTTP ${res.status}`
        throw new Error(msg)
      }
      return data as T
    } catch (err: unknown) {
      if (abort.signal.aborted) {
        throw new Error('Bridge timeout')
      }
      throw err instanceof Error ? err : new Error(String(err))
    } finally {
      window.clearTimeout(timer)
    }
  }

  public async listSessions(): Promise<RcActiveSession[]> {
    const res = await this.req<{ sessions?: RcActiveSession[] }>('/api/sessions', {
      headers: this.headers(),
    })
    return res.sessions ?? []
  }

  public async getHistory(sessionId: string, limit = 30): Promise<RcEvent[]> {
    const sid = encodeURIComponent(sessionId)
    const res = await this.req<{ events?: RcEvent[] }>(
      `/api/sessions/${sid}/events?limit=${limit}`,
      { headers: this.headers() },
    )
    return res.events ?? []
  }

  public async sendMessage(sessionId: string, text: string): Promise<void> {
    const sid = encodeURIComponent(sessionId)
    await this.req(`/api/sessions/${sid}/send`, {
      method: 'POST',
      headers: this.headers(true),
      body: JSON.stringify({ text }),
    })
  }

  public async answerPermission(
    sessionId: string,
    prompt: RcPendingPrompt,
    decision: 'allow' | 'deny',
  ): Promise<void> {
    const sid = encodeURIComponent(sessionId)
    await this.req(`/api/sessions/${sid}/permission`, {
      method: 'POST',
      headers: this.headers(true),
      body: JSON.stringify({
        request_id: prompt.requestId,
        tool_use_id: prompt.toolUseId,
        decision,
      }),
    })
  }

  public async interrupt(sessionId: string): Promise<void> {
    const sid = encodeURIComponent(sessionId)
    await this.req(`/api/sessions/${sid}/interrupt`, {
      method: 'POST',
      headers: this.headers(true),
      body: JSON.stringify({}),
    })
  }

  public openStream(
    sessionId: string,
    fromSeq: number,
    onEvent: (ev: RcEvent) => void,
    onError: (msg: string) => void,
    onOpen?: () => void,
  ): () => void {
    const sid = encodeURIComponent(sessionId)
    const qs = new URLSearchParams({ from_seq: String(fromSeq) })
    if (this.token) qs.set('token', this.token)
    const es = new EventSource(`${this.base}/api/sessions/${sid}/stream?${qs.toString()}`)
    let closed = false

    es.onopen = () => {
      if (!closed) onOpen?.()
    }

    es.onmessage = (msg: MessageEvent) => {
      if (closed || !msg.data) return
      try {
        onEvent(JSON.parse(String(msg.data)) as RcEvent)
      } catch {
        // Ignore malformed SSE frame
      }
    }

    es.addEventListener('error', (ev: Event) => {
      if (closed) return
      const payload = (ev as MessageEvent).data
      if (typeof payload === 'string' && payload) {
        try {
          const parsed = JSON.parse(payload) as { error?: string }
          onError(parsed.error || 'Stream closed')
        } catch {
          onError('Stream error')
        }
        closed = true
        es.close()
        return
      }
      if (es.readyState === EventSource.CLOSED) {
        closed = true
        onError('Stream disconnected')
      }
    })

    return () => {
      closed = true
      es.close()
    }
  }
}
