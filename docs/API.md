# API-Contract (Anker)

Quelle der Wahrheit im Code: `app/models.py` (Pydantic). Diese Datei und der Code ändern sich nur im selben Commit.
Item-IDs kommen aus `schema.json` (wird nach dem Lesen der Reonic-Daten fixiert).

## Routen

| Route | Zweck |
|---|---|
| `POST /api/visits` | multipart: `photos[]`, `transcript` (JSON) → `{visit_id}`; startet die Pipeline |
| `GET /api/visits/{id}` | aktueller Stand: `Result` (unten) inkl. `progress` je Schritt |
| `POST /api/visits/{id}/photos` | Foto nachladen → Triage für dieses Foto, dann Füllen + Abgleich neu |
| `PATCH /api/visits/{id}/items/{item_id}` | `{value, resolved_by: "user"}` → Abgleich neu |
| `GET /api/eval` | letzte Eval-Läufe (aus ClickHouse) |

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
      "note": "warum leer / warum Konflikt",
      "source": "pipeline | user"
    }
  },
  "photos": {"photo_03.jpg": {"category": "roof_tiles", "quality": {"ok": false, "issues": ["blur"]}, "slots": ["<item_id>"]}},
  "flags": [{"level": "high | medium | info", "kind": "overlooked | missing | conflict | quality", "text": "...", "item_id": "...", "evidence": []}],
  "progress": {"triage": "done", "facts": "done", "fill": "running", "crosscheck": "pending"}
}
```

`value` ist je Item-Typ: String (Radio/Freetext), Liste (Checkbox), Liste von Dateinamen (Image), `null` wenn leer.

Regel: `status=filled` nur mit mindestens einem `evidence`-Eintrag, dessen `fact_id` existiert (Grounding-Check in `fill.py`, Test Pflicht).
