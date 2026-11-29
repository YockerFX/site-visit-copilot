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


def test_client_vision_confidence_capped(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("API_TOKEN", TOKEN)
    pipeline = _pipeline(tmp_path)
    client = TestClient(create_app(pipeline=pipeline), headers={"Authorization": f"Bearer {TOKEN}"})
    vid = client.post("/api/visits", json={"postal_code": "86150", "construction_year": 1968, "project_scope": ["pv"]}).json()["visit_id"]
    obs = {"photo_id": "client-photo", "model_used": "x", "extracted_facts": {"pv.roof_tile_type": "Flat tile"}, "confidence": 0.99}
    env = {"event_id": "e1", "visit_id": vid, "idempotency_key": "k1", "event_kind": "vision_observation", "payload": obs}
    assert client.post(f"/api/visits/{vid}/sync", json={"events": [env]}).status_code == 200
    stored = [o for o in pipeline._get_state(vid).vision_observations if o.photo_id == "client-photo"]
    assert stored and all(o.confidence <= CLIENT_VISION_MAX_CONFIDENCE for o in stored)
