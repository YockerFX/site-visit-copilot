import { useState } from 'react'
import { PlannerOnly } from '@/components/PlannerOnly'
import {
  AudioLines,
  Mic,
  PanelRight,
  Plus,
  Send,
  Sparkles,
  X,
} from 'lucide-react'
import type { VisitRecord } from '@/types/visit'

interface CopilotBarProps {
  visit: VisitRecord
  onOpenEvalModal: () => void
  onOpenFollowUpModal: () => void
  onResolveHotWaterWithPhoto: () => void
}

interface CopilotMessage {
  id: string
  role: 'user' | 'assistant'
  text: string
}

export function CopilotBar({
  visit,
  onOpenEvalModal,
  onOpenFollowUpModal,
  onResolveHotWaterWithPhoto,
}: CopilotBarProps) {
  const [open, setOpen] = useState(false)
  const [input, setInput] = useState('')
  const [messages, setMessages] = useState<CopilotMessage[]>([])

  function generateReply(prompt: string): string {
    const q = prompt.toLowerCase()
    const openFlags = visit.flags.filter((f) => !f.resolved)
    const missingItems = visit.items.filter((i) => i.status === 'missing')

    if (q.includes('block') || q.includes('fehlt') || q.includes('offen')) {
      if (openFlags.length === 0 && missingItems.length === 0) {
        return `Für ${visit.title} gibt es aktuell keine offenen Blocker. Alle Pflichtfelder sind belegt — der Besuch kann direkt freigegeben werden.`
      }
      const flagLines = openFlags.map((f) => `• ${f.title} (${f.recommendedAction})`).join('\n')
      return `Aktuell blockieren ${openFlags.length} Punkte die Angebotsfreigabe für ${visit.title}:\n${flagLines}`
    }

    if (q.includes('nachricht') || q.includes('kunde') || q.includes('sms') || q.includes('mail')) {
      return `Entwurf für ${visit.customer.name}:\n„Guten Tag ${visit.customer.name}, vielen Dank für den angenehmen Vor-Ort-Termin am ${visit.customer.street}. Für die finale Auslegung von PV & Wärmepumpe benötigen wir noch ein kurzes Foto Ihres Hausanschlusskastens (HAK) im Keller sowie eine kurze Rückbestätigung zum Warmwasserspeicher. Vielen Dank!“`
    }

    if (q.includes('kosten') || q.includes('asbest') || q.includes('zähler')) {
      return `Kostentreiber laut belegten Fotos (${visit.orderNumber}):\n• Zählerschrank-Tausch nach VDE-AR-N 4100 (Foto 05): ca. 2.400–3.200 € inkl. Montage.\n• Garagendach Wellfaserzement (Fotos 03/04): ohne Asbest-Negativbefund nicht mit PV belegbar (Sanierung ca. 4.500–8.000 € oder Garage aus Belegung streichen).`
    }

    return `Basierend auf ${visit.photos.length} Fotos und ${visit.items.length} Checklisten-Feldern für ${visit.title}: ${visit.houseBrief.headline}. Offene Hinweise: ${openFlags.length}. Frag mich gern nach Blockern, Kostentreibern oder einem Kunden-Entwurf.`
  }

  function handleAsk(question: string) {
    const trimmed = question.trim()
    if (!trimmed) return
    const userMsg: CopilotMessage = { id: `u-${Date.now()}`, role: 'user', text: trimmed }
    const replyMsg: CopilotMessage = {
      id: `a-${Date.now() + 1}`,
      role: 'assistant',
      text: generateReply(trimmed),
    }
    setMessages((prev) => [...prev, userMsg, replyMsg])
    setInput('')
    setOpen(true)
  }

  return (
    <>
      {/* Popover Copilot Panel styled after Reonic KI chat (#f7f5ef + #2d1800 bubbles + #1C71EF accent) */}
      {open && (
        <div className="fixed bottom-20 left-1/2 z-40 w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 overflow-hidden rounded-[26px] border border-[#E6E3DC] bg-white shadow-2xl shadow-black/15">
          <div className="flex items-center justify-between border-b border-[#ECE9E1] bg-[#FBFAF7] px-4 py-3">
            <div className="flex items-center gap-2.5">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#1C71EF] text-white shadow-xs">
                <Sparkles className="h-4 w-4" />
              </span>
              <div>
                <p className="text-[13px] font-semibold text-[#1B1D20]">Reonic KI · Site Visit Copilot</p>
                <p className="text-[11px] text-[#71717A]">
                  Beleggebundener Assistent · {visit.orderNumber} ({visit.title})
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="flex h-7 w-7 items-center justify-center rounded-full text-[#52525B] hover:bg-[#ECE9E1] cursor-pointer"
              aria-label="Copilot schließen"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="max-h-72 overflow-y-auto p-4 space-y-3 bg-[#F7F5EF]">
            {messages.length === 0 ? (
              <div className="space-y-2.5">
                <p className="text-[12.5px] text-[#3F3F46]">
                  Wähle eine Schnellaktion oder stelle eine Frage zu Fotos, Transkript und Checkliste:
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {[
                    'Was blockiert die Angebotsfreigabe?',
                    'Kostentreiber Asbest & Zähler zusammenfassen',
                    'Nachforderung an Kunden entwerfen',
                  ].map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => handleAsk(prompt)}
                      className="rounded-full border border-[#E6E3DC] bg-white px-3 py-1.5 text-[12px] font-medium text-[#1B1D20] hover:border-[#1C71EF] hover:text-[#1C71EF] cursor-pointer"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
                <div className="flex flex-wrap gap-2 pt-2 border-t border-[#E6E3DC]">
                  <PlannerOnly>
                  <button
                    type="button"
                    onClick={() => {
                      setOpen(false)
                      onResolveHotWaterWithPhoto()
                    }}
                    className="text-[12px] font-medium text-[#1C71EF] hover:underline cursor-pointer"
                  >
                    → Konflikt Warmwasser mit Foto lösen
                  </button>
                  </PlannerOnly>
                  <button
                    type="button"
                    onClick={() => {
                      setOpen(false)
                      onOpenFollowUpModal()
                    }}
                    className="text-[12px] font-medium text-[#1C71EF] hover:underline cursor-pointer"
                  >
                    → Nachforderung senden
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setOpen(false)
                      onOpenEvalModal()
                    }}
                    className="text-[12px] font-medium text-[#1C71EF] hover:underline cursor-pointer"
                  >
                    → Eval-Scorecard öffnen
                  </button>
                </div>
              </div>
            ) : (
              messages.map((m) => (
                <div
                  key={m.id}
                  className={
                    m.role === 'user'
                      ? 'ml-auto max-w-[85%] rounded-[18px] bg-[#2D1800] px-3.5 py-2.5 text-[13px] text-white shadow-xs'
                      : 'mr-auto max-w-[92%] rounded-[18px] border border-[#E6E3DC] bg-white px-3.5 py-2.5 text-[13px] leading-relaxed text-[#1B1D20] whitespace-pre-line'
                  }
                >
                  {m.text}
                </div>
              ))
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault()
              handleAsk(input)
            }}
            className="flex items-center gap-2 border-t border-[#ECE9E1] bg-white px-3 py-2.5"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Frage zu diesem Vor-Ort-Termin stellen..."
              className="flex-1 bg-transparent px-1 text-[13px] text-[#1B1D20] placeholder:text-[#8A8A8A] focus:outline-none"
            />
            <button
              type="submit"
              disabled={!input.trim()}
              className="flex h-8 w-8 items-center justify-center rounded-full bg-[#1C71EF] text-white hover:bg-[#155FD0] disabled:bg-[#E6E3DC] disabled:text-[#9A9A9A] cursor-pointer"
              aria-label="Absenden"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </form>
        </div>
      )}

      {/* Floating bottom pill directly echoing Shopify's "Mit Sidekick arbeiten" bar in Reonic colors */}
      <div className="fixed bottom-4 left-1/2 z-30 -translate-x-1/2">
        <div className="flex items-center gap-2 rounded-full border border-[#E6E3DC] bg-white/96 py-2 pl-2.5 pr-3 shadow-lg shadow-[#1B1D20]/10 backdrop-blur-md">
          <button
            type="button"
            onClick={() => setOpen((prev) => !prev)}
            className="flex items-center gap-2.5 pr-4 text-left cursor-pointer"
          >
            <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#1C71EF] text-white shadow-xs">
              <Sparkles className="h-3.5 w-3.5" />
            </span>
            <span className="text-[13.5px] font-medium text-[#52525B] hover:text-[#1B1D20]">
              Mit Reonic KI arbeiten
            </span>
          </button>

          <div className="flex items-center gap-1 text-[#555555]">
            <button
              type="button"
              onClick={() => setOpen(true)}
              className="flex h-7 w-7 items-center justify-center rounded-full hover:bg-[#F1F1F1] cursor-pointer"
              title="Schnellprompt wählen"
              aria-label="Schnellprompt wählen"
            >
              <Plus className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => handleAsk('Was blockiert die Angebotsfreigabe?')}
              className="flex h-7 w-7 items-center justify-center rounded-full hover:bg-[#F1F1F1] cursor-pointer"
              title="Gradium Voice-Zusammenfassung"
              aria-label="Voice-Zusammenfassung"
            >
              <Mic className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={onOpenEvalModal}
              className="flex h-7 w-7 items-center justify-center rounded-full hover:bg-[#F1F1F1] cursor-pointer"
              title="Eval-Scorecard (ClickHouse)"
              aria-label="Eval-Scorecard öffnen"
            >
              <AudioLines className="h-4 w-4" />
            </button>
            <div className="mx-1 h-4 w-px bg-[#E5E5E5]" />
            <button
              type="button"
              onClick={() => setOpen((prev) => !prev)}
              className="flex h-7 w-7 items-center justify-center rounded-full hover:bg-[#F1F1F1] cursor-pointer"
              title="Copilot-Panel umschalten"
              aria-label="Copilot-Panel umschalten"
            >
              <PanelRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>
    </>
  )
}
