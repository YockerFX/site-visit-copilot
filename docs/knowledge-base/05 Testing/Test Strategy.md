---
tags: [testing]
---
# Test Strategy

Judges reward teams that generate their own visits with answers decided **in advance**. Treat it as an eval suite, not a demo prop.

## Build a visit
1. Write the **ground-truth filled checklist** first (`expected.json`).
2. Generate the transcript from it with an LLM: add hedges, consultant questions, small contradictions on purpose.
3. Generate photos per required slot with an image model (Gemini). Reuse provided photos where they fit (file names describe content).
4. Optionally TTS the transcript (Gradium) → voice-note input.

```
visits/
  visit_B_bungalow/
    photos/*.jpg
    transcript.json
    expected.json
    notes.md   # what this visit is designed to test
```

Run the suite on every prompt change → [[Metrics]]. Show one honest failure in the demo.

See [[Synthetic Visits]].
