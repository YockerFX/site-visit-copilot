"""Smoke-test Gemini Tier-3 models: MODEL_DECISION (v1beta), MODEL_OCR, and MODEL_FAST.

Run:
    uv run python -m scripts.gemini_check
"""

from __future__ import annotations

import os
import sys
import time

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.clients.gemini import decide
from app.config import MOCK_GEMINI, MODEL_DECISION, MODEL_FAST, MODEL_OCR

_CHECK_ERRORS = (
    genai_errors.APIError,
    httpx.HTTPError,
    OSError,
    RuntimeError,
    ValueError,
    KeyError,
)


def _check_decisions() -> bool:
    questions = {
        "has_meter_cabinet": {
            "type": "noul",
            "instructions": "Does the field note describe an electrical meter cabinet (Zaehlerschrank)?",
        },
        "recommended_action": {
            "type": "choice",
            "instructions": "Select the best next inspection action based on the field note.",
            "criteria": {
                "inspect_apz_field": "Cabinet is older and may lack an APZ field per VDE-AR-N 4100.",
                "no_action": "Cabinet is brand new and fully compliant.",
            },
        },
    }
    sample_input = (
        "1978 house in Augsburg (PLZ 86150). Main meter cabinet in basement has black Bakelite "
        "backing plate and old screw-in fuses, no APZ compartment visible."
    )
    t0 = time.perf_counter()
    try:
        res = decide(input_content=sample_input, questions=questions, model=MODEL_DECISION)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        usage = res.get("usage", {})
        output_tokens = usage.get("output_tokens", -1)
        input_tokens = usage.get("input_tokens", 0)
        noul_ans = res["answers"]["has_meter_cabinet"]
        choice_ans = res["answers"]["recommended_action"]
        ok = output_tokens == 0 and "noul" in noul_ans and "choice" in choice_ans
        status = "PASS" if ok else "FAIL"
        print(
            f"[{status}] {MODEL_DECISION} (v1beta decisions.create) "
            f"latency={elapsed_ms}ms input_tokens={input_tokens} output_tokens={output_tokens} "
            f"noul={noul_ans.get('noul')} choice={choice_ans.get('choice')} "
            f"mock={res.get('mock', False)} cached={res.get('cached', False)}"
        )
        return ok
    except _CHECK_ERRORS as exc:
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        print(f"[FAIL] {MODEL_DECISION} (v1beta decisions.create) latency={elapsed_ms}ms error={type(exc).__name__}: {exc}")
        return False


def _check_generate_model(client: genai.Client, model: str) -> bool:
    t0 = time.perf_counter()
    try:
        resp = client.models.generate_content(
            model=model,
            contents="Reply with a single word: ready",
        )
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        reply = (resp.text or "").strip().replace("\n", " ")[:40]
        print(f"[PASS] {model} (generate_content) latency={elapsed_ms}ms reply={reply!r}")
        return True
    except _CHECK_ERRORS as exc:
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        print(f"[FAIL] {model} (generate_content) latency={elapsed_ms}ms error={type(exc).__name__}: {exc}")
        return False


def main() -> int:
    print("Gemini Smoke Check (secrets redacted)")
    mock_mode = os.environ.get("MOCK_GEMINI") == "1" or MOCK_GEMINI
    key_present = bool(os.environ.get("GEMINI_API_KEY", "").strip())
    print(f"  GEMINI_API_KEY configured: {key_present} | MOCK_GEMINI={int(mock_mode)}")

    all_ok = _check_decisions()

    if mock_mode:
        print(f"[SKIP] {MODEL_OCR} and {MODEL_FAST} live probes skipped under MOCK_GEMINI=1")
        return 0 if all_ok else 1

    if not key_present:
        print("[FAIL] GEMINI_API_KEY is missing from environment or .env")
        return 1

    client = genai.Client(
        api_key=os.environ["GEMINI_API_KEY"],
        http_options=types.HttpOptions(timeout=60_000),
    )
    for model in (MODEL_OCR, MODEL_FAST):
        all_ok = _check_generate_model(client, model) and all_ok

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
