# Site Visit Copilot — Modular 12-Clip Video Blueprint (Minimal Token Burn)

> Total runtime: **~1:52** across **12 atomic clips (7–11s each)**.
> Total ElevenLabs TTS text: **~1,750 characters** across all 12 clips (~145 chars per clip).
> **Why atomic clips:** Changing one UI detail, metric, or phrase only regenerates **one 9-second clip (~140 chars)** instead of a whole 30s block. Every clip starts and ends on a full sentence so clips splice cleanly with a `0.25s` breath gap.

---

## Clip Map & Token Cost Overview

| Clip | Time | Dur. | Visual Type | Asset / Source | Chars |
|---|---|---|---|---|---|
| `C01` | `0:00–0:09` | 9s | Live-Action (I2V 5s + slow hold) | `uwe_01_yard_roof_look.png` | ~125 |
| `C02` | `0:09–0:19` | 10s | Live-Action (I2V 5s) + Hook cut | `uwe_02_garage_asbestos_photo.png` | ~175 |
| `C03` | `0:19–0:28` | 9s | Live-Action (I2V 5s) | `uwe_03_basement_stairs.png` | ~130 |
| `C04` | `0:28–0:38` | 10s | Live-Action (I2V 5s + 5s) | `uwe_04_meter_cabinet_old.png` + `uwe_05_boiler_voice_note.png` | ~165 |
| `C05` | `0:38–0:48` | 10s | Graphic + Real UI | `02_video_architecture_4stage.png` -> Pipeline pills | ~165 |
| `C06` | `0:48–0:58` | 10s | Real UI (`Tab 1`) | Static Reonic `h360Offer` filled + evidence click | ~165 |
| `C07` | `0:58–1:09` | 11s | Real UI (`Tab 1`) | **USP:** DB Flag -> Modular Asbestos Check auto-unlocked | ~185 |
| `C08` | `1:09–1:18` | 9s | Real UI (`Tab 1`) | Photo-vs-Transcript Hot-Water Conflict Card | ~140 |
| `C09` | `1:18–1:29` | 11s | Split-Screen (I2V 5s + Real UI) | `uwe_06_driveway_alert_followup.png` + Trust Photo & upload | ~170 |
| `C10` | `1:29–1:38` | 9s | Real Code (`Tab 2`) | Python grounding check + deterministic asbestos rule | ~135 |
| `C11` | `1:38–1:48` | 10s | Real Evals (`Tab 3`) | ClickHouse 5-visit eval (`Lindenweg 7` vs `new-build-clean`) | ~175 |
| `C12` | `1:48–1:55` | 7s | Endcard Graphic | `03_video_endcard.png` + GitHub URL | ~115 |

*Tip for ElevenLabs TTS consistency across separate micro-clips:* Use the **exact same Voice, Model, Stability (`0.50`), Similarity (`0.75`), Speed (`1.04`)**, and copy the previous clip's text into **Previous Text** (if using ElevenLabs API/Studio) so intonation flows naturally across cuts.

---

## Atomic Clips (`C01` – `C12`)

### `C01` — Meet Uwe (9s | Live-Action)
- **Visual:** `uwe-keyframes/uwe_01_yard_roof_look.png` (5s I2V clip slowed to 85% or held cleanly)
- **I2V Motion Prompt:** `Handheld 35mm documentary shot. The 58-year-old German technician walks slowly across the driveway, pauses, and looks up at the pitched roof and garage while holding his smartphone. Natural overcast daylight.`
- **ElevenLabs Text (`C01.mp3`):**
```text
Meet Uwe. He's on a first site visit at Lindenweg 7 — a 1968 German house that wants solar and a heat pump.
```

### `C02` — What Slips Through Gets Expensive (10s | Live-Action)
- **Visual:** `uwe-keyframes/uwe_02_garage_asbestos_photo.png` (5s I2V) -> optional 2s flash of `01_video_hook_hero.png`
- **I2V Motion Prompt:** `Over-the-shoulder handheld documentary shot. The technician raises his smartphone with both hands, frames the weathered grey corrugated garage roof, and taps the shutter. Subtle natural movement.`
- **ElevenLabs Text (`C02.mp3`):**
```text
Filling out a Reonic checklist by hand is slow — and if an asbestos roof or old meter cabinet slips through today, it comes back as a costly return visit or a twenty-thousand-euro surprise on installation day.
```

### `C03` — Heading Down to the Basement (9s | Live-Action)
- **Visual:** `uwe-keyframes/uwe_03_basement_stairs.png` (5s I2V)
- **I2V Motion Prompt:** `Documentary tracking shot from slightly behind as the technician walks carefully down narrow concrete basement stairs, lighting the masonry walls with his smartphone flashlight.`
- **ElevenLabs Text (`C03.mp3`):**
```text
So we built Site Visit Copilot to walk through the house with him — turning messy photos and spoken notes into a verified checklist.
```

### `C04` — Old Meter Cabinet & Voice Note (10s | Live-Action)
- **Visual:** 5s I2V `uwe_04_meter_cabinet_old.png` -> cut to 5s I2V `uwe_05_boiler_voice_note.png`
- **I2V Motion Prompt A (`uwe_04`):** `Documentary cellar shot. The technician leans closer to the open vintage wooden meter cabinet with ceramic screw fuses, steadying his smartphone with its light on the old Ferraris meter.`
- **I2V Motion Prompt B (`uwe_05`):** `Medium documentary shot in a boiler room. The technician speaks a short voice note into his smartphone while gesturing briefly toward the white gas boiler and hot-water storage tank.`
- **ElevenLabs Text (`C04.mp3`):**
```text
In the basement, Uwe photographs an old wooden meter cabinet with screw fuses, then dictates a quick voice note via Gradium beside the gas boiler and hot-water tank.
```

### `C05` — 4-Stage Pipeline Architecture (10s | Graphic -> Real UI)
- **Visual:** 5s `video-visuals/02_video_architecture_4stage.png` (slow Ken Burns zoom) -> 5s **Real UI** (4 pipeline pills turning green)
- **ElevenLabs Text (`C05.mp3`):**
```text
Behind the scenes, this isn't one giant prompt — it's a four-stage Gemini pipeline: blind photo triage and quality gate first, then speaker-split facts, grounded fill, and deterministic rules.
```

### `C06` — Static Reonic Core Filled With Evidence (10s | Real UI)
- **Visual:** **Real UI (`Tab 1` Backoffice)** — scroll static Reonic `h360Offer` blocks, click one answer -> photo evidence panel opens; show blurry photo caught in quality check.
- **ElevenLabs Text (`C06.mp3`):**
```text
Every answer in Reonic's static checklist links directly to its photo or exact quote — and in Python code, any field without a verified fact ID is forced to missing. Zero hallucinations.
```

### `C07` — USP: DB Flag Unlocks Modular Asbestos Check (11s | Real UI)
- **Visual:** **Real UI (`Tab 1` Backoffice)** — highlight **Active Modular Checklists (Triggered by DB Flags)** showing the auto-unlocked **Asbestos Roof Check** module + *Triggered by `possible_asbestos_roof`* badge.
- **ElevenLabs Text (`C07.mp3`):**
```text
Now here is the core idea. Reonic's static template has no asbestos section — but the moment our rule engine flags corrugated fibre cement in ClickHouse, a modular Asbestos Check activates automatically right inside the visit.
```

### `C08` — Cross-Modal Conflict Detection (9s | Real UI)
- **Visual:** **Real UI (`Tab 1` Backoffice)** — pan to **Hot-Water Conflict Card** showing homeowner quote (*"small heater under the sink"*) side by side with `06_heating_gas_boiler_with_tank.jpg`.
- **ElevenLabs Text (`C08.mp3`):**
```text
At the same time, it catches a photo-versus-transcript conflict: the homeowner guessed an instantaneous heater, while the photo clearly shows a hot-water tank.
```

### `C09` — Live Fix & Follow-Up Before Leaving (11s | Split-Screen Live-Action + Real UI)
- **Visual:** **Left:** 5s I2V `uwe_06_driveway_alert_followup.png` · **Right:** **Real UI** (Planner clicks *Trust Photo* -> field locks; Uwe's missing HAK / asbestos close-up lands -> flags clear live).
- **I2V Motion Prompt (`uwe_06`):** `Handheld documentary shot beside a white utility van in a driveway. The technician pauses at the door, checks an alert on his smartphone, nods, and turns back toward the garage.`
- **ElevenLabs Text (`C09.mp3`):**
```text
One click locks the planner's decision as human-verified. Meanwhile, Uwe catches the missing photo alert before driving off — and only the affected pipeline steps rerun, clearing the flags in seconds.
```

### `C10` — Under the Hood: Code & Rules (9s | Real Code)
- **Visual:** **Real Code (`Tab 2`, 125% zoom)** — 9s clean view of the grounding check (`if not fact_id: status = "missing"`) and deterministic asbestos rule (`fibre_cement or roof_year < 1993 -> flag + unlock module`).
- **ElevenLabs Text (`C10.mp3`):**
```text
Under the hood, grounding is enforced in code — never prompt vibes — and German installation hazards run as deterministic rules logged to ClickHouse.
```

### `C11` — ClickHouse 5-Visit Eval & Clean Counter-Example (10s | Real Eval Dashboard)
- **Visual:** **Real Eval Dashboard (`Tab 3`)** — highlight `demo-lindenweg` vs. `new-build-clean` (`0` false modular triggers) + honest limitation row + Aikido badge.
- **ElevenLabs Text (`C11.mp3`):**
```text
Across our five-visit ClickHouse benchmark, Lindenweg 7 catches every planted risk, while a clean new-build triggers zero false modular blocks — alongside honest tracking of obscured-fuse edge cases.
```

### `C12` — Closing Line & Endcard (7s | Endcard Graphic)
- **Visual:** `video-visuals/03_video_endcard.png` + GitHub repo URL overlay.
- **ElevenLabs Text (`C12.mp3`):**
```text
Lean static core when a house is simple — automatic modular guardrails before anything expensive slips through. Code and setup are on GitHub.
```
