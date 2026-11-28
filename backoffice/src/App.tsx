import { useState, useCallback } from 'react'
import { Circle, Sparkles } from 'lucide-react'
import { DEFERRED_HAK_PHOTO, INITIAL_VISITS, TEAM_OWNERS } from '@/data/demoVisits'
import { buildReonicExportPayload, syncItemPatch } from '@/lib/api'
import { cn } from '@/lib/utils'
import { TopBar } from '@/components/TopBar'
import { CustomerSupportPanel } from '@/components/CustomerSupportPanel'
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
  WorkflowStageId,
  WorkspaceRoleView,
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
  const [roleView, setRoleView] = useState<WorkspaceRoleView>('overview')
  const [editMode, setEditMode] = useState(false)
  const [isRerunning, setIsRerunning] = useState(false)
  const [highlightedItemId, setHighlightedItemId] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)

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
    }, 3400)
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
          progress: { triage: 'done', facts: 'done', fill: 'done', crosscheck: 'done' },
        }))
        setIsRerunning(false)
        onDone?.()
      }, 900)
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

  function handleChangeOwner(ownerId: string) {
    const nextOwner = TEAM_OWNERS.find((o) => o.id === ownerId)
    if (!nextOwner) return
    const now = nowTimeString()

    updateCurrentVisit((curr) => {
      const nextStage: WorkflowStageId =
        nextOwner.role === 'support'
          ? 'cs_clarification'
          : nextOwner.role === 'planner'
            ? 'planner_review'
            : nextOwner.role === 'sales'
              ? 'offer_ready'
              : curr.workflowStage
      return {
        ...curr,
        currentOwnerId: ownerId,
        workflowStage: nextStage,
        lastActivityLabel: `${nextOwner.name} · ${now}`,
        timeline: [
          {
            id: `ev-${Date.now()}`,
            dateGroup: 'Heute · 28. Nov. 2026',
            time: now,
            kind: 'action',
            role: nextOwner.role,
            author: 'Übergabe',
            text: `Fall an ${nextOwner.name} (${nextOwner.roleLabel}) übergeben.`,
          },
          ...curr.timeline,
        ],
      }
    })
    notify(`Übergeben an ${nextOwner.name}`)
  }

  function handleChangeWorkflowStage(stage: WorkflowStageId) {
    const stageNames: Record<WorkflowStageId, string> = {
      onsite_capture: 'Vor-Ort',
      ai_check: 'KI-Check',
      cs_clarification: 'Klärung',
      planner_review: 'Planung',
      offer_ready: 'Angebot',
    }
    const now = nowTimeString()
    updateCurrentVisit((curr) => ({
      ...curr,
      workflowStage: stage,
      reviewStatus: stage === 'offer_ready' ? 'approved' : curr.reviewStatus,
      lastActivityLabel: `${stageNames[stage]} · ${now}`,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'action',
          role: stage === 'cs_clarification' ? 'support' : 'planner',
          text: `Status auf „${stageNames[stage]}“ gesetzt.`,
        },
        ...curr.timeline,
      ],
    }))
    notify(`Phase: ${stageNames[stage]}`)
  }

  function handleChangeReviewStatus(status: VisitReviewStatus) {
    const labelMap: Record<VisitReviewStatus, string> = {
      approved: 'Für Angebot freigegeben',
      in_clarification: 'An Customer Support übergeben',
      needs_review: 'Wieder auf offen gesetzt',
    }
    const now = nowTimeString()
    updateCurrentVisit((curr) => ({
      ...curr,
      reviewStatus: status,
      workflowStage:
        status === 'approved'
          ? 'offer_ready'
          : status === 'in_clarification'
            ? 'cs_clarification'
            : 'planner_review',
      currentOwnerId:
        status === 'approved'
          ? 'sales-jonas'
          : status === 'in_clarification'
            ? 'cs-lisa'
            : 'planner-christoph',
      nextActionSummary:
        status === 'approved'
          ? 'Technisch freigegeben — bereit für das Angebot in Reonic.'
          : status === 'in_clarification'
            ? 'Customer Support klärt offene Punkte mit dem Kunden.'
            : 'Planung prüft offene Hinweise und gibt den Besuch frei.',
      lastActivityLabel: `Christoph · ${now}`,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'action',
          role: 'planner',
          author: 'Christoph (Planung)',
          text: `${labelMap[status]}.`,
        },
        ...curr.timeline,
      ],
    }))
    notify(labelMap[status])
  }

  function handleUpdateItem(itemId: string, value: string | string[] | null) {
    void syncItemPatch(visit.id, itemId, value)
    const now = nowTimeString()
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
            time: now,
            kind: 'action',
            role: 'planner',
            author: 'Christoph (Planung)',
            text: `„${target?.label ?? itemId}“ auf „${valText}“ geändert.`,
          },
          ...curr.timeline,
        ],
      }
    })
    triggerIncrementalPipeline(['crosscheck'], () => notify('Gespeichert'))
  }

  function handleResolveConflict(itemId: string, value: string | string[], choiceLabel: string) {
    void syncItemPatch(visit.id, itemId, value)
    const now = nowTimeString()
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
              note: `Geklärt: ${choiceLabel}.`,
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
          time: now,
          kind: 'action',
          role: 'planner',
          author: 'Christoph (Planung)',
          text: `Warmwasser-Konflikt geklärt (${choiceLabel}).`,
        },
        ...curr.timeline,
      ],
    }))
    triggerIncrementalPipeline(['crosscheck'], () => notify('Konflikt geklärt'))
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
    const now = nowTimeString()
    triggerIncrementalPipeline(['triage', 'fill', 'crosscheck'], () => {
      updateCurrentVisit((curr) => ({
        ...curr,
        submissionCompleteness: 'complete',
        exceptionReason: undefined,
        workflowStage: 'planner_review',
        currentOwnerId: 'planner-christoph',
        nextActionSummary:
          'HAK-Foto (3×63 A) eingetroffen — jetzt vollständig bei der technischen Planung.',
        photos: [DEFERRED_HAK_PHOTO, ...curr.photos],
        items: curr.items.map((item) => {
          if (item.id === 'photo_house_connection_box') {
            return {
              ...item,
              value: [DEFERRED_HAK_PHOTO.file],
              status: 'filled',
              confidence: 0.96,
              note: 'Nachgereichtes HAK-Foto zugeordnet.',
              evidence: [
                {
                  type: 'photo',
                  fact_id: 'p8-1',
                  file: DEFERRED_HAK_PHOTO.file,
                  url: DEFERRED_HAK_PHOTO.url,
                  text: DEFERRED_HAK_PHOTO.aiSummary,
                  highlightLabel: 'HAK · 3×63 A',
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
              note: 'Aus HAK-Foto erkannt (NH00 3×63 A).',
              evidence: [
                {
                  type: 'photo',
                  fact_id: 'p8-2',
                  file: DEFERRED_HAK_PHOTO.file,
                  url: DEFERRED_HAK_PHOTO.url,
                  text: 'NH00 3×63 A ablesbar.',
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
            time: now,
            kind: 'photo',
            role: 'support',
            text: 'HAK-Foto eingetroffen (3×63 A erkannt). Praxis-Ausnahme geschlossen & an Planung übergeben.',
          },
          ...curr.timeline,
        ],
      }))
      notify('HAK-Foto empfangen — Checkliste aktualisiert')
    })
  }

  function handleUploadLocalPhoto(file: File) {
    const objectUrl = URL.createObjectURL(file)
    const now = nowTimeString()
    updateCurrentVisit((curr) => ({
      ...curr,
      photos: [
        {
          file: file.name,
          url: objectUrl,
          slotId: 'slot_basement',
          slotLabel: 'Upload',
          category: 'manual_upload',
          capturedAt: now,
          quality: { ok: true, issues: [] },
          aiSummary: 'Manuell im Backoffice hochgeladen.',
          linkedItemIds: [],
        },
        ...curr.photos,
      ],
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'photo',
          role: 'planner',
          text: `Foto „${file.name}“ hochgeladen.`,
        },
        ...curr.timeline,
      ],
    }))
    notify(`Foto „${file.name}“ hinzugefügt`)
  }

  function handleLogCustomerOutreach(channel: 'sms' | 'email' | 'phone', message: string) {
    const now = nowTimeString()
    const channelLabel =
      channel === 'sms' ? 'SMS-Link' : channel === 'email' ? 'E-Mail' : 'Telefonat'
    updateCurrentVisit((curr) => ({
      ...curr,
      reviewStatus: curr.reviewStatus === 'approved' ? 'approved' : 'in_clarification',
      customer: {
        ...curr.customer,
        lastContactedLabel: `${channelLabel} heute ${now}`,
      },
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'action',
          role: 'support',
          author: 'Lisa (CS)',
          text: `${channelLabel} an ${curr.customer.name} dokumentiert.`,
          detailLabel: 'Nachricht anzeigen',
          detailContent: message,
        },
        ...curr.timeline,
      ],
    }))
    notify(`${channelLabel} protokolliert`)
  }

  function handleRequestRetake(flag: VisitFlag) {
    const now = nowTimeString()
    updateCurrentVisit((curr) => ({
      ...curr,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'action',
          role: 'support',
          author: 'Lisa (CS)',
          text: `Neuaufnahme zu „${flag.title}“ angefordert.`,
        },
        ...curr.timeline,
      ],
    }))
    notify('Neuaufnahme angefordert')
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
    const now = nowTimeString()

    const extraItems: ChecklistItem[] =
      blockId === 'wallbox'
        ? [
            {
              id: 'wallbox_power',
              blockId: 'wallbox',
              segment: 'Wallbox',
              label: 'Gewünschte Ladeleistung',
              type: 'Radio',
              options: ['11 kW', '22 kW'],
              value: null,
              status: 'missing',
              confidence: null,
              source: 'pipeline',
              evidence: [],
            },
          ]
        : [
            {
              id: 'scaffold_street_permit',
              blockId: 'scaffold_special',
              segment: 'Gerüstbau',
              label: 'Gehwegsperrung nötig?',
              type: 'Radio',
              options: ['Nein', 'Ja'],
              value: null,
              status: 'missing',
              confidence: null,
              source: 'pipeline',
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
          time: now,
          kind: 'action',
          role: 'planner',
          text: `Block „${targetBlock.name}“ hinzugefügt.`,
        },
        ...curr.timeline,
      ],
    }))
    notify(`Block „${targetBlock.name}“ hinzugefügt`)
  }

  function handleAddComment(text: string, role: 'planner' | 'support') {
    const now = nowTimeString()
    updateCurrentVisit((curr) => ({
      ...curr,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'comment',
          role,
          author: role === 'planner' ? 'Christoph' : 'Lisa (CS)',
          text,
        },
        ...curr.timeline,
      ],
    }))
  }

  function handleSendFollowUp(recipient: 'uwe' | 'customer', message: string) {
    const now = nowTimeString()
    const targetLabel = recipient === 'uwe' ? 'Uwe (iOS App)' : visit.customer.name
    updateCurrentVisit((curr) => ({
      ...curr,
      reviewStatus: curr.reviewStatus === 'approved' ? 'approved' : 'in_clarification',
      workflowStage: curr.reviewStatus === 'approved' ? 'offer_ready' : 'cs_clarification',
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'action',
          role: 'support',
          author: 'Lisa (CS)',
          text: `Nachforderung an ${targetLabel} gesendet.`,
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
    notify('Reonic Checkliste (JSON) exportiert')
  }

  function handleCreateOfferDraft() {
    const now = nowTimeString()
    updateCurrentVisit((curr) => ({
      ...curr,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'action',
          role: 'sales',
          text: `Angebots-Entwurf (${curr.customer.projectCode}) in Reonic vorbereitet.`,
        },
        ...curr.timeline,
      ],
    }))
    notify('Angebots-Entwurf vorbereitet')
  }

  function handleJumpToItem(itemId: string) {
    if (roleView === 'support') setRoleView('overview')
    setHighlightedItemId(itemId)
    window.setTimeout(() => {
      document.getElementById(`checklist-item-${itemId}`)?.scrollIntoView({
        behavior: 'smooth',
        block: 'center',
      })
    }, 50)
    window.setTimeout(() => {
      setHighlightedItemId((cur) => (cur === itemId ? null : cur))
    }, 2200)
  }

  const filledCount = visit.items.filter((i) => i.status === 'filled').length

  return (
    <div className="min-h-screen bg-[#F7F5EF] pb-24 text-[#1B1D20]">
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
            notify('Pipeline aktualisiert'),
          )
        }
        onOpenEvalModal={() => setEvalModalOpen(true)}
        onCreateOfferDraft={handleCreateOfferDraft}
        onResetDemo={() => {
          setVisits(cloneInitialVisits())
          setEditMode(false)
          setRoleView('overview')
          notify('Demo zurückgesetzt')
        }}
      />

      <main className="mx-auto max-w-[1220px] px-4 pt-7 sm:px-6">
        {/* Quiet Shopify-style header: Title + max 2 calm pills + subtle role toggle */}
        <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-[24px] font-bold tracking-[-0.025em] text-[#1B1D20] tabular-nums">
                {visit.orderNumber}
              </h1>
              <span className="text-[19px] font-normal text-[#71717A]">{visit.title}</span>

              <span className="inline-flex items-center gap-1.5 rounded-full bg-[#ECE9E1] px-2.5 py-0.5 text-[12px] font-medium text-[#3F3F46] tabular-nums">
                <span className="h-1.5 w-1.5 rounded-full bg-[#52525B]" />
                {visit.submissionCompleteness === 'complete'
                  ? `Vollständig (${filledCount}/${visit.items.length})`
                  : `Ausnahme (${filledCount}/${visit.items.length})`}
              </span>

              {visit.reviewStatus === 'approved' ? (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#E6F7EE] px-2.5 py-0.5 text-[12px] font-medium text-[#15803D]">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#10B981]" />
                  Freigegeben
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#FFF2B2] px-2.5 py-0.5 text-[12px] font-medium text-[#5C4500]">
                  <Circle className="h-2.5 w-2.5 stroke-[2.5]" />
                  {visit.reviewStatus === 'in_clarification' ? 'In Klärung' : 'Prüfung offen'}
                </span>
              )}
            </div>

            <p className="text-[13px] text-[#71717A]">
              {visit.createdAtLabel} · {visit.consultant.name} · {visit.scopeSummary}
            </p>
          </div>

          {/* Minimal 2-tab switch: Planung vs Customer Support */}
          <div className="inline-flex rounded-full bg-[#ECE9E1] p-0.5 text-[12.5px]">
            <button
              type="button"
              onClick={() => setRoleView('overview')}
              className={cn(
                'rounded-full px-3.5 py-1 font-medium transition-colors cursor-pointer',
                roleView !== 'support'
                  ? 'bg-white text-[#1B1D20] shadow-2xs'
                  : 'text-[#71717A] hover:text-[#1B1D20]',
              )}
            >
              Planung
            </button>
            <button
              type="button"
              onClick={() => setRoleView('support')}
              className={cn(
                'rounded-full px-3.5 py-1 font-medium transition-colors cursor-pointer',
                roleView === 'support'
                  ? 'bg-white text-[#1B1D20] shadow-2xs'
                  : 'text-[#71717A] hover:text-[#1B1D20]',
              )}
            >
              Customer Support
            </button>
          </div>
        </div>

        {/* Calm 2-column Shopify layout */}
        <div className="grid grid-cols-1 items-start gap-10 lg:grid-cols-[minmax(0,1fr)_310px]">
          <div className="min-w-0 space-y-8">
            <StatusAndFlagsCard
              visit={visit}
              hasHakPhoto={hasHakPhoto}
              isRerunning={isRerunning}
              onChangeReviewStatus={handleChangeReviewStatus}
              onChangeOwner={handleChangeOwner}
              onChangeWorkflowStage={handleChangeWorkflowStage}
              onResolveHotWaterWithPhoto={handleResolveHotWaterWithPhoto}
              onSimulateHakPhoto={handleSimulateHakPhoto}
              onRequestRetake={handleRequestRetake}
              onToggleFlagResolved={handleToggleFlagResolved}
              onInspectEvidence={(primary, title, secondary) =>
                setInspectedEvidence({ primary, secondary, title })
              }
              onJumpToItem={handleJumpToItem}
            />

            {roleView === 'support' ? (
              <CustomerSupportPanel
                visit={visit}
                hasHakPhoto={hasHakPhoto}
                onLogCustomerOutreach={handleLogCustomerOutreach}
                onHandoffToPlanner={() => {
                  handleChangeOwner('planner-christoph')
                  setRoleView('overview')
                }}
                onSimulateHakPhoto={handleSimulateHakPhoto}
                onNotify={notify}
              />
            ) : (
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
            )}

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

          <RightSidebar
            visit={visit}
            onUpdateNotes={(notes) => {
              updateCurrentVisit((curr) => ({ ...curr, notes }))
              notify('Notiz gespeichert')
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
            onExportJson={handleExportJson}
            onOpenHouseBrief={() => setHouseBriefOpen(true)}
            onNotify={notify}
          />
        </div>
      </main>

      <CopilotBar
        visit={visit}
        onOpenEvalModal={() => setEvalModalOpen(true)}
        onOpenFollowUpModal={() => setFollowUpOpen(true)}
        onResolveHotWaterWithPhoto={handleResolveHotWaterWithPhoto}
      />

      {toast && (
        <div
          role="status"
          className="fixed bottom-20 right-5 z-50 flex items-center gap-2 rounded-full bg-[#1B1D20] px-4 py-2 text-[13px] font-medium text-white shadow-xl"
        >
          <Sparkles className="h-3.5 w-3.5 text-[#1C71EF]" />
          <span>{toast}</span>
        </div>
      )}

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
