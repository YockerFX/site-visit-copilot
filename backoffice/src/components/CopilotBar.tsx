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

    if (q.includes('block') || q.includes('fehlt') || q.includes('offen') || q.includes('missing') || q.includes('open')) {
      if (openFlags.length === 0 && missingItems.length === 0) {
        return `${visit.title} currently has no open blockers. All required fields are backed by evidence — the visit can be approved right away.`
      }
      const flagLines = openFlags.map((f) => `• ${f.title} (${f.recommendedAction})`).join('\n')
      return `${openFlags.length} items are currently blocking quote approval for ${visit.title}:\n${flagLines}`
    }

    if (q.includes('nachricht') || q.includes('kunde') || q.includes('sms') || q.includes('mail') || q.includes('message') || q.includes('customer') || q.includes('draft')) {
      return `Draft for ${visit.customer.name}:\n"Hello ${visit.customer.name}, thank you for the pleasant site visit at ${visit.customer.street}. To finalize the PV & heat pump design, we still need a quick photo of your house connection box (HAK) in the basement and a short confirmation about the hot-water tank. Thank you!"`
    }

    if (q.includes('kosten') || q.includes('asbest') || q.includes('zähler') || q.includes('cost') || q.includes('meter')) {
      return `Cost drivers backed by photos (${visit.orderNumber}):\n• Meter cabinet replacement per VDE-AR-N 4100 (photo 05): approx. 2,400–3,200 € incl. installation.\n• Garage roof corrugated fiber cement (photos 03/04): no PV without a negative asbestos test (remediation approx. 4,500–8,000 €, or drop the garage from the layout).`
    }

    return `Based on ${visit.photos.length} photos and ${visit.items.length} checklist fields for ${visit.title}: ${visit.houseBrief.headline}. Open flags: ${openFlags.length}. Ask me about blockers, cost drivers or a customer draft.`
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
      {/* Popover Copilot Panel styled after Reonic AI chat (#f7f5ef + #2d1800 bubbles + #1C71EF accent) */}
      {open && (
        <div className="fixed bottom-20 left-1/2 z-40 w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 overflow-hidden rounded-[26px] border border-[#E6E3DC] bg-white shadow-2xl shadow-black/15">
          <div className="flex items-center justify-between border-b border-[#ECE9E1] bg-[#FBFAF7] px-4 py-3">
            <div className="flex items-center gap-2.5">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#1C71EF] text-white shadow-xs">
                <Sparkles className="h-4 w-4" />
              </span>
              <div>
                <p className="text-[13px] font-semibold text-[#1B1D20]">Reonic AI · Site Visit Copilot</p>
                <p className="text-[11px] text-[#71717A]">
                  Evidence-grounded assistant · {visit.orderNumber} ({visit.title})
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="flex h-7 w-7 items-center justify-center rounded-full text-[#52525B] hover:bg-[#ECE9E1] cursor-pointer"
              aria-label="Close copilot"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="max-h-72 overflow-y-auto p-4 space-y-3 bg-[#F7F5EF]">
            {messages.length === 0 ? (
              <div className="space-y-2.5">
                <p className="text-[12.5px] text-[#3F3F46]">
                  Pick a quick action or ask about photos, transcript and checklist:
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {[
                    'What is blocking quote approval?',
                    'Summarize cost drivers: asbestos & meter',
                    'Draft a follow-up request to the customer',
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
                    → Resolve hot-water conflict with photo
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
                    → Send follow-up request
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setOpen(false)
                      onOpenEvalModal()
                    }}
                    className="text-[12px] font-medium text-[#1C71EF] hover:underline cursor-pointer"
                  >
                    → Open eval scorecard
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
              placeholder="Ask about this site visit..."
              className="flex-1 bg-transparent px-1 text-[13px] text-[#1B1D20] placeholder:text-[#8A8A8A] focus:outline-none"
            />
            <button
              type="submit"
              disabled={!input.trim()}
              className="flex h-8 w-8 items-center justify-center rounded-full bg-[#1C71EF] text-white hover:bg-[#155FD0] disabled:bg-[#E6E3DC] disabled:text-[#9A9A9A] cursor-pointer"
              aria-label="Send"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </form>
        </div>
      )}

      {/* Floating bottom pill directly echoing Shopify's "Work with Sidekick" bar in Reonic colors */}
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
              Work with Reonic AI
            </span>
          </button>

          <div className="flex items-center gap-1 text-[#555555]">
            <button
              type="button"
              onClick={() => setOpen(true)}
              className="flex h-7 w-7 items-center justify-center rounded-full hover:bg-[#F1F1F1] cursor-pointer"
              title="Choose quick prompt"
              aria-label="Choose quick prompt"
            >
              <Plus className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => handleAsk('What is blocking quote approval?')}
              className="flex h-7 w-7 items-center justify-center rounded-full hover:bg-[#F1F1F1] cursor-pointer"
              title="Gradium voice summary"
              aria-label="Voice summary"
            >
              <Mic className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={onOpenEvalModal}
              className="flex h-7 w-7 items-center justify-center rounded-full hover:bg-[#F1F1F1] cursor-pointer"
              title="Eval-Scorecard (ClickHouse)"
              aria-label="Open eval scorecard"
            >
              <AudioLines className="h-4 w-4" />
            </button>
            <div className="mx-1 h-4 w-px bg-[#E5E5E5]" />
            <button
              type="button"
              onClick={() => setOpen((prev) => !prev)}
              className="flex h-7 w-7 items-center justify-center rounded-full hover:bg-[#F1F1F1] cursor-pointer"
              title="Toggle copilot panel"
              aria-label="Toggle copilot panel"
            >
              <PanelRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>
    </>
  )
}
