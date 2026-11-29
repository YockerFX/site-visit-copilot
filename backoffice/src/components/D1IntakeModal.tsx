import { useEffect, useMemo, useState } from 'react'
import {
  Check,
  Database,
  Loader2,
  Plus,
  ShieldCheck,
  Sparkles,
  Volume2,
  X,
  Zap,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { isBackendConfigured, previewD3Analysis } from '@/lib/api'
import { computeLocalD3Preview, yearToEraBucket } from '@/lib/d3Engine'
import {
  ERA_BUCKETS,
  type BuildingType,
  type D1Intake,
  type D3PreviewResponse,
  type EraBucket,
  type ProjectScope,
} from '@/types/reonic-contracts'

interface D1IntakeModalProps {
  open: boolean
  onClose: () => void
  onCreateVisit: (intake: D1Intake, preview: D3PreviewResponse) => Promise<void>
}

const SCOPE_OPTIONS: ReadonlyArray<{ id: ProjectScope; label: string }> = [
  { id: 'pv', label: 'Photovoltaik (PV)' },
  { id: 'heat_pump', label: 'Wärmepumpe' },
  { id: 'battery', label: 'Batteriespeicher' },
  { id: 'wallbox', label: 'Wallbox' },
]

const BUILDING_OPTIONS: ReadonlyArray<{ id: BuildingType; label: string }> = [
  { id: 'sfh', label: 'Einfamilienhaus (SFH)' },
  { id: 'mfh', label: 'Mehrfamilienhaus (MFH)' },
  { id: 'semi_detached', label: 'Doppelhaushälfte' },
  { id: 'terraced', label: 'Reihenhaus' },
  { id: 'commercial', label: 'Gewerbe' },
]

const PLACEMENT_OPTIONS: ReadonlyArray<{
  id: 'free_field' | 'single_wall' | 'corner'
  label: string
}> = [
  { id: 'free_field', label: 'Freifeld (0 dB)' },
  { id: 'single_wall', label: 'Vor Wand (+3 dB)' },
  { id: 'corner', label: 'Ecke / Nische (+6 dB)' },
]

const PLZ_REGEX = /^\d{5}$/

export function D1IntakeModal({ open, onClose, onCreateVisit }: D1IntakeModalProps) {
  const [postalCode, setPostalCode] = useState('86150')
  const [city, setCity] = useState('Augsburg')
  const [streetAddress, setStreetAddress] = useState('Maximilianstraße 42')
  const [visitLabel, setVisitLabel] = useState('Familie Hartmann')
  const [yearMode, setYearMode] = useState<'year' | 'era'>('year')
  const [constructionYear, setConstructionYear] = useState('1968')
  const [eraBucket, setEraBucket] = useState<EraBucket>('1958_1968')
  const [projectScope, setProjectScope] = useState<ProjectScope[]>(['pv', 'heat_pump'])
  const [buildingType, setBuildingType] = useState<BuildingType>('sfh')
  const [hpDistance, setHpDistance] = useState('4.5')
  const [hpPlacement, setHpPlacement] = useState<'free_field' | 'single_wall' | 'corner'>(
    'single_wall',
  )

  const [preview, setPreview] = useState<D3PreviewResponse | null>(null)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [previewSource, setPreviewSource] = useState<'live' | 'local'>('local')
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)

  const validation = useMemo(() => {
    const errors: Record<string, string> = {}
    if (!PLZ_REGEX.test(postalCode.trim())) {
      errors.postal_code = 'Exakt 5-stellige deutsche PLZ erforderlich (z. B. 86150).'
    }
    if (yearMode === 'year') {
      const parsed = Number(constructionYear)
      if (!Number.isInteger(parsed) || parsed < 1850 || parsed > 2026) {
        errors.construction_year = 'Baujahr muss eine ganze Zahl zwischen 1850 und 2026 sein.'
      }
    }
    if (projectScope.length === 0) {
      errors.project_scope = 'Mindestens ein Gewerk (PV, Wärmepumpe, Speicher, Wallbox) wählen.'
    }
    if (projectScope.includes('heat_pump') && hpDistance.trim() !== '') {
      const d = Number(hpDistance)
      if (Number.isNaN(d) || d <= 0 || d > 500) {
        errors.hp_neighbour_distance_m = 'Nachbarabstand muss > 0 und ≤ 500 m sein.'
      }
    }
    return { valid: Object.keys(errors).length === 0, errors }
  }, [postalCode, yearMode, constructionYear, projectScope, hpDistance])

  const builtIntake = useMemo<D1Intake | null>(() => {
    if (!validation.valid) return null
    const parsedYear = yearMode === 'year' ? Number(constructionYear) : null
    const parsedDist =
      projectScope.includes('heat_pump') && hpDistance.trim() !== ''
        ? Number(hpDistance)
        : null

    return {
      postal_code: postalCode.trim(),
      construction_year: parsedYear,
      era_bucket: yearMode === 'era' ? eraBucket : parsedYear ? yearToEraBucket(parsedYear) : null,
      project_scope: projectScope,
      building_type: buildingType,
      street_address: streetAddress.trim() || null,
      city: city.trim() || null,
      hp_neighbour_distance_m: parsedDist,
      hp_placement: projectScope.includes('heat_pump') ? hpPlacement : undefined,
      checklist_id: 'reonic_h360_offer_en',
      visit_label: visitLabel.trim() || null,
    }
  }, [
    validation.valid,
    postalCode,
    yearMode,
    constructionYear,
    eraBucket,
    projectScope,
    buildingType,
    streetAddress,
    city,
    hpDistance,
    hpPlacement,
    visitLabel,
  ])

  // Instant <5 ms ClickHouse D3 preview as user enters PLZ + build year + scope
  useEffect(() => {
    if (!open || !builtIntake) {
      setPreview(null)
      return
    }
    let cancelled = false
    const timer = window.setTimeout(async () => {
      if (isBackendConfigured()) {
        setPreviewLoading(true)
        try {
          const livePreview = await previewD3Analysis(builtIntake)
          if (!cancelled) {
            setPreview(livePreview)
            setPreviewSource('live')
          }
        } catch {
          if (!cancelled) {
            setPreview(computeLocalD3Preview(builtIntake))
            setPreviewSource('local')
          }
        } finally {
          if (!cancelled) setPreviewLoading(false)
        }
      } else {
        setPreview(computeLocalD3Preview(builtIntake))
        setPreviewSource('local')
      }
    }, 120)

    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [open, builtIntake])

  if (!open) return null

  function toggleScope(scope: ProjectScope) {
    setProjectScope((prev) =>
      prev.includes(scope) ? prev.filter((s) => s !== scope) : [...prev, scope],
    )
  }

  function applyPreset(preset: 'augsburg_1968' | 'modern_2022') {
    setSubmitError(null)
    if (preset === 'augsburg_1968') {
      setPostalCode('86150')
      setCity('Augsburg')
      setStreetAddress('Maximilianstraße 42')
      setVisitLabel('Familie Hartmann')
      setYearMode('year')
      setConstructionYear('1968')
      setProjectScope(['pv', 'heat_pump'])
      setBuildingType('sfh')
      setHpDistance('4.5')
      setHpPlacement('single_wall')
    } else {
      setPostalCode('10115')
      setCity('Berlin')
      setStreetAddress('Chausseestraße 88')
      setVisitLabel('Neubau Familie Richter')
      setYearMode('era')
      setEraBucket('2010_plus')
      setProjectScope(['pv', 'battery'])
      setBuildingType('sfh')
      setHpDistance('')
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!builtIntake) return
    setSubmitting(true)
    setSubmitError(null)
    try {
      const effectivePreview = preview ?? computeLocalD3Preview(builtIntake)
      await onCreateVisit(builtIntake, effectivePreview)
      onClose()
    } catch (err) {
      setSubmitError(
        err instanceof Error ? err.message : 'Besuch konnte nicht angelegt werden.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Neuen Besuch anlegen (D1 Intake)"
    >
      <div
        className="w-full max-w-4xl overflow-hidden rounded-[26px] border border-[#E6E3DC] bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ECE9E1] bg-[#FBFAF7] px-6 py-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#1C71EF] text-white">
              <Plus className="h-4 w-4" />
            </span>
            <div>
              <h2 className="text-[15.5px] font-semibold text-[#1B1D20]">
                Neuen Vor-Ort-Besuch anlegen (D1 Intake)
              </h2>
              <p className="text-[12px] text-[#71717A]">
                Striktes Contract-Formular v1.0.0 · Instant ClickHouse D3 Risiko-Vorschau (&lt; 5 ms)
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => applyPreset('augsburg_1968')}
              className="rounded-full border border-[#E6E3DC] bg-white px-2.5 py-1 text-[11.5px] font-medium text-[#3F3F46] hover:border-[#1C71EF] hover:text-[#1C71EF] cursor-pointer"
            >
              Preset: Augsburg 86150 (1968)
            </button>
            <button
              type="button"
              onClick={() => applyPreset('modern_2022')}
              className="rounded-full border border-[#E6E3DC] bg-white px-2.5 py-1 text-[11.5px] font-medium text-[#3F3F46] hover:border-[#10B981] hover:text-[#15803D] cursor-pointer"
            >
              Preset: Neubau 2010+
            </button>
            <button
              type="button"
              onClick={onClose}
              className="flex h-8 w-8 items-center justify-center rounded-full text-[#52525B] hover:bg-[#ECE9E1] cursor-pointer"
              aria-label="Schließen"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Body: 2-column form + live D3 preview */}
        <form
          onSubmit={handleSubmit}
          className="grid max-h-[82vh] grid-cols-1 divide-y divide-[#ECE9E1] overflow-y-auto md:grid-cols-[1.15fr_0.85fr] md:divide-x md:divide-y-0"
        >
          {/* Left: Strict D1 Form */}
          <div className="space-y-4 p-6">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <label className="text-[12px] font-medium text-[#3F3F46]">
                  PLZ (5-stellig) *
                </label>
                <input
                  type="text"
                  inputMode="numeric"
                  maxLength={5}
                  value={postalCode}
                  onChange={(e) => setPostalCode(e.target.value.replace(/[^\d]/g, '').slice(0, 5))}
                  placeholder="86150"
                  className={cn(
                    'h-9 w-full rounded-xl border bg-white px-3 text-[13px] tabular-nums focus:outline-none',
                    validation.errors.postal_code
                      ? 'border-[#E11D48] focus:border-[#E11D48]'
                      : 'border-[#E6E3DC] focus:border-[#1C71EF]',
                  )}
                />
                {validation.errors.postal_code && (
                  <p className="text-[11px] text-[#E11D48]">{validation.errors.postal_code}</p>
                )}
              </div>

              <div className="space-y-1">
                <label className="text-[12px] font-medium text-[#3F3F46]">Ort (optional)</label>
                <input
                  type="text"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  placeholder="Augsburg"
                  className="h-9 w-full rounded-xl border border-[#E6E3DC] bg-white px-3 text-[13px] focus:border-[#1C71EF] focus:outline-none"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <label className="text-[12px] font-medium text-[#3F3F46]">Straße & Hausnr.</label>
                <input
                  type="text"
                  value={streetAddress}
                  onChange={(e) => setStreetAddress(e.target.value)}
                  placeholder="Lindenweg 7"
                  className="h-9 w-full rounded-xl border border-[#E6E3DC] bg-white px-3 text-[13px] focus:border-[#1C71EF] focus:outline-none"
                />
              </div>
              <div className="space-y-1">
                <label className="text-[12px] font-medium text-[#3F3F46]">Besuchs-Bezeichnung</label>
                <input
                  type="text"
                  value={visitLabel}
                  onChange={(e) => setVisitLabel(e.target.value)}
                  placeholder="Familie Hartmann"
                  className="h-9 w-full rounded-xl border border-[#E6E3DC] bg-white px-3 text-[13px] focus:border-[#1C71EF] focus:outline-none"
                />
              </div>
            </div>

            {/* Baujahr vs EraBucket toggle — never free text */}
            <div className="space-y-2 rounded-2xl border border-[#ECE9E1] bg-[#FBFAF7] p-3.5">
              <div className="flex items-center justify-between gap-2">
                <label className="text-[12px] font-medium text-[#1B1D20]">
                  Baujahr oder Baualtersklasse *
                </label>
                <div className="inline-flex rounded-full bg-[#ECE9E1] p-0.5 text-[11.5px]">
                  <button
                    type="button"
                    onClick={() => setYearMode('year')}
                    className={cn(
                      'rounded-full px-2.5 py-0.5 font-medium cursor-pointer',
                      yearMode === 'year' ? 'bg-white text-[#1B1D20] shadow-2xs' : 'text-[#71717A]',
                    )}
                  >
                    Baujahr (1850–2026)
                  </button>
                  <button
                    type="button"
                    onClick={() => setYearMode('era')}
                    className={cn(
                      'rounded-full px-2.5 py-0.5 font-medium cursor-pointer',
                      yearMode === 'era' ? 'bg-white text-[#1B1D20] shadow-2xs' : 'text-[#71717A]',
                    )}
                  >
                    Baualtersklasse (Enum)
                  </button>
                </div>
              </div>

              {yearMode === 'year' ? (
                <div className="space-y-1">
                  <input
                    type="number"
                    min={1850}
                    max={2026}
                    step={1}
                    value={constructionYear}
                    onChange={(e) => setConstructionYear(e.target.value)}
                    className={cn(
                      'h-9 w-full rounded-xl border bg-white px-3 text-[13px] tabular-nums focus:outline-none',
                      validation.errors.construction_year
                        ? 'border-[#E11D48]'
                        : 'border-[#E6E3DC] focus:border-[#1C71EF]',
                    )}
                  />
                  {validation.errors.construction_year && (
                    <p className="text-[11px] text-[#E11D48]">
                      {validation.errors.construction_year}
                    </p>
                  )}
                </div>
              ) : (
                <select
                  value={eraBucket}
                  onChange={(e) => setEraBucket(e.target.value as EraBucket)}
                  className="h-9 w-full rounded-xl border border-[#E6E3DC] bg-white px-3 text-[13px] focus:border-[#1C71EF] focus:outline-none cursor-pointer"
                >
                  {ERA_BUCKETS.map((bucket) => (
                    <option key={bucket.value} value={bucket.value}>
                      {bucket.label} ({bucket.value})
                    </option>
                  ))}
                </select>
              )}
            </div>

            {/* Project Scope (min 1) */}
            <div className="space-y-1.5">
              <label className="text-[12px] font-medium text-[#3F3F46]">Projektumfang *</label>
              <div className="flex flex-wrap gap-1.5">
                {SCOPE_OPTIONS.map((opt) => {
                  const active = projectScope.includes(opt.id)
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => toggleScope(opt.id)}
                      className={cn(
                        'inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-[12.5px] font-medium transition-colors cursor-pointer',
                        active
                          ? 'border-[#1C71EF] bg-[#1C71EF] text-white'
                          : 'border-[#E6E3DC] bg-white text-[#3F3F46] hover:border-[#1C71EF]',
                      )}
                    >
                      {active && <Check className="h-3.5 w-3.5" />}
                      <span>{opt.label}</span>
                    </button>
                  )
                })}
              </div>
              {validation.errors.project_scope && (
                <p className="text-[11px] text-[#E11D48]">{validation.errors.project_scope}</p>
              )}
            </div>

            {/* Building Type */}
            <div className="space-y-1.5">
              <label className="text-[12px] font-medium text-[#3F3F46]">Gebäudetyp</label>
              <select
                value={buildingType}
                onChange={(e) => setBuildingType(e.target.value as BuildingType)}
                className="h-9 w-full rounded-xl border border-[#E6E3DC] bg-white px-3 text-[13px] focus:border-[#1C71EF] focus:outline-none cursor-pointer"
              >
                {BUILDING_OPTIONS.map((opt) => (
                  <option key={opt.id} value={opt.id}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            {/* Optional TA Lärm Acoustic Check when Heat Pump selected */}
            {projectScope.includes('heat_pump') && (
              <div className="space-y-2.5 rounded-2xl border border-[#DCEBFF] bg-[#F5F9FF] p-3.5">
                <div className="flex items-center gap-1.5 text-[12px] font-semibold text-[#1C71EF]">
                  <Volume2 className="h-3.5 w-3.5" />
                  <span>Optional: Live TA Lärm Schallschutz-Check (Wärmepumpe)</span>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <label className="text-[11.5px] text-[#3F3F46]">
                      Abstand Nachbarfenster (m, 0–500)
                    </label>
                    <input
                      type="number"
                      step="0.5"
                      min="0.5"
                      max="500"
                      value={hpDistance}
                      onChange={(e) => setHpDistance(e.target.value)}
                      placeholder="4.5"
                      className="h-8.5 w-full rounded-xl border border-[#BFDBFE] bg-white px-3 text-[13px] tabular-nums focus:border-[#1C71EF] focus:outline-none"
                    />
                    {validation.errors.hp_neighbour_distance_m && (
                      <p className="text-[11px] text-[#E11D48]">
                        {validation.errors.hp_neighbour_distance_m}
                      </p>
                    )}
                  </div>
                  <div className="space-y-1">
                    <label className="text-[11.5px] text-[#3F3F46]">Aufstellung</label>
                    <select
                      value={hpPlacement}
                      onChange={(e) =>
                        setHpPlacement(e.target.value as 'free_field' | 'single_wall' | 'corner')
                      }
                      className="h-8.5 w-full rounded-xl border border-[#BFDBFE] bg-white px-3 text-[12.5px] focus:border-[#1C71EF] focus:outline-none cursor-pointer"
                    >
                      {PLACEMENT_OPTIONS.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.label}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              </div>
            )}

            {submitError && (
              <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3.5 py-2.5 text-[12.5px] text-[#B91C1C]">
                {submitError}
              </div>
            )}

            <div className="flex items-center justify-end gap-2 pt-2">
              <button type="button" onClick={onClose} className="shopify-pill-btn">
                Abbrechen
              </button>
              <button
                type="submit"
                disabled={!validation.valid || submitting}
                className="shopify-primary-pill disabled:opacity-50"
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    <span>Lege Besuch an…</span>
                  </>
                ) : (
                  <>
                    <Sparkles className="h-3.5 w-3.5" />
                    <span>Besuch & D3 Analyse starten</span>
                  </>
                )}
              </button>
            </div>
          </div>

          {/* Right: Live <5 ms ClickHouse D3 Preview */}
          <div className="flex flex-col justify-between bg-[#FBFAF7] p-6 space-y-4">
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 text-[12px] font-semibold uppercase tracking-wider text-[#52525B]">
                  <Database className="h-3.5 w-3.5 text-[#1C71EF]" />
                  <span>ClickHouse D3 Vorschau</span>
                </div>
                {preview && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#EEF5FF] px-2 py-0.5 text-[11px] font-semibold text-[#1C71EF] tabular-nums">
                    <Zap className="h-3 w-3" />
                    {preview.elapsed_ms.toFixed(1)} ms ·{' '}
                    {previewSource === 'live' ? 'Live' : 'Demo'}
                  </span>
                )}
              </div>

              {previewLoading && (
                <div className="flex items-center gap-2 rounded-2xl border border-[#E6E3DC] bg-white p-4 text-[12.5px] text-[#52525B]">
                  <Loader2 className="h-4 w-4 animate-spin text-[#1C71EF]" />
                  <span>Berechne regionale ClickHouse-Priors…</span>
                </div>
              )}

              {!previewLoading && !preview && (
                <p className="text-[12.5px] text-[#71717A]">
                  Gültige 5-stellige PLZ und Baujahr/Epoche eingeben für sofortige D3 Open-Data-Vorschau.
                </p>
              )}

              {!previewLoading && preview && preview.d3_insights.length === 0 && (
                <div className="rounded-2xl border border-[#DCFCE7] bg-[#F0FDF4] p-4 space-y-1.5">
                  <div className="flex items-center gap-2 text-[13px] font-semibold text-[#15803D]">
                    <ShieldCheck className="h-4 w-4" />
                    <span>Silent-by-Default ({preview.era_bucket})</span>
                  </div>
                  <p className="text-[12px] leading-relaxed text-[#166534]">
                    Neubau-Profil erkannt: Keine Risikokarten oder unnötigen Warnbanner. Uwe startet mit der schlanken Standard-Checkliste.
                  </p>
                </div>
              )}

              {!previewLoading && preview && preview.d3_insights.length > 0 && (
                <div className="space-y-2.5">
                  {preview.vnb_name && (
                    <p className="text-[12px] text-[#52525B]">
                      Netzbetreiber: <strong className="text-[#1B1D20]">{preview.vnb_name}</strong>
                    </p>
                  )}

                  {preview.d3_insights.map((card) => (
                    <div
                      key={card.d3_fact_id}
                      className="rounded-2xl border border-[#E6E3DC] bg-white p-3.5 space-y-1.5 shadow-2xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="rounded-full bg-[#ECE9E1] px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[#3F3F46]">
                          {card.tier}
                        </span>
                        <span className="text-[12px] font-bold text-[#1B1D20] tabular-nums">
                          {(card.posterior * 100).toFixed(1)} % Prior
                        </span>
                      </div>
                      <p className="text-[13px] font-semibold text-[#1B1D20]">{card.title}</p>
                      <p className="text-[11.5px] leading-snug text-[#52525B]">
                        {card.action_prompt}
                      </p>
                      <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px] text-[#71717A] tabular-nums">
                        {card.norm_ref && (
                          <span className="rounded bg-[#F7F5EF] px-1.5 py-0.5 font-medium text-[#3F3F46]">
                            {card.norm_ref}
                          </span>
                        )}
                        {card.cost_delta_eur_max > 0 && (
                          <span>
                            €{card.cost_delta_eur_min.toLocaleString('de-DE')}–€
                            {card.cost_delta_eur_max.toLocaleString('de-DE')}
                          </span>
                        )}
                        {typeof card.acoustic_db_a_margin === 'number' && (
                          <span
                            className={cn(
                              'font-semibold',
                              card.acoustic_db_a_margin < 0 ? 'text-[#E11D48]' : 'text-[#B45309]',
                            )}
                          >
                            {card.acoustic_db_a_margin > 0 ? '+' : ''}
                            {card.acoustic_db_a_margin} dB(A)
                          </span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-xl border border-[#ECE9E1] bg-white p-3 text-[11.5px] leading-snug text-[#71717A]">
              <strong className="text-[#1B1D20]">Zero False Prefills:</strong> D3 Open-Data setzt niemals{' '}
              <code>status = &quot;filled&quot;</code>. Erst echte Vor-Ort-Belege (Sami) oder Planer-Eingaben füllen die Checkliste.
            </div>
          </div>
        </form>
      </div>
    </div>
  )
}
