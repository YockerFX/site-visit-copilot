# Site Visit Copilot — 2-Minute Loom Demo & ElevenLabs Voiceover Script

> Target runtime: **1:52 – 1:58** (strictly under 2:00).
> Voiceover tone: Confident, clear, conversational technical founder / engineer. No hype jargon, crisp pacing (~145–155 words/min).
> ElevenLabs settings suggestion: Voice `Adam`, `Brian`, `Chris`, or `Liam` (or cloned founder voice); Stability `0.45–0.55`, Similarity `0.75`, Style `0.15–0.25`, Speed `1.03–1.05`.

---

## 1. Copy-Paste ElevenLabs Script (Full Continuous Take)

Use `[pause 0.5s]` or natural paragraph breaks / ellipses depending on your ElevenLabs model (v2.5 / v3). Total length: ~285 words (~1:52 at 150 wpm).

```text
Filling out a Reonic site-visit checklist by hand is slow — and the real problem is that critical details slip through.

If an old asbestos garage roof, an outdated meter cabinet, or a missing photo gets missed during the first visit, it doesn't disappear. It comes back weeks later as a costly second visit — or a three-to-thirty-thousand-euro surprise on installation day.

And the people who know what to look for are rare: an experienced consultant like Uwe knows exactly what to photograph and what to ask, a new one does not. We built Site Visit Copilot to put that experience in every consultant's ear, so those edge cases never slip through. Let's run it live on a messy 1968 house: Lindenweg 7.

Watch the four pipeline steps run. Instead of one giant prompt, we built a four-stage multimodal pipeline on Gemini, Gradium, and ClickHouse.

First, blind photo triage and a quality gate sort unsorted photos into Reonic's exact h360Offer image slots — before seeing the transcript, so the vision model can't get biased by what the homeowner guessed.

Second, speaker-split fact extraction strips out small talk and captures typed facts with verbatim quotes.

Third, schema-driven fill populates the static Reonic checklist. Every answer links directly to its photo or transcript quote — and in Python code, any field without a verified fact ID is forced to missing. No hallucinations.

Now here is the core idea. Reonic's static template doesn't have an asbestos section, and you can't bloat every visit with 150 questions.

Instead, the moment our deterministic rule engine detects corrugated fibre cement on a 1968 roof and writes a risk flag to ClickHouse, our modular checklist engine automatically activates an Asbestos Check module right inside the visit — requesting the exact close-up photo and roof-age check a consultant might otherwise miss.

At the same time, it catches a photo-versus-transcript conflict: the homeowner mentioned an instantaneous water heater, while the basement photo clearly shows a gas boiler with a storage tank.

Nothing is a black box. One click lets the planner trust the photo and lock the field as human-verified. And when the missing house-connection-box photo comes in from the phone, only the affected pipeline steps rerun — clearing the flags live in seconds.

Under the hood, grounding is enforced in code, and hazard triggers run as explicit German installation rules logged to ClickHouse — not prompt vibes.

To prove it catches real risks without spamming simple visits, we run a five-visit synthetic benchmark with live Gemini: 82 of 85 checklist answers correct, all seven expected flags on Lindenweg 7, no false flags on the clean new-build, and every miss listed in the README, including one invented answer.

A lean static core when a house is simple, automatic guardrails before anything expensive slips through, and every consultant walks the house like Uwe. Full source code, setup, and evals are in our public GitHub repo. Thanks for watching.
```

---

## 2. Scene-by-Scene Video Editing & Screen-Recording Runbook

| Time | Segment | Visual Source | Exact Action / On-Screen Beat |
|---|---|---|---|
| `0:00 – 0:16` | **Hook: What Slips Through** | `docs/pitch-assets/01_video_hook_hero.png` + quick cuts to `03_garage_roof_asbestos.jpg` & `05_meter_cabinet_old.jpg` | Subtle slow zoom (Ken Burns). Clean minimal captions: *"Asbestos garage roof: €20k–35k"* / *"Old meter cabinet: €1.5k–3k"*. |
| `0:16 – 0:25` | **Live App Entry** | Screen recording (`Tab 1` Backoffice — Visit *Lindenweg 7*) | Show unsorted visit photos + noisy transcript snippet. Click **Analyze Visit**. |
| `0:25 – 0:48` | **4-Stage Pipeline & Static Core** | Brief 4s cutaway to `docs/pitch-assets/02_video_architecture_4stage.png`, then back to `Tab 1` | Pipeline pills light up (`Triage -> Facts -> Fill -> Cross-Check`). Scroll through Reonic `h360Offer` colored blocks (green PV, blue HP). Click one filled answer (e.g. *Meter cabinet replacement = Yes*) -> photo evidence panel opens. Briefly hover over auto-checked *Photo Quality Check* flagging `07_basement_blurry_dark.jpg`. |
| `0:48 – 1:14` | **USP: DB-Triggered Modular Asbestos Check + Conflict** | Screen recording (`Tab 1` Backoffice) | Scroll to **Active Modular Checklists (Triggered by DB Flags)**. Highlight the auto-unlocked **Asbestos Roof Check** module with its *Triggered by `possible_asbestos_roof`* badge pointing to `03_garage_roof_asbestos.jpg`. Show the requested close-up slot (`04_garage_roof_asbestos_closeup.jpg`). Pan to the **Hot-Water Conflict Card** (quote vs. `06_heating_gas_boiler_with_tank.jpg`). |
| `1:14 – 1:28` | **Refinement Loop (Live Fix)** | Screen recording (`Tab 1` Backoffice + optional phone mirror) | Click **Trust Photo** on the hot-water conflict -> field turns *Human Verified / Locked*, conflict flag clears. Upload `08_hak_service_connection_box.jpg` -> incremental rerun clears the missing HAK flag live. |
| `1:28 – 1:39` | **Under the Hood (Tech Depth)** | Screen recording (`Tab 2` Code Editor, 125% zoom) | Show 10 lines of grounding enforcement (`if not fact_id: status = "missing"`) and the deterministic rule (`fibre_cement or roof_year < 1993 -> flag + unlock module`). |
| `1:39 – 1:52` | **ClickHouse Evals & Clean Counter-Example** | Screen recording (`Tab 3` Eval Dashboard / ClickHouse) | Hover over `demo-lindenweg` (hazards caught, modules triggered) vs. `new-build-clean` (`0` modular blocks triggered, `0` false flags). Briefly highlight known limitation + Aikido report badge. |
| `1:52 – 1:58` | **Endcard** | `docs/pitch-assets/03_video_endcard.png` | Hold 5–6 seconds with GitHub repo URL overlay. |

---

## 3. Generated Visual Asset Inventory

### A. Demo Visit: `eval/visits/demo-lindenweg/photos/` (1968 House — All 6 Traps)
- `01_roof_overview_main.jpg` — Main south-facing roof with Frankfurt pan tiles & obstacles
- `02_roof_tile_closeup.jpg` — Close-up of Frankfurt pan tiles for `Tile type` Radio item
- `03_garage_roof_asbestos.jpg` — Corrugated fibre-cement garage roof (triggers `possible_asbestos_roof` DB flag & Modular Asbestos Check)
- `04_garage_roof_asbestos_closeup.jpg` — Close-up sheet edge without AF stamp (follow-up photo for Modular Asbestos Check)
- `05_meter_cabinet_old.jpg` — Open wooden-board meter cabinet with screw fuses & Ferraris meter (triggers `old_meter_cabinet`)
- `06_heating_gas_boiler_with_tank.jpg` — Gas boiler next to 160L hot-water storage tank (triggers photo-vs-transcript conflict)
- `07_basement_blurry_dark.jpg` — Motion-blurred, dark basement photo with flash glare & finger in corner (triggers Photo Quality Gate)
- `08_hak_service_connection_box.jpg` — Sharp closed HAK service connection box (uploaded live during Refinement Loop)
- `09_hp_outdoor_location_narrow.jpg` — Narrow side-yard heat-pump spot <5m from neighbour wall + basement lightwell

### B. Clean Counter-Example: `eval/visits/new-build-clean/photos/` (0 False Flags Test)
- `01_roof_modern_clean.jpg` — Modern anthracite flat-tile roof, unobstructed
- `02_meter_cabinet_modern.jpg` — Modern white TAB-compliant meter cabinet with digital smart meter & free reserve slot
- `03_hp_outdoor_open_garden.jpg` — Spacious open backyard >15m from neighbours

### C. Video Production Visuals: `docs/pitch-assets/` (16:9)
- `01_video_hook_hero.png` — Video intro hook visual
- `02_video_architecture_4stage.png` — 4-stage pipeline architecture diagram
- `03_video_endcard.png` — Closing endcard

---

## 4. Pre-Recording Checklist (5 Minutes Before Recording)

- [ ] Warm Gemini cache (`cache/gemini/`) or enable `MOCK_GEMINI=1` so the pipeline finishes in ~3s on camera.
- [ ] Turn on macOS Do Not Disturb, hide bookmarks bar, set browser zoom to 115–125%.
- [ ] Generate the ElevenLabs audio first and note exact timestamps for each paragraph so screen clicks match the voiceover cleanly.
- [ ] Verify zero secrets/API keys are visible in any editor or terminal tab before recording.
