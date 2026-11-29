import { useState } from 'react'
import type { FormEvent } from 'react'
import { LoginError } from '@/lib/api'

interface LoginScreenProps {
  notice: string | null
  onLogin: (username: string, password: string) => Promise<void>
}

export function LoginScreen({ notice, onLogin }: LoginScreenProps) {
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
      await onLogin(username.trim(), password)
    } catch (err) {
      setPassword('')
      setError(err instanceof LoginError ? err.message : 'Anmeldung fehlgeschlagen.')
      setBusy(false)
    }
  }

  const shown = error ?? notice
  const inputClass =
    'w-full rounded-xl border border-[#E6E3DC] bg-white px-3 py-2.5 text-[14px] text-[#1B1D20] outline-none focus:border-[#1C71EF]'

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#F7F5EF] p-4 text-[#1B1D20]">
      <form
        onSubmit={submit}
        aria-labelledby="login-title"
        className="w-full max-w-[400px] space-y-5 rounded-2xl border border-[#E6E3DC] bg-[#FBFAF7] p-8 shadow-lg shadow-black/5"
      >
        <div className="flex items-center gap-2.5">
          <img src="/favicon.svg" alt="" className="h-8 w-8 rounded-md" />
          <div>
            <h1 id="login-title" className="text-[20px] font-bold tracking-[-0.02em]">
              Anmelden
            </h1>
            <p className="text-[12.5px] text-[#71717A]">Site Visit Copilot · Backoffice</p>
          </div>
        </div>
        {shown && (
          <p role="alert" className="rounded-xl bg-[#FFF4F2] px-3 py-2 text-[13px] font-medium text-[#C2371F]">
            {shown}
          </p>
        )}
        <div className="space-y-1.5">
          <label htmlFor="login-username" className="text-[13px] font-medium text-[#3F3F46]">
            Benutzername
          </label>
          <input
            id="login-username"
            type="text"
            autoFocus
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            className={inputClass}
          />
        </div>
        <div className="space-y-1.5">
          <label htmlFor="login-password" className="text-[13px] font-medium text-[#3F3F46]">
            Passwort
          </label>
          <input
            id="login-password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className={inputClass}
          />
        </div>
        <button
          type="submit"
          disabled={busy || !username.trim() || !password}
          className="shopify-primary-pill w-full justify-center py-2.5 disabled:cursor-not-allowed disabled:opacity-45"
        >
          {busy ? 'Anmelden …' : 'Anmelden'}
        </button>
      </form>
    </main>
  )
}
