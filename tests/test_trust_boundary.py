"""#45: a failed photo analysis is a visible flag; #46: client vision confidence is capped at the HTTP edge."""

from __future__ import annotations

import io
import uuid

from fastapi.testclient import TestClient
from PIL import Image

from app.adapters.clickhouse_store import ClickHouseStore
from app.api.routes import CLIENT_VISION_MAX_CONFIDENCE
from app.contracts.ui_views import D1Intake
from app.main import create_app
from app.pipeline.orchestrator import VisitPipeline

TOKEN = uuid.uuid4().hex


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (90, 90, 90)).save(buf, format="JPEG")
    return buf.getvalue()


def _pipeline(tmp_path) -> VisitPipeline:
    return VisitPipeline(storage_dir=tmp_path / "v", ch_store=ClickHouseStore(force_mode="fallback_json"))


def test_failed_photo_analysis_becomes_flag(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_GEMINI", "1")
    pipeline = _pipeline(tmp_path)

    def broken_model(*_args, **_kwargs):
        raise RuntimeError("model down")

    pipeline.ai_call = broken_model
    visit = pipeline.create_visit(D1Intake(postal_code="86150", construction_year=1968, project_scope=["pv"]))
    pipeline.store_photo(visit.visit_id, data=_jpeg(), filename="roof.jpg")
    codes = [f.rule_code for f in pipeline.get_checklist_y(visit.visit_id).flags]
    assert "PHOTO-NOT-ANALYSED" in codes


def _client(tmp_path, monkeypatch) -> tuple[TestClient, VisitPipeline, str]:
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("API_TOKEN", TOKEN)
    pipeline = _pipeline(tmp_path)
    client = TestClient(create_app(pipeline=pipeline), headers={"Authorization": f"Bearer {TOKEN}"})
    vid = client.post("/api/visits", json={"postal_code": "86150", "construction_year": 1968, "project_scope": ["pv"]}).json()["visit_id"]
    return client, pipeline, vid


def _upload(client: TestClient, vid: str) -> str:
    res = client.post(f"/api/visits/{vid}/photos", files={"file": ("roof.jpg", _jpeg(), "image/jpeg")})
    assert res.status_code == 202
    return res.json()["photo_id"]


def _vision_env(vid: str, photo_id: str, key: str = "k1") -> dict:
    obs = {"photo_id": photo_id, "model_used": "x", "extracted_facts": {"pv.roof_tile_type": "Flat tile"}, "confidence": 0.99}
    return {"event_id": f"e-{key}", "visit_id": vid, "idempotency_key": key, "event_kind": "vision_observation", "payload": obs}


def test_client_vision_confidence_capped(tmp_path, monkeypatch):
    client, pipeline, vid = _client(tmp_path, monkeypatch)
    photo_id = _upload(client, vid)
    res = client.post(f"/api/visits/{vid}/sync", json={"events": [_vision_env(vid, photo_id)]})
    assert res.status_code == 200
    assert "e-k1" in res.json()["accepted_event_ids"]
    stored = [o for o in pipeline._get_state(vid).vision_observations if o.photo_id == photo_id and o.model_used == "x"]
    assert stored and all(o.confidence <= CLIENT_VISION_MAX_CONFIDENCE for o in stored)


def _evidence_photo_ids(pipeline: VisitPipeline, vid: str) -> set[str]:
    records = pipeline._get_state(vid).fact_store.all_records().values()
    return {c.photo_id or c.source_id for r in records for c in r.candidates}


def test_observation_with_unknown_photo_id_is_not_evidence(tmp_path, monkeypatch):
    client, pipeline, vid = _client(tmp_path, monkeypatch)
    res = client.post(f"/api/visits/{vid}/sync", json={"events": [_vision_env(vid, "forged-photo")]})
    assert res.status_code == 200
    assert "e-k1" in res.json()["rejected_event_ids"]
    state = pipeline._get_state(vid)
    assert all(o.photo_id != "forged-photo" for o in state.vision_observations)
    assert "forged-photo" not in _evidence_photo_ids(pipeline, vid)


def test_client_cannot_register_photo_records_without_bytes(tmp_path, monkeypatch):
    client, pipeline, vid = _client(tmp_path, monkeypatch)
    photo = {"photo_id": "ghost", "filename": "x.jpg", "mime_type": "image/jpeg", "sha256": "0" * 64, "byte_size": 10}
    env = {"event_id": "p1", "visit_id": vid, "idempotency_key": "kp", "event_kind": "photo_capture", "payload": photo}
    res = client.post(f"/api/visits/{vid}/sync", json={"events": [env, _vision_env(vid, "ghost", "k2")]})
    assert res.status_code == 200
    assert {"p1", "e-k2"} <= set(res.json()["rejected_event_ids"])
    assert "ghost" not in pipeline._get_state(vid).photos


def test_ios_draft_fact_binds_only_to_uploaded_photo(tmp_path, monkeypatch):
    client, pipeline, vid = _client(tmp_path, monkeypatch)
    photo_id = _upload(client, vid)
    batch = {
        "client_batch_id": "b1",
        "draft_facts": [
            {"key": "pv.roof_tile_type", "value": "Flat tile", "confidence": 0.9, "source_photo_id": photo_id},
            {"key": "pv.roof_tile_type", "value": "Flat tile", "confidence": 0.9, "source_photo_id": "local-uuid"},
        ],
    }
    body = client.post(f"/api/visits/{vid}/sync", json=batch).json()
    assert f"ios-vis-{photo_id}" in body["accepted_event_ids"]
    assert "ios-vis-local-uuid" in body["rejected_event_ids"]
    obs_ids = {o.photo_id for o in pipeline._get_state(vid).vision_observations}
    assert photo_id in obs_ids and "local-uuid" not in obs_ids
