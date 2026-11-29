"""Smoke-test Gemini Tier-3 models: MODEL_DECISION (v1beta + D3 round-trip), MODEL_OCR, and MODEL_FAST.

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

from app.adapters.clickhouse_store import ClickHouseStore
from app.clients.gemini import _is_mock_mode, compile_decision_questions, decide
from app.config import MODEL_DECISION, MODEL_FAST, MODEL_OCR
from app.contracts.common import ProjectScope
from app.contracts.ui_views import D1Intake
from app.pipeline.d3_engine import D3Engine

try:
    import httpx2 as _httpx2

    _HTTPX2_ERROR: type[BaseException] = _httpx2.HTTPError
except ImportError:
    _HTTPX2_ERROR = httpx.HTTPError

try:
    from google.genai._interactions_errors import (
        GeminiNextGenAPIClientError as _GaosApiError,
    )
except ImportError:
    _GaosApiError = genai_errors.APIError  # type: ignore[misc, assignment]

_CHECK_ERRORS = (
    genai_errors.APIError,
    _GaosApiError,
    httpx.HTTPError,
    _HTTPX2_ERROR,
    OSError,
    RuntimeError,
    TypeError,
    ValueError,
    KeyError,
)


def _check_decisions() -> bool:
    questions = {
        "has_meter_cabinet": {
            "type": "noul",
            "instructions": "Does the field note describe an electrical meter cabinet (Zaehlerschrank)?",
            "criteria": {
                "true_description": "An electrical meter cabinet or distribution board is described.",
                "false_description": "No electrical meter cabinet is mentioned.",
            },
        },
        "recommended_action": {
            "type": "choice",
            "instructions": "Select the best next inspection action based on the field note.",
            "criteria": {
                "inspect_apz_field": "Cabinet is older and may lack an APZ field per VDE-AR-N 4100.",
                "no_action": "Cabinet is brand new and fully compliant.",
                "other": "Action falls outside the listed options.",
            },
        },
        "cabinet_upgrade_urgency": {
            "type": "score",
            "instructions": "Rate the urgency of electrical meter cabinet modernization.",
            "criteria": [
                "No upgrade needed; modern compliant cabinet.",
                "Minor retrofit or verification needed.",
                "Full meter cabinet replacement required.",
            ],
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
        score_ans = res["answers"]["cabinet_upgrade_urgency"]
        ok = (
            output_tokens == 0
            and usage.get("total_output_tokens", -1) == 0
            and "noul" in noul_ans
            and "choice" in choice_ans
            and "score" in score_ans
        )
        status = "PASS" if ok else "FAIL"
        print(
            f"[{status}] {MODEL_DECISION} (v1beta decisions.create) "
            f"latency={elapsed_ms}ms input_tokens={input_tokens} output_tokens={output_tokens} "
            f"noul={noul_ans.get('noul')} choice={choice_ans.get('choice')} "
            f"score={score_ans.get('score')} "
            f"mock={res.get('mock', False)} cached={res.get('cached', False)}"
        )
        return ok
    except _CHECK_ERRORS as exc:
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        print(
            f"[FAIL] {MODEL_DECISION} (v1beta decisions.create) "
            f"latency={elapsed_ms}ms error={type(exc).__name__}: {exc}"
        )
        return False


def _check_d3_roundtrip() -> bool:
    """Verify live/offline D3Engine -> CompiledDecisionBatch -> decide() round-trip."""
    sample_input = (
        "Site visit photo notes for 1968 single-family home in Augsburg (PLZ 86150). "
        "Open meter cabinet shows old wooden backing board, Diazed screw fuses, no SLS switch, "
        "no APZ compartment. Roof has grey corrugated fiber-cement panels. Planned heat pump "
        "outdoor unit sits 4.5 m from neighbour bedroom window against a single facade wall."
    )
    t0 = time.perf_counter()
    try:
        store = ClickHouseStore(force_mode="fallback_json")
        engine = D3Engine(store=store)
        d1 = D1Intake(
            postal_code="86150",
            construction_year=1968,
            project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
            hp_neighbour_distance_m=4.5,
            hp_placement="single_wall",
        )
        batch = engine.analyze_pre_visit("gemini-check-86150", d1)
        compiled_questions = compile_decision_questions(batch)
        res = decide(
            input_content=sample_input,
            questions=compiled_questions,
            model=MODEL_DECISION,
        )
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        usage = res.get("usage", {})
        output_tokens = usage.get("output_tokens", -1)
        total_output_tokens = usage.get("total_output_tokens", -1)
        input_tokens = usage.get("input_tokens", 0)
        answers = res.get("answers", {})
        types_match = all(
            q_id in answers and answers[q_id].get("type") == q_spec["type"]
            for q_id, q_spec in compiled_questions.items()
        )
        ok = (
            len(compiled_questions) >= 1
            and output_tokens == 0
            and total_output_tokens == 0
            and types_match
        )
        status = "PASS" if ok else "FAIL"
        print(
            f"[{status}] D3Engine -> CompiledDecisionBatch -> {MODEL_DECISION} "
            f"questions={len(compiled_questions)} answered={len(answers)} "
            f"latency={elapsed_ms}ms input_tokens={input_tokens} output_tokens={output_tokens} "
            f"mock={res.get('mock', False)} cached={res.get('cached', False)}"
        )
        return ok
    except _CHECK_ERRORS as exc:
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        print(
            f"[FAIL] D3Engine -> CompiledDecisionBatch -> {MODEL_DECISION} "
            f"latency={elapsed_ms}ms error={type(exc).__name__}: {exc}"
        )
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
        print(
            f"[FAIL] {model} (generate_content) "
            f"latency={elapsed_ms}ms error={type(exc).__name__}: {exc}"
        )
        return False


def main() -> int:
    print("Gemini Smoke Check (secrets redacted)")
    mock_mode = _is_mock_mode()
    key_present = bool(os.environ.get("GEMINI_API_KEY", "").strip())
    print(f"  GEMINI_API_KEY configured: {key_present} | MOCK_GEMINI={int(mock_mode)}")

    all_ok = _check_decisions()
    all_ok = _check_d3_roundtrip() and all_ok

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
