# Site Visit Copilot — 4 x 30s Real-Person Walkthrough Video Guide (ElevenLabs Ready)

> Total target runtime: **1:54 – 1:58** split cleanly into **four <=30-second blocks** (each ~28–29s) for ElevenLabs TTS / Video / Studio pipelines.
> Character anchor across all live-action shots: **Uwe**, 58-year-old German energy consultant, short salt-and-pepper hair, trimmed grey stubble beard, navy blue workwear jacket over grey polo, holding a black iPhone.
> Rule for judges: Live-action clips create the real-world narrative; **all UI moments use real screen recordings** of the running app.

---

## SPLIT 1 (0:00 – 0:29) — Outside Lindenweg 7: The Visit Begins

### ElevenLabs Voiceover — Split 1 (~70 words, ~28s)
```text
Meet Uwe. He's on a first site visit at Lindenweg 7 — a 1968 German house that wants solar and a heat pump.

Filling out a Reonic checklist by hand is slow, and the real danger is what slips through. If an asbestos garage roof or an outdated meter cabinet gets missed today, it comes back weeks later as a costly return visit — or a twenty-thousand-euro surprise on installation day.

Watch how Site Visit Copilot walks through the house with him.
```

### Shots & Image-to-Video Prompts — Split 1
1. **`0:00 – 0:09` | Keyframe:** `uwe-keyframes/uwe_01_yard_roof_look.png`
   - **Motion Prompt:** `Handheld documentary 35mm film shot. The 58-year-old German technician walks slowly across the residential driveway, pauses, looks up toward the pitched tiled roof and attached garage while raising his smartphone. Subtle natural camera sway, overcast daylight, realistic fabric and foliage movement. No text overlays.`
2. **`0:09 – 0:19` | Keyframe:** `uwe-keyframes/uwe_02_garage_asbestos_photo.png` + **Split-Screen Right:** Real App UI (photos landing in Reonic `PV: Roof planning` slots)
   - **Motion Prompt:** `Over-the-shoulder handheld documentary shot. The technician holds his smartphone steady with both hands, aims slightly up at the weathered grey corrugated fibre-cement garage roof, taps the shutter, then lowers the phone slightly to check the shot. Subtle breeze, natural overcast lighting.`
3. **`0:19 – 0:29` | Keyframe:** `uwe-keyframes/uwe_03_basement_stairs.png`
   - **Motion Prompt:** `Cinematic documentary tracking shot from slightly behind as the technician descends narrow concrete basement stairs, holding his smartphone forward with the LED flashlight illuminating the masonry walls. Natural slow walking pace, dim authentic cellar atmosphere.`

---

## SPLIT 2 (0:29 – 0:58) — Dark Basement + 4-Stage Multimodal Pipeline

### ElevenLabs Voiceover — Split 2 (~71 words, ~28s)
```text
Down in the basement, Uwe snaps the open wooden meter cabinet with old screw fuses, then records a quick voice note beside the gas boiler and hot-water tank.

Behind the scenes, this is not one giant prompt — it's a four-stage multimodal pipeline on Gemini, Gradium, and ClickHouse.

Blind photo triage sorts every image and catches blur before reading the transcript. Speaker-split extraction filters small talk into typed facts, and schema-driven fill populates Reonic's exact static checklist with clickable evidence.
```

### Shots & Image-to-Video Prompts — Split 2
1. **`0:29 – 0:39` | Keyframe:** `uwe-keyframes/uwe_04_meter_cabinet_old.png`
   - **Motion Prompt:** `Authentic documentary cellar shot. The technician leans slightly closer toward the open vintage wooden electrical meter cabinet with ceramic screw-in fuses, steadying his smartphone to capture a clear photo of the old Ferraris meter. Subtle flashlight beam reflection on metal and plaster.`
2. **`0:39 – 0:49` | Keyframe:** `uwe-keyframes/uwe_05_boiler_voice_note.png`
   - **Motion Prompt:** `Medium documentary shot in a German basement boiler room. The technician holds his smartphone near his chin, pressing and holding the screen to record a voice note while gesturing briefly toward the white gas boiler and tall hot-water storage tank beside him. Natural talking mouth movement, steady handheld camera.`
3. **`0:49 – 0:58` | Cutaway Visual:** `video-visuals/02_video_architecture_4stage.png` (4s slow push-in) -> Cut into **Real App Screen Recording** (`Tab 1`: 4 pipeline pills `Triage -> Facts -> Fill -> Cross-Check` turning green).

---

## SPLIT 3 (0:58 – 1:27) — Static Core + DB-Triggered Modular Asbestos Check + Live Fix

### ElevenLabs Voiceover — Split 3 (~73 words, ~29s)
```text
Here is the result inside the backoffice: every standard Reonic field links directly to its photo or quote — and any answer without a verified fact ID is forced to missing in code.

Now watch how we stop expensive edge cases. Reonic's static template has no asbestos section. The moment our rule engine flags corrugated fibre cement in ClickHouse, a modular Asbestos Check activates automatically — alongside a hot-water conflict where the homeowner's guess disagreed with the boiler-room photo.

Before Uwe drives away, he snaps the requested follow-up shots while the planner locks the conflict with one click.
```

### Shots & Real-App / Video Prompts — Split 3
1. **`0:58 – 1:15` | Full-Screen Real App Recording (`Tab 1` Backoffice — Visit *Lindenweg 7*):**
   - Click one filled static field (*Meter cabinet replacement = Yes*) -> photo evidence panel opens.
   - Scroll to **Active Modular Checklists (Triggered by DB Flags)**: hover over auto-unlocked **Asbestos Roof Check** (*Triggered by `possible_asbestos_roof`*) + show **Hot-Water Conflict Card** (quote vs. boiler tank photo).
2. **`1:15 – 1:27` | Split-Screen:**
   - **Left (`uwe-keyframes/uwe_06_driveway_alert_followup.png`):**
     - **Motion Prompt:** `Handheld documentary shot on a residential driveway next to a white utility van. The technician pauses with his hand near the van door, looks down at an alert on his smartphone screen, nods thoughtfully, and turns back toward the house garage to take a follow-up photo. Natural daylight, authentic movement.`
   - **Right (Real App Recording):** Planner clicks **Trust Photo** on hot-water conflict (field locks as *Human Verified*), Uwe's HAK / asbestos close-up photo lands live, incremental pipeline rerun turns flags green.

---

## SPLIT 4 (1:27 – 1:56) — Under the Hood, ClickHouse Evals & Endcard

### ElevenLabs Voiceover — Split 4 (~68 words, ~27s)
```text
Under the hood, grounding is enforced in Python — never left to prompt vibes — and German hazard triggers run as deterministic rules logged to ClickHouse.

Across our five-visit synthetic benchmark, Lindenweg 7 catches every planted hazard, while our clean new-build fixture triggers zero false modular blocks — keeping simple visits frictionless. We also track honest failure modes, like obscured main fuses behind closed covers.

A lean static baseline when things are simple, and automatic modular guardrails before anything expensive slips through. Code and setup are live on GitHub.
```

### Shots & Visuals — Split 4
1. **`1:27 – 1:36` | Real Code Peek (`Tab 2`, 125% zoom):** 9s clean scroll over grounding check (`if not fact_id: status = "missing"`) + deterministic asbestos rule (`fibre_cement or roof_year < 1993 -> flag + unlock module`).
2. **`1:36 – 1:49` | Real Eval Dashboard (`Tab 3` ClickHouse Scoreboard + Aikido Badge):** Highlight `demo-lindenweg` vs. `new-build-clean` (`0` modular triggers, `0` false flags) + known limitations row.
3. **`1:49 – 1:56` | Endcard:** `video-visuals/03_video_endcard.png` (gentle slow fade-in + GitHub repo URL overlay).

---

## ElevenLabs Quick Assembly Checklist
- [ ] Generate **4 separate audio tracks** (`split_01.mp3` .. `split_04.mp3`) using the exact same voice + seed/settings (Stability `0.50`, Similarity `0.75`, Speed `1.04`).
- [ ] Verify each track is **<= 29 seconds** so total runtime stays cleanly under **2:00**.
- [ ] Animate the 6 `uwe_01..06` keyframes (5–6s each) via Image-to-Video (Veo 3 / Kling / ElevenLabs Video).
- [ ] Drop the 4 splits onto a single 1080p timeline (CapCut / iMovie / ElevenLabs Studio), placing **real app screen recordings** on Splits 2–4 so the jury sees real working software end to end.
