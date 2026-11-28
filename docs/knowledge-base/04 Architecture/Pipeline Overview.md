---
tags: [architecture, moc]
---
# Pipeline Overview

**Key move:** photos and quotes → **facts about the house** ([[Fact Layer]]) → reconcile ([[Source Priority Rules]]) → answer checklist items. Not one giant prompt (judges explicitly reward this — [[Judging Criteria]]).

```mermaid
flowchart TD
  P[Photos] --> Q[Quality gate<br/>blur, dark, glare, finger]
  Q --> C[Classify + assign image slots]
  C --> PF[Extract photo facts<br/>typed, bbox, may abstain]
  T[Transcript / voice note] --> STT[Speech-to-text<br/>voice notes only]
  STT --> SP[Split by speaker<br/>claims vs questions]
  SP --> SF[Extract speech facts<br/>quote, segment, hedge]
  S[Checklist schema] --> W[Walk item tree<br/>visibility conditions]
  W --> M[Item-to-fact mapping<br/>generated once, cached]
  PF --> F[(Fact layer)]
  SF --> F
  F --> R[Reconcile<br/>source priority, conflicts]
  R --> RI[Resolve items<br/>allowed options or abstain]
  M --> RI
  RI --> ST[Status + flags<br/>deterministic rules]
  ST --> V[Verify grounding]
  V --> O[Filled checklist<br/>evidence, flags, gaps]
  O -. user edit / new photo .-> F
```

## Stages
1. **Ingest**: EXIF (time, orientation; rotate first), downscale, hash, dedupe. Parse transcript segments.
2. **Quality gate**: Laplacian variance (blur), histogram (dark), saturated-pixel ratio (glare); one LLM check for finger / wrong subject / closed cover. → quality tags + "retake?"
3. **Classify**: multi-label taxonomy (roof overview, roof close-up, meter cabinet, meter, HAK, heating unit, hot water tank, HP outdoor location, wall opening, façade/access, other) → map to Image items by title/description.
4. **Photo facts**: one prompt per category, typed schema, explicit `not_visible`, bbox.
5. **Speech facts**: same keys; segment id, verbatim quote, speaker, hedge flag. Consultant observations ≈ near photo-grade.
6. **Reconcile** → [[Source Priority Rules]]
7. **Resolve items**: visibility first; enum-constrained; abstain allowed.
8. **Status + flags** → [[Status Logic]], [[Red Flag Catalogue]] (code, not LLM)
9. **Verify grounding**: quotes must match verbatim (string match); optional vision re-ask for high-stakes answers; failures → needs human.

See also: [[Refinement Loop]] · [[Failure Modes]] · [[Tech Stack & Partners]]
