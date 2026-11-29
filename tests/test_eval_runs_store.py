"""Eval runs: write/read through the fallback JSON store and GET /api/eval latest_run."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.adapters.clickhouse_store import (
    DEFAULT_EVAL_SUITE_ID,
    ClickHouseStore,
    eval_run_from_table_row,
    eval_run_table_row,
)
from app.main import create_app
from app.pipeline.orchestrator import VisitPipeline


def _run(run_id: str, created: datetime, accuracy: float) -> dict:
    return {
        "run_id": run_id,
        "suite_id": DEFAULT_EVAL_SUITE_ID,
        "created_at": created.isoformat(),
        "visits": ["demo-lindenweg", "new-build-clean"],
        "mode": "fast",
        "model_name": "mock",
        "field_accuracy": accuracy,
        "flag_recall": 0.5,
        "false_positives": 1,
        "invented_answers": 0,
        "latency_ms": 1200,
        "details": {"per_visit": []},
    }


def test_fallback_store_writes_and_reads_latest_run(tmp_path: Path) -> None:
    path = tmp_path / "eval_runs.json"
    store = ClickHouseStore(force_mode="fallback_json", eval_runs_path=path)
    assert store.latest_eval_run() == {"run": None, "source": "fallback_json"}

    now = datetime.now(UTC)
    first = store.record_eval_run(_run("evrun-a", now - timedelta(minutes=5), 0.4))
    second = store.record_eval_run(_run("evrun-b", now, 0.6))
    assert first["source"] == second["source"] == "fallback_json"
    assert path.is_file()

    latest = store.latest_eval_run()
    assert latest["source"] == "fallback_json"
    assert latest["run"]["run_id"] == "evrun-b"
    assert latest["run"]["field_accuracy"] == 0.6

    # a fresh store (e.g. the API process) reads what the eval CLI process wrote
    reread = ClickHouseStore(force_mode="fallback_json", eval_runs_path=path).latest_eval_run()
    assert reread["run"]["run_id"] == "evrun-b"
    assert reread["run"]["visits"] == ["demo-lindenweg", "new-build-clean"]

    # the run also feeds the in-memory leaderboard under its suite
    board = store.get_eval_summary(suite_id=DEFAULT_EVAL_SUITE_ID)["leaderboard"]
    assert board and board[0]["runs"] == 2


def test_eval_run_table_row_round_trip() -> None:
    created = datetime(2026, 11, 29, 10, 0, tzinfo=UTC)
    run = _run("evrun-x", created, 0.75)
    row = dict(
        zip(
            (
                "run_id", "suite_id", "visit_id", "model_name", "prompt_version", "run_ts",
                "field_accuracy", "flag_recall", "false_positives", "hallucinated_fields",
                "latency_ms", "cost_usd", "details_json",
            ),
            eval_run_table_row(run),
            strict=True,
        )
    )
    back = eval_run_from_table_row(row)
    for key in ("run_id", "suite_id", "visits", "mode", "field_accuracy", "invented_answers"):
        assert back[key] == run[key]
    assert back["created_at"] == run["created_at"]


def test_api_eval_returns_latest_run_with_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("API_TOKEN", "test-eval-token")
    store = ClickHouseStore(force_mode="fallback_json", eval_runs_path=tmp_path / "eval_runs.json")
    store.record_eval_run(_run("evrun-api", datetime.now(UTC), 0.5))
    app = create_app(pipeline=VisitPipeline(ch_store=store, storage_dir=tmp_path / "visits"))
    client = TestClient(app)
    resp = client.get("/api/eval", headers={"Authorization": "Bearer test-eval-token"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["latest_run_source"] == "fallback_json"
    assert body["latest_run"]["run_id"] == "evrun-api"
    assert "leaderboard" in body and "calibration" in body
