import type {
  BuildingType,
  ChecklistParentType,
  D1Intake,
  D3InsightCard,
  D3PreviewResponse,
  EraBucket,
  EvalDashboardResponse,
  FlywheelProvenance,
  PipelineStageTrace,
  ProjectScope,
  ReonicExportAnswer,
  ReonicStrictExport,
  SyncPackResponse,
} from '@/types/reonic-contracts'
import type { ChecklistItem, VisitRecord } from '@/types/visit'

// Valid RFC4122 UUID v4 format check for strict Reonic Checklist X export.
const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

// Deterministic Reonic Checklist X UUID mapping for demo items so strict export
// contains verbatim Checklist X UUIDs only (zero internal/d3:* leakage).
export const DEMO_REONIC_ITEM_UUIDS: Record<
  string,
  {
    itemUuid: string
    partUuids?: Record<string, string>
  }
> = {
  roof_tile_type: {
    itemUuid: '4a9f0c2e-7b4d-4d61-9b18-2c1e70d31a01',
    partUuids: {
      'Frankfurter Pfanne': '4a9f0c2e-7b4d-4d61-9b18-2c1e70d31b01',
      Biberschwanz: '4a9f0c2e-7b4d-4d61-9b18-2c1e70d31b02',
      Flachziegel: '4a9f0c2e-7b4d-4d61-9b18-2c1e70d31b03',
      Hohlpfanne: '4a9f0c2e-7b4d-4d61-9b18-2c1e70d31b04',
      'Wellfaserzement / Sonstige': '4a9f0c2e-7b4d-4d61-9b18-2c1e70d31b05',
    },
  },
  garage_roof_asbestos: {
    itemUuid: '5b1e2d3c-8c5e-4e72-a219-3d2f81e42a02',
    partUuids: {
      Ja: '5b1e2d3c-8c5e-4e72-a219-3d2f81e42b01',
      'Nein — Schadstoffprüfung nötig': '5b1e2d3c-8c5e-4e72-a219-3d2f81e42b02',
      'Nicht im Projektumfang': '5b1e2d3c-8c5e-4e72-a219-3d2f81e42b03',
    },
  },
  meter_cabinet_upgrade: {
    // Matches the exact UUID in Matteo's handoff example (Section 4C)
    itemUuid: '9e18fc3f-02f8-4064-bc94-9179ee9393de',
    partUuids: {
      'Ja — Kompletttausch (VDE-AR-N 4100)': 'b174a574-ffc1-40ec-9b8d-82e9fa590dd1',
      'Teilertüchtigung (SLS/ÜSS)': 'b174a574-ffc1-40ec-9b8d-82e9fa590dd2',
      'Nein — entspricht Norm': 'b174a574-ffc1-40ec-9b8d-82e9fa590dd3',
    },
  },
  photo_house_connection_box: {
    itemUuid: '6c2f3e4d-9d6f-4f83-b32a-4e3a92f53a03',
    partUuids: {
      default: '6c2f3e4d-9d6f-4f83-b32a-4e3a92f53b01',
    },
  },
  main_fuse_rating: {
    itemUuid: '7d3a4f5e-ae7a-4a94-c43b-5f4ba3a64a04',
  },
  hot_water_supply: {
    itemUuid: '8e4b5a6f-bf8b-4ba5-d54c-6a5cb4b75a05',
    partUuids: {
      Warmwasserspeicher: '8e4b5a6f-bf8b-4ba5-d54c-6a5cb4b75b01',
      Durchlauferhitzer: '8e4b5a6f-bf8b-4ba5-d54c-6a5cb4b75b02',
      Frischwasserstation: '8e4b5a6f-bf8b-4ba5-d54c-6a5cb4b75b03',
    },
  },
  basement_access_quality: {
    itemUuid: 'af5c6b7a-ca9c-4cb6-e65d-7b6dc5c86a06',
    partUuids: {
      'Frei zugänglich': 'af5c6b7a-ca9c-4cb6-e65d-7b6dc5c86b01',
      'Eng / Sondertransport': 'af5c6b7a-ca9c-4cb6-e65d-7b6dc5c86b02',
      'Foto nachreichen': 'af5c6b7a-ca9c-4cb6-e65d-7b6dc5c86b03',
    },
  },
  customer_signature: {
    itemUuid: 'c06d7c8b-dbad-4dc7-f76e-8c7ed6d97a07',
  },
}

export function yearToEraBucket(year: number): EraBucket {
  if (year < 1919) return 'pre_1919'
  if (year <= 1948) return '1919_1948'
  if (year <= 1957) return '1949_1957'
  if (year <= 1968) return '1958_1968'
  if (year <= 1978) return '1969_1978'
  if (year <= 1983) return '1979_1983'
  if (year <= 1994) return '1984_1994'
  if (year <= 2001) return '1995_2001'
  if (year <= 2009) return '2002_2009'
  return '2010_plus'
}

export function eraBucketToApproxYear(era: EraBucket): number {
  const map: Record<EraBucket, number> = {
    pre_1919: 1910,
    '1919_1948': 1935,
    '1949_1957': 1954,
    '1958_1968': 1964,
    '1969_1978': 1974,
    '1979_1983': 1981,
    '1984_1994': 1989,
    '1995_2001': 1998,
    '2002_2009': 2005,
    '2010_plus': 2019,
  }
  return map[era]
}

export function resolveVnbByPlz(plz: string): { vnbName: string; mastrId: string; gitterId: string } {
  const prefix = plz.slice(0, 2)
  if (plz.startsWith('86')) {
    return {
      vnbName: 'LEW Verteilnetz GmbH (TAB Bayern)',
      mastrId: 'SNB935578300972',
      gitterId: `1kmN2824E4392_${plz}`,
    }
  }
  if (plz.startsWith('14')) {
    return {
      vnbName: 'E.DIS Netz GmbH (TAB Brandenburg)',
      mastrId: 'SNB948120411205',
      gitterId: `1kmN3251E4536_${plz}`,
    }
  }
  if (plz.startsWith('10') || plz.startsWith('12') || plz.startsWith('13')) {
    return {
      vnbName: 'Stromnetz Berlin GmbH (TAB Berlin)',
      mastrId: 'SNB911240552100',
      gitterId: `1kmN3270E4554_${plz}`,
    }
  }
  if (prefix === '80' || prefix === '81' || prefix === '82') {
    return {
      vnbName: 'SWM Infrastruktur GmbH & Co. KG',
      mastrId: 'SNB920441189021',
      gitterId: `1kmN2788E4438_${plz}`,
    }
  }
  return {
    vnbName: `Regionaler VNB (PLZ ${plz})`,
    mastrId: `SNB900${plz}001`,
    gitterId: `1kmN3100E4400_${plz}`,
  }
}

// HACK: Standalone offline ClickHouse D3 preview mirror for demo mode when VITE_API_URL is unset.
// Enforces Silent-by-Default (2010_plus -> []) and Zero False Prefills (never sets status="filled").
export function computeLocalD3Preview(intake: D1Intake): D3PreviewResponse {
  const era: EraBucket =
    intake.era_bucket ??
    (intake.construction_year ? yearToEraBucket(intake.construction_year) : '1958_1968')

  const vnb = resolveVnbByPlz(intake.postal_code)
  const hasPv = intake.project_scope.includes('pv')
  const hasHp = intake.project_scope.includes('heat_pump')
  const hasWallbox = intake.project_scope.includes('wallbox')

  // Silent-by-Default: modern houses (2010_plus) produce zero risk banners unless acoustic margin fails.
  const isModern = era === '2010_plus'
  const isPre1994 = [
    'pre_1919',
    '1919_1948',
    '1949_1957',
    '1958_1968',
    '1969_1978',
    '1979_1983',
    '1984_1994',
  ].includes(era)
  const isPre1984 = [
    'pre_1919',
    '1919_1948',
    '1949_1957',
    '1958_1968',
    '1969_1978',
    '1979_1983',
  ].includes(era)

  const insights: D3InsightCard[] = []

  if (!isModern && isPre1984 && (hasPv || hasHp || hasWallbox)) {
    const basePosterior = era === '1958_1968' || era === 'pre_1919' ? 0.75 : 0.64
    insights.push({
      d3_fact_id: `d3-vde4100-${intake.postal_code}`,
      tier: 'VNB_TAB_PROFILE',
      title: 'Zählerschrank-Ertüchtigung nach VDE-AR-N 4100 wahrscheinlich',
      gitter_id_1km: vnb.gitterId,
      vnb_mastr_id: vnb.mastrId,
      vnb_name: vnb.vnbName,
      posterior: basePosterior,
      ci_lower_95: Number((basePosterior - 0.082).toFixed(3)),
      sample_n: 148,
      prior_source: 'ClickHouse MaStR + Zensus 2022 + TAB-Profil',
      compiled_decision_q_ids: ['Q_METER_CABINET_OPEN', 'Q_SLS_USS_PRESENT'],
      cost_delta_eur_min: 2400,
      cost_delta_eur_max: 3400,
      delay_weeks_max: 4,
      norm_ref: 'VDE-AR-N 4100',
      action_prompt:
        'Zählerschrank offen fotografieren (APZ-Feld, SLS-Schalter, Überspannungsschutz prüfen).',
      linked_item_ids: ['9e18fc3f-02f8-4064-bc94-9179ee9393de', 'meter_cabinet_upgrade'],
      flywheel_provenance: {
        alpha_prior: 10.0,
        live_verified_count: 0,
        posterior_before: basePosterior,
        posterior_after: basePosterior,
      },
      status: 'active',
      acoustic_db_a_margin: null,
    })
  }

  if (!isModern && isPre1994 && hasPv) {
    const asbestosPosterior = era === '1958_1968' || era === '1969_1978' ? 0.68 : 0.46
    insights.push({
      d3_fact_id: `d3-trgs519-${intake.postal_code}`,
      tier: 'RISK_PRIOR',
      title: 'Asbest-/Wellfaserzement-Risiko an Nebendach & Garage',
      gitter_id_1km: vnb.gitterId,
      vnb_mastr_id: null,
      vnb_name: null,
      posterior: asbestosPosterior,
      ci_lower_95: Number((asbestosPosterior - 0.095).toFixed(3)),
      sample_n: 96,
      prior_source: 'ClickHouse Baujahres-Kohorte + TRGS-519-Prior',
      compiled_decision_q_ids: ['Q_GARAGE_ROOF_MATERIAL'],
      cost_delta_eur_min: 4500,
      cost_delta_eur_max: 8000,
      delay_weeks_max: 6,
      norm_ref: 'TRGS 519',
      action_prompt:
        'Nahaufnahme aller Wellplatten / Nebendächer erfassen — keine PV-Belegung ohne Negativbefund.',
      linked_item_ids: ['5b1e2d3c-8c5e-4e72-a219-3d2f81e42a02', 'garage_roof_asbestos'],
      flywheel_provenance: {
        alpha_prior: 10.0,
        live_verified_count: 0,
        posterior_before: asbestosPosterior,
        posterior_after: asbestosPosterior,
      },
      status: 'active',
      acoustic_db_a_margin: null,
    })
  }

  if (hasHp && typeof intake.hp_neighbour_distance_m === 'number' && intake.hp_neighbour_distance_m > 0) {
    const dist = intake.hp_neighbour_distance_m
    const placementPenalty =
      intake.hp_placement === 'corner' ? 6 : intake.hp_placement === 'single_wall' ? 3 : 0
    // Simplified TA Lärm night limit (35 dB(A) WR) at distance r: L_p ≈ L_w(52) - 11 - 20*log10(r) + Q_dir
    const estLevel = 52 - 11 - 20 * Math.log10(Math.max(dist, 0.5)) + placementPenalty
    const margin = Number((35 - estLevel).toFixed(1))

    if (margin < 2.0) {
      insights.push({
        d3_fact_id: `d3-talaerm-${intake.postal_code}`,
        tier: 'ACOUSTIC_CHECK',
        title:
          margin < 0
            ? `TA Lärm Nacht-Grenzwert kritisch (${margin} dB(A) Reserve)`
            : `TA Lärm Nacht-Reserve knapp (+${margin} dB(A))`,
        gitter_id_1km: vnb.gitterId,
        vnb_mastr_id: null,
        vnb_name: null,
        posterior: margin < 0 ? 0.89 : 0.62,
        ci_lower_95: margin < 0 ? 0.81 : 0.52,
        sample_n: 210,
        prior_source: 'TA Lärm Rechenmodell (WR 35 dB(A) nachts)',
        compiled_decision_q_ids: ['Q_HP_PLACEMENT_PHOTO', 'Q_HP_DISTANCE_MEASURE'],
        cost_delta_eur_min: margin < 0 ? 900 : 0,
        cost_delta_eur_max: margin < 0 ? 2200 : 900,
        delay_weeks_max: margin < 0 ? 2 : 0,
        norm_ref: 'TA Lärm §6',
        action_prompt: `Abstand ${dist} m (${intake.hp_placement ?? 'single_wall'}): Aufstellort im Freifeld oder Schallschutzhaube prüfen.`,
        linked_item_ids: ['hp_placement_location'],
        flywheel_provenance: null,
        status: 'active',
        acoustic_db_a_margin: margin,
      })
    }
  }

  return {
    elapsed_ms: 3.2,
    era_bucket: era,
    postal_code: intake.postal_code,
    vnb_name: vnb.vnbName,
    silent_by_default: insights.length === 0,
    d3_insights: insights,
  }
}

// Computes Bayesian Beta-Binomial posterior update matching Matteo's ClickHouse flywheel formula
// Example: alpha_prior=10, posterior_before=0.750 (alpha=7.5, beta=2.5) + 1 confirmed => 8.5/11 = 0.7727 (~0.773)
export function applyBayesianFlywheelUpdate(
  card: D3InsightCard,
  outcome: 'confirmed' | 'dismissed',
): { updatedCard: D3InsightCard; flywheel: FlywheelProvenance } {
  const prev = card.flywheel_provenance
  const alphaPrior = prev?.alpha_prior ?? 10.0
  const priorVerified = prev?.live_verified_count ?? 0
  const totalWeight = alphaPrior + priorVerified
  const before = card.posterior
  const successes = before * totalWeight + (outcome === 'confirmed' ? 1 : 0)
  const after = Number((successes / (totalWeight + 1)).toFixed(3))

  const flywheel: FlywheelProvenance = {
    alpha_prior: alphaPrior,
    live_verified_count: priorVerified + 1,
    posterior_before: before,
    posterior_after: after,
  }

  const updatedCard: D3InsightCard = {
    ...card,
    posterior: after,
    sample_n: card.sample_n + 1,
    status: outcome === 'confirmed' ? 'confirmed' : 'dismissed',
    flywheel_provenance: flywheel,
  }

  return { updatedCard, flywheel }
}

export function buildDefaultPipelineTraces(visit: VisitRecord): PipelineStageTrace[] {
  const now = new Date().toISOString()
  const isModern = visit.customer.buildingYear >= 2010
  return [
    {
      stage: 'd3_clickhouse_priors',
      status: 'ok',
      elapsed_ms: 3.4,
      model_used: 'ClickHouse SQL (Wilson 95%)',
      detail: isModern
        ? 'Silent-by-Default (2010_plus: 0 Risikokarten)'
        : `PLZ ${visit.customer.postalCode} · ${yearToEraBucket(visit.customer.buildingYear)}`,
      timestamp: now,
    },
    {
      stage: 'photo_triage',
      status: 'ok',
      elapsed_ms: 820,
      model_used: 'gemini-2.5-flash',
      detail: `${visit.photos.length} Fotos klassifiziert & EXIF entfernt`,
      timestamp: now,
    },
    {
      stage: 'canonical_fact_fusion',
      status: 'ok',
      elapsed_ms: 14,
      model_used: 'deterministic_fusion_v1',
      detail: `${visit.items.filter((i) => i.status === 'filled').length} Fakten verknüpft`,
      timestamp: now,
    },
    {
      stage: 'decision_adjudication',
      status: 'ok',
      elapsed_ms: 610,
      model_used: 'gemini-decision-1',
      detail: 'Grounding-Gate: 0 unbestätigte Antworten',
      timestamp: now,
    },
  ]
}

// Strict zero-leakage Reonic UUID-only export builder (offline fallback matching GET /api/visits/{id}/export/reonic)
export function buildStrictReonicExport(
  visit: VisitRecord,
  checklistType: ChecklistParentType = 'h360Offer',
): ReonicStrictExport {
  const answers: Record<string, ReonicExportAnswer> = {}

  for (const item of visit.items) {
    // Skip hidden items and D3-injected items (d3:*) — never leak non-Checklist-X IDs!
    if (item.visible === false || item.status === 'hidden') continue
    if (item.origin === 'd3_injected' || item.id.startsWith('d3:')) continue

    const mapping = DEMO_REONIC_ITEM_UUIDS[item.id]
    const itemUuid = UUID_REGEX.test(item.id) ? item.id : mapping?.itemUuid
    if (!itemUuid || !UUID_REGEX.test(itemUuid)) continue

    const isNA = item.status === 'not_applicable'

    if (item.type === 'Radio') {
      const selectedPart =
        item.selectedPartId && UUID_REGEX.test(item.selectedPartId)
          ? item.selectedPartId
          : typeof item.value === 'string' && mapping?.partUuids?.[item.value]
            ? mapping.partUuids[item.value]
            : null
      answers[itemUuid] = {
        type: 'Radio',
        selectedPartId: isNA ? null : selectedPart,
        notApplicable: isNA,
      }
    } else if (item.type === 'Freetext') {
      answers[itemUuid] = {
        type: 'Freetext',
        text: isNA ? null : typeof item.value === 'string' ? item.value : null,
        notApplicable: isNA,
      }
    } else if (item.type === 'Checkbox') {
      const parts: Record<string, { checked: boolean; notApplicable: boolean }> = {}
      if (item.parts && item.parts.length > 0) {
        for (const p of item.parts) {
          if (UUID_REGEX.test(p.part_id)) {
            parts[p.part_id] = {
              checked: Boolean(p.checked),
              notApplicable: p.status === 'not_applicable',
            }
          }
        }
      } else if (mapping?.partUuids) {
        const selectedArr = Array.isArray(item.value) ? item.value : []
        for (const [label, partUuid] of Object.entries(mapping.partUuids)) {
          parts[partUuid] = {
            checked: selectedArr.includes(label),
            notApplicable: isNA,
          }
        }
      }
      answers[itemUuid] = { type: 'Checkbox', parts }
    } else if (item.type === 'Image') {
      const parts: Record<string, { attachmentIds: string[]; notApplicable: boolean }> = {}
      if (item.parts && item.parts.length > 0) {
        for (const p of item.parts) {
          if (UUID_REGEX.test(p.part_id)) {
            parts[p.part_id] = {
              attachmentIds: p.attachment_ids,
              notApplicable: p.status === 'not_applicable',
            }
          }
        }
      } else {
        const defaultPartUuid = mapping?.partUuids?.default
        if (defaultPartUuid) {
          parts[defaultPartUuid] = {
            attachmentIds: Array.isArray(item.value) ? item.value : [],
            notApplicable: isNA,
          }
        }
      }
      answers[itemUuid] = { type: 'Image', parts }
    } else if (item.type === 'Signature') {
      answers[itemUuid] = {
        type: 'Signature',
        signed: item.status === 'filled' && Boolean(item.signerName || item.value),
        signerName: item.signerName ?? (typeof item.value === 'string' ? item.value : null),
      }
    }
  }

  return {
    checklistType,
    templateName: 'reonic_h360_offer_en',
    answers,
  }
}

export function buildLocalSyncPack(visit: VisitRecord): SyncPackResponse {
  const visibleItems = visit.items.filter((i) => i.visible !== false && i.status !== 'hidden')
  const payload: SyncPackResponse = {
    visit_id: visit.id,
    visit_revision: visit.visitRevision ?? 1,
    generated_at: new Date().toISOString(),
    estimated_bytes: 0,
    byte_size: 0,
    d3_insights: visit.d3Insights ?? [],
    required_item_ids: visibleItems.map((i) => i.id),
    missing_item_ids: visibleItems.filter((i) => i.status === 'missing').map((i) => i.id),
    open_flags_count: visit.flags.filter((f) => !f.resolved).length,
  }
  const bytes = new TextEncoder().encode(JSON.stringify(payload)).length
  payload.estimated_bytes = bytes
  payload.byte_size = bytes
  return payload
}

export function createVisitRecordFromD1(
  intake: D1Intake,
  d3Preview: D3PreviewResponse,
  visitIdOverride?: string,
): VisitRecord {
  const now = new Date()
  const timeStr = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
  const visitId = visitIdOverride ?? `vis-${intake.postal_code}-${Date.now().toString().slice(-4)}`
  const era = d3Preview.era_bucket
  const year = intake.construction_year ?? eraBucketToApproxYear(era)
  const buildingLabels: Record<BuildingType, string> = {
    sfh: 'Einfamilienhaus',
    mfh: 'Mehrfamilienhaus',
    semi_detached: 'Doppelhaushälfte',
    terraced: 'Reihenhaus',
    commercial: 'Gewerbeobjekt',
  }
  const scopeLabels: Record<ProjectScope, string> = {
    pv: 'PV',
    heat_pump: 'Wärmepumpe',
    battery: 'Speicher',
    wallbox: 'Wallbox',
  }
  const scopeSummary = intake.project_scope.map((s) => scopeLabels[s]).join(' + ')
  const street = intake.street_address?.trim() || intake.visit_label?.trim() || `Objekt PLZ ${intake.postal_code}`
  const city = intake.city?.trim() || (intake.postal_code.startsWith('86') ? 'Augsburg' : 'Deutschland')

  // Zero False Prefills: D3 open data NEVER sets status = "filled"!
  // All items start as "missing" or "needs_human" (with d3_supposition reason) until D2 or human input arrives.
  const hasVdePrior = d3Preview.d3_insights.some((d) => d.tier === 'VNB_TAB_PROFILE')
  const hasAsbestosPrior = d3Preview.d3_insights.some((d) => d.tier === 'RISK_PRIOR')
  const hasAcousticPrior = d3Preview.d3_insights.some((d) => d.tier === 'ACOUSTIC_CHECK')

  const items: ChecklistItem[] = [
    {
      id: '9e18fc3f-02f8-4064-bc94-9179ee9393de',
      blockId: 'pv',
      segment: 'Elektrik & Zählerschrank',
      label: 'Zählerschrank-Ertüchtigung nach VDE-AR-N 4100 nötig?',
      type: 'Radio',
      options: [
        'Ja — Kompletttausch (VDE-AR-N 4100)',
        'Teilertüchtigung (SLS/ÜSS)',
        'Nein — entspricht Norm',
      ],
      parts: [
        {
          part_id: 'b174a574-ffc1-40ec-9b8d-82e9fa590dd1',
          label: 'Ja — Kompletttausch (VDE-AR-N 4100)',
          required: true,
          status: hasVdePrior ? 'needs_human' : 'missing',
          attachment_ids: [],
          provenance: [],
          review_reasons: hasVdePrior ? ['d3_supposition'] : [],
        },
        {
          part_id: 'b174a574-ffc1-40ec-9b8d-82e9fa590dd2',
          label: 'Teilertüchtigung (SLS/ÜSS)',
          required: true,
          status: 'missing',
          attachment_ids: [],
          provenance: [],
          review_reasons: [],
        },
        {
          part_id: 'b174a574-ffc1-40ec-9b8d-82e9fa590dd3',
          label: 'Nein — entspricht Norm',
          required: true,
          status: 'missing',
          attachment_ids: [],
          provenance: [],
          review_reasons: [],
        },
      ],
      value: null,
      status: hasVdePrior ? 'needs_human' : 'missing',
      confidence: null,
      source: 'pipeline',
      itemRevision: 1,
      origin: 'reonic_template',
      visible: true,
      syncState: 'synced',
      reviewReasons: hasVdePrior ? ['d3_supposition'] : [],
      note: hasVdePrior
        ? 'ClickHouse D3 Prior (kein Auto-Fill): Bitte vor Ort mit Foto vom offenen Zählerschrank verifizieren.'
        : undefined,
      evidence: [],
    },
    {
      id: '5b1e2d3c-8c5e-4e72-a219-3d2f81e42a02',
      blockId: 'pv',
      segment: 'Dach & Substanz',
      label: 'Nebendach / Garage auf Asbest (TRGS 519) geprüft?',
      type: 'Radio',
      options: ['Ja', 'Nein — Schadstoffprüfung nötig', 'Nicht im Projektumfang'],
      parts: [
        {
          part_id: '5b1e2d3c-8c5e-4e72-a219-3d2f81e42b01',
          label: 'Ja',
          required: true,
          status: 'missing',
          attachment_ids: [],
          provenance: [],
          review_reasons: [],
        },
        {
          part_id: '5b1e2d3c-8c5e-4e72-a219-3d2f81e42b02',
          label: 'Nein — Schadstoffprüfung nötig',
          required: true,
          status: 'missing',
          attachment_ids: [],
          provenance: [],
          review_reasons: [],
        },
        {
          part_id: '5b1e2d3c-8c5e-4e72-a219-3d2f81e42b03',
          label: 'Nicht im Projektumfang',
          required: true,
          status: 'missing',
          attachment_ids: [],
          provenance: [],
          review_reasons: [],
        },
      ],
      value: null,
      status: hasAsbestosPrior ? 'needs_human' : 'missing',
      confidence: null,
      source: 'pipeline',
      itemRevision: 1,
      origin: 'reonic_template',
      visible: intake.project_scope.includes('pv'),
      syncState: 'synced',
      reviewReasons: hasAsbestosPrior ? ['hazard', 'd3_supposition'] : [],
      evidence: [],
    },
    {
      id: '8e4b5a6f-bf8b-4ba5-d54c-6a5cb4b75a05',
      blockId: 'hp',
      segment: 'Wärmepumpe & Warmwasser',
      label: 'Vorhandene Warmwasserbereitung',
      type: 'Checkbox',
      parts: [
        {
          part_id: '8e4b5a6f-bf8b-4ba5-d54c-6a5cb4b75b01',
          label: 'Warmwasserspeicher',
          required: false,
          status: 'missing',
          checked: false,
          attachment_ids: [],
          provenance: [],
          review_reasons: [],
        },
        {
          part_id: '8e4b5a6f-bf8b-4ba5-d54c-6a5cb4b75b02',
          label: 'Durchlauferhitzer',
          required: false,
          status: 'missing',
          checked: false,
          attachment_ids: [],
          provenance: [],
          review_reasons: [],
        },
      ],
      value: null,
      status: 'missing',
      confidence: null,
      source: 'pipeline',
      itemRevision: 1,
      origin: 'reonic_template',
      visible: intake.project_scope.includes('heat_pump'),
      syncState: 'synced',
      reviewReasons: [],
      evidence: [],
    },
    {
      id: '6c2f3e4d-9d6f-4f83-b32a-4e3a92f53a03',
      blockId: 'pv',
      segment: 'Elektrik & Zählerschrank',
      label: 'Foto Hausanschlusskasten (HAK)',
      type: 'Image',
      parts: [
        {
          part_id: '6c2f3e4d-9d6f-4f83-b32a-4e3a92f53b01',
          label: 'HAK geöffnet / Hauptsicherung',
          required: true,
          status: 'missing',
          attachment_ids: [],
          max_attachments: 2,
          allowed_attachment_type: 'image/*',
          provenance: [],
          review_reasons: [],
        },
      ],
      value: [],
      status: 'missing',
      confidence: null,
      source: 'pipeline',
      itemRevision: 1,
      origin: 'reonic_template',
      visible: true,
      syncState: 'synced',
      reviewReasons: [],
      evidence: [],
    },
    {
      id: 'c06d7c8b-dbad-4dc7-f76e-8c7ed6d97a07',
      blockId: 'customer',
      segment: 'Abschluss & Freigabe',
      label: 'Unterschrift Kunde (Vor-Ort-Protokoll)',
      type: 'Signature',
      value: null,
      status: 'needs_human',
      confidence: null,
      source: 'pipeline',
      itemRevision: 1,
      origin: 'reonic_template',
      visible: true,
      syncState: 'synced',
      signingPersonType: 'Customer',
      reviewReasons: ['signature_required'],
      evidence: [],
    },
  ]

  const flags = d3Preview.d3_insights.map((insight, index) => ({
    id:
      insight.tier === 'VNB_TAB_PROFILE'
        ? `flag-vde4100-${visitId}`
        : `flag-d3-${index}-${visitId}`,
    level: (insight.tier === 'ACOUSTIC_CHECK' || insight.tier === 'RISK_PRIOR'
      ? 'high'
      : 'medium') as 'high' | 'medium',
    kind: (insight.tier === 'RISK_PRIOR' ? 'overlooked' : 'missing') as 'overlooked' | 'missing',
    title: insight.title,
    text: insight.action_prompt,
    recommendedAction: insight.action_prompt,
    estimatedImpact:
      insight.cost_delta_eur_max > 0
        ? `€${insight.cost_delta_eur_min.toLocaleString('de-DE')} – €${insight.cost_delta_eur_max.toLocaleString('de-DE')}`
        : undefined,
    itemId: insight.linked_item_ids[0] ?? '9e18fc3f-02f8-4064-bc94-9179ee9393de',
    d3FactId: insight.d3_fact_id,
    reason: (insight.tier === 'RISK_PRIOR' ? 'hazard' : 'd3_supposition') as
      | 'hazard'
      | 'd3_supposition',
    flagStatus: 'open' as const,
    flywheelProvenance: insight.flywheel_provenance ?? null,
    evidence: [],
    resolved: false,
  }))

  return {
    id: visitId,
    orderNumber: `V-${Math.floor(1400 + Math.random() * 500)}`,
    title: street,
    createdAtLabel: `Heute um ${timeStr}`,
    sourceLabel: 'D1 Pre-Visit Intake (ClickHouse D3)',
    scopeSummary,
    reviewStatus: 'needs_review',
    submissionCompleteness: 'complete',
    workflowStage: 'onsite_capture',
    currentOwnerId: 'field-uwe',
    nextActionSummary:
      d3Preview.d3_insights.length > 0
        ? `${d3Preview.d3_insights.length} ClickHouse D3 Vorab-Prüfpunkte erkannt (${d3Preview.elapsed_ms} ms) — bereit für Vor-Ort-Aufnahme.`
        : 'Neubau-Profil (Silent-by-Default): Keine Vorab-Risiken — reguläre Checkliste bereit.',
    lastActivityLabel: `D1 Intake · ${timeStr}`,
    handoffTasks: [
      {
        id: `task-d1-${visitId}`,
        title: 'D1 Intake & ClickHouse D3 Vorab-Analyse abgeschlossen',
        description: `PLZ ${intake.postal_code}, Epoche ${era} in ${d3Preview.elapsed_ms} ms analysiert.`,
        ownerRole: 'field',
        done: true,
        completedAt: `Heute ${timeStr}`,
      },
    ],
    notes: hasAcousticPrior
      ? `TA Lärm Vorab-Check aktiv (Abstand ${intake.hp_neighbour_distance_m} m, ${intake.hp_placement ?? 'single_wall'}).`
      : 'Vor-Ort-Aufnahme über D1 Intake angelegt. Keine Auto-Fills ohne Beleg.',
    tags: [
      ...intake.project_scope.map((s) => scopeLabels[s]),
      `PLZ ${intake.postal_code}`,
      era,
    ],
    customer: {
      name: intake.visit_label?.trim() || 'Neukunde (D1 Intake)',
      projectCode: `REO-${intake.postal_code}`,
      visitCountLabel: '1 Vor-Ort-Termin · D1 Pre-Visit',
      email: 'kunde@example.de',
      phone: '+49 821 5550100',
      preferredChannel: 'Telefon / SMS',
      street,
      postalCode: intake.postal_code,
      city,
      country: 'Deutschland',
      buildingYear: year,
      buildingType: buildingLabels[intake.building_type ?? 'sfh'],
      livingAreaSqm: 145,
      ownership: 'Eigentümer',
      lastContactedLabel: 'Neu angelegt',
    },
    consultant: {
      name: 'Uwe Lindner',
      role: 'Technischer Berater · Außendienst',
      device: 'iPhone 15 Pro · Site Visit App',
      syncStatus: 'D3 Sync-Pack bereit',
      lastSync: 'gerade eben',
    },
    timeSavedMinutes: 35,
    blocks: [
      {
        id: 'pv',
        name: 'Elektrik, Dach & PV',
        shortCode: 'PV',
        color: 'amber',
        active: true,
        description: 'VDE-AR-N 4100, HAK & Dachsubstanz',
      },
      {
        id: 'hp',
        name: 'Wärmepumpe & Warmwasser',
        shortCode: 'WP',
        color: 'sky',
        active: intake.project_scope.includes('heat_pump'),
        description: 'Aufstellort, TA Lärm & Warmwasser',
      },
      {
        id: 'customer',
        name: 'Kundenangaben & Abschluss',
        shortCode: 'KD',
        color: 'emerald',
        active: true,
        description: 'Signatur & Freigabe',
      },
    ],
    availableExtraBlocks: [],
    progress: { triage: 'done', facts: 'done', fill: 'done', crosscheck: 'done' },
    items,
    photoSlots: [
      {
        id: 'slot_meter',
        label: 'Zählerschrank offen',
        blockName: 'Elektrik',
        required: true,
        hint: 'APZ-Feld & Sicherungen scharf erfassen',
      },
      {
        id: 'slot_hak',
        label: 'Hausanschlusskasten (HAK)',
        blockName: 'Elektrik',
        required: true,
        hint: 'Hauptsicherung lesbar',
      },
    ],
    photos: [],
    flags,
    timeline: [
      {
        id: `ev-d1-${Date.now()}`,
        dateGroup: 'Heute · 28. Nov. 2026',
        time: timeStr,
        kind: 'system',
        role: 'system',
        text: `Besuch via D1 Intake erstellt (PLZ ${intake.postal_code}, ${era}). ClickHouse D3 lieferte ${d3Preview.d3_insights.length} Insight-Karten in ${d3Preview.elapsed_ms} ms.`,
      },
    ],
    documents: [
      {
        code: `REONIC-${intake.postal_code}`,
        title: 'Strict Reonic UUID Export (JSON)',
        date: 'Heute',
        status: 'Bereit',
        format: 'JSON',
      },
    ],
    houseBrief: {
      headline: `${street} (${intake.postal_code} ${city}) — ${scopeSummary}`,
      topTakeaways:
        d3Preview.d3_insights.length > 0
          ? d3Preview.d3_insights.map((d) => `${d.title} (${Math.round(d.posterior * 100)} % Prior)`)
          : ['Neubau-Profil (Silent-by-Default): Keine Vorab-Risiken erkannt.'],
      nextSteps: ['Vor-Ort-Fotos mit Uwe erfassen und Belege verknüpfen.'],
    },
    visitRevision: 1,
    syncState: 'synced',
    d1Intake: intake,
    d3Insights: d3Preview.d3_insights,
    pipelineTraces: [
      {
        stage: 'd3_clickhouse_priors',
        status: 'ok',
        elapsed_ms: d3Preview.elapsed_ms,
        model_used: 'ClickHouse SQL (Wilson 95%)',
        detail: `${d3Preview.d3_insights.length} Karten · ${d3Preview.vnb_name ?? 'VNB'}`,
        timestamp: now.toISOString(),
      },
    ],
    postVisitAction: d3Preview.d3_insights.length > 0 ? 'planner_review' : 'auto_approve',
  }
}

export const DEMO_EVAL_DASHBOARD: EvalDashboardResponse = {
  source: 'demo_fallback',
  evaluated_visits: 5,
  avg_field_accuracy: 93.4,
  avg_flag_recall: 96.6,
  invented_answers_total: 0,
  ece_10_bin: 0.038,
  cost_saved_pct: 71.4,
  cost_per_visit_eur: 0.09,
  all_llm_cost_per_visit_eur: 0.31,
  d3_p50_latency_ms: 3.4,
  calibration_bins: [
    { bin_index: 1, range_label: '0.1', avg_confidence: 0.12, empirical_accuracy: 0.1, count: 4 },
    { bin_index: 2, range_label: '0.2', avg_confidence: 0.21, empirical_accuracy: 0.2, count: 5 },
    { bin_index: 3, range_label: '0.3', avg_confidence: 0.31, empirical_accuracy: 0.33, count: 6 },
    { bin_index: 4, range_label: '0.4', avg_confidence: 0.42, empirical_accuracy: 0.4, count: 8 },
    { bin_index: 5, range_label: '0.5', avg_confidence: 0.51, empirical_accuracy: 0.5, count: 10 },
    { bin_index: 6, range_label: '0.6', avg_confidence: 0.61, empirical_accuracy: 0.58, count: 14 },
    { bin_index: 7, range_label: '0.7', avg_confidence: 0.71, empirical_accuracy: 0.69, count: 19 },
    { bin_index: 8, range_label: '0.8', avg_confidence: 0.81, empirical_accuracy: 0.8, count: 28 },
    { bin_index: 9, range_label: '0.9', avg_confidence: 0.91, empirical_accuracy: 0.92, count: 42 },
    { bin_index: 10, range_label: '1.0', avg_confidence: 0.97, empirical_accuracy: 0.98, count: 51 },
  ],
  leaderboard: [
    {
      visit_id: 'demo-lindenweg',
      label: 'Lindenweg 7 (Praxis-Ausnahme)',
      field_accuracy: 94,
      flag_recall: 100,
      false_positives: 0,
      invented_answers: 0,
      status: 'pass',
    },
    {
      visit_id: 'new-build-clean',
      label: 'Sonnenallee 12 (Neubau · Silent-by-Default)',
      field_accuracy: 100,
      flag_recall: 100,
      false_positives: 0,
      invented_answers: 0,
      status: 'pass',
    },
    {
      visit_id: 'dark-basement',
      label: 'Keller dunkel / unscharf',
      field_accuracy: 91,
      flag_recall: 100,
      false_positives: 0,
      invented_answers: 0,
      status: 'pass',
    },
    {
      visit_id: 'missing-photos',
      label: 'Lückenhafte Fotos',
      field_accuracy: 96,
      flag_recall: 100,
      false_positives: 1,
      invented_answers: 0,
      status: 'pass',
    },
    {
      visit_id: 'listed-neighbour',
      label: 'Denkmalschutz + <5m WP',
      field_accuracy: 86,
      flag_recall: 83,
      false_positives: 0,
      invented_answers: 0,
      status: 'warn',
      known_failure: 'Abstandsschätzung aus schrägem Weitwinkelfoto teils ungenau (5–10 m vs. <5 m).',
    },
  ],
  updated_at: '2026-11-28T18:50:00Z',
}
