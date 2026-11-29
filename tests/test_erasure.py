"""#47: GDPR erasure route and retention."""

from __future__ import annotations

import io
import uuid
from datetime import timedelta

from fastapi.testclient import TestClient
from PIL import Image

from app.adapters.clickhouse_store import ClickHouseStore
from app.main import create_app
from app.pipeline.orchestrator import VisitPipeline

TOKEN = uuid.uuid4().hex
INTAKE = {"postal_code": "86150", "construction_year": 1968, "project_scope": ["pv"]}


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (90, 90, 90)).save(buf, format="JPEG")
    return buf.getvalue()


def _setup(tmp_path, monkeypatch) -> tuple[TestClient, VisitPipeline]:
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("API_TOKEN", TOKEN)
    monkeypatch.delenv("VISIT_RETENTION_DAYS", raising=False)
    pipeline = VisitPipeline(storage_dir=tmp_path / "v", ch_store=ClickHouseStore(force_mode="fallback_json"))
    client = TestClient(create_app(pipeline=pipeline), headers={"Authorization": f"Bearer {TOKEN}"})
    return client, pipeline


def test_delete_removes_state_media_and_listing(tmp_path, monkeypatch):
    client, pipeline = _setup(tmp_path, monkeypatch)
    vid = client.post("/api/visits", json=INTAKE, headers={"Idempotency-Key": "create-1"}).json()["visit_id"]
    photo = client.post(f"/api/visits/{vid}/photos", files={"file": ("roof.jpg", _jpeg(), "image/jpeg")})
    assert photo.status_code == 202
    visit_dir = tmp_path / "v" / vid
    assert (visit_dir / "state.json").is_file()
    assert any((visit_dir / "media").iterdir())

    res = client.delete(f"/api/visits/{vid}")
    assert res.status_code == 204

    assert not visit_dir.exists()
    assert vid not in [v["visit_id"] for v in client.get("/api/visits").json()]
    assert client.get(f"/api/visits/{vid}/checklist-y").status_code == 404
    assert not pipeline.visit_store.has_visit(vid)
    assert "create-1" not in pipeline.visit_store._create_idempotency_index
    # A fresh pipeline on the same dir does not resurrect the erased visit.
    fresh = VisitPipeline(storage_dir=tmp_path / "v", ch_store=ClickHouseStore(force_mode="fallback_json"))
    assert not fresh.has_visit(vid)
    again = client.post("/api/visits", json=INTAKE, headers={"Idempotency-Key": "create-1"}).json()
    assert again["visit_id"] != vid


def test_delete_unknown_visit_is_404(tmp_path, monkeypatch):
    client, _ = _setup(tmp_path, monkeypatch)
    assert client.delete("/api/visits/no-such-visit").status_code == 404


def test_delete_requires_token(tmp_path, monkeypatch):
    client, pipeline = _setup(tmp_path, monkeypatch)
    vid = client.post("/api/visits", json=INTAKE).json()["visit_id"]
    anon = TestClient(create_app(pipeline=pipeline))
    assert anon.delete(f"/api/visits/{vid}").status_code == 401
    assert pipeline.has_visit(vid)


def test_retention_erases_only_old_visits(tmp_path, monkeypatch):
    client, pipeline = _setup(tmp_path, monkeypatch)
    old = client.post("/api/visits", json=INTAKE).json()["visit_id"]
    new = client.post("/api/visits", json=INTAKE).json()["visit_id"]
    state = pipeline._get_state(old)
    state.created_at = state.created_at - timedelta(days=40)
    assert pipeline.erase_visits_older_than(30) == [old]
    assert not pipeline.has_visit(old)
    assert pipeline.has_visit(new)


def test_retention_runs_on_startup(tmp_path, monkeypatch):
    client, pipeline = _setup(tmp_path, monkeypatch)
    vid = client.post("/api/visits", json=INTAKE).json()["visit_id"]
    state = pipeline._get_state(vid)
    state.created_at = state.created_at - timedelta(days=10)
    monkeypatch.setenv("VISIT_RETENTION_DAYS", "7")
    with TestClient(create_app(pipeline=pipeline)):
        pass
    assert not pipeline.has_visit(vid)
