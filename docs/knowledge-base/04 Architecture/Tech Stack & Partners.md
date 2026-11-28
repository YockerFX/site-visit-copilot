---
tags: [architecture, tooling]
---
# Tech Stack & Partners

| Partner | Use | Notes |
| --- | --- | --- |
| **Google DeepMind (Gemini)** | Photo classify/extract, cross-check, generate test images | Structured Outputs follow JSON Schema, work with Pydantic/Zod ([docs](https://ai.google.dev/gemini-api/docs/interactions/structured-output)). Bboxes `[ymin, xmin, ymax, xmax]` on 0–1000 → rescale for UI. `media_resolution` = more tokens/image for fine text (meter labels). Images tiled 768×768, 258 tokens/tile ([docs](https://ai.google.dev/gemini-api/docs/image-understanding?authuser=7)). Flash for per-photo (parallel), stronger model for reconcile. |
| **Gradium** | Voice notes STT; TTS to turn transcripts into test audio | Streaming STT/TTS via WebSocket/REST; Python CLI: `uvx gradium stt audio.wav --json` (timestamps) ([PyPI](https://pypi.org/project/gradium/0.5.7/)) |
| **Vonage** | Ask homeowner for missing photo/answer | SMS with upload link = simplest convincing demo |
| **Tavily** | Rule lookups (grid operator, asbestos) | Optional; static rules file is more reliable in a demo |
| **ClickHouse** | Store checklists, evidence, eval results | Optional; SQLite/JSON is fine |
| **Aikido** | Security scanning | Quick win for "handles customer data safely" |

## Implementation sketch
- Backend: Python + FastAPI, Pydantic models per fact category, asyncio for parallel photo calls.
- Frontend: simple React/Next or Streamlit; checklist view with status chips + evidence panel (image with bbox overlay, transcript quote).
- Eval: `python eval.py visits/` → prints [[Metrics]] table.
