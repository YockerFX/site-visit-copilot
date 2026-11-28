"""Single entry point to Gemini. Every response is cached by hash: preserves quota
(hackathon account abuse rule) and serves as demo fallback (MOCK_GEMINI=1).
Cache entries can contain facts from homeowner conversations, so they are encrypted at rest
(Fernet, key derived from GEMINI_API_KEY) and logs never contain prompt text."""

import base64
import hashlib
import json
import logging
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from google import genai
from google.genai import types

from app.config import MOCK_GEMINI, THINKING_LEVEL

log = logging.getLogger("gemini")
CACHE = Path("cache/gemini")
_THINKING_LEVELS = frozenset({"MINIMAL", "LOW", "MEDIUM", "HIGH", "XHIGH"})
_client = None


def _get_client():
    global _client
    if _client is None:
        # 503 "high demand" occurs regularly on preview models: retry in SDK, timeout against hanging calls
        retry = types.HttpRetryOptions(attempts=4, initial_delay=1, http_status_codes=[429, 500, 503])
        _client = genai.Client(
            api_key=os.environ["GEMINI_API_KEY"],
            http_options=types.HttpOptions(timeout=60_000, retry_options=retry),
        )
    return _client


def _fernet() -> Fernet:
    # ponytail: key derived from the API key, rotating the key invalidates the cache (it is only a cache)
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set (needed to decrypt the cache)")
    digest = hashlib.sha256(b"svc-cache:" + key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _cache_read(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(_fernet().decrypt(path.read_bytes()))
    except InvalidToken:
        log.warning("gemini cache entry %s unreadable (other key or legacy plaintext), refetching", path.name)
        return None


def _cache_write(path: Path, data: dict) -> None:
    CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
    CACHE.chmod(0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(_fernet().encrypt(json.dumps(data, ensure_ascii=False).encode()))


def _thinking_level() -> str | None:
    if not THINKING_LEVEL:
        return None
    level = THINKING_LEVEL.strip().upper()
    if level not in _THINKING_LEVELS:
        allowed = ", ".join(sorted(_THINKING_LEVELS))
        raise ValueError(f"Unsupported THINKING_LEVEL (expected: {allowed})")
    return level


def generate_json(model: str, prompt: str, images: list[bytes] = (), schema=None) -> dict:
    """Prompt + optional images -> JSON (according to Pydantic schema, if provided)."""
    level = _thinking_level()
    h = hashlib.sha256()
    for part in (model, prompt, json.dumps(schema.model_json_schema() if schema else None)):
        h.update(part.encode())
    if level is not None:
        h.update(f"thinking_level={level}".encode())
    for img in images:
        h.update(img)
    path = CACHE / f"{h.hexdigest()}.bin"
    cached = _cache_read(path)
    if cached is not None:
        return cached
    if MOCK_GEMINI:
        raise RuntimeError(f"MOCK_GEMINI=1, but no cache entry for this call ({path.name})")

    # ponytail: all images declared as JPEG; only handle PNG/HEIC if they show up
    contents = [types.Part.from_bytes(data=img, mime_type="image/jpeg") for img in images] + [prompt]
    thinking = types.ThinkingConfig(thinking_level=level) if level is not None else None
    resp = _get_client().models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=schema,
            thinking_config=thinking,
        ),
    )
    log.info("gemini model=%s call=%s images=%d", model, path.stem[:12], len(images))
    if not resp.text:
        raise RuntimeError(f"Gemini returned empty text for model={model}")
    data = json.loads(resp.text)
    _cache_write(path, data)
    return data
