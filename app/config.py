"""Centralized application configuration loaded cleanly from environment and optional `.env`."""

from __future__ import annotations

import os
import re
from pathlib import Path

_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})


def parse_env_line(line: str) -> tuple[str, str] | None:
    """Parse a single `.env` line supporting both `KEY=VALUE` and `KEY: VALUE` syntax."""
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None
    if stripped.startswith("export "):
        stripped = stripped[7:].strip()

    sep_idx = -1
    for sep in ("=", ":"):
        idx = stripped.find(sep)
        if idx > 0 and _ENV_KEY_RE.match(stripped[:idx].strip()) and (sep_idx == -1 or idx < sep_idx):
            sep_idx = idx

    if sep_idx == -1:
        return None

    key = stripped[:sep_idx].strip()
    value = stripped[sep_idx + 1 :].strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        value = value[1:-1]
    return key, value


def load_dotenv_file(env_path: Path, *, override: bool = False) -> int:
    """Load key/value pairs from `env_path` into `os.environ` without logging or printing values."""
    if not env_path.is_file():
        return 0
    loaded = 0
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        parsed = parse_env_line(raw_line)
        if parsed is None:
            continue
        key, value = parsed
        if override or key not in os.environ:
            os.environ[key] = value
            loaded += 1
    return loaded


def _bootstrap_env() -> None:
    project_root = Path(__file__).resolve().parent.parent
    candidates = [project_root / ".env"]
    cwd_env = Path.cwd() / ".env"
    if cwd_env.resolve() != candidates[0].resolve():
        candidates.append(cwd_env)
    for candidate in candidates:
        load_dotenv_file(candidate, override=False)


_bootstrap_env()


def _parse_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _parse_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in _TRUE_VALUES


# Gemini model registry (3-tier routing). Verify live access with: scripts/gemini_check.py
MODEL_DECISION: str = os.environ.get("MODEL_DECISION", "gemini-decision-1")
MODEL_VISION_FAST: str = os.environ.get("MODEL_VISION_FAST", "gemini-4-hydrogen")
MODEL_VISION: str = os.environ.get("MODEL_VISION", MODEL_VISION_FAST)
MODEL_OCR: str = os.environ.get("MODEL_OCR", "gemini-4-neon")
MODEL_FAST: str = os.environ.get("MODEL_FAST", "gemini-3.8-flash")
MODEL_LIVE: str = os.environ.get("MODEL_LIVE", "gemini-3.8-live")
GEMINI_THINKING_LEVEL: str = os.environ.get("GEMINI_THINKING_LEVEL", "low")

MOCK_GEMINI: bool = _parse_bool("MOCK_GEMINI", False)


def is_mock_gemini() -> bool:
    """Return whether Gemini calls should stay mocked, re-read dynamically for tests."""
    return _parse_bool("MOCK_GEMINI", False)

# Source of facts for photos and transcripts: "ai_layer" (our quote-grounded extraction runs in
# addition to the deterministic D2 path) or "native" (D2 path only).
_FACT_SOURCES = frozenset({"ai_layer", "native"})
FACT_SOURCE: str = os.environ.get("FACT_SOURCE", "ai_layer").strip().lower()


def get_fact_source() -> str:
    """Return the active fact source, re-read from the environment so tests can switch it."""
    raw = os.environ.get("FACT_SOURCE", FACT_SOURCE).strip().lower()
    return raw if raw in _FACT_SOURCES else "ai_layer"


# ClickHouse settings (SQL credentials only; Control Plane keys stay out of runtime)
CLICKHOUSE_HOST: str = os.environ.get("CLICKHOUSE_HOST", "").strip()
CLICKHOUSE_HTTP_PORT: int = _parse_int("CLICKHOUSE_HTTP_PORT", 8443)
CLICKHOUSE_USER: str = os.environ.get("CLICKHOUSE_USER", "default").strip() or "default"
CLICKHOUSE_PASSWORD: str = os.environ.get("CLICKHOUSE_PASSWORD", "")
CLICKHOUSE_DATABASE: str = os.environ.get("CLICKHOUSE_DATABASE", "default").strip() or "default"
CLICKHOUSE_SECURE: bool = _parse_bool("CLICKHOUSE_SECURE", True)
CLICKHOUSE_MODE: str = os.environ.get("CLICKHOUSE_MODE", "auto").strip().lower() or "auto"

# Upload size limits
MAX_IMAGE_UPLOAD_BYTES: int = 15 * 1024 * 1024
MAX_AUDIO_UPLOAD_BYTES: int = 25 * 1024 * 1024
