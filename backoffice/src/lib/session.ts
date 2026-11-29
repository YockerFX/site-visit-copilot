// Account session state. Lives in sessionStorage only (never localStorage) and is never logged.
// The `#token=` service fallback stays in api.ts (unchanged behaviour) and is only consulted here
// to decide which bearer to send.

export type Role = 'consultant' | 'planner' | 'admin'

export interface AuthUser {
  username: string
  display_name: string
  role: Role
}

export interface StoredSession {
  token: string
  user: AuthUser
  expires_at: string
}

export const SESSION_EXPIRED_MESSAGE = 'Session expired. Please sign in again.'
export const FORBIDDEN_MESSAGE = 'You do not have permission for this action.'
export const PLANNER_ONLY_HINT = 'Planners only'

const SESSION_KEY = 'svc_session'
const ROLES: readonly string[] = ['consultant', 'planner', 'admin']

let notice: string | null = null
const sessionListeners = new Set<() => void>()
const forbiddenListeners = new Set<() => void>()

function storage(): Storage | null {
  return typeof window === 'undefined' ? null : window.sessionStorage
}

function isStoredSession(v: unknown): v is StoredSession {
  if (!v || typeof v !== 'object') return false
  const s = v as Record<string, unknown>
  const u = s.user as Record<string, unknown> | undefined
  return (
    typeof s.token === 'string' &&
    typeof s.expires_at === 'string' &&
    !!u &&
    typeof u.username === 'string' &&
    typeof u.display_name === 'string' &&
    typeof u.role === 'string' &&
    ROLES.includes(u.role)
  )
}

function emit() {
  sessionListeners.forEach((l) => l())
}

export function isExpired(expiresAt: string): boolean {
  const t = Date.parse(expiresAt)
  return !Number.isFinite(t) || t <= Date.now()
}

function readRaw(): string | null {
  return storage()?.getItem(SESSION_KEY) ?? null
}

/** Pure read: the stored session, or null if absent, corrupt or expired. */
export function getSession(): StoredSession | null {
  const raw = readRaw()
  if (!raw) return null
  try {
    const parsed: unknown = JSON.parse(raw)
    if (isStoredSession(parsed) && !isExpired(parsed.expires_at)) return parsed
  } catch {
    // corrupt entry: treated as no session, purged by purgeIfExpired
  }
  return null
}

/** Drops a stored but expired/corrupt session and flags the "expired" notice. */
export function purgeIfExpired(): void {
  if (readRaw() && !getSession()) clearSession(SESSION_EXPIRED_MESSAGE)
}

export function setSession(session: StoredSession): void {
  storage()?.setItem(SESSION_KEY, JSON.stringify(session))
  notice = null
  emit()
}

export function clearSession(message: string | null = null): void {
  storage()?.removeItem(SESSION_KEY)
  notice = message
  emit()
}

export function getNotice(): string | null {
  return notice
}

export function subscribeSession(listener: () => void): () => void {
  sessionListeners.add(listener)
  return () => sessionListeners.delete(listener)
}

export function onForbidden(listener: () => void): () => void {
  forbiddenListeners.add(listener)
  return () => forbiddenListeners.delete(listener)
}

export function emitForbidden(): void {
  forbiddenListeners.forEach((l) => l())
}

export function roleLabel(role: Role): string {
  return role === 'consultant' ? 'Consultant' : role === 'planner' ? 'Planner' : 'Admin'
}
