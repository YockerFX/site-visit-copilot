import type { VisitRecord } from '@/types/visit'

// Optional backend URL from env; stays empty in standalone demo mode.
// No secrets or tokens are bundled in the frontend.
const API_BASE_URL = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? ''

export function isBackendConfigured(): boolean {
  return API_BASE_URL.length > 0
}

export async function syncItemPatch(
  visitId: string,
  itemId: string,
  value: string | string[] | null,
): Promise<{ synced: boolean; error?: string }> {
  if (!API_BASE_URL) {
    return { synced: false }
  }

  try {
    const response = await fetch(
      `${API_BASE_URL}/api/visits/${encodeURIComponent(visitId)}/items/${encodeURIComponent(itemId)}`,
      {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ value, resolved_by: 'user' }),
      },
    )
    if (!response.ok) {
      return { synced: false, error: `Backend antwortete mit HTTP ${response.status}` }
    }
    return { synced: true }
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Netzwerkfehler'
    return { synced: false, error: message }
  }
}

export function buildReonicExportPayload(visit: VisitRecord) {
  return {
    visit_id: visit.id,
    order_number: visit.orderNumber,
    project_code: visit.customer.projectCode,
    review_status: visit.reviewStatus,
    exported_at: new Date().toISOString(),
    items: Object.fromEntries(
      visit.items.map((item) => [
        item.id,
        {
          value: item.value,
          status: item.status,
          confidence: item.confidence,
          source: item.source,
          locked_by_user: Boolean(item.lockedByUser),
          evidence: item.evidence.map((ev) => ({
            type: ev.type,
            fact_id: ev.fact_id,
            file: ev.file,
            segment: ev.segment,
            quote: ev.quote,
          })),
        },
      ]),
    ),
    flags: visit.flags.map((flag) => ({
      id: flag.id,
      level: flag.level,
      kind: flag.kind,
      title: flag.title,
      item_id: flag.itemId,
      resolved: Boolean(flag.resolved),
    })),
  }
}
