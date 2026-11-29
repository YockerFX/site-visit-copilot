# API Contract (Anchor)

Source of truth in code: `app/models.py` (Pydantic). This file and the code only change in the same commit.
Item IDs come from `schema.json` (fixed after reading the Reonic data).

## Routes

| Route | Purpose |
|---|---|
| `POST /api/visits` | multipart: `photos[]`, `transcript` (JSON) → `{visit_id}`; starts the pipeline |
| `GET /api/visits/{id}` | current state: `Result` (below) incl. `progress` per step |
| `POST /api/visits/{id}/photos` | upload additional photo → triage for this photo, then re-run fill + cross-check |
| `PATCH /api/visits/{id}/items/{item_id}` | `{value, resolved_by: "user"}` → re-run cross-check |
| `GET /api/eval` | latest eval runs (from ClickHouse) |

## Result

```json
{
  "items": {
    "<item_id>": {
      "value": "Frankfurt pan tile",
      "status": "filled | missing | conflict | needs_human",
      "confidence": 0.9,
      "evidence": [
        {"type": "photo", "file": "photo_03.jpg", "fact_id": "p3-1", "text": "Frankfurt pan tiles visible"},
        {"type": "transcript", "segment": 14, "fact_id": "t14-1", "quote": "we just have a small heater under the sink"}
      ],
      "note": "why empty / why conflict",
      "source": "pipeline | user"
    }
  },
  "photos": {"photo_03.jpg": {"category": "roof_tiles", "quality": {"ok": false, "issues": ["blur"]}, "slots": ["<item_id>"]}},
  "flags": [{"level": "high | medium | info", "kind": "overlooked | missing | conflict | quality", "text": "...", "item_id": "...", "evidence": []}],
  "progress": {"triage": "done", "facts": "done", "fill": "running", "crosscheck": "pending"}
}
```

`value` depends on item type: string (Radio/Freetext), list (Checkbox), list of filenames (Image), `null` if empty.

Rule: `status=filled` only with at least one `evidence` entry whose `fact_id` exists (grounding check in `fill.py`, test mandatory).

## Modular Checklist & Transcript Auto-Fill Routes (`app/checklists/router.py`)

All routes require `Authorization: Bearer <API_TOKEN>`.

| Route | Purpose |
|---|---|
| `GET /api/checklists/templates` | List available modular checklist templates (`reonic_h360_offer_en`, `modular_starter`, custom) |
| `GET /api/checklists/templates/{template_id}` | Fetch template tree (`blocks -> segments -> items -> parts`); supports `?blocks=PV,Heat pump` and `template_id=default` |
| `POST /api/checklists/templates` | Register a new modular template JSON |
| `POST /api/checklists/templates/{template_id}/blocks` | Append a new block (e.g. Wallbox/Battery) to a template |
| `POST /api/checklists/templates/{template_id}/blocks/{b}/segments` | Append a new segment to a block |
| `POST /api/checklists/templates/{template_id}/blocks/{b}/segments/{s}/items` | Append a new item to a segment (auto-fillable immediately) |
| `POST /api/checklists/visits` | Create a visit checklist instance (`{visit_id?, template_id?, blocks?}`) |
| `GET /api/checklists/visits` | List persisted visit checklists with completion summaries |
| `GET /api/checklists/visits/{visit_id}` | Read full visit checklist state (`template`, `items`, `flags`, `transcript_segments`, `summary`) |
| `POST /api/checklists/visits/{visit_id}/autofill-transcript` | Auto-fill `Radio`/`Checkbox`/`Freetext` items from raw text or Gradium `segments[]` with mandatory quote + part-UUID grounding (`Signature` locked) |
| `POST /api/checklists/visits/{visit_id}/voice-note` | Upload `.wav`/`.pcm` -> Gradium STT -> grounded checklist auto-fill + German copilot reply |
| `WS /api/voice/live` | Realtime Gradium STT + TTS WebSocket; passing `visit_id` in `start` auto-fills the visit checklist on each turn and emits `checklist_update` |
| `PATCH /api/checklists/visits/{visit_id}/items/{item_id}` | Manual override by consultant/planner (`locked_by_user=true`, clears item conflict flag) |
| `GET /api/checklists/visits/{visit_id}/export/reonic` | Strict zero-leakage Reonic UUID-only export |
