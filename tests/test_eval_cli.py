"""Tests for app.pipeline.eval CLI (--mock, --strict, cost telemetry, record_eval_run) and ab_fact_source CLI."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

import pytest

from app import config
from app.adapters.clickhouse_store import ClickHouseStore
from app.pipeline import eval as eval_mod
from eval import ab_fact_source

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = REPO_ROOT / "fixtures" / "visits"
GOLD_FILE = REPO_ROOT / "fixtures" / "gold_calibration.json"


def test_eval_cli_accepts_mock_flag_and_sets_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`python -m app.pipeline.eval --mock` parses cleanly, sets MOCK_GEMINI=1, and exits 0."""
    monkeypatch.setenv("MOCK_GEMINI", "0")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")

    out_path = tmp_path / "mock_eval.json"
    exit_code = eval_mod.main(
        [
            "--mock",
            "--fixtures-dir",
            str(FIXTURES_DIR),
            "--output-json",
            str(out_path),
        ]
    )

    assert exit_code == 0
    assert os.environ.get("MOCK_GEMINI") == "1"
    assert config.is_mock_gemini() is True
    payload = json.loads(out_path.read_text(encoding="utf-8"))
    assert payload["mock_gemini"] is True
    assert payload["case_count"] >= 2


def test_eval_cli_strict_exit_code(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`--strict` returns exit code 1 when any case fails threshold and 0 when all pass."""
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")

    failing_summary: dict[str, Any] = {
        "suite_id": "strict-test",
        "cases": [
            {
                "case_id": "01_pass",
                "field_accuracy": 0.95,
                "flag_recall": 1.0,
                "hallucinated_fields": 0,
                "false_critical_flags": 0,
                "strict_export_valid": True,
                "silent_by_default_pass": True,
            },
            {
                "case_id": "03_low_acc",
                "field_accuracy": 0.29,
                "flag_recall": 1.0,
                "hallucinated_fields": 0,
                "false_critical_flags": 0,
                "strict_export_valid": True,
                "silent_by_default_pass": True,
            },
        ],
    }

    monkeypatch.setattr(eval_mod, "run_eval_suite", lambda **kwargs: dict(failing_summary))
    assert eval_mod.main(["--mock"]) == 0
    assert eval_mod.main(["--mock", "--strict"]) == 1

    passing_summary: dict[str, Any] = {
        "suite_id": "strict-pass",
        "cases": [failing_summary["cases"][0]],
    }
    monkeypatch.setattr(eval_mod, "run_eval_suite", lambda **kwargs: dict(passing_summary))
    assert eval_mod.main(["--mock", "--strict"]) == 0


def test_eval_gold_calibration_logs_nonzero_cost_and_baseline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Gold calibration ClickHouse logging records non-zero cost_usd and baseline_all_llm_cost_usd."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")

    logged_events: list[dict[str, Any]] = []
    base_store = ClickHouseStore(force_mode="fallback_json")

    class _CostSpyStore:
        engine_mode = "fallback_json"

        def query_d3_context(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            return base_store.query_d3_context(*args, **kwargs)

        def record_flag_confirmation(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            return base_store.record_flag_confirmation(*args, **kwargs)

        def record_eval_run(self, **kwargs: Any) -> dict[str, Any]:
            return base_store.record_eval_run(**kwargs)

        def log_decision_event(self, **kwargs: Any) -> dict[str, Any]:
            logged_events.append(kwargs)
            return base_store.log_decision_event(**kwargs)

        def get_eval_summary(self, suite_id: str | None = None) -> dict[str, Any]:
            return base_store.get_eval_summary(suite_id=suite_id)

    eval_mod.run_eval_suite(
        fixtures_dir=FIXTURES_DIR,
        gold_file=GOLD_FILE,
        write_clickhouse=True,
        ch_store=_CostSpyStore(),  # type: ignore[arg-type]
        suite_id="test-cost-telemetry",
    )

    gold_events = [e for e in logged_events if e.get("stage") == "gold_calibration"]
    assert len(gold_events) >= 20
    first_events = [e for e in gold_events if e.get("is_first_in_call")]
    assert len(first_events) == 1
    assert first_events[0]["cost_usd"] == pytest.approx(
        eval_mod.ESTIMATED_DECISION1_CALL_COST_USD
    )
    assert first_events[0]["cost_usd"] > 0.0
    assert first_events[0]["baseline_all_llm_cost_usd"] == pytest.approx(
        eval_mod.BASELINE_ALL_LLM_COST_PER_CALL_USD
    )
    assert first_events[0]["baseline_all_llm_cost_usd"] > first_events[0]["cost_usd"]
    assert first_events[0]["input_tokens"] > 0
    assert first_events[0]["output_tokens"] == 0


def test_write_eval_run_uses_record_eval_run_and_logs_exc_type_only(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """_write_eval_run_to_clickhouse calls record_eval_run without touching _client and redacts raw exc."""
    recorded: list[dict[str, Any]] = []

    class _CleanStore:
        engine_mode = "fallback_json"

        @property
        def _client(self) -> Any:
            raise AssertionError("Private _client must never be accessed by eval.py")

        def record_eval_run(self, **kwargs: Any) -> dict[str, Any]:
            recorded.append(kwargs)
            return {"recorded": True}

    case_result = {
        "case_id": "01_old_house_hazards",
        "visit_id": "visit-eval-clean",
        "field_accuracy": 0.96,
        "flag_recall": 1.0,
        "false_positives": 0,
        "hallucinated_fields": 0,
        "latency_ms": 42.5,
        "silent_by_default_pass": True,
        "strict_export_valid": True,
        "vnb_match": True,
    }
    assert eval_mod._write_eval_run_to_clickhouse(
        _CleanStore(),  # type: ignore[arg-type]
        suite_id="clean-suite",
        case_result=case_result,
        model_name="gemini-decision-1",
    )
    assert len(recorded) == 1
    assert recorded[0]["cost_usd"] > 0.0
    assert recorded[0]["suite_id"] == "clean-suite"

    class _BoomStore:
        engine_mode = "cloud"

        def record_eval_run(self, **kwargs: Any) -> dict[str, Any]:
            raise RuntimeError("SECRET_TOKEN_LEAK_SHOULD_NOT_BE_LOGGED")

    with caplog.at_level(logging.WARNING, logger="eval"):
        ok = eval_mod._write_eval_run_to_clickhouse(
            _BoomStore(),  # type: ignore[arg-type]
            suite_id="boom-suite",
            case_result=case_result,
            model_name="gemini-decision-1",
        )
    assert ok is False
    assert "RuntimeError" in caplog.text
    assert "SECRET_TOKEN_LEAK_SHOULD_NOT_BE_LOGGED" not in caplog.text


def test_ab_fact_source_cli_flags_accepted() -> None:
    """eval/ab_fact_source.py CLI accepts --write-clickhouse, --clickhouse-mode, and --suite-id."""
    parser = ab_fact_source._build_arg_parser()
    args = parser.parse_args(
        [
            "--modes",
            "native,ai_layer",
            "--write-clickhouse",
            "--clickhouse-mode",
            "cloud",
            "--suite-id",
            "nightly-ab-suite",
        ]
    )
    assert args.modes == "native,ai_layer"
    assert args.write_clickhouse is True
    assert args.clickhouse_mode == "cloud"
    assert args.suite_id == "nightly-ab-suite"
