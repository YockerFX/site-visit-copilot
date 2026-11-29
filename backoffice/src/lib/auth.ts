import { createContext, useContext, useEffect, useState, useSyncExternalStore } from 'react'
import {
  ApiClientError,
  fetchMe,
  hasServiceToken,
  isBackendConfigured,
  loginRequest,
  logoutRequest,
  dropServiceToken,
  clearBlobCache,
} from '@/lib/api'
import {
  SESSION_EXPIRED_MESSAGE,
  clearSession,
  getNotice,
  getSession,
  purgeIfExpired,
  isExpired,
  setSession,
  subscribeSession,
  type AuthUser,
} from '@/lib/session'

export interface AuthContextValue {
  /** null in standalone demo mode (no backend, no login). */
  user: AuthUser | null
  /** Planner actions are allowed everywhere except for consultants. */
  canPlan: boolean
  logout: () => Promise<void>
}

export const AuthContext = createContext<AuthContextValue>({
  user: null,
  canPlan: true,
  logout: async () => {},
})

export function useAuth(): AuthContextValue {
  return useContext(AuthContext)
}

// Mirrors what GET /api/auth/me returns for the API_TOKEN service caller.
const SERVICE_FALLBACK_USER: AuthUser = { username: 'service', display_name: 'Service', role: 'admin' }

export type AuthState =
  | { status: 'loading' }
  | { status: 'anon'; notice: string | null }
  | { status: 'authed'; user: AuthUser | null }

// Bumps whenever the stored session changes so the hook re-reads it.
let version = 0
subscribeSession(() => {
  version += 1
})
function snapshot(): number {
  return version
}

export function useAuthState(): { state: AuthState; login: (u: string, p: string) => Promise<void>; logout: () => Promise<void> } {
  useSyncExternalStore(subscribeSession, snapshot)
  const [serviceUser, setServiceUser] = useState<AuthUser | null>(null)
  const [serviceChecked, setServiceChecked] = useState(false)

  const backend = isBackendConfigured()
  const session = backend ? getSession() : null
  const useService = backend && !session && hasServiceToken()

  useEffect(() => {
    if (!useService || serviceChecked) return
    let cancelled = false
    fetchMe()
      .then((me) => {
        if (!cancelled) setServiceUser(me.user)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        // 401 already cleared the token. A network blip must not log the planner out mid-demo:
        // keep the token and act as the service account (the server still checks every call).
        if (err instanceof ApiClientError && err.status === 401) dropServiceToken()
        else setServiceUser(SERVICE_FALLBACK_USER)
      })
      .finally(() => {
        if (!cancelled) setServiceChecked(true)
      })
    return () => {
      cancelled = true
    }
  }, [useService, serviceChecked])

  useEffect(() => {
    purgeIfExpired()
  }, [])

  // Expire the session exactly when expires_at passes.
  const expiresAt = session?.expires_at ?? null
  useEffect(() => {
    if (!expiresAt) return
    const ms = Date.parse(expiresAt) - Date.now()
    const id = window.setTimeout(
      () => {
        if (isExpired(expiresAt)) clearSession(SESSION_EXPIRED_MESSAGE)
      },
      Math.min(Math.max(ms, 0) + 50, 2 ** 31 - 1),
    )
    return () => window.clearTimeout(id)
  }, [expiresAt])

  async function login(username: string, password: string) {
    const res = await loginRequest(username, password)
    setSession({ token: res.token, user: res.user, expires_at: res.expires_at })
  }

  async function logout() {
    try {
      await logoutRequest()
    } catch {
      // the local session is cleared regardless of the server result
    }
    dropServiceToken()
    clearBlobCache()
    setServiceUser(null)
    setServiceChecked(false)
    clearSession(null)
  }

  let state: AuthState
  if (!backend) state = { status: 'authed', user: null }
  else if (session) state = { status: 'authed', user: session.user }
  else if (useService && !serviceChecked) state = { status: 'loading' }
  else if (useService && serviceUser) state = { status: 'authed', user: serviceUser }
  else state = { status: 'anon', notice: getNotice() }

  return { state, login, logout }
}
