---
tags: [architecture]
---
# Status Logic

| Status | When | UI action |
| --- | --- | --- |
| **filled** | One resolved value, confidence ≥ threshold, evidence attached | Click to see evidence |
| **missing** | No evidence at all (e.g. no HAK photo) | Attach question / photo request ("ask homeowner") |
| **conflict** | Sources disagree on a value that changes the answer | Show both sides; one click to pick |
| **needs human** | Evidence insufficient/uncertain (closed cover, blur, asbestos suspicion) or Signature item | Assign to consultant |
| *(hidden)* | Item not visible under current conditions | No status — not "missing" |

Confidence: derive from evidence features (source type, agreement, quality tags, hedging), not only the model's self-report → [[Failure Modes]].
