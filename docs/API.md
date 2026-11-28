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
| `GET /api/visits/{id}/packet` | `VisitPacket`: form, priors and trigger rules for the phone |
| `POST /api/visits/{id}/sync` | multipart: `files[]` + JSON part `batch` (`SyncBatch`) → `SyncResponse`; idempotent per client id |
| `GET /api/visits/{id}/followups` | `list[FollowUp]` currently open for the visit |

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

`Result` also carries `facts: list[Fact]`. Item evidence entries reference facts via `fact_id`.

## Fact

```json
{"id": "p3-1", "key": "meter_cabinet.age_class", "value": "old", "unit": null, "item_ids": ["<item_id>"],
 "source": "on_device | cloud | transcript | prior | user", "model": "gemini-4-neon", "validated": false,
 "confidence": 0.8,
 "evidence": [{"type": "photo | transcript | prior | user", "file": "photo_03.jpg", "segment": null,
               "bbox": [ymin, xmin, ymax, xmax], "text": "...", "quote": null}]}
```

`value`: str | int | float | bool | list[str] | null; `bbox` is 0-1000; `confidence` in [0, 1]; `validated` only after cloud validation or user confirmation.
Reconcile priority: user > cloud > transcript > on_device > prior. Numeric facts are trusted only when two sources agree (`numeric_confirmed` in `app/grounding.py`).

## FollowUp

```json
{"id": "f1", "item_id": null, "slot_id": "s1", "zone_id": "z1",
 "kind": "retake | photo | question | confirm", "prompt_de": "one German sentence for Uwe", "reason": "internal, English",
 "why_de": "short German line", "impact": "decides whether ...", "priority": 1,
 "answer_type": "photo | voice | choice | number", "choices": [], "fact_ids": ["p3-1"],
 "origin": "zone_check | gap_engine"}
```

## TriggerRule (evaluated on the phone)

```json
{"id": "r1", "description": "...",
 "when": [{"fact_key": "house_connection.main_fuse_a", "op": "lt | lte | gt | gte | eq | neq | in | missing | present", "value": 35}],
 "then": {"kind": "photo", "prompt_de": "...", "why_de": "...", "impact": null, "answer_type": "photo",
          "slot_id": "s2", "item_id": null, "priority": 2},
 "flag": {"level": "high | medium | info", "kind": "overlooked", "text": "..."}}
```

All conditions in `when` must hold. `flag` is optional.

## VisitPacket (`GET /packet`)

```json
{"visit_id": "...", "form": {"version": "1", "zones": [{"id": "z1", "title_de": "...", "order": 1, "slots": [
   {"id": "s1", "kind": "photo | choice | number | voice | text", "required": true, "prompt_de": "...", "hint_de": "...",
    "fact_keys": ["..."], "expects_number": false, "choices": [], "unit": null}]}]},
 "priors": [Fact], "rules": [TriggerRule]}
```

## SyncBatch / SyncResponse (`POST /sync`)

```json
{"client_batch_id": "b1",
 "answers": [{"client_id": "a1", "slot_id": "s1", "value": 35, "captured_at": "ISO-8601"}],
 "photos": [{"client_id": "c1", "slot_id": "s1", "filename": "a.jpg", "captured_at": "ISO-8601",
             "sharpness": 0.9, "quality_issues": []}],
 "audio": [{"client_id": "c2", "zone_id": "z1", "filename": "a.m4a", "duration_s": 3.5, "captured_at": "ISO-8601"}],
 "draft_facts": [Fact]}
```

Response: `{"accepted": ["c1", "c2"], "followups": [FollowUp]}`. Sending the same client ids twice must not duplicate anything.
