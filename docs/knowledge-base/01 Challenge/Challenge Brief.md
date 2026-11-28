---
tags: [challenge]
source: "[[CONTEXT]]"
---
# Challenge Brief

**One line:** an AI copilot that takes the photos and conversation from a home visit and fills out the installer's checklist, with evidence per answer and flags for missing / conflicting / overlooked items.

## Who's involved
| Role | Where | Needs |
| --- | --- | --- |
| Installer | Company that sells, plans, installs energy systems; Reonic's customer | More visits per person, fewer surprises |
| Consultant | On site (sales rep or technician) | Less typing; told *before leaving* what's missing |
| Planner | Office, never saw the house | A trustworthy, traceable record; risks up front |
| Homeowner | At home | No second visit; an offer that doesn't change on install day |

## Why it matters
- Installer capacity, not demand, is the bottleneck of the energy transition.
- Missed details are expensive: old meter cabinet or asbestos roof found on install day = extra cost, delay, unhappy customer. See [[Red Flag Catalogue]].
- Expert knowledge doesn't scale: seniors know what to photograph; new consultants don't.

## Why it's hard
- Messy evidence: dark basements, odd angles, chatty conversations.
- Two sources that can disagree: photo vs. what the homeowner says → [[Source Priority Rules]].
- Gaps must be flagged, not invented → [[Failure Modes]].

## Input (per visit)
- Photos: unsorted, any angle, any quality
- Meeting transcript (segments with speaker + timestamp), optionally a consultant voice note
- The checklist to fill → [[Checklist Format]]

## Output
For every item: **value**, **status** (filled / missing / conflict / needs human), **evidence** (photo or transcript segment), **confidence** (recommended). Plus a short list of **flags**. See [[Output Format]] and [[Status Logic]].

## Minimum goals
1. Fill the example checklist from photos + transcript: choices, free text, photos in the right image slots.
2. Show evidence for every answer.
3. Flag gaps and conflicts: missing photos/info, photo vs. conversation disagreements, overlooked issues (old meter cabinet, asbestos).
4. Let the user refine: correct a field or add a photo → checklist updates ([[Refinement Loop]]).

## Stretch goals
- [ ] Photo quality check: blur, reflections, fingers
- [ ] Voice notes on site with speech-to-text ([[Tech Stack & Partners]] → Gradium)
- [ ] More sources, e.g. emails (generate our own)
- [ ] Ask the homeowner for what's missing (Vonage SMS/call)
- [ ] Any checklist built from the same blocks ([[Any-Checklist Support]])

## Data we get
- `checklist/schema.json` + `examples/` (empty templates)
- ~40 AI-generated photos (file names describe content; variants, hidden details, bad photos)
- Example transcripts in Reonic's format
- ⚠️ Photos and transcripts are **not linked**: build our own matched visits → [[Synthetic Visits]]

## Rules
- Use provided data only for this hackathon. Any models/APIs allowed.
- Don't over-invest in infra: a simple solution that runs beats a complex one that doesn't.
- Generated photos/transcripts are encouraged. Public images only if allowed; mention in README.
