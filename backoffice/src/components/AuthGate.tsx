import type { ReactNode } from 'react'
import { AuthContext, useAuthState } from '@/lib/auth'
import { LoginScreen } from '@/components/LoginScreen'

// Shows the login screen until a session (or the #token= service fallback) exists.
// Demo mode (no VITE_API_URL) renders the app directly.
export function AuthGate({ children }: { children: ReactNode }) {
  const { state, login, logout } = useAuthState()

  if (state.status === 'loading') {
    return (
      <div role="status" className="flex min-h-screen items-center justify-center bg-[#F7F5EF] text-[13px] text-[#71717A]">
        Loading…
      </div>
    )
  }
  if (state.status === 'anon') {
    return <LoginScreen notice={state.notice} onLogin={login} />
  }
  const user = state.user
  return (
    <AuthContext.Provider value={{ user, canPlan: !user || user.role !== 'consultant', logout }}>
      {children}
    </AuthContext.Provider>
  )
}
