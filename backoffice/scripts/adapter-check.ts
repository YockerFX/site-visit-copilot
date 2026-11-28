// Self-check for src/lib/checklistAdapter.ts. Run: npm run check:adapter
// Optional: pass a saved GET /checklist-y JSON file to smoke-test real backend output.
import { readFileSync } from 'node:fs'
import { adaptAuditEvents, adaptChecklistY, adaptPhotoRequests, parseBackendPhotoRef } from '../src/lib/checklistAdapter.ts'
import { buildAttention, confidenceBand, cropRect, isFlagHandled } from '../src/lib/attention.ts'
import type { BackendChecklistY } from '../src/types/backend.ts'

function check(cond: boolean, msg: string) {
  if (!cond) throw new Error(`FAIL: ${msg}`)
  console.log(`ok   ${msg}`)
}

const prov = { source_type: 'photo', source_id: 'p1', label: 'Alter Zaehlerschrank', photo_id: 'photo-1', bbox: [100, 200, 600, 800] } as const

const fixture: BackendChecklistY = {
  visit_id: 'v1',
  visit_revision: 3,
  intake: { postal_code: '10115', construction_year: 1968, project_scope: ['pv', 'heat_pump'], building_type: 'sfh', city: 'Berlin', street_address: 'Lindenweg 7' },
  blocks: [{
    block_index: 0, name: 'PV', visible: true,
    segments: [{
      segment_index: 0, name: 'Zaehlerschrank', visible: true,
      items: [
        { item_id: 'i-radio', item_type: 'Radio', title: 'Zaehler', description: '', required: true, visible: true, status: 'filled', locked_by_user: false, selected_part_id: 'a', text_value: null, fact_id: 'f1', confidence: 0.9, review_reasons: [], provenance: [prov],
          parts: [{ part_id: 'a', label: 'Ferraris', required: false, status: 'filled', attachment_ids: [], provenance: [], review_reasons: [] }, { part_id: 'b', label: 'Digital', required: false, status: 'missing', attachment_ids: [], provenance: [], review_reasons: [] }] },
        { item_id: 'i-conf', item_type: 'Radio', title: 'Warmwasser', description: '', required: true, visible: true, status: 'needs_human', locked_by_user: false, selected_part_id: null, fact_id: 'f2', review_reasons: ['conflict'], provenance: [], parts: [] },
        { item_id: 'i-img', item_type: 'Image', title: 'HAK', description: 'Foto', required: true, visible: true, status: 'missing', locked_by_user: false, review_reasons: [], provenance: [],
          parts: [{ part_id: 'slot-hak', label: 'HAK', required: true, status: 'missing', attachment_ids: [], provenance: [], review_reasons: [] }] },
        { item_id: 'i-title', item_type: 'Title', title: 'Header', description: '', required: false, visible: true, status: 'missing', locked_by_user: false, review_reasons: [], provenance: [], parts: [] },
      ],
    }],
  }],
  canonical_facts: [
    { fact_id: 'f2', canonical_key: 'hot_water', value: 'Speicher', confidence: 0.8, provenance: [{ source_type: 'photo', source_id: 'p2', label: 'Speicher im Keller', photo_id: 'photo-2' }], linked_item_ids: ['i-conf'], conflict_fact_ids: ['f3'] },
    { fact_id: 'f3', canonical_key: 'hot_water', value: 'Durchlauferhitzer', confidence: 0.6, provenance: [{ source_type: 'transcript', source_id: 't1', label: 'Gespraech', quote: 'wir haben einen Durchlauferhitzer', time_seconds: 75, speaker: 'homeowner' }], linked_item_ids: ['i-conf'], conflict_fact_ids: ['f2'] },
  ],
  flags: [{ flag_id: 'fl1', visit_id: 'v1', reason: 'hazard', severity: 'critical', title: 'Asbest', detail: 'Wellplatten', item_id: 'i-radio', status: 'open', provenance: [prov] }],
  pipeline_traces: [{ stage: 'd2_ingest', status: 'ok' }, { stage: 'adjudicator', status: 'error' }],
  summary: { visit_id: 'v1', checklist_id: 'c', postal_code: '10115', project_scope: ['pv'], building_type: 'sfh', created_at: '2026-11-28T14:00:00Z', updated_at: '2026-11-28T14:05:00Z', total_items: 3, filled_items: 1, open_flags_count: 1 },
  generated_at: '2026-11-28T14:05:00Z',
}

const v = adaptChecklistY(fixture)
const radio = v.items.find((i) => i.id === 'i-radio')!
check(v.items.length === 3, 'Title items are dropped')
check(radio.value === 'Ferraris' && radio.status === 'filled', 'Radio value is the selected part label')
check(radio.evidence[0].bbox?.join() === '100,200,600,800', 'photo bbox is carried to evidence')
check(parseBackendPhotoRef(radio.evidence[0].url!)?.photoId === 'photo-1', 'photo evidence uses a backend photo ref')
const conf = v.items.find((i) => i.id === 'i-conf')!
check(conf.status === 'conflict' && conf.conflictOptions?.length === 2, 'conflict reason maps to conflict with two options')
check(v.items.find((i) => i.id === 'i-img')!.value === null, 'empty Image slot is null')
check(v.photoSlots.some((s) => s.id === 'slot-hak' && s.required), 'Image part becomes a required photo slot')
check(v.flags[0].level === 'high' && v.flags[0].kind === 'overlooked' && !v.flags[0].resolved, 'critical hazard flag maps to high/overlooked/open')
check(v.progress.triage === 'done' && v.progress.fill === 'error' && v.progress.crosscheck === 'done', 'pipeline traces map to progress')

check(v.flags[0].regulatory === true && !isFlagHandled(v.flags[0]), 'critical flag is regulatory and blocks approval')
const acked = adaptChecklistY({ ...fixture, flags: [{ ...fixture.flags[0], status: 'acknowledged', resolved_by: 'planner', resolved_at: '2026-11-28T14:06:00Z', resolution_note: 'gesehen' }] })
check(acked.flags[0].status === 'acknowledged' && isFlagHandled(acked.flags[0]) && acked.flags[0].acknowledgedBy === 'planner', 'acknowledged flag stays listed and counts as handled')
check(acked.flags[0].resolved === false, 'acknowledged is not resolved')

const att = buildAttention(v)
check(att[0].kind === 'flag' && att.map((e) => e.kind).join() === 'flag,conflict,missing', 'attention order: flag, conflict, missing')
check(confidenceBand(0.9) === 'sure' && confidenceBand(0.7) === 'check' && confidenceBand(0.2) === 'unsure' && confidenceBand(null) === null, 'confidence bands')
const crop = cropRect([450, 450, 470, 470])
check(crop.w >= 0.18 && crop.h >= 0.18 && crop.left >= 0 && crop.left + crop.w <= 1, 'tiny bbox is grown to a readable crop inside the image')

const reqs = adaptPhotoRequests([{ request_id: 'req-1', slot_id: 'hak_photo', part_id: 'slot-hak', note: 'Deckel offen', status: 'requested', created_at: '2026-11-28T14:07:00Z' }])
check(reqs[0].partId === 'slot-hak' && reqs[0].status === 'requested', 'photo request maps part id and status')
const tl = adaptAuditEvents([
  { seq: 1, event_type: 'visit_created', recorded_at: '2026-11-28T14:00:00Z', payload: {} },
  { seq: 2, event_type: 'snapshot_saved', recorded_at: '2026-11-28T14:01:00Z', payload: {} },
  { seq: 3, event_type: 'item_patched', recorded_at: '2026-11-28T14:02:00Z', payload: { item_id: 'i-conf', actor: 'planner', note: 'Konflikt: Foto übernommen' } },
], v)
check(tl.length === 2 && tl[0].text.includes('Warmwasser') && tl[0].text.includes('Foto übernommen'), 'audit events: newest first, bookkeeping dropped, item patch carries the reason')

const file = process.argv[2]
if (file) {
  const real = adaptChecklistY(JSON.parse(readFileSync(file, 'utf8')) as BackendChecklistY)
  console.log(`real: ${real.items.length} items, ${real.flags.length} flags, ${real.photoSlots.length} slots, ${real.photos.length} photos`)
}
console.log('all checks passed')
