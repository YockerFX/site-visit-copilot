import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, login } from '@/lib/api'
import type { Session } from '@/lib/api'

interface LoginScreenProps {
  message?: string | null
  onLoggedIn: (session: Session) => void
}

/** Username/password sign-in; the session lives in sessionStorage only. */
export function LoginScreen({ message, onLoggedIn }: LoginScreenProps) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy || !username.trim() || !password) return
    setBusy(true)
    setError(null)
    try {
      onLoggedIn(await login(username.trim(), password))
      setPassword('')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Backend nicht erreichbar.')
    } finally {
      setBusy(false)
    }
  }

  const shown = error ?? message ?? null
  const inputClass =
    'w-full rounded-lg border border-[#D4D4D8] bg-white px-3 py-2.5 text-[15px] text-[#1B1D20] focus:border-[#1B1D20]'

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#FDFDFB] p-4">
      <form
        onSubmit={submit}
        className="w-full max-w-[400px] space-y-5 rounded-[10px] border border-[#E4E4E7] bg-white p-8"
        aria-labelledby="login-title"
      >
        <div className="space-y-1">
          <h1 id="login-title" className="text-[24px] font-semibold tracking-[-0.02em] text-[#1B1D20]">
            Anmelden
          </h1>
          <p className="text-[14px] text-[#6B6B73]">Site Visit Copilot · Backoffice</p>
        </div>
        {shown && (
          <p role="alert" className="rounded-lg bg-[#FFF4F2] px-3 py-2 text-[13px] font-medium text-[#C2371F]">
            {shown}
          </p>
        )}
        <label className="block space-y-1.5">
          <span className="text-[13px] font-medium text-[#3F3F46]">Benutzername</span>
          <input
            type="text"
            autoFocus
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            className={inputClass}
          />
        </label>
        <label className="block space-y-1.5">
          <span className="text-[13px] font-medium text-[#3F3F46]">Passwort</span>
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className={inputClass}
          />
        </label>
        <button
          type="submit"
          disabled={busy || !username.trim() || !password}
          className="w-full cursor-pointer rounded-full bg-[#1B1D20] px-4 py-2.5 text-[15px] font-semibold text-[#FDFDFB] disabled:cursor-not-allowed disabled:opacity-40"
        >
          {busy ? 'Anmelden …' : 'Anmelden'}
        </button>
      </form>
    </main>
  )
}
