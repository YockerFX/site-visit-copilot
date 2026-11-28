"""Single entry point to Gemini (generate_content + v1beta decisions.create).

Every live response is cached by SHA-256 hash to preserve quota and guarantee
deterministic replay. Under MOCK_GEMINI=1, `decide()` returns deterministic
calibrated mock probabilities (`output_tokens=0`) so offline tests pass cleanly.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types

from app.config import MOCK_GEMINI, MODEL_DECISION

log = logging.getLogger("gemini")
CACHE = Path("cache/gemini")
_client: genai.Client | None = None
_decisions_client: genai.Client | None = None


def _is_mock_mode() -> bool:
    env_val = os.environ.get("MOCK_GEMINI")
    if env_val is not None:
        return env_val == "1"
    return MOCK_GEMINI


def _build_retry_options() -> types.HttpRetryOptions:
    # 503 "high demand" and 429 occur regularly on preview models: retry in SDK.
    return types.HttpRetryOptions(attempts=4, initial_delay=1, http_status_codes=[429, 500, 503])


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client(
            api_key=os.environ["GEMINI_API_KEY"],
            http_options=types.HttpOptions(timeout=60_000, retry_options=_build_retry_options()),
        )
    return _client


def _get_decisions_client() -> genai.Client:
    global _decisions_client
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


def _summarize_input_for_log(input_content: str | Sequence[Mapping[str, Any]]) -> str:
    """Summarize decision input for structured logs while stripping all inline media bytes."""
    if isinstance(input_content, str):
        preview = input_content.replace("\n", " ")[:80]
        return f"text(len={len(input_content)}, preview={preview!r})"
    parts: list[str] = []
    for item in input_content:
        block_type = str(item.get("type", "unknown"))
        if block_type == "text":
            text_val = str(item.get("text", ""))
            parts.append(f"text(len={len(text_val)})")
        else:
            mime = str(item.get("mime_type", "unknown"))
            data_val = item.get("data")
            data_len = len(data_val) if isinstance(data_val, (str, bytes, bytearray)) else 0
            parts.append(f"{block_type}(mime={mime}, b64_len={data_len})")
    return "[" + ", ".join(parts) + "]"


def _decision_cache_path(
    resolved_model: str,
    normalized_input: str | list[dict[str, Any]],
    questions: Mapping[str, Mapping[str, Any]],
) -> tuple[Path, str]:
    payload = {
        "op": "decisions.create",
        "model": resolved_model,
        "input": normalized_input,
        "questions": {k: dict(v) for k, v in questions.items()},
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

    input_tokens = int(usage_dict.get("total_input_tokens") or 0)
    output_tokens = int(usage_dict.get("total_output_tokens") or 0)
    total_tokens = int(usage_dict.get("total_tokens") or (input_tokens + output_tokens))

    return {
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


def _mock_decision_response(
    resolved_model: str,
    normalized_input: str | list[dict[str, Any]],
    questions: Mapping[str, Mapping[str, Any]],
    seed_digest: str,
) -> dict[str, Any]:
    """Synthesize deterministic calibrated mock answers for `noul`, `choice`, and `score`."""
    answers: dict[str, dict[str, Any]] = {}
    for q_id, q_spec in questions.items():
        q_type = str(q_spec.get("type", "noul")).lower()
        q_hash = hashlib.sha256(
            f"{seed_digest}:{q_id}:{q_spec.get('instructions', '')}".encode()
        ).digest()

        if q_type == "choice":
            criteria = q_spec.get("criteria")
            if isinstance(criteria, Mapping) and criteria:
                options = [str(k) for k in criteria]
            elif isinstance(criteria, Sequence) and not isinstance(criteria, (str, bytes)):
                options = [str(opt) for opt in criteria if str(opt)]
            else:
                options = ["option_a", "option_b"]

            winner_idx = q_hash[0] % len(options)
            if len(options) == 1:
                probs = {options[0]: 1.0}
            else:
                winner_p = round(0.72 + (q_hash[1] % 21) / 100.0, 4)
                rem = round(1.0 - winner_p, 4)
                other_count = len(options) - 1
                base_other = round(rem / other_count, 4)
                probs = {}
                assigned = 0.0
                for idx, opt in enumerate(options):
                    if idx == winner_idx:
                        probs[opt] = winner_p
                    elif idx == len(options) - 1 or (
                        winner_idx == len(options) - 1 and idx == len(options) - 2
                    ):
                        probs[opt] = round(max(0.0, rem - assigned), 4)
                    else:
                        probs[opt] = base_other
                        assigned = round(assigned + base_other, 4)
            winner = options[winner_idx]
            answers[q_id] = {
                "type": "choice",
                "choice": winner,
                "probabilities": probs,
                "confidence": probs[winner],
            }
        elif q_type == "score":
            criteria = q_spec.get("criteria")
            if isinstance(criteria, Sequence) and not isinstance(criteria, (str, bytes)) and criteria:
                levels = [str(item) for item in criteria]
            elif isinstance(criteria, Mapping) and criteria:
                levels = [str(v) for _, v in sorted(criteria.items(), key=lambda kv: str(kv[0]))]
            else:
                levels = ["Low", "Medium", "High"]

            winner_idx = q_hash[0] % len(levels)
            legend = {str(idx): desc for idx, desc in enumerate(levels) if desc}
            if len(levels) == 1:
                probs = {"0": 1.0}
            else:
                winner_p = round(0.70 + (q_hash[1] % 25) / 100.0, 4)
                rem = round(1.0 - winner_p, 4)
                other_count = len(levels) - 1
                base_other = round(rem / other_count, 4)
                probs = {}
                assigned = 0.0
                for idx in range(len(levels)):
                    key = str(idx)
                    if idx == winner_idx:
                        probs[key] = winner_p
                    elif idx == len(levels) - 1 or (
                        winner_idx == len(levels) - 1 and idx == len(levels) - 2
                    ):
                        probs[key] = round(max(0.0, rem - assigned), 4)
                    else:
                        probs[key] = base_other
                        assigned = round(assigned + base_other, 4)
            expected_score = round(sum(int(k) * p for k, p in probs.items()), 4)
            answers[q_id] = {
                "type": "score",
                "score": expected_score,
                "legend": legend,
                "probabilities": probs,
                "confidence": max(probs.values()),
            }
        else:
            # Default: binary calibrated `noul` in [0.01, 0.99]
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
    questions: Mapping[str, Mapping[str, Any]],
    model: str | None = None,
) -> dict[str, Any]:
    """Evaluate a batch of calibrated decision questions via `v1beta` `decisions.create`.

    Returns a JSON-serializable dict with keys `model`, `answers`, `usage`
    (`input_tokens`, `output_tokens=0`, `total_tokens`), `latency_ms`, `cached`, and `mock`.
    """
    if not questions:
        raise ValueError("decisions.create requires at least one question.")

    resolved_model = model or MODEL_DECISION
    normalized_input = _normalize_decision_input(input_content)
    cache_path, digest = _decision_cache_path(resolved_model, normalized_input, questions)
    input_summary = _summarize_input_for_log(normalized_input)

    if cache_path.exists():
        cached_payload = json.loads(cache_path.read_text(encoding="utf-8"))
        cached_payload["cached"] = True
        log.info(
            "gemini.decide cache_hit model=%s questions=%d input=%s",
            resolved_model,
            len(questions),
            input_summary,
        )
        return cached_payload

    if _is_mock_mode():
        mock_payload = _mock_decision_response(resolved_model, normalized_input, questions, digest)
        log.info(
            "gemini.decide mock model=%s questions=%d input=%s output_tokens=0",
            resolved_model,
            len(questions),
            input_summary,
        )
        return mock_payload

    t0 = time.perf_counter()
    resp = _get_decisions_client().decisions.create(
        model=resolved_model,
        input=normalized_input,
        questions={k: dict(v) for k, v in questions.items()},
    )
    latency_ms = int((time.perf_counter() - t0) * 1000)
    payload = _serialize_decision_response(resp, resolved_model, latency_ms)

    log.info(
        "gemini.decide model=%s questions=%d input=%s input_tokens=%d output_tokens=%d latency_ms=%d",
        resolved_model,
        len(questions),
        input_summary,
        payload["usage"]["input_tokens"],
        payload["usage"]["output_tokens"],
        latency_ms,
    )

    CACHE.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return payload


async def decide_async(
    input_content: str | Sequence[Mapping[str, Any]],
    questions: Mapping[str, Mapping[str, Any]],
    model: str | None = None,
    *,
    semaphore: asyncio.Semaphore | None = None,
) -> dict[str, Any]:
    """Async wrapper for `v1beta` `decisions.create`, ready for parallel `Semaphore(8)` triage."""
    if not questions:
        raise ValueError("decisions.create requires at least one question.")

    resolved_model = model or MODEL_DECISION
    normalized_input = _normalize_decision_input(input_content)
    cache_path, digest = _decision_cache_path(resolved_model, normalized_input, questions)
    input_summary = _summarize_input_for_log(normalized_input)

    if cache_path.exists():
        cached_payload = json.loads(cache_path.read_text(encoding="utf-8"))
        cached_payload["cached"] = True
        log.info(
            "gemini.decide_async cache_hit model=%s questions=%d input=%s",
            resolved_model,
            len(questions),
            input_summary,
        )
        return cached_payload

    if _is_mock_mode():
        mock_payload = _mock_decision_response(resolved_model, normalized_input, questions, digest)
        log.info(
            "gemini.decide_async mock model=%s questions=%d input=%s output_tokens=0",
            resolved_model,
            len(questions),
            input_summary,
        )
        return mock_payload

    async def _invoke() -> dict[str, Any]:
        t0 = time.perf_counter()
        resp = await _get_decisions_client().aio.decisions.create(
            model=resolved_model,
            input=normalized_input,
            questions={k: dict(v) for k, v in questions.items()},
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
        len(questions),
        input_summary,
        payload["usage"]["input_tokens"],
        payload["usage"]["output_tokens"],
        payload["latency_ms"],
    )

    CACHE.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return payload


def generate_json(
    model: str,
    prompt: str,
    images: Sequence[bytes] = (),
    schema: Any = None,
    mime_types: Sequence[str] | None = None,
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

    h = hashlib.sha256()
    schema_json = json.dumps(schema.model_json_schema() if schema else None, sort_keys=True)
    for part in (model, prompt, schema_json):
        h.update(part.encode("utf-8"))
    for img, mime in zip(images, resolved_mimes, strict=True):
        h.update(mime.encode("utf-8"))
        h.update(img)

    path = CACHE / f"{h.hexdigest()}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    if _is_mock_mode():
        raise RuntimeError(f"MOCK_GEMINI=1, but no cache entry for this call ({path.name})")

    contents: list[Any] = [
        types.Part.from_bytes(data=img, mime_type=mime)
        for img, mime in zip(images, resolved_mimes, strict=True)
    ] + [prompt]
    t0 = time.perf_counter()
    resp = _get_client().models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=schema,
        ),
    )
    latency_ms = int((time.perf_counter() - t0) * 1000)
    log.info(
        "gemini.generate_json model=%s prompt=%r attachments=%d mimes=%s latency_ms=%d",
        model,
        prompt[:80],
        len(images),
        resolved_mimes,
        latency_ms,
    )
    data = json.loads(resp.text)
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data
