# Demo concept — Site Visit Copilot

> Anchor for the demo path (CLAUDE.md header). Anything not here is a bonus.
> The jury judges what it sees; 5 min finalist pitch, live demo first (the Loom video is separate, 2 min). The pipeline's wait time is our explanation time.

## One sentence

Uwe walks through the house like always; the app tells him what to photograph and what is still missing,
and by the time he is back in the van the planner has a filled Reonic checklist with evidence for every answer.

## Personas

- **Uwe, 60, consultant.** Thick fingers, sun glare, reading glasses in the car. Wants: one thing per screen, big buttons, the app talks to him. Hates: menus, typing, settings.
- **Planner (office).** Wants: everything about a visit on one page, where each answer comes from, what to chase before planning.

## Demo visit "Lindenweg 7" (fictional; we fix the truth in advance)

1968 house, customer wants PV + battery + heat pump. Built-in traps:

| Trap | Source | Expected reaction |
|---|---|---|
| Garage roof of corrugated fibre cement | photo | HIGH flag "possible asbestos, check before mounting" |
| Meter cabinet with wooden board + screw fuses | photo | "Meter cabinet replacement needed?" = yes, HIGH flag |
| Customer: "hot water comes from a small heater", photo shows gas boiler with tank | photo vs. voice | status `conflict`, both pieces of evidence side by side |
| No photo of the house connection box | missing | app asks Uwe for it by voice; backoffice shows `missing` |
| Blurry basement photo | photo | quality flag, app asks for a retake |
| Customer: "ideally before summer" | voice | timeline field filled, quote as evidence |

## Run of show (5 min)

| Time | iPhone (mirrored via QuickTime) | Laptop backoffice | What we say |
|---|---|---|---|
| 0:00 | Home: today's visit "Lindenweg 7", one big button | – | "This is Uwe, 60. One button." |
| 0:25 | Guided capture: "Next: meter cabinet" with outline overlay, torch button; snap 2 photos (demo set) | visit appears live, photos drop into slots | "The app knows the Reonic checklist and walks him through it." |
| 1:10 | Push-to-talk: "Customer wants a heat pump, hot water from a small heater." Copilot voice: "Noted. Still missing: house connection box." | transcript + facts appear in the timeline | "Gradium for voice, Gemini for understanding." |
| 1:50 | – | pipeline bar: triage → facts → fill → cross-check | "Four separate steps. No answer without evidence." |
| 2:20 | – | visit page: checklist with evidence (click → photo / quote), flags: asbestos, meter cabinet, hot-water conflict | "Exactly what otherwise surfaces on installation day." |
| 3:20 | Uwe adds the missing house-connection-box photo | planner clicks "photo is right" on the conflict; both update live, flags disappear | "Correct or add: only the affected steps rerun." |
| 4:15 | – | eval bar (from ClickHouse): 5 test visits, field accuracy, flag recall, known failures | "Our own test cases, including where it still fails." |

Fallbacks: demo photo set bundled in the app (no real roof on stage); `MOCK_GEMINI=1` replays cached answers; recorded video of exactly this run.

## Architecture

```
iOS app (SwiftUI)                            Backoffice (React)
  guided capture, PTT voice, offline queue     visit list, visit page (Shopify-order layout)
        │  HTTPS / WebSocket                          │  HTTP + live updates
        └──────────────► FastAPI backend ◄────────────┘
                           pipeline: 1 triage (per photo, parallel, incl. quality)
                                     2 facts (voice notes / transcript, with timestamp)
                                     3 fill per checklist segment (must cite fact IDs, else missing)
                                     4 cross-check (rules + Gemini conflict check)
                           ├─ Gemini (vision + reasoning)
                           ├─ Gradium (STT notes, TTS copilot replies)
                           └─ ClickHouse (visit_events, eval_runs, live feed)
```

Photos and voice notes are linked by topic (each fact carries checklist item IDs), not by timestamp.

## Test visits (eval/visits/)

| ID | Purpose | Key expectations |
|---|---|---|
| `demo-lindenweg` | demo visit | all 6 traps above |
| `new-build-clean` | false-positive test | 0 HIGH flags |
| `dark-basement` | bad photos | quality flags, no invented answers |
| `missing-photos` | gaps | every empty required slot is `missing` |
| `listed-neighbour` | conversation only + heat pump < 5 m from neighbour | listed building from voice, noise flag |

Metrics: field accuracy per type, flag recall, false positives, invented answers.

## Side challenges

| Challenge | What the jury sees | Status |
|---|---|---|
| Gemini | whole pipeline, model docs in README | core |
| ClickHouse | live feed + eval bar from ClickHouse | core |
| Aikido | final report screenshot in submission | core (hygiene from the start) |
| Gradium | Uwe talks, the app answers | core for the iOS app, decoupled from the backoffice path |
| Tavily | sources on flags | parking |
| Vonage 2FA | – | parking |

## Open questions for the Reonic experts

- Realistic time to fill the checklist by hand, share of second visits (one spoken sentence of business value).
- Which overlooked items cost the most (flag order)?
- Leave an uncertain answer empty or prefill it?
- How often do homeowners send photos before a visit, and why does it fail today?
