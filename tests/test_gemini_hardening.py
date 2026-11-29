"""Hardening tests for A1 (v1beta gemini-decision-1 schema parity) and A4 (atomic cache & thread safety)."""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.adapters.clickhouse_store import ClickHouseStore
from app.clients import gemini
from app.clients.gemini import (
    CACHE,
    _atomic_write_json,
    _decision_cache_path,
    _read_cache_json,
    _reset_clients,
    _serialize_decision_response,
    compile_decision_questions,
    decide,
    decide_async,
    generate_json,
    validate_and_normalize_questions,
)
from app.contracts.common import ProjectScope
from app.contracts.ui_views import D1Intake
from app.pipeline.d3_engine import D3Engine
from scripts.gemini_check import _check_d3_roundtrip, _check_decisions


def _drive_coroutine(coro: Any) -> Any:
    """Drive a coroutine to completion without opening a Windows loopback self-pipe socket."""
    try:
        coro.send(None)
    except StopIteration as stop:
        return stop.value
    raise AssertionError("Coroutine yielded unexpectedly instead of completing")


# ---------------------------------------------------------------------------
# A1: v1beta gemini-decision-1 wire schema parity & strict validation
# ---------------------------------------------------------------------------


def test_validate_valid_noul_choice_score_and_sdk_parity() -> None:
    """Normalized noul/choice/score questions match the installed google-genai SDK CreateDecisionRequest."""
    from google.genai._gaos.types.decisions import CreateDecisionRequest

    raw_questions: dict[str, Any] = {
        "noul_plain": {
            "type": "noul",
            "instructions": "Is the meter cabinet door open?",
        },
        "noul_empty_criteria": {
            "type": "noul",
            "instructions": {"type": "text", "text": "Is an SLS switch installed?"},
            "criteria": {"true_description": "   ", "false_description": None},
        },
        "noul_with_criteria": {
            "type": "noul",
            "instructions": [{"type": "text", "text": "Is corrugated fiber cement visible?"}],
            "criteria": {
                "true_description": "Grey corrugated panels consistent with TRGS 519 asbestos cement.",
                "false_description": "Clay or concrete interlocking roof tiles.",
            },
        },
        "choice_unsorted": {
            "type": "choice",
            "instructions": "Select the outdoor unit mounting geometry.",
            "criteria": {
                "single wall": "Adjacent to one reflective facade wall.",
                "corner": "Bounded by two reflective walls.",
                "free standing": "",
                "other": "Another geometry.",
            },
        },
        "score_rubric": {
            "type": "score",
            "instructions": "Rate photo legibility.",
            "criteria": ["Unusable", "Readable with effort", "Sharp and legible"],
        },
    }

    normalized = validate_and_normalize_questions(raw_questions)

    # Empty noul criteria omitted cleanly
    assert "criteria" not in normalized["noul_plain"]
    assert "criteria" not in normalized["noul_empty_criteria"]
    assert normalized["noul_with_criteria"]["criteria"] == {
        "true_description": "Grey corrugated panels consistent with TRGS 519 asbestos cement.",
        "false_description": "Clay or concrete interlocking roof tiles.",
    }

    # Choice option keys sorted in UTF-8 byte order
    choice_keys = list(normalized["choice_unsorted"]["criteria"].keys())
    assert choice_keys == sorted(choice_keys, key=lambda k: k.encode("utf-8"))
    assert normalized["choice_unsorted"]["criteria"]["free standing"] == ""

    # Score levels preserved in 0-based order
    assert normalized["score_rubric"]["criteria"] == [
        "Unusable",
        "Readable with effort",
        "Sharp and legible",
    ]

    # Exact parity against installed google-genai SDK CreateDecisionRequest Pydantic model
    sdk_req = CreateDecisionRequest.model_validate(
        {
            "model": "gemini-decision-1",
            "input": "Site inspection notes",
            "questions": normalized,
        }
    )
    assert set(sdk_req.questions.keys()) == set(raw_questions.keys())


def test_choice_option_key_order_is_cache_digest_invariant() -> None:
    """Reordering choice criteria keys yields identical normalized dict and SHA-256 cache path."""
    q_a = {
        "wall_type": {
            "type": "choice",
            "instructions": "Identify wall geometry.",
            "criteria": {"zeta": "Z", "alpha": "A", "other": "Other"},
        }
    }
    q_b = {
        "wall_type": {
            "type": "choice",
            "instructions": "Identify wall geometry.",
            "criteria": {"other": "Other", "zeta": "Z", "alpha": "A"},
        }
    }
    norm_a = validate_and_normalize_questions(q_a)
    norm_b = validate_and_normalize_questions(q_b)
    assert list(norm_a["wall_type"]["criteria"].keys()) == ["alpha", "other", "zeta"]
    assert norm_a == norm_b
    _, digest_a = _decision_cache_path("gemini-decision-1", "same input", norm_a)
    _, digest_b = _decision_cache_path("gemini-decision-1", "same input", norm_b)
    assert digest_a == digest_b


@pytest.mark.parametrize(
    "bad_q_id",
    [
        "",
        "has.dot",
        "has space",
        "bad/slash",
        "umlaut_ä",
        "a" * 65,
    ],
)
def test_rejects_invalid_q_ids_offline_and_online(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, bad_q_id: str
) -> None:
    """Invalid question keys (including dots or >64 chars) fail fast even under MOCK_GEMINI=1."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setattr(gemini, "CACHE", tmp_path / "cache")

    payload = {bad_q_id: {"type": "noul", "instructions": "Check something?"}}
    with pytest.raises(ValueError, match="Invalid decision question id"):
        decide("input text", payload)


@pytest.mark.parametrize(
    ("questions", "match"),
    [
        ({}, "at least one question"),
        (
            {f"q_{i}": {"type": "noul", "instructions": "ok"} for i in range(1001)},
            "at most 1000",
        ),
        (
            {"q1": {"type": "NOUL", "instructions": "ok"}},
            "invalid type",
        ),
        (
            {"q1": {"type": "noul", "instructions": "   "}},
            "non-empty string",
        ),
        (
            {"q1": {"type": "noul", "instructions": "ok", "rule_code": "VDE4100"}},
            "unsupported wire field",
        ),
        (
            {"q1": {"type": "noul", "instructions": "ok", "criteria": "bare string not allowed"}},
            "must be a dict",
        ),
        (
            {"q1": {"type": "noul", "instructions": "ok", "criteria": {"yes": "bad key"}}},
            "unsupported key",
        ),
        (
            {"q1": {"type": "choice", "instructions": "pick", "criteria": ["a", "b"]}},
            "dict\\[str, str\\]",
        ),
        (
            {"q1": {"type": "choice", "instructions": "pick", "criteria": {"only_one": "desc"}}},
            "between 2 and 255",
        ),
        (
            {
                "q1": {
                    "type": "choice",
                    "instructions": "pick",
                    "criteria": {f"opt_{i}": "" for i in range(256)},
                }
            },
            "between 2 and 255",
        ),
        (
            {
                "q1": {
                    "type": "choice",
                    "instructions": "pick",
                    "criteria": {" leading": "bad", "ok": "good"},
                }
            },
            "leading or trailing whitespace",
        ),
        (
            {
                "q1": {
                    "type": "choice",
                    "instructions": "pick",
                    "criteria": {"bad\x00key": "bad", "ok": "good"},
                }
            },
            "control character",
        ),
        (
            {
                "q1": {
                    "type": "choice",
                    "instructions": "pick",
                    "criteria": {"bad\u200bzwsp": "bad", "ok": "good"},
                }
            },
            "control character",
        ),
        (
            {
                "q1": {
                    "type": "choice",
                    "instructions": "pick",
                    "criteria": {"bad\u00a0nbsp": "bad", "ok": "good"},
                }
            },
            "non-ASCII or control whitespace",
        ),
        (
            {
                "q1": {
                    "type": "choice",
                    "instructions": "pick",
                    "criteria": {"k" * 129: "too long", "ok": "good"},
                }
            },
            "exceeds 128 chars",
        ),
        (
            {
                "q1": {
                    "type": "score",
                    "instructions": "rate",
                    "criteria": {"0": "Low", "1": "High"},
                }
            },
            "list\\[str\\]",
        ),
        (
            {"q1": {"type": "score", "instructions": "rate", "criteria": ["only one"]}},
            "between 2 and 255",
        ),
        (
            {"q1": {"type": "score", "instructions": "rate", "criteria": ["Low", "   "]}},
            "non-empty string",
        ),
    ],
)
def test_strict_schema_rejects_malformed_questions_in_mock_mode(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    questions: dict[str, Any],
    match: str,
) -> None:
    """Malformed raw question dicts raise ValueError in both sync and async mock calls."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setattr(gemini, "CACHE", tmp_path / "cache")

    with pytest.raises(ValueError, match=match):
        decide("sample input", questions)

    coro = decide_async("sample input", questions)
    try:
        with pytest.raises(ValueError, match=match):
            _drive_coroutine(coro)
    finally:
        coro.close()


def test_compile_decision_questions_duck_typed_and_duplicate_q_id_guard() -> None:
    """compile_decision_questions accepts duck-typed question objects and rejects duplicate q_ids."""

    @dataclass
    class FakeCompiledQuestion:
        q_id: str
        payload: dict[str, Any]

        def to_gemini_question_dict(self) -> dict[str, Any]:
            return self.payload

    q1 = FakeCompiledQuestion(
        q_id="check_apz",
        payload={"type": "noul", "instructions": "Is APZ compartment visible?"},
    )
    q2 = FakeCompiledQuestion(
        q_id="mount_type",
        payload={
            "type": "choice",
            "instructions": "Select mounting surface.",
            "criteria": {"wall": "Wall mounted", "free": "Free standing"},
        },
    )
    compiled = compile_decision_questions([q1, q2])
    assert list(compiled.keys()) == ["check_apz", "mount_type"]
    assert list(compiled["mount_type"]["criteria"].keys()) == ["free", "wall"]

    # Duplicate q_id must raise ValueError
    with pytest.raises(ValueError, match="Duplicate decision question id"):
        compile_decision_questions([q1, q1])


def test_d3_engine_batch_roundtrip_passes_sdk_validation_and_mock_decide(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Real D3Engine -> CompiledDecisionBatch -> compile_decision_questions -> decide() passes cleanly."""
    from google.genai._gaos.types.decisions import CreateDecisionRequest

    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setattr(gemini, "CACHE", tmp_path / "cache")

    store = ClickHouseStore(force_mode="fallback_json")
    engine = D3Engine(store=store)
    d1 = D1Intake(
        postal_code="86150",
        construction_year=1968,
        project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
        hp_neighbour_distance_m=4.5,
        hp_placement="single_wall",
    )
    batch = engine.analyze_pre_visit("visit-hardening-86150", d1)
    compiled = compile_decision_questions(batch)
    assert len(compiled) >= 6

    # Validate every D3-compiled question against the live SDK Pydantic request schema
    sdk_req = CreateDecisionRequest.model_validate(
        {
            "model": "gemini-decision-1",
            "input": "Basement meter cabinet photo",
            "questions": compiled,
        }
    )
    assert len(sdk_req.questions) == len(compiled)

    # Also verify passing the CompiledDecisionBatch directly to decide() works
    res = decide("Basement meter cabinet photo", batch)
    assert res["mock"] is True
    assert res["usage"]["output_tokens"] == 0
    assert res["usage"]["total_output_tokens"] == 0
    assert set(res["answers"].keys()) == set(compiled.keys())
    for q_id, q_spec in compiled.items():
        assert res["answers"][q_id]["type"] == q_spec["type"]


def test_serialize_decision_response_preserves_prompt_feedback(caplog: pytest.LogCaptureFixture) -> None:
    """_serialize_decision_response preserves prompt_feedback and warns when answers is empty."""
    fake_resp = SimpleNamespace(
        answers={},
        usage={"total_input_tokens": 42, "total_output_tokens": 0, "total_tokens": 42},
        prompt_feedback={"block_reason": "SAFETY", "block_reason_message": "Blocked input"},
    )
    with caplog.at_level("WARNING", logger="gemini"):
        serialized = _serialize_decision_response(fake_resp, "gemini-decision-1", latency_ms=12)

    assert serialized["answers"] == {}
    assert serialized["usage"]["output_tokens"] == 0
    assert serialized["prompt_feedback"] == {
        "block_reason": "SAFETY",
        "block_reason_message": "Blocked input",
    }
    assert any("empty_answers" in rec.message for rec in caplog.records)


def test_gemini_check_smoke_helpers_pass_in_mock_mode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """scripts/gemini_check.py decision + D3 round-trip probes both pass cleanly offline."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setattr(gemini, "CACHE", tmp_path / "cache")

    assert _check_decisions() is True
    assert _check_d3_roundtrip() is True


# ---------------------------------------------------------------------------
# A4: Relative-CWD safe cache, thread-safe clients, atomic writes, self-heal
# ---------------------------------------------------------------------------


def test_cache_path_is_absolute_and_cwd_independent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CACHE is anchored to repo_root/cache/gemini and unaffected by os.chdir()."""
    expected_root = Path(gemini.__file__).resolve().parents[2] / "cache" / "gemini"
    assert CACHE.is_absolute()
    assert CACHE == expected_root

    monkeypatch.chdir(tmp_path)
    q = validate_and_normalize_questions({"q1": {"type": "noul", "instructions": "Check?"}})
    cache_path, _ = _decision_cache_path("gemini-decision-1", "test", q)
    assert cache_path.is_absolute()
    assert cache_path.parent == expected_root


def test_thread_safe_lazy_client_initialization(monkeypatch: pytest.MonkeyPatch) -> None:
    """16 concurrent threads construct each Gemini client singleton exactly once."""
    _reset_clients()
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key-not-secret")

    created_clients: list[dict[str, Any]] = []
    create_lock = threading.Lock()

    class FakeClient:
        def __init__(self, *, api_key: str, http_options: Any) -> None:
            time.sleep(0.01)
            with create_lock:
                created_clients.append({"api_key": api_key, "http_options": http_options})

    monkeypatch.setattr(gemini.genai, "Client", FakeClient)

    try:
        n_threads = 16
        barrier = threading.Barrier(n_threads)

        def _worker_standard() -> Any:
            barrier.wait()
            return gemini._get_client()

        with ThreadPoolExecutor(max_workers=n_threads) as pool:
            std_results = list(pool.map(lambda _: _worker_standard(), range(n_threads)))

        assert len({id(obj) for obj in std_results}) == 1
        assert len(created_clients) == 1

        barrier_dec = threading.Barrier(n_threads)

        def _worker_decisions() -> Any:
            barrier_dec.wait()
            return gemini._get_decisions_client()

        with ThreadPoolExecutor(max_workers=n_threads) as pool:
            dec_results = list(pool.map(lambda _: _worker_decisions(), range(n_threads)))

        assert len({id(obj) for obj in dec_results}) == 1
        assert len(created_clients) == 2
    finally:
        _reset_clients()


def test_atomic_write_json_concurrent_and_windows_retry(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Concurrent atomic encrypted writes leave zero .tmp leftovers and retry transient PermissionError."""
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key-not-secret")
    target = tmp_path / "cache" / "concurrent.json"

    def _writer(idx: int) -> None:
        _atomic_write_json(target, {"writer": idx, "ok": True, "payload": "x" * 256})

    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(_writer, range(24)))

    assert b"payload" not in target.read_bytes()
    parsed = _read_cache_json(target)
    assert parsed is not None
    assert parsed["ok"] is True
    assert list(target.parent.glob("*.tmp")) == []

    # Simulate transient Windows PermissionError on os.replace
    real_replace = os.replace
    attempts = {"count": 0}

    def _flaky_replace(src: Any, dst: Any) -> None:
        attempts["count"] += 1
        if attempts["count"] <= 2:
            raise PermissionError("Simulated Windows file lock")
        real_replace(src, dst)

    monkeypatch.setattr(gemini.os, "replace", _flaky_replace)
    _atomic_write_json(target, {"retried": True})
    assert attempts["count"] == 3
    assert _read_cache_json(target) == {"retried": True}
    assert list(target.parent.glob("*.tmp")) == []

    # Persistent failure cleans up temp file
    def _always_fail_replace(src: Any, dst: Any) -> None:
        raise PermissionError("Persistent lock")

    monkeypatch.setattr(gemini.os, "replace", _always_fail_replace)
    with pytest.raises(PermissionError):
        _atomic_write_json(target, {"fail": True})
    assert list(target.parent.glob("*.tmp")) == []


def test_corrupt_cache_auto_evicts_and_refetches_for_decide_and_async(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Corrupt/truncated decision cache files are evicted and transparently re-fetched."""
    cache_dir = tmp_path / "gemini_cache"
    monkeypatch.setattr(gemini, "CACHE", cache_dir)
    monkeypatch.setenv("MOCK_GEMINI", "0")
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key-not-secret")

    questions = {"is_open": {"type": "noul", "instructions": "Is the cabinet open?"}}
    norm_q = validate_and_normalize_questions(questions)
    cache_path, _ = _decision_cache_path("gemini-decision-1", "cabinet photo", norm_q)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text("{truncated_json", encoding="utf-8")

    call_count = {"sync": 0, "async": 0}

    class FakeSyncDecisions:
        def create(self, *, model: str, input: Any, questions: Any) -> Any:
            call_count["sync"] += 1
            return SimpleNamespace(
                answers={"is_open": {"type": "noul", "noul": 0.91, "confidence": 0.91}},
                usage={"total_input_tokens": 50, "total_output_tokens": 0, "total_tokens": 50},
            )

    class FakeAsyncDecisions:
        async def create(self, *, model: str, input: Any, questions: Any) -> Any:
            call_count["async"] += 1
            return SimpleNamespace(
                answers={"is_open": {"type": "noul", "noul": 0.88, "confidence": 0.88}},
                usage={"total_input_tokens": 45, "total_output_tokens": 0, "total_tokens": 45},
            )

    fake_client = SimpleNamespace(
        decisions=FakeSyncDecisions(),
        aio=SimpleNamespace(decisions=FakeAsyncDecisions()),
    )
    monkeypatch.setattr(gemini, "_get_decisions_client", lambda: fake_client)

    # Sync call: corrupt file evicted -> live fetch -> healed cache written atomically
    res1 = decide("cabinet photo", questions, model="gemini-decision-1")
    assert call_count["sync"] == 1
    assert res1["cached"] is False
    assert res1["answers"]["is_open"]["noul"] == 0.91
    assert list(cache_dir.glob("*.tmp")) == []

    # Second sync call: hits healed cache cleanly without calling client again
    res2 = decide("cabinet photo", questions, model="gemini-decision-1")
    assert call_count["sync"] == 1
    assert res2["cached"] is True
    assert res2["answers"]["is_open"]["noul"] == 0.91

    # Corrupt cache again with encrypted invalid shape -> async call evicts and re-fetches via asyncio.to_thread
    _atomic_write_json(cache_path, {"wrong_shape": True})
    offloaded_fns: list[str] = []

    async def _recording_to_thread(fn: Any, *args: Any, **kwargs: Any) -> Any:
        offloaded_fns.append(getattr(fn, "__name__", str(fn)))
        return fn(*args, **kwargs)

    monkeypatch.setattr(gemini.asyncio, "to_thread", _recording_to_thread)

    res_async = _drive_coroutine(
        decide_async(
            "cabinet photo",
            questions,
            model="gemini-decision-1",
            semaphore=asyncio.Semaphore(4),
        )
    )
    assert call_count["async"] == 1
    assert res_async["cached"] is False
    assert res_async["answers"]["is_open"]["noul"] == 0.88
    assert offloaded_fns == ["_read_cache_json", "_atomic_write_json"]
    assert _read_cache_json(cache_path, require_decision_shape=True) is not None

    # Second async call hits healed cache via asyncio.to_thread without calling live client again
    offloaded_fns.clear()
    res_async_cached = _drive_coroutine(
        decide_async(
            "cabinet photo",
            questions,
            model="gemini-decision-1",
            semaphore=asyncio.Semaphore(4),
        )
    )
    assert call_count["async"] == 1
    assert res_async_cached["cached"] is True
    assert offloaded_fns == ["_read_cache_json"]


def test_corrupt_cache_auto_evicts_and_refetches_for_generate_json(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """generate_json() auto-evicts corrupt/unreadable cache and atomically writes encrypted data."""
    cache_dir = tmp_path / "gemini_cache"
    monkeypatch.setattr(gemini, "CACHE", cache_dir)
    monkeypatch.setenv("MOCK_GEMINI", "0")
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key-not-secret")

    calls = {"n": 0}

    class FakeModels:
        def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
            calls["n"] += 1
            return SimpleNamespace(text=json.dumps({"status": "ok", "call": calls["n"]}))

    monkeypatch.setattr(gemini, "_get_client", lambda: SimpleNamespace(models=FakeModels()))

    # First call populates cache
    first = generate_json("gemini-3.8-flash", "Return status JSON")
    assert first == {"status": "ok", "call": 1}
    cache_files = list(cache_dir.glob("*.json"))
    assert len(cache_files) == 1

    # Corrupt cache with invalid UTF-8 bytes
    cache_files[0].write_bytes(b"\xff\xfe\x00invalid")

    # Next call evicts corrupt file, re-fetches, and atomically rewrites cache
    second = generate_json("gemini-3.8-flash", "Return status JSON")
    assert second == {"status": "ok", "call": 2}
    assert calls["n"] == 2
    assert list(cache_dir.glob("*.tmp")) == []

    # Subsequent call hits fresh cache
    third = generate_json("gemini-3.8-flash", "Return status JSON")
    assert third == {"status": "ok", "call": 2}
    assert calls["n"] == 2
