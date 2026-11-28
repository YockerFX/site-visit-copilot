import { useState, useCallback } from 'react'
import { CheckCircle2, Circle, Sparkles } from 'lucide-react'
import { DEFERRED_HAK_PHOTO, INITIAL_VISITS } from '@/data/demoVisits'
import { buildReonicExportPayload, syncItemPatch } from '@/lib/api'
import { TopBar } from '@/components/TopBar'
import { StatusAndFlagsCard } from '@/components/StatusAndFlagsCard'
import { ChecklistCard } from '@/components/ChecklistCard'
import { PhotoSlotsCard } from '@/components/PhotoSlotsCard'
import { BlocksAndTimeline } from '@/components/BlocksAndTimeline'
import { RightSidebar } from '@/components/RightSidebar'
import { EvidenceModal } from '@/components/EvidenceModal'
import { CopilotBar } from '@/components/CopilotBar'
import {
  EvalScorecardModal,
  FollowUpModal,
  HouseBriefModal,
  VisitListDrawer,
} from '@/components/BackofficeModals'
import type {
  ChecklistItem,
  EvidenceItem,
  VisitFlag,
  VisitRecord,
  VisitReviewStatus,
} from '@/types/visit'

function cloneInitialVisits(): VisitRecord[] {
  return structuredClone(INITIAL_VISITS)
}

function nowTimeString(): string {
  const now = new Date()
  return `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
}

export function App() {
  const [visits, setVisits] = useState<VisitRecord[]>(cloneInitialVisits)
  const [activeVisitId, setActiveVisitId] = useState<string>(INITIAL_VISITS[0].id)
  const [editMode, setEditMode] = useState(false)
  const [isRerunning, setIsRerunning] = useState(false)
  const [highlightedItemId, setHighlightedItemId] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)

  // Modals & drawers
  const [visitListOpen, setVisitListOpen] = useState(false)
  const [followUpOpen, setFollowUpOpen] = useState(false)
  const [evalModalOpen, setEvalModalOpen] = useState(false)
  const [houseBriefOpen, setHouseBriefOpen] = useState(false)
  const [inspectedEvidence, setInspectedEvidence] = useState<{
    primary: EvidenceItem
    secondary?: EvidenceItem
    title: string
  } | null>(null)

  const visitIndex = Math.max(
    0,
    visits.findIndex((v) => v.id === activeVisitId),
  )
  const visit = visits[visitIndex] ?? visits[0]

  const notify = useCallback((message: string) => {
    setToast(message)
    window.setTimeout(() => {
      setToast((current) => (current === message ? null : current))
    }, 3600)
  }, [])

  const updateCurrentVisit = useCallback(
    (updater: (current: VisitRecord) => VisitRecord) => {
      setVisits((prev) =>
        prev.map((v) => (v.id === activeVisitId ? updater(v) : v)),
      )
    },
    [activeVisitId],
  )

  const triggerIncrementalPipeline = useCallback(
    (steps: Array<'triage' | 'facts' | 'fill' | 'crosscheck'>, onDone?: () => void) => {
      setIsRerunning(true)
      updateCurrentVisit((curr) => ({
        ...curr,
        progress: {
          ...curr.progress,
          triage: steps.includes('triage') ? 'running' : curr.progress.triage,
          facts: steps.includes('facts') ? 'running' : curr.progress.facts,
          fill: steps.includes('fill') ? 'pending' : curr.progress.fill,
          crosscheck: steps.includes('crosscheck') ? 'pending' : curr.progress.crosscheck,
        },
      }))

      window.setTimeout(() => {
        updateCurrentVisit((curr) => ({
          ...curr,
          progress: {
            triage: 'done',
            facts: 'done',
            fill: steps.includes('fill') ? 'running' : 'done',
            crosscheck: steps.includes('crosscheck') ? 'running' : 'done',
          },
        }))
      }, 450)

      window.setTimeout(() => {
        updateCurrentVisit((curr) => ({
          ...curr,
          progress: {
            triage: 'done',
            facts: 'done',
            fill: 'done',
            crosscheck: 'done',
          },
        }))
        setIsRerunning(false)
        onDone?.()
      }, 1050)
    },
    [updateCurrentVisit],
  )

  const hasHakPhoto = visit.photos.some((p) => p.slotId === 'slot_hak')

  function handleNavigateVisit(direction: 'prev' | 'next') {
    const nextIdx =
      direction === 'next'
        ? (visitIndex + 1) % visits.length
        : (visitIndex - 1 + visits.length) % visits.length
    setActiveVisitId(visits[nextIdx].id)
    setEditMode(false)
  }

  function handleChangeReviewStatus(status: VisitReviewStatus) {
    const labelMap: Record<VisitReviewStatus, string> = {
      approved: 'Als „geprüft“ freigegeben',
      in_clarification: 'In Rückfrage mit Uwe gesetzt',
      needs_review: 'Wieder auf „Prüfung offen“ gesetzt',
    }
    updateCurrentVisit((curr) => ({
      ...curr,
      reviewStatus: status,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: nowTimeString(),
          kind: 'action',
          author: 'Christoph (Planung)',
          authorInitials: 'CT',
          text: `Besuchsstatus geändert: ${labelMap[status]}.`,
          badge: status === 'approved' ? 'Freigegeben' : status === 'in_clarification' ? 'Rückfrage' : 'Offen',
        },
        ...curr.timeline,
      ],
    }))
    notify(labelMap[status])
  }

  function handleUpdateItem(itemId: string, value: string | string[] | null) {
    void syncItemPatch(visit.id, itemId, value)
    updateCurrentVisit((curr) => {
      const target = curr.items.find((i) => i.id === itemId)
      const valText = Array.isArray(value) ? value.join(', ') : (value ?? 'leer')
      return {
        ...curr,
        items: curr.items.map((item) =>
          item.id === itemId
            ? {
                ...item,
                value,
                status: value !== null ? 'filled' : 'missing',
                source: 'user',
                lockedByUser: true,
              }
            : item,
        ),
        timeline: [
          {
            id: `ev-${Date.now()}`,
            dateGroup: 'Heute · 28. Nov. 2026',
            time: nowTimeString(),
            kind: 'action',
            author: 'Christoph (Planung)',
            text: `Checklisten-Feld „${target?.label ?? itemId}“ manuell auf „${valText}“ gesetzt und gegen KI-Überschreibung gesperrt.`,
            badge: 'Planer-Sperre',
          },
          ...curr.timeline,
        ],
      }
    })
    triggerIncrementalPipeline(['crosscheck'], () => {
      notify('Feld gespeichert & Cross-Check aktualisiert')
    })
  }

  function handleResolveConflict(itemId: string, value: string | string[], choiceLabel: string) {
    void syncItemPatch(visit.id, itemId, value)
    updateCurrentVisit((curr) => ({
      ...curr,
      items: curr.items.map((item) =>
        item.id === itemId
          ? {
              ...item,
              value,
              status: 'filled',
              source: 'user',
              lockedByUser: true,
              note: `Konflikt durch Planer geklärt (${choiceLabel}).`,
            }
          : item,
      ),
      flags: curr.flags.map((f) =>
        f.itemId === itemId ? { ...f, resolved: true } : f,
      ),
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: nowTimeString(),
          kind: 'action',
          author: 'Christoph (Planung)',
          text: `Widerspruch Warmwasserbereitung aufgelöst: „${choiceLabel}“.`,
          badge: 'Konflikt geklärt',
        },
        ...curr.timeline,
      ],
    }))
    triggerIncrementalPipeline(['crosscheck'], () => {
      notify('Konflikt gelöst — Cross-Check & Checkliste aktualisiert')
    })
  }

  function handleResolveHotWaterWithPhoto() {
    handleResolveConflict(
      'hot_water_supply',
      ['Warmwasserspeicher'],
      'Foto übernehmen: Warmwasserspeicher',
    )
  }

  function handleSimulateHakPhoto() {
    if (hasHakPhoto) return
    triggerIncrementalPipeline(['triage', 'fill', 'crosscheck'], () => {
      updateCurrentVisit((curr) => ({
        ...curr,
        photos: [DEFERRED_HAK_PHOTO, ...curr.photos],
        items: curr.items.map((item) => {
          if (item.id === 'photo_house_connection_box') {
            return {
              ...item,
              value: [DEFERRED_HAK_PHOTO.file],
              status: 'filled',
              confidence: 0.96,
              note: 'Nachgereichtes Foto von Uwe automatisch im Slot HAK einsortiert.',
              evidence: [
                {
                  type: 'photo',
                  fact_id: 'p8-1',
                  file: DEFERRED_HAK_PHOTO.file,
                  url: DEFERRED_HAK_PHOTO.url,
                  text: DEFERRED_HAK_PHOTO.aiSummary,
                  highlightLabel: 'HAK · 3×63 A erkannt',
                },
              ],
            }
          }
          if (item.id === 'main_fuse_rating') {
            return {
              ...item,
              value: '3×63 A',
              status: 'filled',
              confidence: 0.92,
              note: 'Aus HAK-Foto extrahiert: NH00 3×63 A ausreichend für PV + Wärmepumpe.',
              evidence: [
                {
                  type: 'photo',
                  fact_id: 'p8-2',
                  file: DEFERRED_HAK_PHOTO.file,
                  url: DEFERRED_HAK_PHOTO.url,
                  text: 'NH00-Hauptsicherung 3×63 A eindeutig ablesbar.',
                  highlightLabel: 'Hauptsicherung 3×63 A',
                },
              ],
            }
          }
          return item
        }),
        flags: curr.flags.map((f) =>
          f.id === 'flag_hak_missing' ? { ...f, resolved: true } : f,
        ),
        timeline: [
          {
            id: `ev-${Date.now()}`,
            dateGroup: 'Heute · 28. Nov. 2026',
            time: nowTimeString(),
            kind: 'photo',
            text: 'Uwe hat das fehlende HAK-Foto (08_hak_service_connection_box.jpg) nachgereicht. Triage + Fill haben 3×63 A erkannt und das Flag geschlossen.',
            badge: 'Live-Update · 3×63 A',
          },
          ...curr.timeline,
        ],
      }))
      notify('HAK-Foto empfangen: 2 Felder gefüllt & Risiko geschlossen')
    })
  }

  function handleUploadLocalPhoto(file: File) {
    const objectUrl = URL.createObjectURL(file)
    updateCurrentVisit((curr) => ({
      ...curr,
      photos: [
        {
          file: file.name,
          url: objectUrl,
          slotId: 'slot_basement',
          slotLabel: 'Manueller Upload (Backoffice)',
          category: 'manual_upload',
          capturedAt: nowTimeString(),
          quality: { ok: true, issues: [] },
          aiSummary: 'Manuell im Backoffice hochgeladen — bereit für Triage & Zuordnung.',
          linkedItemIds: [],
        },
        ...curr.photos,
      ],
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: nowTimeString(),
          kind: 'photo',
          author: 'Christoph (Planung)',
          text: `Foto „${file.name}“ im Backoffice hochgeladen und dem Besuch zugeordnet.`,
          badge: 'Upload',
        },
        ...curr.timeline,
      ],
    }))
    notify(`Foto „${file.name}“ hinzugefügt`)
  }

  function handleRequestRetake(flag: VisitFlag) {
    updateCurrentVisit((curr) => ({
      ...curr,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: nowTimeString(),
          kind: 'action',
          author: 'Christoph (Planung)',
          text: `Neuaufnahme-Auftrag zu „${flag.title}“ an Uwe (iOS Vor-Ort-App) gesendet.`,
          badge: 'Push gesendet',
        },
        ...curr.timeline,
      ],
    }))
    notify(`Neuaufnahme für „${flag.title}“ an Uwe gesendet`)
  }

  function handleToggleFlagResolved(flagId: string) {
    updateCurrentVisit((curr) => ({
      ...curr,
      flags: curr.flags.map((f) =>
        f.id === flagId ? { ...f, resolved: !f.resolved } : f,
      ),
    }))
  }

  function handleAddExtraBlock(blockId: string) {
    const targetBlock = visit.availableExtraBlocks.find((b) => b.id === blockId)
    if (!targetBlock) return

    const extraItems: ChecklistItem[] =
      blockId === 'wallbox'
        ? [
            {
              id: 'wallbox_power',
              blockId: 'wallbox',
              segment: 'Wallbox: Planung',
              label: 'Gewünschte Ladeleistung',
              type: 'Radio',
              options: ['11 kW (anmeldepflichtig)', '22 kW (genehmigungspflichtig)'],
              value: null,
              status: 'missing',
              confidence: null,
              source: 'pipeline',
              note: 'Neu hinzugefügter Block — noch nicht durch Fotos oder Gespräch belegt.',
              evidence: [],
            },
          ]
        : [
            {
              id: 'scaffold_street_permit',
              blockId: 'scaffold_special',
              segment: 'Gerüstbau: Sonderprüfung',
              label: 'Gehwegsperrung / Sondernutzung nötig?',
              type: 'Radio',
              options: ['Nein (Privatgrund)', 'Ja (Antrag Stadt nötig)'],
              value: null,
              status: 'missing',
              confidence: null,
              source: 'pipeline',
              note: 'Neu hinzugefügter Block — bitte im Backoffice oder Vor-Ort klären.',
              evidence: [],
            },
          ]

    updateCurrentVisit((curr) => ({
      ...curr,
      blocks: [...curr.blocks, { ...targetBlock, active: true }],
      availableExtraBlocks: curr.availableExtraBlocks.map((b) =>
        b.id === blockId ? { ...b, active: true } : b,
      ),
      items: [...curr.items, ...extraItems],
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: nowTimeString(),
          kind: 'action',
          author: 'Christoph (Planung)',
          text: `Checklisten-Block „${targetBlock.name}“ dynamisch zum Besuch hinzugefügt.`,
          badge: `+ Block ${targetBlock.shortCode}`,
        },
        ...curr.timeline,
      ],
    }))
    notify(`Block „${targetBlock.name}“ zur Checkliste hinzugefügt`)
  }

  function handleAddComment(text: string) {
    updateCurrentVisit((curr) => ({
      ...curr,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: nowTimeString(),
          kind: 'comment',
          author: 'Christoph (Planung)',
          authorInitials: 'CT',
          text,
        },
        ...curr.timeline,
      ],
    }))
  }

  function handleSendFollowUp(recipient: 'uwe' | 'customer', message: string) {
    const targetLabel =
      recipient === 'uwe'
        ? `Uwe Lindner (iOS Vor-Ort-App)`
        : `${visit.customer.name} (SMS Upload-Link)`
    updateCurrentVisit((curr) => ({
      ...curr,
      reviewStatus: curr.reviewStatus === 'approved' ? 'approved' : 'in_clarification',
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: nowTimeString(),
          kind: 'action',
          author: 'Christoph (Planung)',
          text: `Nachforderung an ${targetLabel} versendet.`,
          badge: recipient === 'uwe' ? 'App-Push' : 'SMS-Link',
          detailLabel: 'Nachricht anzeigen',
          detailContent: message,
        },
        ...curr.timeline,
      ],
    }))
    notify(`Nachforderung an ${targetLabel} gesendet`)
  }

  function handleExportJson() {
    const payload = buildReonicExportPayload(visit)
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: 'application/json',
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${visit.orderNumber.toLowerCase()}-${visit.id}-reonic-checklist.json`
    link.click()
    URL.revokeObjectURL(url)
    notify(`Reonic Checkliste (${visit.orderNumber}) als JSON exportiert`)
  }

  function handleCreateOfferDraft() {
    updateCurrentVisit((curr) => ({
      ...curr,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: nowTimeString(),
          kind: 'action',
          author: 'Christoph (Planung)',
          text: `Angebots-Entwurf für Projekt ${curr.customer.projectCode} in Reonic vorbereitet (inkl. markierter Risiken).`,
          badge: 'Reonic Entwurf',
        },
        ...curr.timeline,
      ],
    }))
    notify(`Angebots-Entwurf für ${visit.customer.projectCode} vorgemerkt`)
  }

  function handleJumpToItem(itemId: string) {
    setHighlightedItemId(itemId)
    const el = document.getElementById(`checklist-item-${itemId}`)
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    window.setTimeout(() => {
      setHighlightedItemId((cur) => (cur === itemId ? null : cur))
    }, 2400)
  }

  const filledCount = visit.items.filter((i) => i.status === 'filled').length
  const openFlagsCount = visit.flags.filter((f) => !f.resolved).length

  return (
    <div className="min-h-screen bg-[#F6F6F7] pb-24 text-[#1A1A1A]">
      <TopBar
        visit={visit}
        visitIndex={visitIndex}
        totalVisits={visits.length}
        editMode={editMode}
        onToggleEditMode={() => setEditMode((p) => !p)}
        onOpenVisitList={() => setVisitListOpen(true)}
        onNavigateVisit={handleNavigateVisit}
        onOpenFollowUpModal={() => setFollowUpOpen(true)}
        onExportJson={handleExportJson}
        onRerunPipeline={() =>
          triggerIncrementalPipeline(['triage', 'facts', 'fill', 'crosscheck'], () =>
            notify('4-stufige Pipeline vollständig neu durchgelaufen'),
          )
        }
        onOpenEvalModal={() => setEvalModalOpen(true)}
        onCreateOfferDraft={handleCreateOfferDraft}
        onResetDemo={() => {
          setVisits(cloneInitialVisits())
          setEditMode(false)
          notify('Demo-Daten zurückgesetzt')
        }}
      />

      {/* Main 2-column Shopify Order-style workspace */}
      <main className="mx-auto max-w-[1260px] px-4 pt-6 sm:px-6">
        {/* Page Title & Status Pills mirroring Shopify "S-1390  • Bezahlt  ○ Nicht ausgeführt" */}
        <div className="mb-6 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-[24px] font-bold tracking-[-0.025em] text-[#1A1A1A] tabular-nums">
              {visit.orderNumber}
            </h1>
            <span className="text-[20px] font-medium text-[#616161]">· {visit.title}</span>

            {/* Pill 1: Grounded completion (analogous to '• Bezahlt') */}
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#E8E8E8] px-2.5 py-0.5 text-[12px] font-medium text-[#303030] tabular-nums">
              <span className="h-2 w-2 rounded-full bg-[#4A4A4A]" />
              {filledCount}/{visit.items.length} Belegt
            </span>

            {/* Pill 2: Review status (analogous to yellow '○ Nicht ausgeführt') */}
            {visit.reviewStatus === 'approved' ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[12px] font-semibold text-[#15803D]">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Geprüft
              </span>
            ) : visit.reviewStatus === 'in_clarification' ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[#DBEAFE] px-2.5 py-0.5 text-[12px] font-semibold text-[#1D4ED8]">
                <Circle className="h-3 w-3 stroke-[2.5]" />
                In Rückfrage ({openFlagsCount} offen)
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[#FFE867] px-2.5 py-0.5 text-[12px] font-semibold text-[#473600]">
                <Circle className="h-3 w-3 stroke-[2.5]" />
                {openFlagsCount > 0 ? `Prüfung offen (${openFlagsCount})` : 'Bereit zur Freigabe'}
              </span>
            )}
          </div>

          <p className="text-[13px] text-[#616161]">
            {visit.createdAtLabel} von {visit.sourceLabel} · {visit.scopeSummary}
          </p>
        </div>

        {/* Two-column grid: ~66% main flow, ~34% clean right sidebar */}
        <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-[minmax(0,1fr)_330px] xl:grid-cols-[minmax(0,1fr)_350px]">
          {/* Left Main Column */}
          <div className="min-w-0 space-y-7">
            <StatusAndFlagsCard
              visit={visit}
              hasHakPhoto={hasHakPhoto}
              isRerunning={isRerunning}
              onChangeReviewStatus={handleChangeReviewStatus}
              onResolveHotWaterWithPhoto={handleResolveHotWaterWithPhoto}
              onSimulateHakPhoto={handleSimulateHakPhoto}
              onRequestRetake={handleRequestRetake}
              onToggleFlagResolved={handleToggleFlagResolved}
              onInspectEvidence={(primary, title, secondary) =>
                setInspectedEvidence({ primary, secondary, title })
              }
              onJumpToItem={handleJumpToItem}
            />

            <ChecklistCard
              blocks={visit.blocks}
              items={visit.items}
              editMode={editMode}
              highlightedItemId={highlightedItemId}
              onUpdateItem={handleUpdateItem}
              onResolveConflict={handleResolveConflict}
              onInspectEvidence={(primary, title, secondary) =>
                setInspectedEvidence({ primary, secondary, title })
              }
              onSimulateHakPhoto={handleSimulateHakPhoto}
            />

            <PhotoSlotsCard
              slots={visit.photoSlots}
              photos={visit.photos}
              hasHakPhoto={hasHakPhoto}
              onSimulateHakPhoto={handleSimulateHakPhoto}
              onUploadLocalPhoto={handleUploadLocalPhoto}
              onInspectEvidence={(primary, title) =>
                setInspectedEvidence({ primary, title })
              }
            />

            <BlocksAndTimeline
              availableExtraBlocks={visit.availableExtraBlocks}
              timeline={visit.timeline}
              onAddExtraBlock={handleAddExtraBlock}
              onAddComment={handleAddComment}
            />
          </div>

          {/* Right Sidebar */}
          <RightSidebar
            visit={visit}
            onUpdateNotes={(notes) => {
              updateCurrentVisit((curr) => ({ ...curr, notes }))
              notify('Interne Notiz gespeichert')
            }}
            onAddTag={(tag) => {
              updateCurrentVisit((curr) =>
                curr.tags.includes(tag) ? curr : { ...curr, tags: [...curr.tags, tag] },
              )
            }}
            onRemoveTag={(tag) => {
              updateCurrentVisit((curr) => ({
                ...curr,
                tags: curr.tags.filter((t) => t !== tag),
              }))
            }}
            onOpenFollowUpModal={() => setFollowUpOpen(true)}
            onExportJson={handleExportJson}
            onOpenHouseBrief={() => setHouseBriefOpen(true)}
            onNotify={notify}
          />
        </div>
      </main>

      {/* Floating Bottom Copilot Pill ("Mit Sidekick arbeiten" style) */}
      <CopilotBar
        visit={visit}
        onOpenEvalModal={() => setEvalModalOpen(true)}
        onOpenFollowUpModal={() => setFollowUpOpen(true)}
        onResolveHotWaterWithPhoto={handleResolveHotWaterWithPhoto}
      />

      {/* Toast notification */}
      {toast && (
        <div
          role="status"
          className="fixed bottom-20 right-5 z-50 flex items-center gap-2 rounded-full bg-[#1A1A1A] px-4 py-2.5 text-[13px] font-medium text-white shadow-xl"
        >
          <Sparkles className="h-3.5 w-3.5 text-[#FBBF24]" />
          <span>{toast}</span>
        </div>
      )}

      {/* Modals & Drawers */}
      <EvidenceModal
        evidence={inspectedEvidence?.primary ?? null}
        secondaryEvidence={inspectedEvidence?.secondary}
        title={inspectedEvidence?.title ?? ''}
        onClose={() => setInspectedEvidence(null)}
      />

      <VisitListDrawer
        open={visitListOpen}
        visits={visits}
        activeVisitId={visit.id}
        onSelectVisit={(id) => {
          setActiveVisitId(id)
          setEditMode(false)
        }}
        onClose={() => setVisitListOpen(false)}
      />

      <FollowUpModal
        open={followUpOpen}
        visit={visit}
        onSend={handleSendFollowUp}
        onClose={() => setFollowUpOpen(false)}
      />

      <EvalScorecardModal
        open={evalModalOpen}
        onClose={() => setEvalModalOpen(false)}
      />

      <HouseBriefModal
        open={houseBriefOpen}
        visit={visit}
        onClose={() => setHouseBriefOpen(false)}
      />
    </div>
  )
}

export default App
