import { Bell, Camera, Flag, History, Mic, PenLine } from 'lucide-react'
import type { ReactNode } from 'react'
import type { TimelineEvent } from '@/types/visit'

const ICONS: Record<TimelineEvent['kind'], ReactNode> = {
  system: <History className="h-3.5 w-3.5" aria-hidden />,
  voice: <Mic className="h-3.5 w-3.5" aria-hidden />,
  photo: <Camera className="h-3.5 w-3.5" aria-hidden />,
  flag: <Flag className="h-3.5 w-3.5" aria-hidden />,
  comment: <Bell className="h-3.5 w-3.5" aria-hidden />,
  action: <PenLine className="h-3.5 w-3.5" aria-hidden />,
}

/** Every request, upload, override and acknowledgement of the visit, newest first. */
export function AuditTimeline({ events }: { events: TimelineEvent[] }) {
  const shown = events.slice(0, 40)
  return (
    <section aria-label="Verlauf" className="rounded-2xl border border-[#D4D4D8] bg-white p-4">
      <h2 className="mb-3 text-[14px] font-bold text-[#1A1A1A]">Verlauf</h2>
      {shown.length === 0 ? (
        <p className="text-[13px] text-[#52525B]">Noch keine Ereignisse.</p>
      ) : (
        <ol className="space-y-3">
          {shown.map((ev) => (
            <li key={ev.id} className="flex gap-2 text-[13px] text-[#1A1A1A]">
              <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-[#1B1D20] bg-[#F4F4F5]">
                {ICONS[ev.kind]}
              </span>
              <div className="min-w-0">
                <p className="break-words">{ev.text}</p>
                <p className="text-[11px] text-[#52525B]">
                  {[ev.author, ev.time, ev.badge].filter(Boolean).join(' · ')}
                </p>
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
