import { useState, useMemo } from 'react'
import {
  ArrowRightLeft,
  Camera,
  Check,
  CheckCircle2,
  Copy,
  Headphones,
  Mail,
  MessageSquare,
  Phone,
  Send,
} from 'lucide-react'
import { DEMO_IDS } from '@/data/demoIds'
import { cn } from '@/lib/utils'
import { isHakSlot } from '@/lib/checklistYAdapter'
import type { VisitRecord } from '@/types/visit'

interface CustomerSupportPanelProps {
  visit: VisitRecord
  hasHakPhoto: boolean
  onLogCustomerOutreach: (channel: 'sms' | 'email' | 'phone', message: string) => void
  onHandoffToPlanner: () => void
  onSimulateHakPhoto: () => void
  onNotify: (msg: string) => void
}

type Channel = 'sms' | 'email' | 'phone'

export function CustomerSupportPanel({
  visit,
  hasHakPhoto,
  onLogCustomerOutreach,
  onHandoffToPlanner,
  onSimulateHakPhoto,
  onNotify,
}: CustomerSupportPanelProps) {
  const [channel, setChannel] = useState<Channel>('sms')
  const [customDraft, setCustomDraft] = useState<string | null>(null)

  const openCustomerPoints = useMemo(() => {
    const points: Array<{ id: string; title: string; detail: string; kind: 'missing' | 'conflict' | 'info' }> = []
    for (const flag of visit.flags) {
      if (flag.resolved) continue
      if (flag.kind === 'missing') {
        points.push({
          id: flag.id,
          title: 'Send photo of the house connection box (HAK)',
          detail:
            'The room was locked during the visit. A smartphone photo is enough — we will send a secure upload link.',
          kind: 'missing',
        })
      } else if (flag.kind === 'quality') {
        points.push({
          id: flag.id,
          title: 'Bright photo of basement access / stairs',
          detail:
            'The on-site photo was too dark. Please take a quick photo of the basement door and stairs with the light on.',
          kind: 'missing',
        })
      } else if (flag.kind === 'conflict') {
        points.push({
          id: flag.id,
          title: 'Quick confirmation: hot-water tank',
          detail:
            'There is a ~150 L tank next to the gas boiler. Please confirm whether it is actively used.',
          kind: 'conflict',
        })
      }
    }
    return points
  }, [visit.flags])

  const defaultTemplate = useMemo(() => {
    const customerName = visit.customer.name
    const address = visit.customer.street
    const bulletText =
      openCustomerPoints.length > 0
        ? openCustomerPoints.map((p, idx) => `${idx + 1}. ${p.title}`).join('\n')
        : 'No open items — all documents are complete.'

    if (channel === 'sms') {
      // HACK: placeholder upload link, no real homeowner upload portal exists in this prototype
      return `Hello ${customerName}, thank you for the site visit (${address})! To finish your quote right away, we still need:\n${bulletText}\nUpload securely here (no login needed): https://upload.example.invalid/${visit.orderNumber.toLowerCase()}`
    }
    if (channel === 'email') {
      return `Dear ${customerName},\n\nthank you for the pleasant site visit at ${address} with our consultant ${visit.consultant.name}.\n\nTo prepare your quote without a second site visit, we kindly ask for the following:\n${bulletText}\n\nYou can simply reply to this email with the photos or use our upload link.\n\nKind regards\nLisa Meier · Customer Support`
    }
    return `Call script for ${customerName} (${visit.customer.phone}):\n• Greeting & thanks for the visit at ${address}\n• Quickly ask about:\n${bulletText}\n• Note: we will clarify the garage roof (built ${visit.customer.buildingYear}) together before planning panels on it.\n• Document the result in the backoffice & hand off to planning.`
  }, [channel, openCustomerPoints, visit])

  const activeText = customDraft ?? defaultTemplate

  function handleCopy() {
    if (!navigator.clipboard) {
      onNotify('Copy failed')
      return
    }
    navigator.clipboard.writeText(activeText).then(
      () => onNotify('Template copied to clipboard'),
      () => onNotify('Copy failed'),
    )
  }

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#F3E8FF] text-[#6B21A8]">
            <Headphones className="h-4 w-4" />
          </span>
          <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1A1A1A]">
            Customer Support · Customer clarification
          </h2>
          <span className="rounded-full bg-[#F3E8FF] px-2.5 py-0.5 text-[11.5px] font-semibold text-[#6B21A8]">
            {openCustomerPoints.length > 0
              ? `${openCustomerPoints.length} items for customer`
              : 'No follow-up needed'}
          </span>
        </div>

        <button
          type="button"
          onClick={onHandoffToPlanner}
          className="shopify-pill-btn text-[12px]"
        >
          <ArrowRightLeft className="h-3.5 w-3.5 text-[#555555]" />
          <span>Hand off to technical planning</span>
        </button>
      </div>

      <div className="shopify-card overflow-hidden">
        {/* Customer contact meta bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#EFEFEF] bg-[#FAFAFA] px-4 py-2.5 text-[12.5px]">
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-semibold text-[#1A1A1A]">{visit.customer.name}</span>
            <span className="text-[#616161]">{visit.customer.phone}</span>
            <span className="text-[#616161]">Preferred: {visit.customer.preferredChannel}</span>
          </div>
          <span className="text-[12px] font-medium text-[#4A4A4A]">
            Last contact: {visit.customer.lastContactedLabel}
          </span>
        </div>

        <div className="grid grid-cols-1 divide-y divide-[#EFEFEF] md:grid-cols-[1fr_1.25fr] md:divide-x md:divide-y-0">
          {/* Left: Plain-language items CS needs from the homeowner */}
          <div className="p-4 space-y-3">
            <h3 className="text-[12.5px] font-semibold uppercase tracking-wider text-[#737373]">
              What we need from the customer (no jargon)
            </h3>

            {openCustomerPoints.length === 0 ? (
              <div className="rounded-xl border border-[#DCFCE7] bg-[#F0FDF4] p-3.5 text-[13px] text-[#166534] flex items-start gap-2.5">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                <div>
                  <p className="font-semibold">All customer details complete!</p>
                  <p className="mt-0.5 text-[12px]">
                    No follow-up needed — the case can go straight to technical planning.
                  </p>
                </div>
              </div>
            ) : (
              <ul className="space-y-2.5">
                {openCustomerPoints.map((pt, idx) => (
                  <li
                    key={pt.id}
                    className="rounded-xl border border-[#EAEAEA] bg-[#FAFAFA] p-3 space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[13px] font-semibold text-[#1A1A1A]">
                        {idx + 1}. {pt.title}
                      </span>
                      <span
                        className={cn(
                          'rounded-full px-2 py-0.5 text-[10.5px] font-semibold',
                          pt.kind === 'conflict'
                            ? 'bg-[#FEE2E2] text-[#B91C1C]'
                            : 'bg-[#FEF3C7] text-[#92400E]',
                        )}
                      >
                        {pt.kind === 'conflict' ? 'Confirmation' : 'Photo'}
                      </span>
                    </div>
                    <p className="text-[12px] leading-snug text-[#4A4A4A]">{pt.detail}</p>
                  </li>
                ))}
              </ul>
            )}

            {!hasHakPhoto &&
              (visit.id === DEMO_IDS.visitLindenweg || visit.photoSlots.some(isHakSlot)) && (
                <button
                  type="button"
                  onClick={onSimulateHakPhoto}
                  className="w-full shopify-pill-btn justify-center py-2 text-[12.5px]"
                >
                  <Camera className="h-3.5 w-3.5 text-[#1A1A1A]" />
                  <span>Demo: customer uploads HAK photo via link</span>
                </button>
              )}
          </div>

          {/* Right: 1-Click Outreach Composer */}
          <div className="p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="inline-flex items-center gap-1 rounded-full bg-[#F3F3F3] p-0.5">
                {(
                  [
                    { id: 'sms', label: 'SMS link', icon: MessageSquare },
                    { id: 'email', label: 'Email', icon: Mail },
                    { id: 'phone', label: 'Phone script', icon: Phone },
                  ] as Array<{ id: Channel; label: string; icon: typeof Mail }>
                ).map((tab) => {
                  const Icon = tab.icon
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => {
                        setChannel(tab.id)
                        setCustomDraft(null)
                      }}
                      className={cn(
                        'inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[12px] font-medium transition-colors cursor-pointer',
                        channel === tab.id
                          ? 'bg-white text-[#1A1A1A] shadow-2xs'
                          : 'text-[#616161] hover:text-[#1A1A1A]',
                      )}
                    >
                      <Icon className="h-3 w-3" />
                      <span>{tab.label}</span>
                    </button>
                  )
                })}
              </div>

              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex items-center gap-1 text-[12px] font-medium text-[#616161] hover:text-[#1A1A1A] cursor-pointer"
              >
                <Copy className="h-3.5 w-3.5" />
                <span>Copy</span>
              </button>
            </div>

            <textarea
              rows={6}
              value={activeText}
              onChange={(e) => setCustomDraft(e.target.value)}
              className="w-full rounded-xl border border-[#DCDCDC] bg-white p-3 text-[12.5px] leading-relaxed text-[#1A1A1A] focus:border-[#1A1A1A] focus:outline-none"
            />

            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11.5px] text-[#737373]">
                Automatically logged with a timestamp in the history
              </span>
              <button
                type="button"
                onClick={() => onLogCustomerOutreach(channel, activeText)}
                className="shopify-primary-pill px-3.5 py-1.5 text-[12.5px]"
              >
                {channel === 'phone' ? (
                  <>
                    <Check className="h-3.5 w-3.5" />
                    <span>Log call as done</span>
                  </>
                ) : (
                  <>
                    <Send className="h-3.5 w-3.5" />
                    <span>Log to history</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
