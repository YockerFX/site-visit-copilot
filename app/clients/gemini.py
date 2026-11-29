"""Single entry point to Gemini (generate_content + v1beta decisions.create).

Every live response is cached atomically by SHA-256 hash and encrypted at rest
with Fernet (0700 dir, 0600 files; key from `CACHE_KEY`, falling back to
`GEMINI_API_KEY`) to preserve quota and guarantee deterministic replay without
storing plaintext homeowner data on disk. Logs never include prompt or input
text (only short SHA-256 hashes). Both live and offline (`MOCK_GEMINI=1`)
decision calls strictly validate and normalize questions against the exact
`v1beta` `gemini-decision-1` wire schema so malformed payloads fail fast locally
rather than returning HTTP 400 in production.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import threading
import time
import unicodedata
import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from google import genai
from google.genai import types

from app import config
from app.config import MOCK_GEMINI, MODEL_DECISION

log = logging.getLogger("gemini")

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
CACHE = _PROJECT_ROOT / "cache" / "gemini"

_client_lock = threading.Lock()
_client: genai.Client | None = None
_decisions_client: genai.Client | None = None

# Exact v1beta Decisions API limits (verified against Gemini API Docs & google-genai 3.6.1).
_MAX_QUESTIONS_PER_REQUEST = 1000
_MIN_CRITERIA_ITEMS = 2
_MAX_CRITERIA_ITEMS = 255
_MAX_OPTION_KEY_CHARS = 128
_MAX_OPTION_KEY_UTF8_BYTES = 512
_Q_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$", re.ASCII)
_ALLOWED_QUESTION_TYPES = frozenset({"noul", "choice", "score"})
_ALLOWED_QUESTION_KEYS = frozenset({"type", "instructions", "criteria"})
_ALLOWED_NOUL_CRITERIA_KEYS = frozenset({"true_description", "false_description"})
_DISALLOWED_UNICODE_CATEGORIES = frozenset({"Cc", "Cf"})
_ATOMIC_REPLACE_RETRIES = 5

_THINKING_LEVEL_MAP: dict[str, Any] = {
    name.lower(): getattr(types.ThinkingLevel, name)
    for name in ("MINIMAL", "LOW", "MEDIUM", "HIGH", "XHIGH")
    if hasattr(types, "ThinkingLevel") and hasattr(types.ThinkingLevel, name)
}

_MEDIA_RESOLUTION_NAMES: dict[str, str] = {
    "LOW": "MEDIA_RESOLUTION_LOW",
    "MEDIUM": "MEDIA_RESOLUTION_MEDIUM",
    "HIGH": "MEDIA_RESOLUTION_HIGH",
    "MEDIA_RESOLUTION_LOW": "MEDIA_RESOLUTION_LOW",
    "MEDIA_RESOLUTION_MEDIUM": "MEDIA_RESOLUTION_MEDIUM",
    "MEDIA_RESOLUTION_HIGH": "MEDIA_RESOLUTION_HIGH",
}


def _is_mock_mode() -> bool:
    if os.environ.get("MOCK_GEMINI") is not None:
        return config.is_mock_gemini()
    return MOCK_GEMINI


def _resolve_thinking_config(
    model: str,
    thinking_level: str | None,
) -> types.ThinkingConfig | None:
    """Resolve optional thinking level string into a `ThinkingConfig` for thinking-capable models."""
    if not thinking_level:
        return None
    norm = thinking_level.strip().lower()
    if not norm or norm in {"off", "none", "default"}:
        return None
    model_low = model.strip().lower()
    if model_low.startswith(("gemini-1.", "gemini-2.0", "gemini-decision")):
        return None
    level_enum = _THINKING_LEVEL_MAP.get(norm)
    if level_enum is None:
        log.warning("gemini.thinking_level unsupported value=%s model=%s", norm, model)
        return None
    return types.ThinkingConfig(thinking_level=level_enum)


def _resolve_media_resolution(media_resolution: str | None) -> Any | None:
    """Resolve `"LOW" | "MEDIUM" | "HIGH"` into `types.MediaResolution.MEDIA_RESOLUTION_*` safely."""
    if not media_resolution:
        return None
    norm = media_resolution.strip().upper()
    attr_name = _MEDIA_RESOLUTION_NAMES.get(norm)
    if not attr_name:
        log.warning("gemini.media_resolution unsupported value=%s", norm)
        return None
    enum_cls = getattr(types, "MediaResolution", None)
    if enum_cls is None:
        return None
    return getattr(enum_cls, attr_name, None)


def _build_retry_options() -> types.HttpRetryOptions:
    # 503 "high demand" and 429 occur regularly on preview models: retry in SDK.
    return types.HttpRetryOptions(attempts=4, initial_delay=1, http_status_codes=[429, 500, 503])


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = genai.Client(
                    api_key=os.environ["GEMINI_API_KEY"],
                    http_options=types.HttpOptions(
                        timeout=60_000,
                        retry_options=_build_retry_options(),
                    ),
                )
    return _client


def _get_decisions_client() -> genai.Client:
    global _decisions_client
    if _decisions_client is None:
        with _client_lock:
            if _decisions_client is None:
                _decisions_client = genai.Client(
                    api_key=os.environ["GEMINI_API_KEY"],
                    http_options=types.HttpOptions(
                        api_version="v1beta",
                        timeout=60_000,
                        retry_options=_build_retry_options(),
                    ),
                )
    return _decisions_client


def _reset_clients() -> None:
    """Reset cached Gemini client singletons (intended for test isolation)."""
    global _client, _decisions_client
    with _client_lock:
        _client = None
        _decisions_client = None


def _short_hash(text: str) -> str:
    """Return a short non-reversible SHA-256 prefix for structured logs."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _fernet() -> Fernet:
    """Derive a Fernet key for encrypted-at-rest cache entries.

    Uses `CACHE_KEY` when set, falling back to `GEMINI_API_KEY` only when
    `CACHE_KEY` is unset or empty.
    """
    key = os.environ.get("CACHE_KEY") or os.environ.get("GEMINI_API_KEY", "")
    if not key:
        raise RuntimeError(
            "CACHE_KEY (or fallback GEMINI_API_KEY) is not set (needed for encrypted cache)"
        )
    digest = hashlib.sha256(b"svc-cache:" + key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _evict_corrupt_cache(path: Path, reason: str) -> None:
    log.warning("gemini.cache corrupt_evict path=%s error=%s", path.name, reason)
    try:
        path.unlink(missing_ok=True)
    except OSError as unlink_exc:
        log.warning(
            "gemini.cache evict_failed path=%s error=%s",
            path.name,
            type(unlink_exc).__name__,
        )


def _cache_read(
    path: Path,
    *,
    require_decision_shape: bool = False,
) -> dict[str, Any] | None:
    """Read, decrypt, and validate a Fernet-encrypted cache entry.

    Returns None on cache miss, key mismatch, or legacy plaintext entry.
    """
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None

    try:
        fernet = _fernet()
    except RuntimeError:
        # no CACHE_KEY / GEMINI_API_KEY (e.g. MOCK_GEMINI=1 on a fresh machine): a miss, not a crash
        return None

    try:
        decrypted = fernet.decrypt(raw)
    except InvalidToken:
        log.warning(
            "gemini.cache unreadable path=%s (other key or legacy plaintext), treating as miss",
            path.name,
        )
        return None

    try:
        parsed = json.loads(decrypted.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        _evict_corrupt_cache(path, type(exc).__name__)
        return None

    if not isinstance(parsed, dict):
        _evict_corrupt_cache(path, f"unexpected_{type(parsed).__name__}")
        return None
    if require_decision_shape:
        answers = parsed.get("answers")
        if not isinstance(answers, dict) or not answers:
            _evict_corrupt_cache(path, "missing_or_empty_answers")
            return None
    return parsed


def _cache_write(path: Path, data: dict[str, Any]) -> None:
    """Atomically write a Fernet-encrypted cache entry (dir 0700, file 0600)."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != "nt":
        path.parent.chmod(0o700)
    token = _fernet().encrypt(json.dumps(data, ensure_ascii=False).encode("utf-8"))
    unique_suffix = f"{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex}"
    tmp_path = path.parent / f".{path.name}.{unique_suffix}.tmp"
    replaced = False
    try:
        fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(token)
            fh.flush()
        if os.name != "nt":
            os.chmod(tmp_path, 0o600)

        for attempt in range(_ATOMIC_REPLACE_RETRIES):
            try:
                os.replace(tmp_path, path)
                replaced = True
                break
            except PermissionError:
                if attempt == _ATOMIC_REPLACE_RETRIES - 1:
                    raise
                time.sleep(0.005 * (2**attempt))
        if os.name != "nt":
            path.chmod(0o600)
    finally:
        if not replaced:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError as unlink_exc:
                log.warning(
                    "gemini.cache tmp_cleanup_failed path=%s error=%s",
                    tmp_path.name,
                    type(unlink_exc).__name__,
                )


def _validate_q_id(q_id: Any) -> str:
    if not isinstance(q_id, str) or not _Q_ID_RE.fullmatch(q_id):
        raise ValueError(
            f"Invalid decision question id {q_id!r}: must be 1..64 ASCII chars matching ^[A-Za-z0-9_-]+$."
        )
    return q_id


def _validate_text_instruction_block(block: Any, q_id: str) -> dict[str, Any]:
    if not isinstance(block, Mapping):
        raise TypeError(
            f"Question {q_id!r} instruction block must be a mapping with type='text' and non-empty text."
        )
    if block.get("type") != "text":
        raise ValueError(
            f"Question {q_id!r} instruction block has unsupported type {block.get('type')!r}; expected 'text'."
        )
    text_val = block.get("text")
    if not isinstance(text_val, str) or not text_val.strip():
        raise ValueError(f"Question {q_id!r} text instruction block requires non-empty 'text'.")
    return dict(block)


def _validate_and_normalize_instructions(instructions: Any, q_id: str) -> str | dict[str, Any] | list[dict[str, Any]]:
    if isinstance(instructions, str):
        if not instructions.strip():
            raise ValueError(f"Question {q_id!r} 'instructions' must be a non-empty string.")
        return instructions
    if isinstance(instructions, Mapping):
        return _validate_text_instruction_block(instructions, q_id)
    if isinstance(instructions, Sequence) and not isinstance(instructions, (bytes, bytearray)):
        if not instructions:
            raise ValueError(f"Question {q_id!r} 'instructions' sequence must not be empty.")
        return [_validate_text_instruction_block(item, q_id) for item in instructions]
    raise ValueError(
        f"Question {q_id!r} 'instructions' must be a non-empty string or TextContent block(s)."
    )


def _validate_choice_option_key(opt_key: Any, q_id: str) -> str:
    if not isinstance(opt_key, str) or not opt_key:
        raise ValueError(f"Question {q_id!r} choice option key must be a non-empty string.")
    if len(opt_key) > _MAX_OPTION_KEY_CHARS:
        raise ValueError(
            f"Question {q_id!r} choice option key {opt_key!r} exceeds {_MAX_OPTION_KEY_CHARS} chars."
        )
    if len(opt_key.encode("utf-8")) > _MAX_OPTION_KEY_UTF8_BYTES:
        raise ValueError(
            f"Question {q_id!r} choice option key {opt_key!r} exceeds {_MAX_OPTION_KEY_UTF8_BYTES} UTF-8 bytes."
        )
    if opt_key[0].isspace() or opt_key[-1].isspace():
        raise ValueError(
            f"Question {q_id!r} choice option key {opt_key!r} must not have leading or trailing whitespace."
        )
    for ch in opt_key:
        if unicodedata.category(ch) in _DISALLOWED_UNICODE_CATEGORIES:
            raise ValueError(
                f"Question {q_id!r} choice option key {opt_key!r} contains disallowed control character {ch!r}."
            )
        if ch.isspace() and ch != " ":
            raise ValueError(
                f"Question {q_id!r} choice option key {opt_key!r} contains disallowed non-ASCII or control whitespace {ch!r}."
            )
    return opt_key


def _validate_and_normalize_single_question(q_id: str, raw_spec: Any) -> dict[str, Any]:
    if hasattr(raw_spec, "to_gemini_question_dict") and callable(raw_spec.to_gemini_question_dict):
        spec = raw_spec.to_gemini_question_dict()
    elif isinstance(raw_spec, Mapping):
        spec = dict(raw_spec)
    else:
        raise ValueError(
            f"Question {q_id!r} must be a mapping or implement to_gemini_question_dict(), got {type(raw_spec).__name__}."
        )

    if not isinstance(spec, Mapping):
        raise TypeError(
            f"Question {q_id!r} to_gemini_question_dict() must return a mapping, got {type(spec).__name__}."
        )

    unknown_keys = set(spec.keys()) - _ALLOWED_QUESTION_KEYS
    if unknown_keys:
        raise ValueError(
            f"Question {q_id!r} contains unsupported wire field(s): {sorted(unknown_keys)}."
        )

    q_type = spec.get("type")
    if not isinstance(q_type, str) or q_type not in _ALLOWED_QUESTION_TYPES:
        raise ValueError(
            f"Question {q_id!r} has invalid type {q_type!r}; expected one of {sorted(_ALLOWED_QUESTION_TYPES)}."
        )

    instructions = _validate_and_normalize_instructions(spec.get("instructions"), q_id)
    has_criteria = "criteria" in spec and spec["criteria"] is not None
    raw_criteria = spec.get("criteria")

    if q_type == "noul":
        normalized_q: dict[str, Any] = {
            "type": "noul",
            "instructions": instructions,
        }
        if has_criteria:
            if not isinstance(raw_criteria, Mapping):
                raise ValueError(
                    f"Noul question {q_id!r} 'criteria' must be a dict with optional 'true_description'/'false_description', got {type(raw_criteria).__name__}."
                )
            bad_keys = set(raw_criteria.keys()) - _ALLOWED_NOUL_CRITERIA_KEYS
            if bad_keys:
                raise ValueError(
                    f"Noul question {q_id!r} 'criteria' has unsupported key(s): {sorted(bad_keys)}."
                )
            noul_criteria: dict[str, str] = {}
            for key in ("true_description", "false_description"):
                val = raw_criteria.get(key)
                if val is None:
                    continue
                if not isinstance(val, str):
                    raise TypeError(
                        f"Noul question {q_id!r} criteria[{key!r}] must be a string, got {type(val).__name__}."
                    )
                if val.strip():
                    noul_criteria[key] = val
            if noul_criteria:
                normalized_q["criteria"] = noul_criteria
        return normalized_q

    if q_type == "choice":
        if not has_criteria or not isinstance(raw_criteria, Mapping):
            raise ValueError(
                f"Choice question {q_id!r} requires 'criteria' as a dict[str, str] with 2..255 options."
            )
        count = len(raw_criteria)
        if count < _MIN_CRITERIA_ITEMS or count > _MAX_CRITERIA_ITEMS:
            raise ValueError(
                f"Choice question {q_id!r} requires between {_MIN_CRITERIA_ITEMS} and {_MAX_CRITERIA_ITEMS} options, got {count}."
            )
        validated_pairs: list[tuple[str, str]] = []
        for opt_key, opt_desc in raw_criteria.items():
            clean_key = _validate_choice_option_key(opt_key, q_id)
            if not isinstance(opt_desc, str):
                raise TypeError(
                    f"Choice question {q_id!r} criteria[{clean_key!r}] description must be a string, got {type(opt_desc).__name__}."
                )
            validated_pairs.append((clean_key, opt_desc))
        # Match v1beta Decisions API UTF-8 byte-order sorting so cache keys & mock outputs are order-invariant.
        validated_pairs.sort(key=lambda pair: pair[0].encode("utf-8"))
        return {
            "type": "choice",
            "instructions": instructions,
            "criteria": dict(validated_pairs),
        }

    # q_type == "score"
    if (
        not has_criteria
        or not isinstance(raw_criteria, Sequence)
        or isinstance(raw_criteria, (str, bytes, bytearray, Mapping))
    ):
        raise ValueError(
            f"Score question {q_id!r} requires 'criteria' as a list[str] with 2..255 non-empty rubric levels."
        )
    count = len(raw_criteria)
    if count < _MIN_CRITERIA_ITEMS or count > _MAX_CRITERIA_ITEMS:
        raise ValueError(
            f"Score question {q_id!r} requires between {_MIN_CRITERIA_ITEMS} and {_MAX_CRITERIA_ITEMS} levels, got {count}."
        )
    levels: list[str] = []
    for idx, level in enumerate(raw_criteria):
        if not isinstance(level, str) or not level.strip():
            raise ValueError(
                f"Score question {q_id!r} criteria[{idx}] must be a non-empty string."
            )
        levels.append(level)
    return {
        "type": "score",
        "instructions": instructions,
        "criteria": levels,
    }


def compile_decision_questions(
    source: Mapping[str, Any] | Sequence[Any] | Any,
) -> dict[str, dict[str, Any]]:
    """Compile a batch, sequence, or mapping of decision questions into validated v1beta wire dicts.

    Accepts:
    - A `CompiledDecisionBatch` (duck-typed via `.questions` sequence),
    - A `Sequence[CompiledDecisionQuestion]` (duck-typed via `.q_id` and `.to_gemini_question_dict()`),
    - A `Mapping[str, Mapping[str, Any] | CompiledDecisionQuestion]`.

    Raises `ValueError` on duplicate `q_id`s or any violation of the live
    `v1beta` `decisions.create` schema.
    """
    if isinstance(source, (str, bytes, bytearray)):
        raise TypeError("Decision questions cannot be a raw string or bytes.")

    raw_items: list[tuple[Any, Any]] = []
    if isinstance(source, Mapping):
        raw_items = list(source.items())
    elif hasattr(source, "questions") and not isinstance(source, type):
        batch_questions = source.questions
        if isinstance(batch_questions, Mapping):
            raw_items = list(batch_questions.items())
        elif isinstance(batch_questions, Sequence) and not isinstance(
            batch_questions, (str, bytes, bytearray)
        ):
            for idx, q in enumerate(batch_questions):
                if not hasattr(q, "q_id"):
                    raise ValueError(
                        f"Batch question at index {idx} is missing required 'q_id' attribute."
                    )
                raw_items.append((q.q_id, q))
        else:
            raise TypeError("Object '.questions' attribute must be a sequence or mapping.")
    elif isinstance(source, Sequence):
        for idx, q in enumerate(source):
            if not hasattr(q, "q_id"):
                raise ValueError(
                    f"Question at index {idx} is missing required 'q_id' attribute."
                )
            raw_items.append((q.q_id, q))
    else:
        raise ValueError(
            f"Unsupported questions container {type(source).__name__}; expected mapping, sequence, or batch."
        )

    if not raw_items:
        raise ValueError("decisions.create requires at least one question.")
    if len(raw_items) > _MAX_QUESTIONS_PER_REQUEST:
        raise ValueError(
            f"decisions.create supports at most {_MAX_QUESTIONS_PER_REQUEST} questions, got {len(raw_items)}."
        )

    compiled: dict[str, dict[str, Any]] = {}
    for raw_q_id, raw_spec in raw_items:
        q_id = _validate_q_id(raw_q_id)
        if q_id in compiled:
            raise ValueError(f"Duplicate decision question id: {q_id!r}.")
        compiled[q_id] = _validate_and_normalize_single_question(q_id, raw_spec)
    return compiled


def validate_and_normalize_questions(
    questions: Mapping[str, Any] | Sequence[Any] | Any,
) -> dict[str, dict[str, Any]]:
    """Validate and normalize decision questions against the exact `v1beta` wire schema."""
    return compile_decision_questions(questions)


def _infer_attachment_mime(data: bytes) -> str:
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if len(data) >= 12 and data[4:8] == b"ftyp" and any(
        b in data[8:24] for b in (b"heic", b"heix", b"mif1")
    ):
        return "image/heic"
    return "image/jpeg"


def build_decision_media_block(data: bytes, mime_type: str) -> dict[str, Any]:
    """Build an inline Decisions API content block (`image`, `document`, `audio`, or `video`)."""
    encoded = base64.b64encode(data).decode("ascii")
    if mime_type == "application/pdf" or mime_type.startswith("application/"):
        block_type = "document"
    elif mime_type.startswith("audio/"):
        block_type = "audio"
    elif mime_type.startswith("video/"):
        block_type = "video"
    else:
        block_type = "image"
    return {"type": block_type, "data": encoded, "mime_type": mime_type}


def _normalize_decision_input(
    input_content: str | Sequence[Mapping[str, Any]],
) -> str | list[dict[str, Any]]:
    if isinstance(input_content, str):
        return input_content
    normalized: list[dict[str, Any]] = []
    for item in input_content:
        block = dict(item)
        raw_data = block.get("data")
        if isinstance(raw_data, (bytes, bytearray)):
            block["data"] = base64.b64encode(bytes(raw_data)).decode("ascii")
        normalized.append(block)
    return normalized


_LOG_MIME_RE = re.compile(r"[a-z]+/[a-z0-9.+-]{1,40}")


def _summarize_input_for_log(input_content: str | Sequence[Mapping[str, Any]]) -> str:
    """Summarize decision input for structured logs using only lengths and short hashes."""
    if isinstance(input_content, str):
        return f"text(len={len(input_content)}, sha256={_short_hash(input_content)})"
    parts: list[str] = []
    for item in input_content:
        # Caller-controlled strings never reach the log verbatim: allow-listed type, shape-checked mime.
        raw_type = str(item.get("type", "unknown"))
        block_type = raw_type if raw_type in {"text", "image", "document", "audio", "video"} else "other"
        if block_type == "text":
            text_val = str(item.get("text", ""))
            parts.append(f"text(len={len(text_val)}, sha256={_short_hash(text_val)})")
        else:
            raw_mime = str(item.get("mime_type", "unknown"))
            mime = raw_mime if _LOG_MIME_RE.fullmatch(raw_mime) else "other"
            data_val = item.get("data")
            data_len = len(data_val) if isinstance(data_val, (str, bytes, bytearray)) else 0
            parts.append(f"{block_type}(mime={mime}, b64_len={data_len})")
    return "[" + ", ".join(parts) + "]"


def _decision_cache_path(
    resolved_model: str,
    normalized_input: str | list[dict[str, Any]],
    normalized_questions: Mapping[str, Mapping[str, Any]],
) -> tuple[Path, str]:
    payload = {
        "op": "decisions.create",
        "model": resolved_model,
        "input": normalized_input,
        "questions": normalized_questions,
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()
    return CACHE / f"decide_{digest}.json", digest


def _serialize_decision_response(
    resp: Any,
    resolved_model: str,
    latency_ms: int,
) -> dict[str, Any]:
    raw_answers = getattr(resp, "answers", None) or {}
    answers: dict[str, Any] = {}
    for q_id, ans in raw_answers.items():
        if hasattr(ans, "model_dump"):
            answers[q_id] = ans.model_dump(mode="json", exclude_none=True)
        elif isinstance(ans, Mapping):
            answers[q_id] = dict(ans)
        else:
            answers[q_id] = ans

    raw_usage = getattr(resp, "usage", None)
    if raw_usage is None:
        usage_dict: dict[str, Any] = {}
    elif hasattr(raw_usage, "model_dump"):
        usage_dict = raw_usage.model_dump(mode="json", exclude_none=True)
    elif isinstance(raw_usage, Mapping):
        usage_dict = dict(raw_usage)
    else:
        usage_dict = {}

    raw_feedback = getattr(resp, "prompt_feedback", None)
    feedback_dict: dict[str, Any] | None = None
    if raw_feedback is not None:
        if hasattr(raw_feedback, "model_dump"):
            dumped = raw_feedback.model_dump(mode="json", exclude_none=True)
            feedback_dict = dumped if dumped else None
        elif isinstance(raw_feedback, Mapping):
            dumped = dict(raw_feedback)
            feedback_dict = dumped if dumped else None

    if not answers:
        log.warning(
            "gemini.decide empty_answers model=%s block_reason=%s",
            resolved_model,
            # Only the block reason: prompt feedback can echo prompt fragments.
            (feedback_dict or {}).get("block_reason"),
        )

    input_tokens = int(usage_dict.get("total_input_tokens") or 0)
    output_tokens = int(usage_dict.get("total_output_tokens") or 0)
    total_tokens = int(usage_dict.get("total_tokens") or (input_tokens + output_tokens))

    payload: dict[str, Any] = {
        "model": resolved_model,
        "answers": answers,
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "total_input_tokens": input_tokens,
            "total_output_tokens": output_tokens,
        },
        "latency_ms": latency_ms,
        "cached": False,
        "mock": False,
    }
    if feedback_dict is not None:
        payload["prompt_feedback"] = feedback_dict
    return payload


def _distribute_mock_probabilities(
    keys: Sequence[str],
    winner_idx: int,
    winner_p: float,
) -> dict[str, float]:
    rem = round(1.0 - winner_p, 4)
    other_count = len(keys) - 1
    base_other = round(rem / other_count, 4)
    probs: dict[str, float] = {}
    assigned = 0.0
    last_other_idx = len(keys) - 2 if winner_idx == len(keys) - 1 else len(keys) - 1
    for idx, key in enumerate(keys):
        if idx == winner_idx:
            probs[key] = winner_p
        elif idx == last_other_idx:
            probs[key] = round(max(0.0, rem - assigned), 4)
        else:
            probs[key] = base_other
            assigned = round(assigned + base_other, 4)
    return probs


def _mock_decision_response(
    resolved_model: str,
    normalized_input: str | list[dict[str, Any]],
    normalized_questions: Mapping[str, Mapping[str, Any]],
    seed_digest: str,
) -> dict[str, Any]:
    """Synthesize deterministic calibrated mock answers matching exact v1beta schemas."""
    answers: dict[str, dict[str, Any]] = {}
    for q_id, q_spec in normalized_questions.items():
        q_type = q_spec["type"]
        instructions_key = json.dumps(
            q_spec["instructions"], sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        # Seeded on the question only (not the whole decision input), so unrelated pipeline changes
        # do not reroll every mock answer and offline eval numbers stay comparable across commits.
        q_hash = hashlib.sha256(f"{q_id}:{instructions_key}".encode()).digest()

        if q_type == "choice":
            # criteria is guaranteed dict[str, str] with 2..255 keys already sorted by UTF-8 bytes.
            options = list(q_spec["criteria"].keys())
            winner_idx = q_hash[0] % len(options)
            winner_p = round(0.72 + (q_hash[1] % 21) / 100.0, 4)
            probs = _distribute_mock_probabilities(options, winner_idx, winner_p)
            # Ties break to the alphabetically first key in UTF-8 byte order (matching live API).
            winner = max(options, key=lambda opt: probs[opt])
            answers[q_id] = {
                "type": "choice",
                "choice": winner,
                "probabilities": probs,
                "confidence": probs[winner],
            }
        elif q_type == "score":
            # criteria is guaranteed list[str] with 2..255 non-empty level descriptions.
            levels = list(q_spec["criteria"])
            level_keys = [str(idx) for idx in range(len(levels))]
            legend = {str(idx): desc for idx, desc in enumerate(levels)}
            winner_idx = q_hash[0] % len(levels)
            winner_p = round(0.70 + (q_hash[1] % 25) / 100.0, 4)
            probs = _distribute_mock_probabilities(level_keys, winner_idx, winner_p)
            expected_score = round(sum(int(k) * p for k, p in probs.items()), 4)
            answers[q_id] = {
                "type": "score",
                "score": expected_score,
                "legend": legend,
                "probabilities": probs,
                "confidence": max(probs.values()),
            }
        else:
            # Binary calibrated `noul` in [0.01, 0.99]
            noul_val = round(0.10 + (q_hash[0] % 81) / 100.0, 4)
            answers[q_id] = {
                "type": "noul",
                "noul": noul_val,
                "confidence": round(max(noul_val, 1.0 - noul_val), 4),
            }

    approx_chars = (
        len(normalized_input)
        if isinstance(normalized_input, str)
        else sum(
            len(str(b.get("text", ""))) if b.get("type") == "text" else 1024
            for b in normalized_input
        )
    )
    est_tokens = max(16, approx_chars // 4)
    return {
        "model": resolved_model,
        "answers": answers,
        "usage": {
            "input_tokens": est_tokens,
            "output_tokens": 0,
            "total_tokens": est_tokens,
            "total_input_tokens": est_tokens,
            "total_output_tokens": 0,
        },
        "latency_ms": 1,
        "cached": False,
        "mock": True,
    }


def decide(
    input_content: str | Sequence[Mapping[str, Any]],
    questions: Mapping[str, Any] | Sequence[Any] | Any,
    model: str | None = None,
) -> dict[str, Any]:
    """Evaluate a batch of calibrated decision questions via `v1beta` `decisions.create`.

    Validates and normalizes `questions` against the exact `v1beta` schema BEFORE
    cache lookup and BEFORE mock mode. Accepts raw wire dicts, `CompiledDecisionQuestion`
    objects (via `.to_gemini_question_dict()`), or a `CompiledDecisionBatch`.

    Returns a JSON-serializable dict with keys `model`, `answers`, `usage`
    (`input_tokens`, `output_tokens=0`, `total_tokens`), `latency_ms`, `cached`, and `mock`.
    """
    normalized_questions = validate_and_normalize_questions(questions)
    resolved_model = model or MODEL_DECISION
    normalized_input = _normalize_decision_input(input_content)
    cache_path, digest = _decision_cache_path(resolved_model, normalized_input, normalized_questions)
    input_summary = _summarize_input_for_log(normalized_input)

    cached_payload = _cache_read(cache_path, require_decision_shape=True)
    if cached_payload is not None:
        cached_payload["cached"] = True
        log.info(
            "gemini.decide cache_hit model=%s questions=%d input=%s",
            resolved_model,
            len(normalized_questions),
            input_summary,
        )
        return cached_payload

    if _is_mock_mode():
        mock_payload = _mock_decision_response(
            resolved_model, normalized_input, normalized_questions, digest
        )
        log.info(
            "gemini.decide mock model=%s questions=%d input=%s output_tokens=0",
            resolved_model,
            len(normalized_questions),
            input_summary,
        )
        return mock_payload

    t0 = time.perf_counter()
    resp = _get_decisions_client().decisions.create(
        model=resolved_model,
        input=normalized_input,
        questions=normalized_questions,
    )
    latency_ms = int((time.perf_counter() - t0) * 1000)
    payload = _serialize_decision_response(resp, resolved_model, latency_ms)

    log.info(
        "gemini.decide model=%s questions=%d input=%s input_tokens=%d output_tokens=%d latency_ms=%d",
        resolved_model,
        len(normalized_questions),
        input_summary,
        payload["usage"]["input_tokens"],
        payload["usage"]["output_tokens"],
        latency_ms,
    )

    if isinstance(payload.get("answers"), dict) and payload["answers"]:
        _cache_write(cache_path, payload)
    return payload


async def decide_async(
    input_content: str | Sequence[Mapping[str, Any]],
    questions: Mapping[str, Any] | Sequence[Any] | Any,
    model: str | None = None,
    *,
    semaphore: asyncio.Semaphore | None = None,
) -> dict[str, Any]:
    """Async wrapper for `v1beta` `decisions.create`, ready for parallel `Semaphore(8)` triage."""
    normalized_questions = validate_and_normalize_questions(questions)
    resolved_model = model or MODEL_DECISION
    normalized_input = _normalize_decision_input(input_content)
    cache_path, digest = _decision_cache_path(resolved_model, normalized_input, normalized_questions)
    input_summary = _summarize_input_for_log(normalized_input)

    cached_payload = await asyncio.to_thread(
        _cache_read, cache_path, require_decision_shape=True
    )
    if cached_payload is not None:
        cached_payload["cached"] = True
        log.info(
            "gemini.decide_async cache_hit model=%s questions=%d input=%s",
            resolved_model,
            len(normalized_questions),
            input_summary,
        )
        return cached_payload

    if _is_mock_mode():
        mock_payload = _mock_decision_response(
            resolved_model, normalized_input, normalized_questions, digest
        )
        log.info(
            "gemini.decide_async mock model=%s questions=%d input=%s output_tokens=0",
            resolved_model,
            len(normalized_questions),
            input_summary,
        )
        return mock_payload

    async def _invoke() -> dict[str, Any]:
        t0 = time.perf_counter()
        resp = await _get_decisions_client().aio.decisions.create(
            model=resolved_model,
            input=normalized_input,
            questions=normalized_questions,
        )
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return _serialize_decision_response(resp, resolved_model, latency_ms)

    if semaphore is not None:
        async with semaphore:
            payload = await _invoke()
    else:
        payload = await _invoke()

    log.info(
        "gemini.decide_async model=%s questions=%d input=%s input_tokens=%d output_tokens=%d latency_ms=%d",
        resolved_model,
        len(normalized_questions),
        input_summary,
        payload["usage"]["input_tokens"],
        payload["usage"]["output_tokens"],
        payload["latency_ms"],
    )

    if isinstance(payload.get("answers"), dict) and payload["answers"]:
        await asyncio.to_thread(_cache_write, cache_path, payload)
    return payload


def generate_json(
    model: str,
    prompt: str,
    images: Sequence[bytes] = (),
    schema: Any = None,
    mime_types: Sequence[str] | None = None,
    thinking_level: str | None = None,
    media_resolution: str | None = None,
) -> dict[str, Any]:
    """Prompt + optional binary attachments (JPEG/PNG/WEBP/HEIC/PDF) -> JSON."""
    if mime_types is not None and len(mime_types) != len(images):
        raise ValueError(
            f"mime_types length ({len(mime_types)}) must match images length ({len(images)})."
        )
    resolved_mimes = (
        list(mime_types)
        if mime_types is not None
        else [_infer_attachment_mime(img) for img in images]
    )
    norm_level = (thinking_level or "").strip().lower()
    norm_mr = (media_resolution or "").strip().upper()

    h = hashlib.sha256()
    schema_json = json.dumps(schema.model_json_schema() if schema else None, sort_keys=True)
    for part in (model, prompt, schema_json, f"tl={norm_level}", f"mr={norm_mr}"):
        h.update(part.encode("utf-8"))
    for img, mime in zip(images, resolved_mimes, strict=True):
        h.update(mime.encode("utf-8"))
        h.update(img)

    path = CACHE / f"{h.hexdigest()}.json"
    cached = _cache_read(path, require_decision_shape=False)
    if cached is not None:
        return cached
    if _is_mock_mode():
        raise RuntimeError(f"MOCK_GEMINI=1, but no cache entry for this call ({path.name})")

    contents: list[Any] = [
        types.Part.from_bytes(data=img, mime_type=mime)
        for img, mime in zip(images, resolved_mimes, strict=True)
    ] + [prompt]

    cfg_kwargs: dict[str, Any] = {
        "response_mime_type": "application/json",
        "response_schema": schema,
    }
    thinking_cfg = _resolve_thinking_config(model, thinking_level)
    if thinking_cfg is not None:
        cfg_kwargs["thinking_config"] = thinking_cfg
    media_res_cfg = _resolve_media_resolution(media_resolution)
    if media_res_cfg is not None:
        cfg_kwargs["media_resolution"] = media_res_cfg

    t0 = time.perf_counter()
    resp = _get_client().models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(**cfg_kwargs),
    )
    latency_ms = int((time.perf_counter() - t0) * 1000)
    log.info(
        "gemini.generate_json model=%s thinking=%s media_res=%s prompt_sha256=%s attachments=%d mimes=%s latency_ms=%d",
        model,
        norm_level or "default",
        norm_mr or "default",
        _short_hash(prompt),
        len(images),
        resolved_mimes,
        latency_ms,
    )
    if not resp.text:
        raise RuntimeError(f"Gemini generate_content returned empty text for model={model}")
    data = json.loads(resp.text)
    if isinstance(data, dict):
        _cache_write(path, data)
    else:
        log.warning(
            "gemini.generate_json non_object_response model=%s type=%s (not cached)",
            model,
            type(data).__name__,
        )
    return data


async def generate_json_async(
    model: str,
    prompt: str,
    images: Sequence[bytes] = (),
    schema: Any = None,
    mime_types: Sequence[str] | None = None,
    *,
    thinking_level: str | None = None,
    media_resolution: str | None = None,
    semaphore: asyncio.Semaphore | None = None,
) -> dict[str, Any]:
    """Run `generate_json` in a worker thread with optional concurrency semaphore."""

    async def _run() -> dict[str, Any]:
        return await asyncio.to_thread(
            generate_json,
            model,
            prompt,
            images,
            schema,
            mime_types,
            thinking_level=thinking_level,
            media_resolution=media_resolution,
        )

    if semaphore is not None:
        async with semaphore:
            return await _run()
    return await _run()
