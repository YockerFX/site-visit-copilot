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
| `POST /api/visits/{id}/sync` | canonical `D2EventEnvelope` batch or native iOS `SyncBatchDTO` |
| `POST /api/visits/{id}/submit` | iOS visit completion or Force Pass field exception override |
| `POST /api/visits/{id}/voice-note` | audio upload (WAV/PCM) → Gradium STT → AI Layer `VisitPipeline` + SSE |
| `POST /api/voice/transcribe` | standalone Gradium EU STT (`Authorization: Bearer <API_TOKEN>`) |
| `POST /api/voice/speak` | standalone Gradium EU TTS WAV (`Authorization: Bearer <API_TOKEN>`) |
| `WS /api/voice/live` | bidirectional live Gradium STT + TTS + checklist/pipeline autofill |
| `GET /api/checklists/templates` | modular checklist template catalog (Reonic + custom) |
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
