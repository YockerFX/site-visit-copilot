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
      className="fixed inset-0 z-[60] flex items-center justify-center bg-[#1B1D20]/40 p-4 "
      role="dialog"
      aria-modal="true"
      aria-label="API-Token"
    >
      <form
        className="w-full max-w-md space-y-4 rounded-[10px] border border-[#E4E4E7] bg-white p-6"
        onSubmit={(e) => {
          e.preventDefault()
          if (value.trim()) {
            onSubmit(value.trim())
            setValue('')
          }
        }}
      >
        <div className="flex items-center gap-2 text-[15px] font-semibold text-[#1B1D20]">
          <KeyRound className="h-4 w-4 text-[#1B1D20]" />
          API-Token eingeben
        </div>
        <p className="text-[13px] text-[#3F3F46]">
          Das Backend verlangt ein Bearer-Token. Es wird nur in dieser Browser-Sitzung gespeichert.
        </p>
        {message && (
          <p role="alert" className="rounded-lg bg-[#FFF4F2] px-3 py-2 text-[13px] font-medium text-[#C2371F]">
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
          className="w-full rounded-lg border border-[#D4D4D8] px-3 py-2 text-[14px] focus:border-[#1B1D20]"
        />
        <button
          type="submit"
          disabled={!value.trim()}
          className="w-full rounded-full bg-[#1B1D20] px-4 py-2 text-[14px] font-semibold text-[#FDFDFB] disabled:opacity-40 cursor-pointer"
        >
          Verbinden
        </button>
      </form>
    </div>
  )
}
