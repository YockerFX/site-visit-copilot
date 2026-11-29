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
          title: 'Foto Hausanschlusskasten (HAK) nachreichen',
          detail:
            'Raum war beim Termin abgeschlossen. Ein Smartphone-Foto reicht — wir schicken einen sicheren Upload-Link.',
          kind: 'missing',
        })
      } else if (flag.kind === 'quality') {
        points.push({
          id: flag.id,
          title: 'Helles Foto vom Kellerzugang / Treppe',
          detail:
            'Das Vor-Ort-Foto war zu dunkel. Bitte mit eingeschaltetem Licht kurz Kellertür und Treppe fotografieren.',
          kind: 'missing',
        })
      } else if (flag.kind === 'conflict') {
        points.push({
          id: flag.id,
          title: 'Kurze Rückbestätigung: Warmwasserspeicher',
          detail:
            'Neben dem Gaskessel steht ein ~150-L-Speicher. Kurz bestätigen, ob dieser aktiv genutzt wird.',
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
        : 'Keine offenen Punkte — alle Unterlagen sind vollständig.'

    if (channel === 'sms') {
      // HACK: placeholder upload link, no real homeowner upload portal exists in this prototype
      return `Hallo ${customerName}, vielen Dank für den Vor-Ort-Termin (${address})! Damit wir Ihr Angebot direkt fertigstellen können, fehlen uns noch kurz:\n${bulletText}\nHier sicher hochladen (kein Login nötig): https://upload.example.invalid/${visit.orderNumber.toLowerCase()}`
    }
    if (channel === 'email') {
      return `Guten Tag ${customerName},\n\nvielen Dank für den angenehmen Vor-Ort-Termin in der ${address} mit unserem Berater ${visit.consultant.name}.\n\nUm Ihr Angebot ohne zweiten Vor-Ort-Termin sauber auszuarbeiten, bitten wir kurz um folgende Ergänzung:\n${bulletText}\n\nSie können Fotos einfach direkt auf diese E-Mail antworten oder unseren Upload-Link nutzen.\n\nFreundliche Grüße\nLisa Meier · Customer Support`
    }
    return `Gesprächsleitfaden für ${customerName} (${visit.customer.phone}):\n• Begrüßung & Dank für Termin am ${address}\n• Kurz abfragen:\n${bulletText}\n• Hinweis: Garagendach (Baujahr ${visit.customer.buildingYear}) klären wir vor Belegung gemeinsam ab.\n• Ergebnis direkt im Backoffice dokumentieren & an Planung übergeben.`
  }, [channel, openCustomerPoints, visit])

  const activeText = customDraft ?? defaultTemplate

  function handleCopy() {
    if (!navigator.clipboard) {
      onNotify('Kopieren fehlgeschlagen')
      return
    }
    navigator.clipboard.writeText(activeText).then(
      () => onNotify('Vorlage in Zwischenablage kopiert'),
      () => onNotify('Kopieren fehlgeschlagen'),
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
            Customer Support · Kundenklärung
          </h2>
          <span className="rounded-full bg-[#F3E8FF] px-2.5 py-0.5 text-[11.5px] font-semibold text-[#6B21A8]">
            {openCustomerPoints.length > 0
              ? `${openCustomerPoints.length} Punkte für Kunden`
              : 'Kein Rückfragebedarf'}
          </span>
        </div>

        <button
          type="button"
          onClick={onHandoffToPlanner}
          className="shopify-pill-btn text-[12px]"
        >
          <ArrowRightLeft className="h-3.5 w-3.5 text-[#555555]" />
          <span>An Techn. Planung übergeben</span>
        </button>
      </div>

      <div className="shopify-card overflow-hidden">
        {/* Customer contact meta bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#EFEFEF] bg-[#FAFAFA] px-4 py-2.5 text-[12.5px]">
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-semibold text-[#1A1A1A]">{visit.customer.name}</span>
            <span className="text-[#616161]">{visit.customer.phone}</span>
            <span className="text-[#616161]">Bevorzugt: {visit.customer.preferredChannel}</span>
          </div>
          <span className="text-[12px] font-medium text-[#4A4A4A]">
            Letzter Kontakt: {visit.customer.lastContactedLabel}
          </span>
        </div>

        <div className="grid grid-cols-1 divide-y divide-[#EFEFEF] md:grid-cols-[1fr_1.25fr] md:divide-x md:divide-y-0">
          {/* Left: Plain-language items CS needs from the homeowner */}
          <div className="p-4 space-y-3">
            <h3 className="text-[12.5px] font-semibold uppercase tracking-wider text-[#737373]">
              Was wir vom Kunden brauchen (ohne Fachjargon)
            </h3>

            {openCustomerPoints.length === 0 ? (
              <div className="rounded-xl border border-[#DCFCE7] bg-[#F0FDF4] p-3.5 text-[13px] text-[#166534] flex items-start gap-2.5">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                <div>
                  <p className="font-semibold">Alle Kundenangaben vollständig!</p>
                  <p className="mt-0.5 text-[12px]">
                    Kein Nachfassen nötig — der Fall kann direkt an die technische Planung übergeben werden.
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
                        {pt.kind === 'conflict' ? 'Rückbestätigung' : 'Foto'}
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
                  <span>Demo: Kunde lädt HAK-Foto über Link hoch</span>
                </button>
              )}
          </div>

          {/* Right: 1-Click Outreach Composer */}
          <div className="p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="inline-flex items-center gap-1 rounded-full bg-[#F3F3F3] p-0.5">
                {(
                  [
                    { id: 'sms', label: 'SMS-Link', icon: MessageSquare },
                    { id: 'email', label: 'E-Mail', icon: Mail },
                    { id: 'phone', label: 'Telefon-Skript', icon: Phone },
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
                <span>Kopieren</span>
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
                Wird automatisch mit Zeitstempel in der Chronik protokolliert
              </span>
              <button
                type="button"
                onClick={() => onLogCustomerOutreach(channel, activeText)}
                className="shopify-primary-pill px-3.5 py-1.5 text-[12.5px]"
              >
                {channel === 'phone' ? (
                  <>
                    <Check className="h-3.5 w-3.5" />
                    <span>Anruf als erledigt loggen</span>
                  </>
                ) : (
                  <>
                    <Send className="h-3.5 w-3.5" />
                    <span>Senden & in Chronik loggen</span>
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
