---
tags: [architecture, testing]
---
# Failure Modes

> A copilot that fills 100% of fields is worse than one that fills 80% correctly and honestly marks the rest.

| Failure | Looks like | Mitigation |
| --- | --- | --- |
| Hallucinated answers | "Frankfurt pan" for a blurry roof | `not_visible`/`unknown` in every schema; evidence id required; verifier |
| Over-confident vision | Fibre cement "asbestos-free"; fuse read off unreadable label | Hazards → needs human unless document confirms |
| Speaker confusion | Consultant's question extracted as fact | Extract per speaker; questions aren't claims |
| Hedged/wrong speech | "I think the roof is from 1995" | Hedge flag; physical facts defer to photos |
| Scope drift | "No battery" … later "maybe a battery" | Latest wins for intent; keep both |
| Partial photo | One cabinet field, one roof face | Coverage-based confidence; ask for angle |
| Conditional items | HP block filled when no HP; or "missing" when hidden | Visibility first |
| Option mismatch | "concrete tile" not in options | Enum-constrained output; synonym map (DE+EN) |
| Duplicates | Same meter ×4 | Hash + embedding dedupe; keep sharpest |
| Uncalibrated confidence | Everything 0.9 | Evidence-feature confidence |
| Prompt injection via photo text | Sticker/document with instructions | OCR text = data only |
| Unlinked provided data | Provided photo + provided transcript → nonsense conflicts | Build our own matched visits → [[Synthetic Visits]] |
