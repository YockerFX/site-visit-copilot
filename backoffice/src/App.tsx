import { useState, useCallback, useEffect } from 'react'
import { AlertCircle, CheckCircle2, Circle, ShieldCheck } from 'lucide-react'
import { DEFERRED_HAK_PHOTO, INITIAL_VISITS, TEAM_OWNERS } from '@/data/demoVisits'
import {
  buildReonicExportPayload,
  canPlan,
  createPhotoRequest,
  FORBIDDEN_MESSAGE,
  isBackendConfigured,
  onForbidden,
  syncFlagPatch,
  syncItemPatch,
} from '@/lib/api'
import { isFlagHandled } from '@/lib/attention'
import { adaptSummary } from '@/lib/checklistAdapter'
import { useLiveVisits } from '@/lib/useLiveVisits'
import { LoginScreen } from '@/components/LoginScreen'
import { TopBar } from '@/components/TopBar'
import { WorkflowHandoffBar } from '@/components/WorkflowHandoffBar'
import { CustomerSupportPanel } from '@/components/CustomerSupportPanel'
import { ApproveControl, AttentionSection } from '@/components/AttentionSection'
import { AuditTimeline } from '@/components/AuditTimeline'
import { FilledSection } from '@/components/FilledSection'
import type { ConflictSource } from '@/components/ConflictCard'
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

const LIVE_MODE = isBackendConfigured()

function cloneInitialVisits(): VisitRecord[] {
  return LIVE_MODE ? [] : structuredClone(INITIAL_VISITS)
}

// Shown only while the first live load is pending or failed; never real data.
const EMPTY_VISIT: VisitRecord = adaptSummary({
  visit_id: '-',
  checklist_id: '',
  postal_code: '00000',
  project_scope: [],
  building_type: '',
  created_at: '',
  updated_at: '',
  total_items: 0,
  filled_items: 0,
  open_flags_count: 0,
})

function nowTimeString(): string {
  const now = new Date()
  return `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
}

export function App() {
  const [visits, setVisits] = useState<VisitRecord[]>(cloneInitialVisits)
  const [activeVisitId, setActiveVisitId] = useState<string>(LIVE_MODE ? '' : INITIAL_VISITS[0].id)
  const [roleView, setRoleView] = useState<WorkspaceRoleView>('overview')
  const [editMode, setEditMode] = useState(false)
  const [isRerunning, setIsRerunning] = useState(false)
  const [highlightedItemId, setHighlightedItemId] = useState<string | null>(null)
  const [toast, setToast] = useState<{ message: string; kind: 'ok' | 'error' } | null>(null)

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
  const visit = visits[visitIndex] ?? visits[0] ?? EMPTY_VISIT

  const notify = useCallback((message: string, kind: 'ok' | 'error' = 'ok') => {
    setToast({ message, kind })
    window.setTimeout(() => {
      setToast((current) => (current?.message === message ? null : current))
    }, kind === 'error' ? 7000 : 3600)
  }, [])

  const liveState = useLiveVisits({ activeVisitId, setActiveVisitId, setVisits })
  const { refreshNow } = liveState
  // Demo mode has no accounts and behaves like a planner.
  const canEdit = !LIVE_MODE || canPlan(liveState.session?.user.role)
  const NO_PERMISSION_REASON = 'Nur Planer dürfen diese Aktion ausführen.'

  useEffect(() => onForbidden(() => notify(FORBIDDEN_MESSAGE, 'error')), [notify])

  function denyUnlessPlanner(): boolean {
    if (canEdit) return false
    notify(NO_PERMISSION_REASON, 'error')
    return true
  }

  // Writes to the backend and reports failures; in demo mode there is nothing to write.
  async function persistItem(
    itemId: string,
    value: string | string[] | null,
    note?: string,
  ): Promise<boolean> {
    if (!LIVE_MODE) return true
    const result = await syncItemPatch(visit.id, itemId, value, note)
    if (!result.synced) {
      notify(`Speichern fehlgeschlagen: ${result.error ?? 'unbekannter Fehler'}`, 'error')
    }
    refreshNow()
    return result.synced
  }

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
        lastActivityLabel: `Übergabe an ${nextOwner.name} · ${now}`,
        timeline: [
          {
            id: `ev-${Date.now()}`,
            dateGroup: 'Heute · 28. Nov. 2026',
            time: now,
            kind: 'action',
            role: nextOwner.role,
            author: 'Backoffice-Übergabe',
            text: `Fall an ${nextOwner.name} (${nextOwner.roleLabel}) übergeben.`,
            badge: `→ ${nextOwner.roleLabel}`,
          },
          ...curr.timeline,
        ],
      }
    })
    notify(`Zuständigkeit an ${nextOwner.name} (${nextOwner.roleLabel}) übergeben`)
  }

  function handleChangeWorkflowStage(stage: WorkflowStageId) {
    const stageNames: Record<WorkflowStageId, string> = {
      onsite_capture: 'Vor-Ort-Aufnahme',
      ai_check: 'KI-Check',
      cs_clarification: 'Klärung / Customer Support',
      planner_review: 'Technische Planung',
      offer_ready: 'Angebots-Übergabe',
    }
    const now = nowTimeString()
    updateCurrentVisit((curr) => ({
      ...curr,
      workflowStage: stage,
      reviewStatus: stage === 'offer_ready' ? 'approved' : curr.reviewStatus,
      lastActivityLabel: `Status: ${stageNames[stage]} · ${now}`,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'action',
          role: stage === 'cs_clarification' ? 'support' : 'planner',
          author: 'Workflow-Update',
          text: `Bearbeitungsstand auf „${stageNames[stage]}“ gesetzt.`,
          badge: stageNames[stage],
        },
        ...curr.timeline,
      ],
    }))
    notify(`Phase aktualisiert: ${stageNames[stage]}`)
  }

  function handleToggleTask(taskId: string) {
    const now = nowTimeString()
    updateCurrentVisit((curr) => {
      const target = curr.handoffTasks.find((t) => t.id === taskId)
      if (!target) return curr
      const nextDone = !target.done
      const actor =
        target.ownerRole === 'support'
          ? 'Lisa Meier (CS)'
          : target.ownerRole === 'sales'
            ? 'Jonas Becker (Angebot)'
            : 'Christoph Thiel (Planung)'

      return {
        ...curr,
        lastActivityLabel: `${actor} · ${now}`,
        handoffTasks: curr.handoffTasks.map((t) =>
          t.id === taskId
            ? {
                ...t,
                done: nextDone,
                completedBy: nextDone ? actor : undefined,
                completedAt: nextDone ? `Heute ${now}` : undefined,
              }
            : t,
        ),
        timeline: [
          {
            id: `ev-${Date.now()}`,
            dateGroup: 'Heute · 28. Nov. 2026',
            time: now,
            kind: 'action',
            role: target.ownerRole,
            author: actor,
            text: nextDone
              ? `Aufgabe abgeschlossen: „${target.title}“.`
              : `Aufgabe wieder geöffnet: „${target.title}“.`,
            badge: nextDone ? 'Erledigt' : 'Wieder offen',
          },
          ...curr.timeline,
        ],
      }
    })
  }

  function handleChangeReviewStatus(status: VisitReviewStatus) {
    if (denyUnlessPlanner()) return
    const labelMap: Record<VisitReviewStatus, string> = {
      approved: 'Als „geprüft“ für Angebots-Team freigegeben',
      in_clarification: 'In Klärung mit Customer Support / Uwe gesetzt',
      needs_review: 'Wieder auf „Prüfung offen“ gesetzt',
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
          ? 'Technisch freigegeben — Angebots-Team erstellt und versendet das Angebot in Reonic.'
          : status === 'in_clarification'
            ? 'Customer Support fasst offene Punkte beim Hausbesitzer nach.'
            : 'Technischer Planer prüft offene Hinweise und gibt Checkliste frei.',
      lastActivityLabel: `Christoph Thiel · ${now}`,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'action',
          role: 'planner',
          author: 'Christoph Thiel (Planung)',
          authorInitials: 'CT',
          text: `Besuchsstatus geändert: ${labelMap[status]}.`,
          badge:
            status === 'approved'
              ? 'Freigegeben'
              : status === 'in_clarification'
                ? 'Klärung'
                : 'Offen',
        },
        ...curr.timeline,
      ],
    }))
    notify(labelMap[status])
  }

  function handleUpdateItem(itemId: string, value: string | string[] | null) {
    if (denyUnlessPlanner()) return
    const persisted = persistItem(itemId, value)
    const now = nowTimeString()
    updateCurrentVisit((curr) => {
      const target = curr.items.find((i) => i.id === itemId)
      const valText = Array.isArray(value) ? value.join(', ') : (value ?? 'leer')
      return {
        ...curr,
        lastActivityLabel: `Christoph Thiel (Planung) · ${now}`,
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
            author: 'Christoph Thiel (Planung)',
            text: `Checklisten-Feld „${target?.label ?? itemId}“ manuell auf „${valText}“ gesetzt und gegen KI-Überschreibung gesperrt.`,
            badge: 'Planer-Sperre',
          },
          ...curr.timeline,
        ],
      }
    })
    if (LIVE_MODE) {
      void persisted.then((ok) => ok && notify('Feld gespeichert'))
      return
    }
    triggerIncrementalPipeline(['crosscheck'], () => {
      notify('Feld gespeichert & Cross-Check aktualisiert')
    })
  }

  function handleResolveConflict(
    itemId: string,
    value: string | string[],
    choiceLabel: string,
    auditNote?: string,
  ) {
    if (denyUnlessPlanner()) return
    const persisted = persistItem(itemId, value, auditNote ?? choiceLabel)
    const now = nowTimeString()
    const conflictLabel = visit.items.find((i) => i.id === itemId)?.label ?? itemId
    updateCurrentVisit((curr) => ({
      ...curr,
      lastActivityLabel: `Christoph Thiel · Konflikt geklärt (${now})`,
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
      handoffTasks: curr.handoffTasks.map((t) =>
        t.linkedItemId === itemId
          ? {
              ...t,
              done: true,
              completedBy: 'Christoph Thiel (Planung)',
              completedAt: `Heute ${now}`,
            }
          : t,
      ),
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'action',
          role: 'planner',
          author: 'Christoph Thiel (Planung)',
          text: `Widerspruch „${conflictLabel}“ aufgelöst: ${auditNote ?? choiceLabel}`,
          badge: 'Konflikt geklärt',
        },
        ...curr.timeline,
      ],
    }))
    if (LIVE_MODE) {
      void persisted.then((ok) => ok && notify('Konflikt gelöst'))
      return
    }
    triggerIncrementalPipeline(['crosscheck'], () => {
      notify('Konflikt gelöst — Aufgabe abgehakt & Cross-Check aktualisiert')
    })
  }

  function handleResolveConflictCard(
    item: ChecklistItem,
    value: string | string[],
    source: ConflictSource,
    reason?: string,
  ) {
    const valueText = Array.isArray(value) ? value.join(', ') : value
    const via = { photo: 'Foto übernommen', transcript: 'Gespräch übernommen', other: 'anderer Wert' }[source]
    const note = `Konflikt: ${via} (${valueText})${reason ? `. Grund: ${reason}` : ''}`
    handleResolveConflict(item.id, value, via, note)
  }

  async function handleRequestPhoto(item: ChecklistItem, note: string): Promise<boolean> {
    if (denyUnlessPlanner()) return false
    const partId = (item.partIds ?? [item.id])[0]
    if (LIVE_MODE) {
      const result = await createPhotoRequest(visit.id, partId, note)
      if (!result.ok) {
        notify(`Anforderung fehlgeschlagen: ${result.error ?? 'unbekannter Fehler'}`, 'error')
        return false
      }
      refreshNow()
      notify('Foto bei Uwe angefordert')
      return true
    }
    const now = nowTimeString()
    updateCurrentVisit((curr) => ({
      ...curr,
      requests: [
        ...(curr.requests ?? []),
        { id: `req-${Date.now()}`, slotId: item.id, partId, note, status: 'requested', createdAt: new Date().toISOString() },
      ],
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'action',
          role: 'planner',
          author: 'Planer',
          text: `Foto bei Uwe angefordert: ${item.label}${note ? ` – ${note}` : ''}`,
          badge: 'Angefordert',
        },
        ...curr.timeline,
      ],
    }))
    notify('Foto bei Uwe angefordert')
    return true
  }

  function handleAcknowledgeFlag(flag: VisitFlag, note: string) {
    if (denyUnlessPlanner()) return
    const now = nowTimeString()
    if (LIVE_MODE) {
      void syncFlagPatch(visit.id, flag.id, false, { acknowledge: true, note }).then((result) => {
        if (!result.synced) {
          notify(`Quittierung fehlgeschlagen: ${result.error ?? 'unbekannter Fehler'}`, 'error')
        } else {
          notify('Hinweis quittiert')
        }
        refreshNow()
      })
    }
    updateCurrentVisit((curr) => ({
      ...curr,
      flags: curr.flags.map((f) =>
        f.id === flag.id
          ? { ...f, status: 'acknowledged', acknowledgedBy: 'Planer', acknowledgedAt: now, acknowledgeNote: note || undefined }
          : f,
      ),
      timeline: LIVE_MODE
        ? curr.timeline
        : [
            {
              id: `ev-${Date.now()}`,
              dateGroup: 'Heute · 28. Nov. 2026',
              time: now,
              kind: 'flag',
              role: 'planner',
              author: 'Planer',
              text: `Hinweis „${flag.title}“ zur Kenntnis genommen${note ? `: ${note}` : '.'}`,
              badge: 'Quittiert',
            },
            ...curr.timeline,
          ],
    }))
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
          'Praxis-Ausnahme behoben (HAK-Foto 3×63 A eingetroffen) — Ball liegt jetzt bei Techn. Planung zur finalen Freigabe.',
        lastActivityLabel: `HAK-Foto eingetroffen · ${now}`,
        photos: [DEFERRED_HAK_PHOTO, ...curr.photos],
        requests: curr.requests?.map((r) =>
          r.partId === 'photo_house_connection_box' ? { ...r, status: 'received' } : r,
        ),
        items: curr.items.map((item) => {
          if (item.id === 'photo_house_connection_box') {
            return {
              ...item,
              value: [DEFERRED_HAK_PHOTO.file],
              status: 'filled',
              confidence: 0.96,
              note: 'Nachgereichtes HAK-Foto automatisch im Slot einsortiert — Ausnahme geschlossen.',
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
        handoffTasks: curr.handoffTasks.map((t) =>
          t.id === 'task-hak'
            ? {
                ...t,
                done: true,
                completedBy: 'Upload-Link / KI-Triage',
                completedAt: `Heute ${now}`,
              }
            : t,
        ),
        timeline: [
          {
            id: `ev-${Date.now()}`,
            dateGroup: 'Heute · 28. Nov. 2026',
            time: now,
            kind: 'photo',
            role: 'support',
            author: 'Eingang über Upload-Link',
            text: 'Fehlendes HAK-Foto (08_hak_service_connection_box.jpg) eingetroffen. Triage + Fill haben 3×63 A erkannt, Praxis-Ausnahme geschlossen und Fall an Techn. Planung übergeben.',
            badge: 'Ausnahme behoben → Planung',
          },
          ...curr.timeline,
        ],
      }))
      notify('HAK-Foto empfangen: Ausnahme behoben & an Planung übergeben')
    })
  }

  function handleUploadLocalPhoto(file: File) {
    const objectUrl = URL.createObjectURL(file)
    const now = nowTimeString()
    updateCurrentVisit((curr) => ({
      ...curr,
      lastActivityLabel: `Foto-Upload · ${now}`,
      photos: [
        {
          file: file.name,
          url: objectUrl,
          slotId: 'slot_basement',
          slotLabel: 'Manueller Upload (Backoffice)',
          category: 'manual_upload',
          capturedAt: now,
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
          time: now,
          kind: 'photo',
          role: 'planner',
          author: 'Christoph Thiel (Planung)',
          text: `Foto „${file.name}“ im Backoffice hochgeladen und dem Besuch zugeordnet.`,
          badge: 'Upload',
        },
        ...curr.timeline,
      ],
    }))
    notify(`Foto „${file.name}“ hinzugefügt`)
  }

  function handleLogCustomerOutreach(channel: 'sms' | 'email' | 'phone', message: string) {
    const now = nowTimeString()
    const channelLabel =
      channel === 'sms' ? 'SMS Upload-Link' : channel === 'email' ? 'E-Mail' : 'Telefonat'
    updateCurrentVisit((curr) => ({
      ...curr,
      reviewStatus: curr.reviewStatus === 'approved' ? 'approved' : 'in_clarification',
      lastActivityLabel: `Lisa Meier (CS) · ${channelLabel} (${now})`,
      customer: {
        ...curr.customer,
        lastContactedLabel: `${channelLabel} heute ${now} (Lisa Meier)`,
      },
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'action',
          role: 'support',
          author: 'Lisa Meier (CS)',
          text: `${channelLabel} an ${curr.customer.name} gesendet / protokolliert.`,
          badge: channelLabel,
          detailLabel: 'Inhalt anzeigen',
          detailContent: message,
        },
        ...curr.timeline,
      ],
    }))
    notify(`${channelLabel} protokolliert & in Chronik gespeichert`)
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
      lastActivityLabel: `Christoph Thiel · + Block ${targetBlock.shortCode}`,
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
          author: 'Christoph Thiel (Planung)',
          text: `Checklisten-Block „${targetBlock.name}“ dynamisch zum Besuch hinzugefügt.`,
          badge: `+ Block ${targetBlock.shortCode}`,
        },
        ...curr.timeline,
      ],
    }))
    notify(`Block „${targetBlock.name}“ zur Checkliste hinzugefügt`)
  }

  function handleAddComment(text: string, role: 'planner' | 'support') {
    const now = nowTimeString()
    const author = role === 'planner' ? 'Christoph Thiel (Planung)' : 'Lisa Meier (CS)'
    updateCurrentVisit((curr) => ({
      ...curr,
      lastActivityLabel: `${author} · ${now}`,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'comment',
          role,
          author,
          authorInitials: role === 'planner' ? 'CT' : 'LM',
          text,
        },
        ...curr.timeline,
      ],
    }))
  }

  function handleSendFollowUp(recipient: 'uwe' | 'customer', message: string) {
    const now = nowTimeString()
    const targetLabel =
      recipient === 'uwe'
        ? `Uwe Lindner (iOS Vor-Ort-App)`
        : `${visit.customer.name} (SMS Upload-Link)`
    updateCurrentVisit((curr) => ({
      ...curr,
      reviewStatus: curr.reviewStatus === 'approved' ? 'approved' : 'in_clarification',
      workflowStage: curr.reviewStatus === 'approved' ? 'offer_ready' : 'cs_clarification',
      currentOwnerId: recipient === 'uwe' ? 'field-uwe' : 'cs-lisa',
      lastActivityLabel: `Nachforderung · ${now}`,
      customer:
        recipient === 'customer'
          ? { ...curr.customer, lastContactedLabel: `SMS-Link gesendet (${now})` }
          : curr.customer,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'action',
          role: 'support',
          author: 'Lisa Meier (CS)',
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
    const now = nowTimeString()
    updateCurrentVisit((curr) => ({
      ...curr,
      lastActivityLabel: `Angebots-Entwurf · ${now}`,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: 'Heute · 28. Nov. 2026',
          time: now,
          kind: 'action',
          role: 'sales',
          author: 'Jonas Becker (Angebot)',
          text: `Angebots-Entwurf für Projekt ${curr.customer.projectCode} in Reonic vorbereitet (inkl. markierter Risiken).`,
          badge: 'Reonic Entwurf',
        },
        ...curr.timeline,
      ],
    }))
    notify(`Angebots-Entwurf für ${visit.customer.projectCode} vorgemerkt`)
  }

  function handleJumpToItem(itemId: string) {
    if (roleView === 'support') {
      setRoleView('overview')
    }
    setHighlightedItemId(itemId)
    window.setTimeout(() => {
      const el = document.getElementById(`checklist-item-${itemId}`)
      el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }, 50)
    window.setTimeout(() => {
      setHighlightedItemId((cur) => (cur === itemId ? null : cur))
    }, 2400)
  }

  if (liveState.authOpen) {
    return <LoginScreen message={liveState.authMessage} onLoggedIn={liveState.handleLoggedIn} />
  }

  const filledCount = visit.items.filter((i) => i.status === 'filled').length
  const openFlagsCount = visit.flags.filter((f) => !isFlagHandled(f)).length

  return (
    <div className="min-h-screen bg-[#F4F4F5] pb-24 text-[#1B1D20]">
      <TopBar
        visit={visit}
        visitIndex={visitIndex}
        totalVisits={visits.length}
        editMode={editMode}
        user={LIVE_MODE ? liveState.session?.user : null}
        canEdit={canEdit}
        onSignOut={() => void liveState.signOut()}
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
          if (LIVE_MODE) {
            refreshNow()
            notify('Live-Daten neu geladen')
            return
          }
          setVisits(cloneInitialVisits())
          setEditMode(false)
          setRoleView('overview')
          notify('Demo-Daten zurückgesetzt')
        }}
      />

      <main className="mx-auto max-w-[1260px] px-4 pt-6 sm:px-6">
        {/* Page Title & Status Pills mirroring Shopify "S-1390  • Bezahlt  ○ Nicht ausgeführt" */}
        <div className="mb-6 flex flex-wrap items-start justify-between gap-4 border-b border-[#E4E4E7] pb-5">
         <div className="min-w-0 space-y-2">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-[24px] font-semibold tracking-[-0.02em] text-[#1B1D20] tabular-nums">
              {visit.orderNumber}
            </h1>
            <span className="text-[20px] font-normal text-[#6B6B73]">· {visit.title}</span>

            {!LIVE_MODE && (
              <span className="inline-flex items-center rounded-full border border-[#E4E4E7] bg-[#F4F4F5] px-2.5 py-0.5 text-[12px] font-medium text-[#3F3F46]">
                Demo data
              </span>
            )}

            {/* Completeness gate badge: Standard Complete vs Praxis-Exception */}
            {visit.submissionCompleteness === 'complete' ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[#E4E4E7] bg-[#F4F4F5] px-2.5 py-0.5 text-[12px] font-medium text-[#047857]">
                <ShieldCheck className="h-3.5 w-3.5" />
                Vollständig eingereicht
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[#E4E4E7] bg-[#F4F4F5] px-2.5 py-0.5 text-[12px] font-medium text-[#92400E]">
                <AlertCircle className="h-3.5 w-3.5" />
                Praxis-Ausnahme
              </span>
            )}

            {/* Grounded completion pill */}
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#E4E4E7] bg-[#F4F4F5] px-2.5 py-0.5 text-[12px] font-medium text-[#3F3F46] tabular-nums">
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden />
              {filledCount}/{visit.items.length} Belegt
            </span>

            {/* Review status pill */}
            {visit.reviewStatus === 'approved' ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[#E4E4E7] bg-[#F4F4F5] px-2.5 py-0.5 text-[12px] font-medium text-[#047857]">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Geprüft & freigegeben
              </span>
            ) : visit.reviewStatus === 'in_clarification' ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[#E4E4E7] bg-[#F4F4F5] px-2.5 py-0.5 text-[12px] font-medium text-[#3F3F46]">
                <Circle className="h-3 w-3 stroke-[2.5]" />
                Klärung durch CS
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[#E4E4E7] bg-[#F4F4F5] px-2.5 py-0.5 text-[12px] font-medium text-[#92400E]">
                <Circle className="h-3 w-3 stroke-[2.5]" />
                {openFlagsCount > 0 ? `Prüfung offen (${openFlagsCount})` : 'Bereit zur Freigabe'}
              </span>
            )}
          </div>

          <p className="text-[13px] text-[#6B6B73] tabular-nums">
            {visit.createdAtLabel} von {visit.sourceLabel} · {visit.scopeSummary}
          </p>
         </div>
         {roleView !== 'support' && (
           <ApproveControl visit={visit} onChangeReviewStatus={handleChangeReviewStatus} readOnly={!canEdit} />
         )}
        </div>

        {LIVE_MODE && (liveState.error || (liveState.loading && visits.length === 0)) && (
          <div
            role={liveState.error ? 'alert' : 'status'}
            className={`mb-5 flex flex-wrap items-center justify-between gap-2 rounded-[10px] px-4 py-2.5 text-[13px] font-medium ${
              liveState.error ? 'border border-[#E5533F]/40 bg-[#FFF4F2] text-[#C2371F]' : 'border border-[#E4E4E7] bg-[#F4F4F5] text-[#1B1D20]'
            }`}
          >
            <span>
              {liveState.error
                ? `Live-Daten nicht erreichbar: ${liveState.error}`
                : 'Besuche werden geladen …'}
            </span>
            {liveState.error && (
              <button type="button" onClick={refreshNow} className="underline cursor-pointer">
                Erneut versuchen
              </button>
            )}
          </div>
        )}

        {/* Two-column grid: ~66% main flow, ~34% clean right sidebar */}
        <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-[minmax(0,1fr)_330px] xl:grid-cols-[minmax(0,1fr)_350px]">
          {/* Left Main Column */}
          <div className="min-w-0 space-y-7 pb-24">
            {/* Attention first: regulatory flags, conflicts, missing, needs_human */}
            {roleView !== 'support' && (
              <AttentionSection
                readOnly={!canEdit}
                visit={visit}
                onInspect={(primary, title, secondary) =>
                  setInspectedEvidence({ primary, secondary, title })
                }
                onCloseEvidence={() => setInspectedEvidence(null)}
                isRerunning={isRerunning}
                onResolveConflict={handleResolveConflictCard}
                onConfirmItem={(item) => handleUpdateItem(item.id, item.value)}
                onRequestPhoto={handleRequestPhoto}
                onAcknowledgeFlag={handleAcknowledgeFlag}
                onSimulatePhoto={LIVE_MODE || hasHakPhoto ? undefined : handleSimulateHakPhoto}
              />
            )}

            {/* Operational Status, Completeness Gate, Handoff Tasks & Role Switcher */}
            <WorkflowHandoffBar
              visit={visit}
              roleView={roleView}
              onChangeRoleView={setRoleView}
              onChangeOwner={handleChangeOwner}
              onChangeWorkflowStage={handleChangeWorkflowStage}
              onToggleTask={handleToggleTask}
              onJumpToItem={handleJumpToItem}
            />

            {/* Customer Support Workspace (shown first in CS mode, or when exception is open) */}
            {roleView === 'support' && (
              <CustomerSupportPanel
                visit={visit}
                hasHakPhoto={hasHakPhoto}
                onLogCustomerOutreach={handleLogCustomerOutreach}
                onHandoffToPlanner={() => {
                  handleChangeOwner('planner-christoph')
                  setRoleView('planner')
                }}
                onSimulateHakPhoto={handleSimulateHakPhoto}
                onNotify={notify}
              />
            )}

            {/* Filled items stay collapsed; edit mode shows the full editable checklist */}
            {roleView !== 'support' &&
              (editMode ? (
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
              ) : (
                <FilledSection
                  visit={visit}
                  onInspect={(primary, title, secondary) =>
                    setInspectedEvidence({ primary, secondary, title })
                  }
                />
              ))}

            {/* Photos & Slots (always useful for both Planner & CS!) */}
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

            {/* Blocks & Role-Filtered Chronik */}
            <BlocksAndTimeline
              availableExtraBlocks={visit.availableExtraBlocks}
              timeline={visit.timeline}
              onAddExtraBlock={handleAddExtraBlock}
              onAddComment={handleAddComment}
            />
          </div>

          {/* Right column: audit timeline first, then customer / owner details */}
          <div className="min-w-0 space-y-6 lg:sticky lg:top-[72px] lg:max-h-[calc(100vh-88px)] lg:overflow-y-auto lg:pb-6">
          <AuditTimeline events={visit.timeline} />
          <RightSidebar
            visit={visit}
            onChangeOwner={handleChangeOwner}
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
            onSwitchToSupport={() => setRoleView('support')}
            onExportJson={handleExportJson}
            onOpenHouseBrief={() => setHouseBriefOpen(true)}
            onNotify={notify}
          />
          </div>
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
          role={toast.kind === 'error' ? 'alert' : 'status'}
          className={`fixed bottom-20 right-5 z-50 flex max-w-[420px] items-center gap-2 rounded-full px-4 py-2.5 text-[13px] font-medium text-[#FDFDFB] ${
            toast.kind === 'error' ? 'bg-[#C2371F]' : 'bg-[#1B1D20]'
          }`}
        >
          {toast.kind === 'error' ? (
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
          ) : (
            <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" aria-hidden />
          )}
          <span>{toast.message}</span>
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
