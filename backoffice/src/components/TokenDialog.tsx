import { useState } from 'react'
import { KeyRound } from 'lucide-react'

interface TokenDialogProps {
  open: boolean
  message?: string | null
  onSubmit: (token: string) => void
}

/** Asks the planner for the API token once per browser session (kept in sessionStorage only). */
export function TokenDialog({ open, message, onSubmit }: TokenDialogProps) {
  const [value, setValue] = useState('')
  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center bg-black/55 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label="API-Token"
    >
      <form
        className="w-full max-w-md space-y-4 rounded-[22px] border border-[#E6E3DC] bg-white p-6 shadow-2xl"
        onSubmit={(e) => {
          e.preventDefault()
          if (value.trim()) {
            onSubmit(value.trim())
            setValue('')
          }
        }}
      >
        <div className="flex items-center gap-2 text-[15px] font-semibold text-[#1B1D20]">
          <KeyRound className="h-4 w-4 text-[#1C71EF]" />
          API-Token eingeben
        </div>
        <p className="text-[13px] text-[#52525B]">
          Das Backend verlangt ein Bearer-Token. Es wird nur in dieser Browser-Sitzung gespeichert.
        </p>
        {message && (
          <p role="alert" className="rounded-lg bg-[#FEF2F2] px-3 py-2 text-[13px] font-medium text-[#B91C1C]">
            {message}
          </p>
        )}
        <input
          type="password"
          autoFocus
          autoComplete="off"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="API_TOKEN"
          className="w-full rounded-lg border border-[#D4D4D8] px-3 py-2 text-[14px] outline-none focus:border-[#1C71EF]"
        />
        <button
          type="submit"
          disabled={!value.trim()}
          className="w-full rounded-full bg-[#1B1D20] px-4 py-2 text-[14px] font-semibold text-white disabled:opacity-40 cursor-pointer"
        >
          Verbinden
        </button>
      </form>
    </div>
  )
}
