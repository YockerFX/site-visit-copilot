# Site Visit Copilot — Full 2-Minute Veo 3 Video Script & Prompt Pack (15 x 8s = 120s)

> Note: The active `GEMINI_API_KEY` in `.env` does not expose `veo-*` endpoints (verified via `models.list()`).
> Use these **15 x 8-second prompts** directly in **Google Flow / Veo 3 / Gemini Video / ElevenLabs Video**, attaching the matching 16:9 keyframe image where noted so "Uwe" stays visually consistent across the entire 2:00 film.
> Interactive local preview (with animated UI beats + speech timing): open `docs/pitch-assets/preview-player.html` in any browser.

---

## Global Consistency Anchor (keep across all live-action Veo shots)
- **Character:** Uwe, 58-year-old friendly German energy consultant, short salt-and-pepper grey hair, trimmed grey stubble beard, dark navy canvas work jacket over heather-grey polo, dark work trousers, matte black smartphone.
- **Look:** 35mm documentary film, natural overcast German daylight outside, realistic dim cellar lighting inside, subtle handheld cinema movement, 16:9 widescreen, zero garbled text.
- **Voiceover style (Veo native audio or ElevenLabs overlay):** Crisp, calm, confident male technical founder voice (English, ~145 wpm) over subtle ambient sound (gravel footsteps, distant birds, cellar hum, quiet camera shutter).

---

## Scene-by-Scene 2:00 Veo 3 Prompts (15 x 8s)

### Shot 01 (`0:00 – 0:08`) — Meet Uwe at Lindenweg 7
- **Start Frame:** `docs/pitch-assets/uwe-keyframes/uwe_01_yard_roof_look.png`
- **Veo 3 Prompt:**
  > Handheld 35mm documentary cinema shot. The 58-year-old German technician Uwe in a dark navy work jacket walks slowly across the paved driveway of a 1968 German house on an overcast day, pausing to look up at the pitched tiled roof and attached garage while holding his black smartphone. Subtle ambient outdoor wind and gravel footsteps. Voiceover (calm confident English): "Meet Uwe. He's on a first site visit at Lindenweg 7 — a 1968 house that wants solar and a heat pump."

### Shot 02 (`0:08 – 0:16`) — The Pain: What Slips Through Gets Expensive
- **Start Frame:** `docs/pitch-assets/uwe-keyframes/uwe_02_garage_asbestos_photo.png`
- **Veo 3 Prompt:**
  > Over-the-shoulder 35mm documentary shot. The same 58-year-old technician Uwe holds his black smartphone steady with both hands and photographs the weathered grey corrugated fibre-cement garage roof. Subtle camera shutter click. Voiceover: "Filling out a Reonic checklist by hand is slow — and if an asbestos roof or old meter cabinet slips through today, it becomes a twenty-thousand-euro surprise on installation day."

### Shot 03 (`0:16 – 0:24`) — Entering the Dark Basement
- **Start Frame:** `docs/pitch-assets/uwe-keyframes/uwe_03_basement_stairs.png`
- **Veo 3 Prompt:**
  > Rear three-quarter documentary tracking shot. Uwe carefully descends narrow concrete basement stairs of the 1968 house, holding his smartphone forward with its LED flashlight illuminating painted masonry walls and overhead copper pipes. Quiet footsteps on concrete. Voiceover: "We built Site Visit Copilot to walk through the house with him — turning messy photos and spoken notes into a verified checklist."

### Shot 04 (`0:24 – 0:32`) — Old Wooden Meter Cabinet in Cellar
- **Start Frame:** `docs/pitch-assets/uwe-keyframes/uwe_04_meter_cabinet_old.png`
- **Veo 3 Prompt:**
  > Authentic dim basement documentary shot. Uwe stands in front of an open vintage 1968 wooden-board electrical meter cabinet with a black Ferraris meter and white ceramic screw-in fuses, leaning slightly closer as he photographs the fuses with his smartphone flashlight. Voiceover: "Down in the basement, he snaps an outdated wooden meter cabinet with screw fuses — no free meter slot, high replacement risk."

### Shot 05 (`0:32 – 0:40`) — Voice Note Beside Gas Boiler & Hot-Water Tank
- **Start Frame:** `docs/pitch-assets/uwe-keyframes/uwe_05_boiler_voice_note.png`
- **Veo 3 Prompt:**
  > Medium documentary shot in a fluorescent-lit German basement boiler room. Uwe holds his black smartphone near his chin speaking a push-to-talk voice note while gesturing briefly toward the white wall-mounted gas boiler and 160-liter cylindrical hot-water storage tank beside him. Voiceover: "Beside the gas boiler and hot-water tank, he records a quick push-to-talk note via Gradium while the homeowner chats about the house."

### Shot 06 (`0:40 – 0:48`) — 4-Stage Grounded Pipeline (Not One Giant Prompt)
- **Start Frame:** `docs/pitch-assets/02_video_architecture_4stage.png`
- **Veo 3 Prompt:**
  > Sleek dark-mode SaaS motion graphic animation starting from the 4-stage pipeline diagram. Subtle glowing emerald energy pulses flow sequentially left to right across the four glassmorphic cards: 1 Blind Photo Triage, 2 Fact Extraction, 3 Grounded Fill, and finally lighting up the amber-bordered card 4 DB Flags to Modular Checks. Crisp modern tech aesthetic, clean readable text. Voiceover: "Behind the scenes, this isn't one giant prompt — it's a four-stage Gemini pipeline: blind photo triage and quality gate, speaker-split facts, grounded fill, and deterministic rules."

### Shot 07 (`0:48 – 0:56`) — Static Reonic Checklist Auto-Filled With Evidence
- **Recommended Source:** Real App Screen Recording (`Tab 1` Backoffice) — *or Veo concept clip:*
- **Veo 3 Prompt:**
  > Clean ultra-sharp modern web application screen walkthrough on dark slate and crisp white cards. A Reonic h360Offer checklist with green PV and blue Heat Pump sections populates automatically with green status chips; a cursor clicks "Meter cabinet replacement: Yes" and a side evidence drawer smoothly slides open showing the vintage meter cabinet photo. Voiceover: "Reonic's static first-contact checklist fills itself automatically. Every single answer links directly to its exact photo or verbatim transcript quote."

### Shot 08 (`0:56 – 1:04`) — Hard Grounding & Photo Quality Gate
- **Start Frame:** `eval/visits/demo-lindenweg/photos/07_basement_blurry_dark.jpg` (or Real App Recording)
- **Veo 3 Prompt:**
  > Clean modern software UI cutaway showing the built-in Reonic Photo Quality Check automatically flagging a dark, motion-blurred basement photo with flash glare and a thumb in the corner, tagging it "Retake Needed", while an empty Service Connection Box slot shows status "Missing". Voiceover: "Our quality gate catches blurry, dark shots automatically — and in Python code, any field without a verified fact ID is forced to missing. Zero hallucinations."

### Shot 09 (`1:04 – 1:12`) — Core Innovation: DB Flag Unlocks Modular Asbestos Check
- **Start Frame:** `eval/visits/demo-lindenweg/photos/03_garage_roof_asbestos.jpg` (or Real App Recording)
- **Veo 3 Prompt:**
  > Smooth dark-to-light modern SaaS UI reveal. A ClickHouse database flag event "possible_asbestos_roof" triggers an amber-bordered modular card sliding smoothly into the checklist: "Modular Check Unlocked: Asbestos Roof Check (TRGS 519)", displaying the corrugated grey garage roof photo as trigger evidence and adding two new required items: close-up sheet-edge photo and roof-age confirmation. Voiceover: "Here is the core shift. Reonic's static template has no asbestos section — the moment our rule engine flags corrugated fibre cement in ClickHouse, a modular Asbestos Check activates automatically."

### Shot 10 (`1:12 – 1:20`) — Cross-Modal Conflict Detection (Photo vs. Conversation)
- **Start Frame:** `eval/visits/demo-lindenweg/photos/06_heating_gas_boiler_with_tank.jpg` (or Real App Recording)
- **Veo 3 Prompt:**
  > Crisp SaaS UI split comparison card showing a red-amber Conflict badge on "How is hot water supplied?". Left side displays transcript quote "we just have a small heater under the sink"; right side displays the clear basement photo of the gas boiler connected to a tall 160-liter hot-water storage tank, with two action buttons: "Trust Photo" and "Trust Transcript". Voiceover: "At the same time, cross-check catches a photo-versus-transcript conflict: the homeowner guessed a small heater, while the basement photo clearly shows a hot-water tank."

### Shot 11 (`1:20 – 1:28`) — Before Leaving: Uwe Catches the Alert at His Van
- **Start Frame:** `docs/pitch-assets/uwe-keyframes/uwe_06_driveway_alert_followup.png`
- **Veo 3 Prompt:**
  > Handheld 35mm documentary shot on the German driveway next to an unmarked white installer van. Uwe pauses with his hand on the van door handle, looks down at his smartphone screen receiving a missing-item alert, nods with quiet relief, and turns back toward the house garage to capture the follow-up photo. Voiceover: "Before Uwe drives off, the copilot alerts him on site to snap the missing service-connection-box photo and an asbestos sheet-edge close-up."

### Shot 12 (`1:28 – 1:36`) — Live Refinement Loop (Trust Photo + Incremental Rerun)
- **Start Frame:** `eval/visits/demo-lindenweg/photos/08_hak_service_connection_box.jpg` (or Real App Recording)
- **Veo 3 Prompt:**
  > Fast crisp SaaS UI interaction: a cursor clicks "Trust Photo" on the hot-water conflict card, turning the badge emerald "Human Verified & Locked". Next to it, the sharp house-connection-box photo uploads live, only the affected pipeline pills briefly pulse and turn green, and the missing-photo flag disappears. Voiceover: "In the office, one click locks the planner's decision as human-verified — and as Uwe's follow-up photos arrive, only the affected steps rerun, clearing the flags in seconds."

### Shot 13 (`1:36 – 1:44`) — Under the Hood: Deterministic Rules & Grounding Code
- **Recommended Source:** Real Code Editor (`Tab 2`) — *or Veo concept clip:*
- **Veo 3 Prompt:**
  > Crisp dark-mode code editor view gliding gently down clean syntax-highlighted Python code showing two short blocks: a strict grounding guard ("if not fact_id: status = 'missing'") and a deterministic German hazard rule ("if fibre_cement or roof_year < 1993: emit_flag('possible_asbestos_roof')"). Subtle emerald line highlight. Voiceover: "Under the hood, grounding is enforced in Python — never left to prompt vibes — and German hazard triggers run as explicit deterministic rules logged to ClickHouse."

### Shot 14 (`1:44 – 1:52`) — ClickHouse 5-Visit Eval (Altbau vs. Clean New-Build)
- **Start Frame:** `eval/visits/new-build-clean/photos/01_roof_modern_clean.jpg` (or Real Eval Dashboard)
- **Veo 3 Prompt:**
  > Clean dark-mode analytics dashboard powered by ClickHouse showing a 5-visit evaluation table: "demo-lindenweg" highlights 100% hazard recall and 2 modular blocks triggered, contrasted cleanly against "new-build-clean" showing a bright modern house thumbnail with 0 false modular blocks and 0 false flags, plus an Aikido security pass badge. Voiceover: "Across our five-visit ClickHouse benchmark, Lindenweg 7 catches every planted risk, while a clean new-build triggers zero false modular blocks — plus honest tracking of obscured-fuse edge cases."

### Shot 15 (`1:52 – 2:00`) — Closing Tagline & Endcard
- **Start Frame:** `docs/pitch-assets/03_video_endcard.png`
- **Veo 3 Prompt:**
  > Minimalist high-craft dark navy closing title card with a soft breathing emerald radial glow behind bold white sans-serif typography reading "Site Visit Copilot", emerald subtitle "Static Core. Modular Guardrails. Nothing Slips Through.", and bottom credit "Built for Reonic • Big Berlin Hack 2026". Smooth subtle fade to black at 7.5 seconds. Voiceover: "A lean static core when a house is simple — and automatic modular guardrails before anything expensive slips through. Full code, README, and evals are live on GitHub. Thanks for watching."
