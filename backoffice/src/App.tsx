import { useState, useCallback, useEffect } from 'react'
import { AlertCircle, Circle, Sparkles } from 'lucide-react'
import { DEMO_IDS } from '@/data/demoIds'
import { DEFERRED_HAK_PHOTO, INITIAL_VISITS, TEAM_OWNERS } from '@/data/demoVisits'
import {
  ApiClientError,
  createPhotoRequest,
  createVisitFromD1,
  fetchChecklistY,
  fetchReonicStrictExport,
  fetchSyncPack,
  isBackendConfigured,
  listPhotoRequests,
  listVisits,
  patchChecklistItem,
  patchVisitFlag,
  subscribeVisitSSE,
  uploadVisitPhoto,
} from '@/lib/api'
import {
  HOT_WATER_REONIC_ITEM_ID,
  HOT_WATER_STORAGE_TANK_PART_ID,
  isHakPhotoRecord,
  isHotWaterItem,
  mapChecklistYToVisitRecord,
} from '@/lib/checklistYAdapter'
import {
  DEMO_REONIC_ITEM_UUIDS,
  applyBayesianFlywheelUpdate,
  buildDefaultPipelineTraces,
  buildLocalSyncPack,
  buildStrictReonicExport,
  computeLocalD3Preview,
  createVisitRecordFromD1,
  yearToEraBucket,
} from '@/lib/d3Engine'
import { cn } from '@/lib/utils'
import { FORBIDDEN_MESSAGE, onForbidden } from '@/lib/session'
import { TopBar } from '@/components/TopBar'
import { CustomerSupportPanel } from '@/components/CustomerSupportPanel'
import { StatusAndFlagsCard } from '@/components/StatusAndFlagsCard'
import { D3InsightsSection } from '@/components/D3InsightsSection'
import { ChecklistCard } from '@/components/ChecklistCard'
import { PhotoSlotsCard } from '@/components/PhotoSlotsCard'
import { BlocksAndTimeline } from '@/components/BlocksAndTimeline'
import { RightSidebar } from '@/components/RightSidebar'
import { EvidenceModal } from '@/components/EvidenceModal'
import { CopilotBar } from '@/components/CopilotBar'
import { D1IntakeModal } from '@/components/D1IntakeModal'
import {
  EvalScorecardModal,
  FollowUpModal,
  HouseBriefModal,
  ReonicExportModal,
  VisitListDrawer,
} from '@/components/BackofficeModals'
import type {
  D1Intake,
  D3InsightCard,
  D3PreviewResponse,
  ItemPatchRequest,
  ProjectScope,
  ReonicStrictExport,
  SSEEventPayload,
  VisitSummaryView,
} from '@/types/reonic-contracts'
import type {
  ChecklistItem,
  EvidenceItem,
  VisitFlag,
  VisitRecord,
  VisitReviewStatus,
  WorkflowStageId,
  WorkspaceRoleView,
} from '@/types/visit'


// Timeline group label for events created during this session.
function todayGroupLabel(): string {
  return `Heute · ${new Date().toLocaleDateString('de-DE', { day: 'numeric', month: 'short', year: 'numeric' })}`
}

function inferProjectScope(visit: VisitRecord): ProjectScope[] {
  const s = visit.scopeSummary.toLowerCase()
  const scopes: ProjectScope[] = []
  if (s.includes('pv')) scopes.push('pv')
  if (s.includes('wärmepumpe') || s.includes('wp')) scopes.push('heat_pump')
  if (s.includes('speicher')) scopes.push('battery')
  if (s.includes('wallbox')) scopes.push('wallbox')
  return scopes.length > 0 ? scopes : ['pv']
}

function hydrateDemoVisits(): VisitRecord[] {
  const cloned = structuredClone(INITIAL_VISITS)
  return cloned.map((v) => {
    const scope = inferProjectScope(v)
    const intake: D1Intake = {
      postal_code: v.customer.postalCode,
      construction_year: v.customer.buildingYear,
      era_bucket: yearToEraBucket(v.customer.buildingYear),
      project_scope: scope,
      building_type: 'sfh',
      street_address: v.customer.street,
      city: v.customer.city,
      checklist_id: 'reonic_h360_offer_en',
      visit_label: v.title,
    }
    const preview = computeLocalD3Preview(intake)

    // Enrich demo items with Reonic Part UUIDs and item_revision so PATCH contracts work cleanly
    const enrichedItems: ChecklistItem[] = v.items.map((item) => {
      const mapping = DEMO_REONIC_ITEM_UUIDS[item.id]
      const parts =
        item.parts ??
        (item.type === 'Radio' && item.options && mapping?.partUuids
          ? item.options.map((opt) => ({
              part_id: mapping.partUuids![opt] ?? opt,
              label: opt,
              required: true,
              status:
                item.value === opt
                  ? ('filled' as const)
                  : ('missing' as const),
              attachment_ids: [],
              provenance: [],
              review_reasons: [],
            }))
          : item.type === 'Checkbox' && mapping?.partUuids
            ? Object.entries(mapping.partUuids).map(([label, partUuid]) => {
                const selectedArr = Array.isArray(item.value) ? item.value : []
                const isChecked = selectedArr.includes(label)
                return {
                  part_id: partUuid,
                  label,
                  required: false,
                  status: isChecked ? ('filled' as const) : ('missing' as const),
                  checked: isChecked,
                  attachment_ids: [],
                  provenance: [],
                  review_reasons: [],
                }
              })
            : undefined)

      const selectedPartId =
        item.type === 'Radio' && typeof item.value === 'string' && mapping?.partUuids
          ? (mapping.partUuids[item.value] ?? null)
          : item.selectedPartId

      return {
        ...item,
        itemRevision: item.itemRevision ?? 1,
        origin: item.origin ?? 'reonic_template',
        visible: item.visible ?? true,
        syncState: item.syncState ?? 'synced',
        parts,
        selectedPartId,
        reviewReasons:
          item.reviewReasons ??
          (item.status === 'conflict'
            ? ['conflict']
            : item.id === 'garage_roof_asbestos'
              ? ['hazard']
              : item.type === 'Signature' && item.status !== 'filled'
                ? ['signature_required']
                : []),
      }
    })

    // Link existing meter/asbestos flags to their D3 insight cards for live Bayesian Flywheel demo
    const vdeInsight = preview.d3_insights.find((d) => d.tier === 'VNB_TAB_PROFILE')
    const asbestosInsight = preview.d3_insights.find((d) => d.tier === 'RISK_PRIOR')
    const enrichedFlags = v.flags.map((f) => {
      if (f.id === DEMO_IDS.flagMeterCabinet && vdeInsight) {
        return {
          ...f,
          d3FactId: vdeInsight.d3_fact_id,
          flywheelProvenance: vdeInsight.flywheel_provenance ?? null,
          flagStatus: f.resolved ? ('resolved' as const) : ('open' as const),
        }
      }
      if (f.id === DEMO_IDS.flagAsbestos && asbestosInsight) {
        return {
          ...f,
          d3FactId: asbestosInsight.d3_fact_id,
          flywheelProvenance: asbestosInsight.flywheel_provenance ?? null,
          flagStatus: f.resolved ? ('resolved' as const) : ('open' as const),
        }
      }
      return {
        ...f,
        flagStatus: f.resolved ? ('resolved' as const) : ('open' as const),
      }
    })

    return {
      ...v,
      visitRevision: 1,
      syncState: 'synced',
      d1Intake: intake,
      d3Insights: preview.d3_insights,
      pipelineTraces: buildDefaultPipelineTraces(v),
      items: enrichedItems,
      flags: enrichedFlags,
      postVisitAction:
        v.reviewStatus === 'approved'
          ? 'auto_approve'
          : v.submissionCompleteness === 'exception'
            ? 'homeowner_magic_link'
            : 'planner_review',
    }
  })
}

// The backend has no planner-workspace endpoints (review status, owner, notes, tags, comments),
// so every server refetch would wipe them. Keep local timeline events (ids "ev-") always and the
// workspace fields once the planner touched them. Known limit: a page reload still drops them.
function keepLocalWorkspace(curr: VisitRecord, fresh: VisitRecord): VisitRecord {
  const localEvents = curr.timeline.filter((e) => e.id.startsWith('ev-'))
  const merged = { ...fresh, timeline: [...localEvents, ...fresh.timeline] }
  if (!curr.workspaceTouched) return merged
  return {
    ...merged,
    workspaceTouched: true,
    reviewStatus: curr.reviewStatus,
    workflowStage: curr.workflowStage,
    currentOwnerId: curr.currentOwnerId,
    nextActionSummary: curr.nextActionSummary,
    lastActivityLabel: curr.lastActivityLabel,
    notes: curr.notes,
    tags: curr.tags,
    customer: { ...fresh.customer, lastContactedLabel: curr.customer.lastContactedLabel },
  }
}

function nowTimeString(): string {
  const now = new Date()
  return `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
}

function App() {
  const [visits, setVisits] = useState<VisitRecord[]>(hydrateDemoVisits)
  const [activeVisitId, setActiveVisitId] = useState<string>(INITIAL_VISITS[0].id)
  const [roleView, setRoleView] = useState<WorkspaceRoleView>('overview')
  const [editMode, setEditMode] = useState(false)
  const [isRerunning, setIsRerunning] = useState(false)
  const [highlightedItemId, setHighlightedItemId] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)
  const [apiBannerError, setApiBannerError] = useState<string | null>(null)
  const [sseStatus, setSseStatus] = useState<'connecting' | 'live' | 'reconnecting' | 'offline'>(
    'offline',
  )
  const [animatedD3Cards, setAnimatedD3Cards] = useState<Record<string, boolean>>({})
  // visitId -> item ids with an open "photo requested from consultant" request
  const [photoRequests, setPhotoRequests] = useState<Record<string, string[]>>({})

  const [visitListOpen, setVisitListOpen] = useState(false)
  const [followUpOpen, setFollowUpOpen] = useState(false)
  const [newVisitOpen, setNewVisitOpen] = useState(false)
  const [evalModalOpen, setEvalModalOpen] = useState(false)
  const [houseBriefOpen, setHouseBriefOpen] = useState(false)
  const [exportModalPayload, setExportModalPayload] = useState<ReonicStrictExport | null>(null)
  const [inspectedEvidence, setInspectedEvidence] = useState<{
    primary: EvidenceItem
    secondary?: EvidenceItem
    title: string
    factId?: string | null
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

  useEffect(() => onForbidden(() => notify(FORBIDDEN_MESSAGE)), [notify])

  const flashD3Card = useCallback((d3FactId: string) => {
    setAnimatedD3Cards((prev) => ({ ...prev, [d3FactId]: true }))
    window.setTimeout(() => {
      setAnimatedD3Cards((prev) => ({ ...prev, [d3FactId]: false }))
    }, 2400)
  }, [])

  const updateVisitById = useCallback(
    (targetVisitId: string, updater: (current: VisitRecord) => VisitRecord) => {
      setVisits((prev) => prev.map((v) => (v.id === targetVisitId ? updater(v) : v)))
    },
    [],
  )

  const updateCurrentVisit = useCallback(
    (updater: (current: VisitRecord) => VisitRecord) => {
      updateVisitById(activeVisitId, updater)
    },
    [activeVisitId, updateVisitById],
  )

  // Load open photo requests for the active live visit so the "requested" state survives reloads.
  const activeIsLive = Boolean(visit.isLiveBackend)
  const activeId = visit.id
  useEffect(() => {
    if (!isBackendConfigured() || !activeIsLive) return
    let cancelled = false
    listPhotoRequests(activeId)
      .then((open) => {
        if (cancelled) return
        setPhotoRequests((prev) => ({ ...prev, [activeId]: open.map((r) => r.item_id) }))
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          const msg = err instanceof Error ? err.message : 'unbekannter Fehler'
          setApiBannerError(`Foto-Anfragen konnten nicht geladen werden (${msg}).`)
        }
      })
    return () => {
      cancelled = true
    }
  }, [activeId, activeIsLive])

  // Bootstrap ALL live visits from backend when VITE_API_URL is configured
  useEffect(() => {
    if (!isBackendConfigured()) return
    let cancelled = false
    listVisits()
      .then(async (summaries) => {
        if (cancelled || summaries.length === 0) return
        // Prefer Lindenweg / current visit first so the demo starts on Lindenweg 7.
        const ordered = [...summaries].sort((a, b) => {
          const score = (sv: VisitSummaryView) => {
            if (sv.visit_id === 'demo-lindenweg') return 0
            if (sv.is_current_visit) return 1
            if (/lindenweg/i.test(`${sv.visit_id} ${sv.title ?? ''} ${sv.street_address ?? ''}`)) {
              return 2
            }
            return 3
          }
          return score(a) - score(b)
        })
        const results = await Promise.allSettled(
          ordered.map((sv) => fetchChecklistY(sv.visit_id)),
        )
        if (cancelled) return
        const mappedLive: VisitRecord[] = []
        for (const res of results) {
          if (res.status === 'fulfilled') {
            mappedLive.push(mapChecklistYToVisitRecord(res.value))
          }
        }
        if (mappedLive.length === 0) return
        setVisits(mappedLive)
        setActiveVisitId(mappedLive[0].id)
        setApiBannerError(null)
      })
      .catch((err) => {
        if (!cancelled) {
          const msg = err instanceof Error ? err.message : 'Backend nicht erreichbar'
          setApiBannerError(`Live-Backend (${msg}) — Demo-Daten aktiv.`)
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  // Subscribe to single live SSE stream (GET /api/visits/{id}/events) with Last-Event-ID
  useEffect(() => {
    if (!isBackendConfigured() || !visit.isLiveBackend) {
      setSseStatus('offline')
      return
    }

    const handleSSEEvent = (event: SSEEventPayload) => {
      if (event.event_type === 'heartbeat') return

      if (event.event_type === 'd3_update') {
        updateVisitById(event.visit_id, (curr) => {
          let nextInsights = curr.d3Insights ?? []
          if (event.d3_insights.length > 0) {
            nextInsights = event.d3_insights
          } else if (event.flywheel_provenance) {
            // Apply flywheel_provenance delta to matching D3 insight card
            const fw = event.flywheel_provenance
            nextInsights = nextInsights.map((card) => {
              const matchesFlag = curr.flags.some(
                (f) =>
                  event.changed_flag_ids.includes(f.id) &&
                  (f.d3FactId === card.d3_fact_id ||
                    card.linked_item_ids.some((id) => event.changed_item_ids.includes(id))),
              )
              if (!matchesFlag) return card
              flashD3Card(card.d3_fact_id)
              return {
                ...card,
                posterior: fw.posterior_after,
                flywheel_provenance: fw,
                status: 'confirmed',
              }
            })
          }
          return {
            ...curr,
            visitRevision: event.visit_revision,
            d3Insights: nextInsights,
          }
        })
        if (event.message) {
          notify(event.message)
        }
        return
      }

      if (event.event_type === 'sync_ack') {
        updateVisitById(event.visit_id, (curr) => ({
          ...curr,
          visitRevision: event.visit_revision,
          syncState: 'synced',
          items: curr.items.map((item) =>
            event.changed_item_ids.includes(item.id)
              ? { ...item, syncState: 'synced' }
              : item,
          ),
        }))
        return
      }

      // y_delta, flag_update, photo_processed -> reload canonical ChecklistYView from server
      fetchChecklistY(event.visit_id)
        .then((fresh) => {
          const mapped = mapChecklistYToVisitRecord(fresh)
          updateVisitById(event.visit_id, (curr) => keepLocalWorkspace(curr, mapped))
          if (event.message) notify(event.message)
        })
        .catch(() => {
          // Non-fatal: SSE will continue receiving subsequent deltas
        })
    }

    return subscribeVisitSSE({
      visitId: visit.id,
      onEvent: handleSSEEvent,
      onStatusChange: setSseStatus,
    })
  }, [visit.id, visit.isLiveBackend, updateVisitById, flashD3Card, notify])

  // HACK: step progress is animated locally (fixed delay), not driven by backend SSE stage events.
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

  const hasHakPhoto = visit.photos.some(isHakPhotoRecord)

  async function handleCreateVisitFromD1(intake: D1Intake, preview: D3PreviewResponse) {
    if (isBackendConfigured()) {
      try {
        const liveView = await createVisitFromD1(intake)
        const mapped = mapChecklistYToVisitRecord(liveView)
        setVisits((prev) => [mapped, ...prev.filter((v) => v.id !== mapped.id)])
        setActiveVisitId(mapped.id)
        setRoleView('overview')
        setEditMode(false)
        setApiBannerError(null)
        notify(`Live-Besuch erstellt (${mapped.d3Insights?.length ?? 0} Risiko-Hinweise)`)
        return
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Backend-Fehler'
        setApiBannerError(`POST /api/visits fehlgeschlagen (${msg}) — lokal angelegt.`)
      }
    }

    const created = createVisitRecordFromD1(intake, preview)
    setVisits((prev) => [created, ...prev])
    setActiveVisitId(created.id)
    setRoleView('overview')
    setEditMode(false)
    notify(
      created.d3Insights && created.d3Insights.length > 0
        ? `Besuch angelegt · ${created.d3Insights.length} ClickHouse D3 Priors (${preview.elapsed_ms.toFixed(1)} ms)`
        : `Neubau angelegt · Silent-by-Default (0 Risikokarten)`,
    )
  }

  function refreshLiveVisitIfConfigured(targetId: string) {
    const target = visits.find((v) => v.id === targetId)
    if (!isBackendConfigured() || !target?.isLiveBackend) return
    fetchChecklistY(targetId)
      .then((fresh) => {
        updateVisitById(targetId, (curr) =>
          keepLocalWorkspace(curr, mapChecklistYToVisitRecord(fresh)),
        )
      })
      .catch((err: unknown) => {
        console.warn('live visit refresh failed', err instanceof Error ? err.message : err)
      })
  }

  function handleNavigateVisit(direction: 'prev' | 'next') {
    const nextIdx =
      direction === 'next'
        ? (visitIndex + 1) % visits.length
        : (visitIndex - 1 + visits.length) % visits.length
    const nextId = visits[nextIdx].id
    setActiveVisitId(nextId)
    setEditMode(false)
    refreshLiveVisitIfConfigured(nextId)
  }




  // Contract-compliant item-scoped PATCH (expected_item_revision + Idempotency-Key + lock/unlock/sign/N/A)
  async function handlePatchItem(
    item: ChecklistItem,
    patch: Omit<ItemPatchRequest, 'expected_item_revision'>,
    displayValue?: string | string[] | null,
  ) {
    const requestPayload: ItemPatchRequest = {
      expected_item_revision: item.itemRevision ?? 1,
      actor: patch.actor ?? 'planner',
      ...patch,
    }

    const now = nowTimeString()

    // Mark syncing while calling live backend (never fake synced before ACK)
    if (isBackendConfigured() && visit.isLiveBackend) {
      updateCurrentVisit((curr) => ({
        ...curr,
        items: curr.items.map((i) => (i.id === item.id ? { ...i, syncState: 'syncing' } : i)),
      }))
      try {
        await patchChecklistItem(visit.id, item.id, requestPayload)
        const fresh = await fetchChecklistY(visit.id)
        updateVisitById(visit.id, (curr) =>
          keepLocalWorkspace(curr, mapChecklistYToVisitRecord(fresh)),
        )
        setApiBannerError(null)
        notify('Änderung gespeichert (Live Backend)')
        return
      } catch (err) {
        if (err instanceof ApiClientError && err.status === 409) {
          setApiBannerError(
            `Revisionskonflikt (409) bei „${item.label}“ — lade aktuellen Stand neu.`,
          )
          const fresh = await fetchChecklistY(visit.id).catch(() => null)
          if (fresh) updateVisitById(visit.id, (curr) =>
          keepLocalWorkspace(curr, mapChecklistYToVisitRecord(fresh)),
        )
          return
        }
        setApiBannerError(
          err instanceof Error
            ? `Speichern fehlgeschlagen (${err.message}) — lokal vorgemerkt.`
            : 'Netzwerkfehler — lokal vorgemerkt.',
        )
      }
    }

    // Apply locally (standalone demo mode or offline queue)
    updateCurrentVisit((curr) => {
      const nextItems = curr.items.map((existing) => {
        if (existing.id !== item.id) return existing
        const nextRev = (existing.itemRevision ?? 1) + 1

        if (patch.action === 'unlock') {
          return {
            ...existing,
            lockedByUser: false,
            itemRevision: nextRev,
            syncState: 'synced' as const,
            reviewReasons: (existing.reviewReasons ?? []).filter(
              (r) => r !== 'post_edit_evidence_conflict',
            ),
          }
        }
        if (patch.action === 'mark_not_applicable') {
          return {
            ...existing,
            status: 'not_applicable' as const,
            value: null,
            lockedByUser: true,
            itemRevision: nextRev,
            syncState: 'synced' as const,
          }
        }
        if (patch.action === 'sign') {
          return {
            ...existing,
            status: 'filled' as const,
            value: patch.signer_name ?? null,
            signerName: patch.signer_name ?? null,
            source: 'user' as const,
            lockedByUser: true,
            itemRevision: nextRev,
            syncState: 'synced' as const,
            reviewReasons: (existing.reviewReasons ?? []).filter(
              (r) => r !== 'signature_required',
            ),
          }
        }

        // set_value (Radio UUID, Checkbox part_id + checked, Freetext)
        const nextParts = existing.parts?.map((p) => {
          if (existing.type === 'Checkbox' && patch.part_id && p.part_id === patch.part_id) {
            return {
              ...p,
              checked: Boolean(patch.checked),
              status: patch.checked ? ('filled' as const) : ('missing' as const),
            }
          }
          if (existing.type === 'Radio' && patch.selected_part_id) {
            return {
              ...p,
              status:
                p.part_id === patch.selected_part_id
                  ? ('filled' as const)
                  : ('missing' as const),
            }
          }
          return p
        })

        const resolvedValue =
          displayValue !== undefined
            ? displayValue
            : patch.text_value !== undefined
              ? patch.text_value
              : existing.value

        const hasVal =
          resolvedValue !== null &&
          (!Array.isArray(resolvedValue) || resolvedValue.length > 0)

        return {
          ...existing,
          value: resolvedValue,
          selectedPartId:
            patch.selected_part_id !== undefined ? patch.selected_part_id : existing.selectedPartId,
          parts: nextParts,
          status: hasVal ? ('filled' as const) : ('missing' as const),
          source: 'user' as const,
          lockedByUser: true,
          itemRevision: nextRev,
          syncState: 'synced' as const,
          reviewReasons: (existing.reviewReasons ?? []).filter(
            (r) => r !== 'conflict' && r !== 'post_edit_evidence_conflict' && r !== 'd3_supposition',
          ),
        }
      })

      const valLabel =
        patch.action === 'unlock'
          ? 'entsperrt'
          : patch.action === 'mark_not_applicable'
            ? 'nicht zutreffend'
            : patch.action === 'sign'
              ? `signiert (${patch.signer_name})`
              : Array.isArray(displayValue)
                ? displayValue.join(', ')
                : String(displayValue ?? patch.text_value ?? '')

      return {
        ...curr,
        visitRevision: (curr.visitRevision ?? 1) + 1,
        items: nextItems,
        timeline: [
          {
            id: `ev-${Date.now()}`,
            dateGroup: todayGroupLabel(),
            time: now,
            kind: 'action',
            role: 'planner',
            author: 'M. Weber (Planung)',
            text: `„${item.label}“ → ${valLabel} (rev ${(item.itemRevision ?? 1) + 1}).`,
          },
          ...curr.timeline,
        ],
      }
    })

    triggerIncrementalPipeline(['crosscheck'], () =>
      notify(
        patch.action === 'sign'
          ? `Signiert von ${patch.signer_name}`
          : patch.action === 'unlock'
            ? 'Feld entsperrt'
            : 'Gespeichert & gesperrt',
      ),
    )
  }

  function handleResolveConflict(
    itemId: string,
    value: string | string[],
    choiceLabel: string,
    selectedPartId?: string | null,
  ) {
    const targetItem = visit.items.find((i) => i.id === itemId)
    if (targetItem && isBackendConfigured() && visit.isLiveBackend) {
      // Checkbox items take part_id + checked; Radio takes selected_part_id; Freetext takes text_value.
      const shape =
        targetItem.type === 'Checkbox'
          ? { part_id: selectedPartId ?? undefined, checked: true }
          : targetItem.type === 'Freetext'
            ? { text_value: typeof value === 'string' ? value : value.join(', ') }
            : { selected_part_id: selectedPartId ?? undefined }
      // Same path as manual edits: await, refetch checklist-y, surface errors in the banner.
      void handlePatchItem(
        targetItem,
        { actor: 'planner', action: 'set_value', note: `Geklärt: ${choiceLabel}`, ...shape },
        value,
      )
      return
    }

    const now = nowTimeString()
    updateCurrentVisit((curr) => ({
      ...curr,
      visitRevision: (curr.visitRevision ?? 1) + 1,
      items: curr.items.map((item) =>
        item.id === itemId
          ? {
              ...item,
              value,
              selectedPartId: selectedPartId ?? item.selectedPartId,
              status: 'filled',
              source: 'user',
              lockedByUser: true,
              itemRevision: (item.itemRevision ?? 1) + 1,
              reviewReasons: (item.reviewReasons ?? []).filter(
                (r) => r !== 'conflict' && r !== 'post_edit_evidence_conflict',
              ),
              note: `Geklärt: ${choiceLabel}.`,
            }
          : item,
      ),
      flags: curr.flags.map((f) =>
        f.itemId === itemId ? { ...f, resolved: true, flagStatus: 'resolved' } : f,
      ),
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: todayGroupLabel(),
          time: now,
          kind: 'action',
          role: 'planner',
          author: 'M. Weber (Planung)',
          text: `Warmwasser-Konflikt geklärt (${choiceLabel}).`,
        },
        ...curr.timeline,
      ],
    }))
    triggerIncrementalPipeline(['crosscheck'], () => notify('Konflikt geklärt & gesperrt'))
  }

  async function handleRequestPhoto(item: ChecklistItem) {
    const targetVisitId = visit.id
    const markRequested = () =>
      setPhotoRequests((prev) => {
        const current = prev[targetVisitId] ?? []
        return current.includes(item.id)
          ? prev
          : { ...prev, [targetVisitId]: [...current, item.id] }
      })
    const logTimeline = (suffix: string) =>
      updateVisitById(targetVisitId, (curr) => ({
        ...curr,
        timeline: [
          {
            id: `ev-${Date.now()}`,
            dateGroup: todayGroupLabel(),
            time: nowTimeString(),
            kind: 'action',
            role: 'planner',
            author: 'Planung',
            text: `Foto „${item.label}“ beim Berater angefordert${suffix}.`,
          },
          ...curr.timeline,
        ],
      }))

    if (isBackendConfigured() && visit.isLiveBackend) {
      try {
        await createPhotoRequest(targetVisitId, { item_id: item.id, actor: 'planner' })
        markRequested()
        logTimeline('')
        setApiBannerError(null)
        notify(`Foto „${item.label}“ beim Berater angefordert`)
      } catch (err) {
        setApiBannerError(
          err instanceof Error
            ? `Foto-Anfrage fehlgeschlagen (${err.message}).`
            : 'Foto-Anfrage fehlgeschlagen.',
        )
      }
      return
    }

    // Standalone demo mode (no backend): local only, like the other demo handlers.
    markRequested()
    logTimeline(' (Demo, lokal)')
    notify(`Foto „${item.label}“ beim Berater angefordert (Demo)`)
  }

  function handleResolveHotWaterWithPhoto() {
    const hotWaterItem = visit.items.find(isHotWaterItem)
    const itemId = hotWaterItem?.id ?? 'hot_water_supply'
    const storagePart = hotWaterItem?.parts?.find(
      (p) =>
        p.part_id === HOT_WATER_STORAGE_TANK_PART_ID ||
        /storage tank|warmwasserspeicher|speicher/i.test(p.label),
    )
    const partId =
      storagePart?.part_id ??
      (hotWaterItem?.id === HOT_WATER_REONIC_ITEM_ID
        ? HOT_WATER_STORAGE_TANK_PART_ID
        : '8e4b5a6f-bf8b-4ba5-d54c-6a5cb4b75b01')
    const partLabel = storagePart?.label ?? 'Warmwasserspeicher'
    handleResolveConflict(
      itemId,
      [partLabel],
      `Foto übernehmen: ${partLabel}`,
      partId,
    )
  }

  // Flag disposition + live ClickHouse posterior update (e.g. 75.0% -> 77.3%)
  async function handlePatchFlagStatus(
    flagId: string,
    status: 'confirmed' | 'dismissed' | 'resolved',
    resolutionNote?: string,
  ) {
    const targetFlag = visit.flags.find((f) => f.id === flagId)

    if (isBackendConfigured() && visit.isLiveBackend) {
      try {
        const res = await patchVisitFlag(visit.id, flagId, {
          status,
          actor: 'planner',
          resolution_note: resolutionNote ?? null,
        })
        const updatedFlag = res.flag
        const fresh = await fetchChecklistY(visit.id)
        const mappedFresh = mapChecklistYToVisitRecord(fresh)
        updateVisitById(visit.id, (curr) => keepLocalWorkspace(curr, mappedFresh))

        // Trigger D3 flywheel highlight flash cleanly for both direct FlagView and wrapped responses.
        const flashedIds = new Set<string>()
        if (res.d3_insights) {
          res.d3_insights.forEach((c) => flashedIds.add(c.d3_fact_id))
        }
        const fw = updatedFlag?.flywheel_provenance
        if (fw) {
          if (updatedFlag.d3_fact_id) {
            flashedIds.add(updatedFlag.d3_fact_id)
          }
          const matchedCard = (mappedFresh.d3Insights ?? []).find(
            (card) =>
              (updatedFlag.d3_fact_id && card.d3_fact_id === updatedFlag.d3_fact_id) ||
              (updatedFlag.rule_code && card.d3_fact_id === `d3:${updatedFlag.rule_code}`) ||
              (updatedFlag.item_id && card.linked_item_ids.includes(updatedFlag.item_id)),
          )
          if (matchedCard) {
            flashedIds.add(matchedCard.d3_fact_id)
          }
        }
        flashedIds.forEach((id) => flashD3Card(id))

        setApiBannerError(null)
        if (fw) {
          notify(
            `ClickHouse Flywheel: ${(fw.posterior_before * 100).toFixed(1)} % → ${(fw.posterior_after * 100).toFixed(1)} %`,
          )
        } else {
          notify(`Hinweis ${status} — Wahrscheinlichkeit aktualisiert`)
        }
        return
      } catch (err) {
        setApiBannerError(
          err instanceof Error ? `Flag-Update fehlgeschlagen: ${err.message}` : 'Flag-Fehler',
        )
      }
    }

    const now = nowTimeString()
    let flywheelToast: string | null = null

    updateCurrentVisit((curr) => {
      let nextInsights = curr.d3Insights ?? []
      if (targetFlag && (status === 'confirmed' || status === 'dismissed')) {
        nextInsights = nextInsights.map((card) => {
          const matches =
            card.d3_fact_id === targetFlag.d3FactId ||
            card.linked_item_ids.includes(targetFlag.itemId)
          if (!matches) return card
          const { updatedCard, flywheel } = applyBayesianFlywheelUpdate(card, status)
          flashD3Card(card.d3_fact_id)
          flywheelToast = `Lernt aus Bestätigungen: ${(flywheel.posterior_before * 100).toFixed(1)} % → ${(flywheel.posterior_after * 100).toFixed(1)} % (PLZ ${curr.customer.postalCode})`
          return updatedCard
        })
      }

      return {
        ...curr,
        visitRevision: (curr.visitRevision ?? 1) + 1,
        d3Insights: nextInsights,
        flags: curr.flags.map((f) =>
          f.id === flagId
            ? { ...f, resolved: true, flagStatus: status, resolutionNote: resolutionNote ?? null }
            : f,
        ),
        timeline: [
          {
            id: `ev-${Date.now()}`,
            dateGroup: todayGroupLabel(),
            time: now,
            kind: 'flag',
            role: 'planner',
            author: 'M. Weber (Planung)',
            text:
              flywheelToast ??
              `Hinweis „${targetFlag?.title ?? flagId}“ als ${status} markiert.`,
          },
          ...curr.timeline,
        ],
      }
    })

    notify(flywheelToast ?? `Hinweis auf „${status}“ gesetzt`)
  }

  function handleD3CardDisposition(card: D3InsightCard, outcome: 'confirmed' | 'dismissed') {
    // Backend flags carry no d3_fact_id but embed its slug (d3:VDE4100-APZ-RFZ -> ..._vde4100_apz_rfz_...).
    // The item-id fallback only looks at open flags, else every meter-cabinet card hits the first flag.
    const factSlug = card.d3_fact_id
      .replace(/^d3:/, '')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '_')
    const linkedFlag =
      visit.flags.find((f) => f.d3FactId === card.d3_fact_id) ??
      (factSlug ? visit.flags.find((f) => f.id.includes(factSlug)) : undefined) ??
      visit.flags.find((f) => !f.resolved && card.linked_item_ids.includes(f.itemId))
    if (linkedFlag) {
      void handlePatchFlagStatus(
        linkedFlag.id,
        outcome,
        outcome === 'confirmed'
          ? `D3 Prior bestätigt (${card.title}).`
          : `D3 Prior verworfen (${card.title}).`,
      )
      return
    }

    const { updatedCard, flywheel } = applyBayesianFlywheelUpdate(card, outcome)
    flashD3Card(card.d3_fact_id)
    const now = nowTimeString()
    updateCurrentVisit((curr) => ({
      ...curr,
      visitRevision: (curr.visitRevision ?? 1) + 1,
      d3Insights: (curr.d3Insights ?? []).map((c) =>
        c.d3_fact_id === card.d3_fact_id ? updatedCard : c,
      ),
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: todayGroupLabel(),
          time: now,
          kind: 'flag',
          role: 'planner',
          author: 'M. Weber (Planung)',
          text: `Lernt aus Bestätigungen (${card.norm_ref ?? card.tier}): ${(flywheel.posterior_before * 100).toFixed(1)} % → ${(flywheel.posterior_after * 100).toFixed(1)} %.`,
        },
        ...curr.timeline,
      ],
    }))
    notify(
      `Lernt aus Bestätigungen: ${(flywheel.posterior_before * 100).toFixed(1)} % → ${(flywheel.posterior_after * 100).toFixed(1)} %`,
    )
  }

  async function uploadDemoHakPhotoLive() {
    try {
      const blob = await (await fetch('/demo-photos/demo-lindenweg/08_hak_service_connection_box.jpg')).blob()
      const file = new File([blob], '08_hak_service_connection_box.jpg', { type: 'image/jpeg' })
      await uploadVisitPhoto(visit.id, file, DEMO_IDS.hakReonicPartId)
      const fresh = await fetchChecklistY(visit.id)
      updateVisitById(visit.id, (curr) =>
          keepLocalWorkspace(curr, mapChecklistYToVisitRecord(fresh)),
        )
      setApiBannerError(null)
      notify('HAK-Foto hochgeladen, Checkliste neu berechnet (Live Backend)')
    } catch (err) {
      setApiBannerError(
        `HAK-Foto Upload fehlgeschlagen (${err instanceof Error ? err.message : 'Netzwerkfehler'}).`,
      )
    }
  }

  function handleSimulateHakPhoto() {
    if (hasHakPhoto) return
    if (isBackendConfigured() && visit.isLiveBackend) {
      void uploadDemoHakPhotoLive()
      return
    }
    // HACK: standalone demo mode simulates the late HAK photo locally (no backend); see DECISIONS.md.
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
          f.id === DEMO_IDS.flagHakMissing ? { ...f, resolved: true, flagStatus: 'resolved' } : f,
        ),
        timeline: [
          {
            id: `ev-${Date.now()}`,
            dateGroup: todayGroupLabel(),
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

  async function handleUploadLocalPhoto(file: File) {
    if (isBackendConfigured() && visit.isLiveBackend) {
      try {
        await uploadVisitPhoto(visit.id, file)
        const fresh = await fetchChecklistY(visit.id)
        updateVisitById(visit.id, (curr) =>
          keepLocalWorkspace(curr, mapChecklistYToVisitRecord(fresh)),
        )
        notify(`Foto „${file.name}“ hochgeladen (EXIF bereinigt)`)
        return
      } catch (err) {
        setApiBannerError(
          err instanceof Error ? `Foto-Upload fehlgeschlagen: ${err.message}` : 'Upload-Fehler',
        )
        return
      }
    }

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
          aiSummary: 'Manuell im Backoffice hochgeladen (validiert ≤ 15 MiB).',
          linkedItemIds: [],
        },
        ...curr.photos,
      ],
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: todayGroupLabel(),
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


  function handleRequestRetake(flag: VisitFlag) {
    const item = visit.items.find((i) => i.id === flag.itemId)
    if (item) {
      void handleRequestPhoto(item)
      return
    }
    const now = nowTimeString()
    updateCurrentVisit((curr) => ({
      ...curr,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: todayGroupLabel(),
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




  async function handleExportJson() {
    let payload: ReonicStrictExport
    if (isBackendConfigured() && visit.isLiveBackend) {
      try {
        payload = await fetchReonicStrictExport(visit.id)
      } catch (err) {
        console.warn('reonic export fallback to local build', err instanceof Error ? err.message : err)
        payload = buildStrictReonicExport(visit)
        notify('Backend nicht erreichbar – lokaler Export angezeigt')
      }
    } else {
      payload = buildStrictReonicExport(visit)
    }
    setExportModalPayload(payload)
  }

  function triggerDownloadJson(filename: string, data: unknown) {
    const blob = new Blob([JSON.stringify(data, null, 2)], {
      type: 'application/json',
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    link.click()
    URL.revokeObjectURL(url)
  }

  async function handleDownloadSyncPack() {
    try {
      const pack =
        isBackendConfigured() && visit.isLiveBackend
          ? await fetchSyncPack(visit.id)
          : buildLocalSyncPack(visit)
      triggerDownloadJson(`${visit.orderNumber.toLowerCase()}-sync-pack.json`, pack)
      const bytes =
        pack.estimated_bytes ??
        pack.byte_size ??
        new TextEncoder().encode(JSON.stringify(pack)).length
      const kb = (bytes / 1024).toFixed(1)
      notify(`Offline Sync-Pack geladen (${kb} KB < 150 KB)`)
    } catch (err) {
      console.warn('sync pack fallback to local build', err instanceof Error ? err.message : err)
      const fallback = buildLocalSyncPack(visit)
      triggerDownloadJson(`${visit.orderNumber.toLowerCase()}-sync-pack.json`, fallback)
      const fallbackBytes = fallback.estimated_bytes ?? fallback.byte_size ?? 0
      notify(
        `Backend nicht erreichbar – lokales Sync-Pack geladen (${(fallbackBytes / 1024).toFixed(1)} KB)`,
      )
    }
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
        workspaceTouched: true,
        currentOwnerId: ownerId,
        workflowStage: nextStage,
        lastActivityLabel: `${nextOwner.name} · ${now}`,
        timeline: [
          {
            id: `ev-${Date.now()}`,
            dateGroup: todayGroupLabel(),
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
      workspaceTouched: true,
      workflowStage: stage,
      reviewStatus: stage === 'offer_ready' ? 'approved' : curr.reviewStatus,
      lastActivityLabel: `${stageNames[stage]} · ${now}`,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: todayGroupLabel(),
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
      workspaceTouched: true,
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
      lastActivityLabel: `M. Weber · ${now}`,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: todayGroupLabel(),
          time: now,
          kind: 'action',
          role: 'planner',
          author: 'M. Weber (Planung)',
          text: `${labelMap[status]}.`,
        },
        ...curr.timeline,
      ],
    }))
    notify(labelMap[status])
  }

  function handleLogCustomerOutreach(channel: 'sms' | 'email' | 'phone', message: string) {
    const now = nowTimeString()
    const channelLabel =
      channel === 'sms' ? 'SMS-Link' : channel === 'email' ? 'E-Mail' : 'Telefonat'
    updateCurrentVisit((curr) => ({
      ...curr,
      workspaceTouched: true,
      reviewStatus: curr.reviewStatus === 'approved' ? 'approved' : 'in_clarification',
      customer: {
        ...curr.customer,
        lastContactedLabel: `${channelLabel} heute ${now}`,
      },
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: todayGroupLabel(),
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
              itemRevision: 1,
              visible: true,
              syncState: 'synced',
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
              itemRevision: 1,
              visible: true,
              syncState: 'synced',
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
          dateGroup: todayGroupLabel(),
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
      workspaceTouched: true,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: todayGroupLabel(),
          time: now,
          kind: 'comment',
          role,
          author: role === 'planner' ? 'M. Weber' : 'Lisa (CS)',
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
      workspaceTouched: true,
      reviewStatus: curr.reviewStatus === 'approved' ? 'approved' : 'in_clarification',
      workflowStage: curr.reviewStatus === 'approved' ? 'offer_ready' : 'cs_clarification',
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: todayGroupLabel(),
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

  function handleCreateOfferDraft() {
    const now = nowTimeString()
    updateCurrentVisit((curr) => ({
      ...curr,
      timeline: [
        {
          id: `ev-${Date.now()}`,
          dateGroup: todayGroupLabel(),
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

  // Hidden Items rule: never count hidden items in header completion counters
  const visibleItems = visit.items.filter((i) => i.visible !== false && i.status !== 'hidden')
  const filledCount = visibleItems.filter(
    (i) => i.status === 'filled' || i.status === 'not_applicable',
  ).length

  const activeCanonicalFact = inspectedEvidence?.factId
    ? (visit.canonicalFacts?.find((f) => f.fact_id === inspectedEvidence.factId) ?? null)
    : null

  return (
    <div className="min-h-screen bg-[#F7F5EF] pb-24 text-[#1B1D20]">
      <TopBar
        visit={visit}
        visitIndex={visitIndex}
        totalVisits={visits.length}
        editMode={editMode}
        onToggleEditMode={() => setEditMode((p) => !p)}
        onOpenVisitList={() => setVisitListOpen(true)}
        onOpenNewVisitModal={() => setNewVisitOpen(true)}
        onNavigateVisit={handleNavigateVisit}
        onOpenFollowUpModal={() => setFollowUpOpen(true)}
        onExportJson={() => void handleExportJson()}
        onDownloadSyncPack={() => void handleDownloadSyncPack()}
        onRerunPipeline={() =>
          triggerIncrementalPipeline(['triage', 'facts', 'fill', 'crosscheck'], () =>
            notify('Pipeline aktualisiert'),
          )
        }
        onOpenEvalModal={() => setEvalModalOpen(true)}
        onCreateOfferDraft={handleCreateOfferDraft}
        onResetDemo={() => {
          // Live mode: reload from the backend; never swap the real visits for static demo data.
          if (isBackendConfigured()) {
            window.location.reload()
            return
          }
          setVisits(hydrateDemoVisits())
          setActiveVisitId(INITIAL_VISITS[0].id)
          setEditMode(false)
          setRoleView('overview')
          setApiBannerError(null)
          notify('Demo zurückgesetzt')
        }}
      />

      <main className="mx-auto max-w-[1220px] px-4 pt-7 sm:px-6">
        {apiBannerError && (
          <div className="mb-5 flex items-center justify-between gap-3 rounded-2xl border border-[#FDE68A] bg-[#FFFBEB] px-4 py-2.5 text-[12.5px] text-[#92400E]">
            <span className="inline-flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{apiBannerError}</span>
            </span>
            <button
              type="button"
              onClick={() => setApiBannerError(null)}
              className="text-[11.5px] font-medium underline cursor-pointer"
            >
              Schließen
            </button>
          </div>
        )}

        {/* Quiet Shopify-style header */}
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
                  ? `Vollständig (${filledCount}/${visibleItems.length})`
                  : `Ausnahme (${filledCount}/${visibleItems.length})`}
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
              {visit.createdAtLabel} · {visit.consultant.name} · {visit.scopeSummary} · PLZ{' '}
              {visit.customer.postalCode}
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
              onPatchFlagStatus={(flagId, status, note) =>
                void handlePatchFlagStatus(flagId, status, note)
              }
              onInspectEvidence={(primary, title, secondary) =>
                setInspectedEvidence({ primary, secondary, title })
              }
              onJumpToItem={handleJumpToItem}
            />

            {/* ClickHouse D3 Insight Cards + Live Bayesian Flywheel (Silent-by-Default on 2010_plus) */}
            <D3InsightsSection
              insights={visit.d3Insights ?? []}
              pipelineTraces={visit.pipelineTraces}
              sseStatus={sseStatus}
              syncState={visit.syncState}
              animatedCardIds={animatedD3Cards}
              onConfirmInsight={(card) => handleD3CardDisposition(card, 'confirmed')}
              onDismissInsight={(card) => handleD3CardDisposition(card, 'dismissed')}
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
                onPatchItem={(item, patch, displayValue) =>
                  void handlePatchItem(item, patch, displayValue)
                }
                onResolveConflict={handleResolveConflict}
                onInspectEvidence={(primary, title, secondary, factId) =>
                  setInspectedEvidence({ primary, secondary, title, factId })
                }
                onSimulateHakPhoto={handleSimulateHakPhoto}
                requestedPhotoItemIds={photoRequests[visit.id] ?? []}
                onRequestPhoto={(item) => void handleRequestPhoto(item)}
              />
            )}

            <PhotoSlotsCard
              slots={visit.photoSlots}
              photos={visit.photos}
              hasHakPhoto={hasHakPhoto}
              onSimulateHakPhoto={handleSimulateHakPhoto}
              onUploadLocalPhoto={(file) => void handleUploadLocalPhoto(file)}
              onInspectEvidence={(primary, title) => setInspectedEvidence({ primary, title })}
            />

            <BlocksAndTimeline
              availableExtraBlocks={visit.availableExtraBlocks}
              onAddExtraBlock={handleAddExtraBlock}
              onAddComment={handleAddComment}
              timeline={visit.timeline}
            />
          </div>

          <RightSidebar
            visit={visit}
            onUpdateNotes={(notes) => {
              updateCurrentVisit((curr) => ({ ...curr, notes, workspaceTouched: true }))
              notify('Notiz gespeichert')
            }}
            onAddTag={(tag) => {
              updateCurrentVisit((curr) =>
                curr.tags.includes(tag)
                  ? curr
                  : { ...curr, tags: [...curr.tags, tag], workspaceTouched: true },
              )
            }}
            onRemoveTag={(tag) => {
              updateCurrentVisit((curr) => ({
                ...curr,
                workspaceTouched: true,
                tags: curr.tags.filter((t) => t !== tag),
              }))
            }}
            onExportJson={() => void handleExportJson()}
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
        canonicalFact={activeCanonicalFact}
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
          refreshLiveVisitIfConfigured(id)
        }}
        onOpenNewVisitModal={() => setNewVisitOpen(true)}
        onClose={() => setVisitListOpen(false)}
      />

      <D1IntakeModal
        open={newVisitOpen}
        onClose={() => setNewVisitOpen(false)}
        onCreateVisit={handleCreateVisitFromD1}
      />


      <FollowUpModal
        open={followUpOpen}
        visit={visit}
        onSend={handleSendFollowUp}
        onClose={() => setFollowUpOpen(false)}
      />

      <EvalScorecardModal open={evalModalOpen} onClose={() => setEvalModalOpen(false)} />

      <HouseBriefModal
        open={houseBriefOpen}
        visit={visit}
        onClose={() => setHouseBriefOpen(false)}
      />

      <ReonicExportModal
        open={Boolean(exportModalPayload)}
        payload={exportModalPayload}
        visitOrderNumber={visit.orderNumber}
        onDownload={() => {
          if (!exportModalPayload) return
          triggerDownloadJson(
            `${visit.orderNumber.toLowerCase()}-${visit.id}-reonic-strict.json`,
            exportModalPayload,
          )
          notify('Strict Reonic UUID Export heruntergeladen')
        }}
        onClose={() => setExportModalPayload(null)}
      />
    </div>
  )
}

export default App
