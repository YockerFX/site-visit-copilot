---
tags: [challenge, architecture]
---
# Checklist Format

A checklist is a tree: **Checklist → Block** (e.g. "PV", "Heat pump") **→ Segment** (e.g. "PV: Roof planning") **→ Item** (one question/field). Some blocks/items only appear under conditions (e.g. heat pump questions only if a heat pump is relevant). Details in `schema.json` (not yet seen; check it).

## Item types
| Type | What it is | Pipeline does |
| --- | --- | --- |
| `Title` | Heading | Nothing |
| `Description` | Hint text for the consultant | Nothing, but use as prompt context |
| `Radio` | Single choice | Pick one option or leave empty if unknown |
| `Checkbox` | Multiple choice | Pick all that apply |
| `Freetext` | Free text | Short answer |
| `Image` | Photo upload slot | Assign matching photos |
| `Signature` | Signed by a person | Leave empty; a human signs |

## Example items
| Segment | Item | Type | Options |
| --- | --- | --- | --- |
| PV: Roof planning | Roof tile type | Radio | Beaver tail, flat tile, hollow pan tile, Frankfurt pan tile, other |
| PV: Roof planning | Photos of the roof surfaces | Image | |
| PV: Meter cabinet | Meter cabinet replacement needed? | Radio | Yes, no, not sure |
| PV: Building & scaffolding | Can scaffolding be set up? | Radio | Yes, no |
| Heat pump: Outdoor area | Distance of HP location to neighbouring buildings | Radio | >50 m, 20–50 m, 10–20 m, 5–10 m, <5 m |
| Heat pump: Basics | How is hot water supplied? | Checkbox | Hot water tank, instantaneous water heater |
| PV: Basic customer info | When should the project be implemented? | Radio | ASAP, in 2–3 months, … |

**From photos:** roof tile type, meter cabinet replacement, scaffolding, HP location.
**From conversation:** wishes, timeline, ownership, listed-building status, hot water setup.
A good pipeline uses both and notices when they **disagree**.

Related: [[Reonic Checklists]] · [[Any-Checklist Support]]
