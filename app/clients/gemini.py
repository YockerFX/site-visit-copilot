"""Einziger Zugang zu Gemini. Jede Antwort wird per Hash gecacht: schont das Kontingent
(Missbrauchsregel der Hackathon-Accounts) und dient als Demo-Fallback (MOCK_GEMINI=1)."""

import hashlib
import json
import logging
import os
from pathlib import Path

from google import genai
from google.genai import types

from app.config import MOCK_GEMINI

log = logging.getLogger("gemini")
CACHE = Path("cache/gemini")
_client = None


def _get_client():
    global _client
    if _client is None:
        # 503 "high demand" kommt bei den Preview-Modellen regelmäßig: Retry im SDK, Timeout gegen hängende Calls
        retry = types.HttpRetryOptions(attempts=4, initial_delay=1, http_status_codes=[429, 500, 503])
        _client = genai.Client(
            api_key=os.environ["GEMINI_API_KEY"],
            http_options=types.HttpOptions(timeout=60_000, retry_options=retry),
        )
    return _client


def generate_json(model: str, prompt: str, images: list[bytes] = (), schema=None) -> dict:
    """Prompt + optionale Bilder -> JSON (gemäß Pydantic-Schema, falls angegeben)."""
    h = hashlib.sha256()
    for part in (model, prompt, json.dumps(schema.model_json_schema() if schema else None)):
        h.update(part.encode())
    for img in images:
        h.update(img)
    path = CACHE / f"{h.hexdigest()}.json"
    if path.exists():
        return json.loads(path.read_text())
    if MOCK_GEMINI:
        raise RuntimeError(f"MOCK_GEMINI=1, aber kein Cache-Eintrag für diesen Call ({path.name})")

    # ponytail: alle Bilder als JPEG deklariert; PNG/HEIC erst behandeln, wenn sie auftauchen
    contents = [types.Part.from_bytes(data=img, mime_type="image/jpeg") for img in images] + [prompt]
    resp = _get_client().models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=schema),
    )
    log.info("gemini model=%s prompt=%r images=%d", model, prompt[:80], len(images))
    data = json.loads(resp.text)
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False))
    return data
