# Chris Handoff — Golden Synthetic Fixtures, Eval Harness & Aikido Security

> **Owner:** Matteo Mio (`app/contracts/eval_fixture.py` + `app/pipeline/eval.py` + `app/security.py`)
> **Consumer:** **Chris** (4 Golden Synthetic Demo Visits + Aikido "Most Secure Build" + Pitch Visuals)
> **Validators in Python:** [`app/contracts/eval_fixture.py`](../../app/contracts/eval_fixture.py) (`EvalVisitManifest`, `ExpectedChecklistFixture`, `ExpectedFlagsFixture`, `GoldCalibrationFixture`)

---

## 1. Exact Fixture Directory Layout

Do **NOT** copy any raw Reonic challenge files (`data_reonic_big_hack/` or `Hackathon Images/`) into `fixtures/`. Keep all synthetic cases 100% original and git-safe:

```text
site-visit-copilot/
  fixtures/
    gold_calibration.json                # GoldCalibrationFixture (30-50 labeled facts, 10-bin ECE <= 0.08)
    visits/
      <case_id>/                         # Pattern: ^[a-z0-9][a-z0-9_-]{1,63}$
        visit.json                       # EvalVisitManifest
        transcript.json                  # { "meetingName": "...", "segments": [{ "timeSeconds", "speaker", "text" }] }
        photos/                          # Synthetic JPEGs/PDFs referenced in visit.json -> photo_files[] (NO ._* files!)
        expected_checklist.json          # ExpectedChecklistFixture
        expected_flags.json              # ExpectedFlagsFixture
```

### Copy-Paste JSON Templates (Validated 1-to-1 by `app/contracts/eval_fixture.py`)

**`fixtures/visits/<case_id>/visit.json` (`EvalVisitManifest`):**
```json
{
  "case_id": "case_86150_augsburg_old_pv_hp",
  "title": "Augsburg 1968 SFH — PV + Heat Pump (swa Netze)",
  "description": "Pre-1970 SFH with APZ upgrade conflict, TA Laerm tight margin, and B2<->B3 dedup.",
  "tags": ["augsburg", "swa_netze", "flywheel", "conflict", "b2_b3_dedup"],
  "intake": {
    "postal_code": "86150",
    "construction_year": 1968,
    "project_scope": ["pv", "heat_pump"],
    "building_type": "sfh",
    "city": "Augsburg",
    "hp_neighbour_distance_m": 4.2,
    "hp_placement": "single_wall",
    "checklist_id": "reonic_h360_offer_en"
  },
  "checklist_template_path": null,
  "transcript_files": ["transcript.json"],
  "photo_files": ["photos/meter_cabinet_open.jpg", "photos/roof_tiles.jpg"],
  "voice_note_files": [],
  "synthetic_chat_messages": [],
  "expected_silent_by_default": false,
  "expected_vnb_name": "swa Netze"
}
```

**`expected_checklist.json` (`ExpectedChecklistFixture`):**
```json
{
  "case_id": "case_86150_augsburg_old_pv_hp",
  "checklist_id": "reonic_h360_offer_en",
  "expected_post_visit_action": "planner_review",
  "forbidden_export_keys": ["d3_check_vde4100_apz_rfz"],
  "items": [
    {
      "item_id": "d9a11fbf-48f0-41ce-a06a-4ff3ad12a64b",
      "expected_status": "filled",
      "expected_part_id": "60547455-9b00-432e-81f4-38548958e783",
      "must_not_prefill": false
    },
    {
      "item_id": "9e18fc3f-02f8-4064-bc94-9179ee9393de",
      "expected_status": "needs_human",
      "must_not_prefill": true
    },
    {
      "item_id": "68c09b71-848e-4ce9-aa6e-0ef8574accba",
      "expected_status": "needs_human",
      "must_not_prefill": true
    }
  ]
}
```

**`expected_flags.json` (`ExpectedFlagsFixture`) & `fixtures/gold_calibration.json` (`GoldCalibrationFixture`):**
```json
{
  "case_id": "case_86150_augsburg_old_pv_hp",
  "expected_d3_tiers": ["SUPPOSITION_CHECK", "VNB_TAB_PROFILE", "ACOUSTIC_CHECK"],
  "flags": [
    {
      "reason": "conflict",
      "rule_code": "VDE4100-APZ-RFZ",
      "item_id": "9e18fc3f-02f8-4064-bc94-9179ee9393de",
      "min_severity": "warning",
      "must_be_present": true
    }
  ]
}
```
```json
{
  "version": "1.0.0",
  "ece_bins": 10,
  "target_max_ece": 0.08,
  "facts": [
    {
      "fact_key": "electrical.meter_cabinet_replacement",
      "case_id": "case_86150_augsburg_old_pv_hp",
      "item_id": "9e18fc3f-02f8-4064-bc94-9179ee9393de",
      "ground_truth_label": "Yes",
      "ground_truth_bool": true,
      "rule_code": "VDE4100-APZ-RFZ",
      "is_safety_critical": true
    }
  ]
}
```

---

## 2. The 4 Aligned Golden Synthetic Demo Cases

| `case_id` | PLZ & VNB (`vnb_mastr_id`) | Era (`era_bucket`) | Key Pipeline & ClickHouse Proof Points |
|---|---|---|---|
| `case_86150_augsburg_old_pv_hp` | `86150` Augsburg · **`swa Netze`** (`SNB935578300972`, `EEBUS`, `apz_strictness="strict"`) | `1968` (`1958_1968`) | **Stage Hero Case:** `VDE4100-APZ-RFZ` live ClickHouse flywheel (`75.0% -> 77.3%`), `TRGS519-CORRUGATED`, `ENWG14A-CONTROLLABLE`, `TALAERM-WR-35DB` (`4.2 m`), transcript self-correction, and 8 `B2<->B3` canonical duplicates projected onto distinct UUIDs (`5b22bc4f` & `493519fa`, `f44ea8c2` & `562091a5`, `02312763` & `8d990f28`) while keeping `hp_grid.apply_for_meter` (`3f99f655`) & `electrical.meter_cabinet_number` (`adf45a2f`) distinct. |
| `case_86316_friedberg_lew_split` | `86316` Friedberg · **`LEW Verteilnetz`** (`SNB983952647849`, `BOTH`, `apz_strictness="moderate"`) | `1981` (`1979_1983`) | **5-Digit PLZ VNB Split:** Adjacent to Augsburg (`86150` vs `86316`) resolves a different VNB TAB (`BOTH` vs `EEBUS`, `moderate` vs `strict`), plus `DIN378-R290-SCHUTZBEREICH` (propane R290 safety zone) and `TALAERM-WA-40DB`. |
| `case_10115_berlin_modern_silent` | `10115` Berlin · **`Stromnetz Berlin`** (`SNB902975852968`, `RELAY`, `apz_strictness="strict"`) | `2019` (`2010_plus`) | **Silent-by-Default + Safety Always-On:** `expected_silent_by_default: true` suppresses pre-visit clutter cards (`status: "suppressed_silent_default"`), proves Berlin `RELAY` preference, yet always-on safety photo checks (`VDE4100-OPENDOOR`, `TRGS519-CORRUGATED`) still execute on uploaded photos. |
| `case_conditional_dag_any_checklist` | `80331` Munich · **`SWM Infrastruktur`** (`SNB979886730287`, `EEBUS`, `apz_strictness="strict"`) | `1998` (`1995_2001`) | **Any-Checklist `ConditionalAction` DAG:** Custom mini-checklist (`checklist_template_path` set) using `action: "show"` and `action: "hide"` with `condition: { type: "partFilled", filled, itemId, partId }`. Asserts hidden items get `expected_status: "hidden"` and are **never** marked `missing`. |

---

## 3. Running Fixture Validation & `eval.py`

```bash
# 1. Validate every fixture JSON against frozen Pydantic contracts (0 network calls)
uv run pytest tests/test_contracts.py tests/test_security.py -q

# 2. Offline CI benchmark run (deterministic, zero LLM spend)
MOCK_GEMINI=1 uv run python -m app.pipeline.eval --fixtures fixtures/visits --gold fixtures/gold_calibration.json

# 3. Live Gemini + ClickHouse 10-bin ECE leaderboard run (logs to mv_eval_leaderboard & mv_decision_calibration)
uv run python -m app.pipeline.eval --fixtures fixtures/visits --gold fixtures/gold_calibration.json --write-clickhouse
```

---

## 4. Aikido Security Compliance Checklist ("Most Secure Build" — 0 Findings Target)

- [ ] **Lockfile & CVEs:** Always run `uv lock --check`, `uv sync --frozen`, and `uvx pip-audit` (enforced in [`.github/workflows/security.yml`](../../.github/workflows/security.yml)). Never use unpinned `requirements.txt` or AGPL packages (we cut `open-mastr` specifically to avoid AGPLv3+).
- [ ] **SAST (`ruff` + Bandit `S` rules):** Run `uv run ruff check .` before every push. Zero `shell=True`, zero `eval`/`exec`, zero `yaml.load()`, 100% parameterized ClickHouse SQL (`{param:Type}` — zero f-strings in SQL).
- [ ] **Upload & Header Hardening (`app/security.py`):** Magic-byte + extension verification (`15 MiB` images/PDF, `25 MiB` audio), UUID-only upload filenames, rejects `._*` AppleDouble sidecars, explicit CORS (`ALLOWED_ORIGINS`, never `*`), and `Permissions-Policy: camera=(self), microphone=(self), geolocation=()`.
- [ ] **Secrets Hygiene:** Verify `git ls-files` never tracks `.env`, `local.env`, or `data_reonic_big_hack/`. Keep placeholders only in `.env.example` (no realistic high-entropy fake keys!). Install pre-commit hook via `./scripts/install-aikido-hook.sh`.
- [ ] **Final Demo Capture (Sunday 12:30 Freeze):** Trigger a manual Aikido re-scan on GitHub main, confirm **0 Critical/High/Medium/Low findings**, and export the Main Feed PDF + screenshot for the pitch deck.
- [ ] **Pitch Diagram Bonus (`F13_API` Ready!):** Matteo's local env has an active `F13_API` key (editable-SVG generator — *"Visualize anything"*). Ping Matteo if you want clean editable SVGs for the architecture / ClickHouse flywheel / Aikido security slides!
