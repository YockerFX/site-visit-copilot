import { useState } from 'react'
import {
  AudioLines,
  Mic,
  PanelRight,
  Plus,
  Send,
  MessageSquare,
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
      {/* Popover Copilot Panel styled after Reonic KI chat (#F4F4F5 + #2d1800 bubbles + #1B1D20 accent) */}
      {open && (
        <div className="fixed bottom-20 left-1/2 z-40 w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 overflow-hidden rounded-[10px] border border-[#E4E4E7] bg-white">
          <div className="flex items-center justify-between border-b border-[#E4E4E7] bg-[#FAFAFA] px-4 py-3">
            <div className="flex items-center gap-2.5">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#1B1D20] text-[#FDFDFB]">
                <MessageSquare className="h-4 w-4" />
              </span>
              <div>
                <p className="text-[13px] font-semibold text-[#1B1D20]">Reonic KI · Site Visit Copilot</p>
                <p className="text-[11px] text-[#6B6B73]">
                  Beleggebundener Assistent · {visit.orderNumber} ({visit.title})
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="flex h-7 w-7 items-center justify-center rounded-full text-[#3F3F46] hover:bg-[#E4E4E7] cursor-pointer"
              aria-label="Copilot schließen"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="max-h-72 overflow-y-auto p-4 space-y-3 bg-[#F4F4F5]">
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
                      className="rounded-full border border-[#E4E4E7] bg-white px-3 py-1.5 text-[12px] font-medium text-[#1B1D20] hover:border-[#1B1D20] hover:text-[#1B1D20] cursor-pointer"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
                <div className="flex flex-wrap gap-2 pt-2 border-t border-[#E4E4E7]">
                  <button
                    type="button"
                    onClick={() => {
                      setOpen(false)
                      onResolveHotWaterWithPhoto()
                    }}
                    className="text-[12px] font-medium text-[#1B1D20] hover:underline cursor-pointer"
                  >
                    → Konflikt Warmwasser mit Foto lösen
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setOpen(false)
                      onOpenFollowUpModal()
                    }}
                    className="text-[12px] font-medium text-[#1B1D20] hover:underline cursor-pointer"
                  >
                    → Nachforderung senden
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setOpen(false)
                      onOpenEvalModal()
                    }}
                    className="text-[12px] font-medium text-[#1B1D20] hover:underline cursor-pointer"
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
                      ? 'ml-auto max-w-[85%] rounded-[10px] bg-[#2D1800] px-3.5 py-2.5 text-[13px] text-[#FDFDFB]'
                      : 'mr-auto max-w-[92%] rounded-[10px] border border-[#E4E4E7] bg-white px-3.5 py-2.5 text-[13px] leading-relaxed text-[#1B1D20] whitespace-pre-line'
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
            className="flex items-center gap-2 border-t border-[#E4E4E7] bg-white px-3 py-2.5"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Frage zu diesem Vor-Ort-Termin stellen..."
              className="flex-1 bg-transparent px-1 text-[13px] text-[#1B1D20] placeholder:text-[#6B6B73]"
            />
            <button
              type="submit"
              disabled={!input.trim()}
              className="flex h-8 w-8 items-center justify-center rounded-full bg-[#1B1D20] text-[#FDFDFB] hover:bg-[#2E3136] disabled:bg-[#E4E4E7] disabled:text-[#6B6B73] cursor-pointer"
              aria-label="Absenden"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </form>
        </div>
      )}

      {/* Floating bottom pill directly echoing Shopify's "Mit Sidekick arbeiten" bar in Reonic colors */}
      <div className="fixed bottom-4 left-1/2 z-30 -translate-x-1/2">
        <div className="flex items-center gap-2 rounded-full border border-[#E4E4E7] bg-white py-2 pl-2.5 pr-3">
          <button
            type="button"
            onClick={() => setOpen((prev) => !prev)}
            className="flex items-center gap-2.5 pr-4 text-left cursor-pointer"
          >
            <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#1B1D20] text-[#FDFDFB]">
              <MessageSquare className="h-3.5 w-3.5" />
            </span>
            <span className="text-[13.5px] font-medium text-[#3F3F46] hover:text-[#1B1D20]">
              Mit Reonic KI arbeiten
            </span>
          </button>

          <div className="flex items-center gap-1 text-[#3F3F46]">
            <button
              type="button"
              onClick={() => setOpen(true)}
              className="flex h-7 w-7 items-center justify-center rounded-full hover:bg-[#E4E4E7] cursor-pointer"
              title="Schnellprompt wählen"
              aria-label="Schnellprompt wählen"
            >
              <Plus className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => handleAsk('Was blockiert die Angebotsfreigabe?')}
              className="flex h-7 w-7 items-center justify-center rounded-full hover:bg-[#E4E4E7] cursor-pointer"
              title="Gradium Voice-Zusammenfassung"
              aria-label="Voice-Zusammenfassung"
            >
              <Mic className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={onOpenEvalModal}
              className="flex h-7 w-7 items-center justify-center rounded-full hover:bg-[#E4E4E7] cursor-pointer"
              title="Eval-Scorecard (ClickHouse)"
              aria-label="Eval-Scorecard öffnen"
            >
              <AudioLines className="h-4 w-4" />
            </button>
            <div className="mx-1 h-4 w-px bg-[#E4E4E7]" />
            <button
              type="button"
              onClick={() => setOpen((prev) => !prev)}
              className="flex h-7 w-7 items-center justify-center rounded-full hover:bg-[#E4E4E7] cursor-pointer"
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
