# Eval: our fictional test visits

`eval/visits/<id>/` holds one fictional visit each: `photos/`, `transcript.json` (German, same
shape as the Reonic transcripts) and `expected.json` (truth per checklist item, expected flags,
known failures). `eval/eval.py` feeds each visit through `VisitPipeline` the way the phone does
(photos with their capture slot, then the transcript) and scores it.

```
uv run python eval/eval.py --fast            # gate: MOCK_GEMINI=1, deterministic, offline
uv run --env-file .env python eval/eval.py   # live Gemini (photo triage + LLM extraction)
```

| ID | Purpose | Key expectations |
|---|---|---|
| `demo-lindenweg` | demo visit | asbestos garage roof, old meter cabinet, hot-water conflict, missing HAK photo, blurry nameplate |
| `new-build-clean` | false-positive test | 0 HIGH flags |
| `dark-basement` | bad photos | dark/blurry cabinet + heater photos -> needs_human + retake flag, nothing read off them |
| `missing-photos` | gaps | only the roof overview photographed; every other required slot `missing`, nothing invented |
| `listed-neighbour` | conversation only | no photos; listed building from the voice, heat pump 3-4 m from neighbour -> noise flag |

## Metrics

- **field accuracy**: scorable items whose status/value matches. Values are compared on canonical
  keys via `app/pipeline/ai_layer_bridge.KEY_MAP`; `photo.<slot>` items are checked against the
  `photo_slot.<slot>` facts (needs_human additionally needs a PHOTO-RETAKE flag). Items without a
  canonical counterpart are reported as `unscored`, not counted. `building.year` comes from the
  intake and is not scored.
- **flag recall**: expected flags found among the raised flags (regex per expected flag text).
- **false positives**: raised `critical` flags that match no expected `high` flag.
- **invented answers**: items expected `missing`/`needs_human` that got a non-prior value.

Every run writes one row to ClickHouse `eval_runs` (suite `eval-visits-v1`; fallback JSON file
`cache/eval_runs.json` when ClickHouse is unavailable). `GET /api/eval` returns it as
`latest_run` with `latest_run_source` = `clickhouse` or `fallback_json`.

## Known failures (honest)

`--fast` runs without Gemini: no photo triage and no LLM extraction, only the offline transcript
parser (English patterns), the rules and the D3 priors. Expected-empty items therefore score well
and expected-filled items poorly; the live run is the number that counts. We do not tune
`expected.json` to make a case pass; each visit lists its known failures in `known_failures`, and
the eval prints every miss of the current run.

Seen in `--fast` (2026-11-29):

- `building.listed` is extracted as **Yes** from negated German sentences ("Nein, kein
  Denkmalschutz", demo-lindenweg and missing-photos): the offline parser matches the keyword and
  misses the negation. Wrong answer with transcript evidence.
- `KFW458-UMFELD` raises a critical flag on `missing-photos` (1996 house) that no expected flag
  covers: counted as a false positive.
- No MISSING-PHOTO flag for the house connection box (HAK): the Reonic checklist has no HAK photo
  item (demo-lindenweg, missing-photos).
- `listed-neighbour`: the listed building is read from the voice, but neither the
  `HERITAGE-DENKMALSCHUTZ` flag nor the TA Laerm noise flag fires, because the German distance
  ("drei Meter, hoechstens vier") is not extracted offline.
- `dark-basement`: no photo is judged unusable offline, so the retake flag and the three
  needs_human photo slots fail by construction.

## Image sources

All visits and people are fictional. `demo-lindenweg` and `new-build-clean` photos are generated
images (see `docs/pitch-assets` / commit 38c14cf). The new visits reuse or derive from them, no new
image source:

| File | Derived from |
|---|---|
| `dark-basement/photos/01_roof_overview_ok.jpg` | `demo-lindenweg/photos/01_roof_overview_main.jpg`, downscaled |
| `dark-basement/photos/02_meter_cabinet_dark.jpg` | `demo-lindenweg/photos/05_meter_cabinet_old.jpg`, brightness x0.12, Gaussian blur 6 |
| `dark-basement/photos/03_heating_dark_blurry.jpg` | `demo-lindenweg/photos/06_heating_gas_boiler_with_tank.jpg`, brightness x0.15, blur 8 |
| `dark-basement/photos/04_nameplate_blurry.jpg` | `demo-lindenweg/photos/07_basement_blurry_dark.jpg`, brightness x0.6, blur 4 |
| `missing-photos/photos/01_roof_overview.jpg` | `new-build-clean/photos/01_roof_modern_clean.jpg`, downscaled |
| `listed-neighbour` | no photos (conversation only) |

Derived with Pillow (`ImageEnhance.Brightness`, `ImageFilter.GaussianBlur`), re-encoded as JPEG
without EXIF.
