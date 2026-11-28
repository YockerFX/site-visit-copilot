---
tags: [architecture]
---
# Source Priority Rules

Write them down; **show them in the UI** so planners see *why* a value won.

| Fact type | Trust order | Example |
| --- | --- | --- |
| Physical, visible (tile type, fuse type, tank present) | Human edit > clear photo > consultant statement > homeowner statement | Photo of a tank beats "we just have a heater under the sink" |
| Physical, hidden (main fuse rating, roof age, insulation) | Human edit > legible label in photo > documents > homeowner statement | "Roof was redone in the 90s" = evidence, low confidence |
| Intent & context (timeline, budget, wishes, ownership, listed) | Human edit > homeowner statement > anything else | Photos can't tell the timeline |

## Rules
- Disagreement that changes the answer → **conflict** with both evidences. Never silently pick (brief: photos usually win, but can mislead or show only part).
- Hedged speech ("I think…") lowers confidence.
- Intent: latest statement wins, keep both as evidence.
- Hazards (asbestos) are never *cleared* by the model → [[Asbestos Roofs]].
