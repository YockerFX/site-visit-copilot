"""Planner -> consultant photo requests (issue #8): create, idempotent retry, 404s, auth."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.adapters.clickhouse_store import ClickHouseStore
from app.main import DEMO_VISIT_ID, create_app, seed_demo_visit
from app.pipeline.orchestrator import VisitPipeline

_AUTH_VALUE = "photo-request-test-token"
AUTH = {"Authorization": f"Bearer {_AUTH_VALUE}"}


def _missing_photo_item_id(pipeline: VisitPipeline) -> str:
    view = pipeline.get_checklist_y(DEMO_VISIT_ID)
    for block in view.blocks:
        for segment in block.segments:
            for item in segment.items:
                if (
                    item.item_type == "Image"
                    and item.visible
                    and not any(p.attachment_ids for p in item.parts)
                ):
                    return item.item_id
    raise AssertionError("demo visit has no missing photo item")


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")
    monkeypatch.setenv("API_TOKEN", _AUTH_VALUE)
    monkeypatch.delenv("SEED_DEMO_VISIT", raising=False)
    pipeline = VisitPipeline(
        storage_dir=tmp_path / "visits", ch_store=ClickHouseStore(force_mode="fallback_json")
    )
    seed_demo_visit(pipeline)
    with TestClient(create_app(pipeline)) as client:
        yield client, pipeline, _missing_photo_item_id(pipeline)


def test_create_then_list_and_event_logged(setup):
    client, pipeline, item_id = setup
    url = f"/api/visits/{DEMO_VISIT_ID}/photo-requests"

    res = client.post(url, json={"item_id": item_id}, headers=AUTH)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["item_id"] == item_id
    assert body["status"] == "open"
    assert body["request_id"].startswith("preq_")
    assert body["item_title"]

    listed = client.get(url, headers=AUTH)
    assert listed.status_code == 200
    assert [r["request_id"] for r in listed.json()] == [body["request_id"]]

    events = pipeline.get_audit_events(DEMO_VISIT_ID)
    assert any(e.event_type == "photo_requested" for e in events)


def test_duplicate_returns_existing_open_request(setup):
    client, _, item_id = setup
    url = f"/api/visits/{DEMO_VISIT_ID}/photo-requests"
    first = client.post(url, json={"item_id": item_id}, headers=AUTH)
    second = client.post(url, json={"item_id": item_id}, headers=AUTH)
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["request_id"] == first.json()["request_id"]
    assert len(client.get(url, headers=AUTH).json()) == 1


def test_request_survives_reload(setup, tmp_path):
    client, pipeline, item_id = setup
    url = f"/api/visits/{DEMO_VISIT_ID}/photo-requests"
    created = client.post(url, json={"item_id": item_id}, headers=AUTH).json()
    reloaded = VisitPipeline(
        storage_dir=pipeline.storage_dir, ch_store=ClickHouseStore(force_mode="fallback_json")
    )
    assert [r.request_id for r in reloaded.list_photo_requests(DEMO_VISIT_ID)] == [
        created["request_id"]
    ]


def test_unknown_item_and_unknown_visit_return_404(setup):
    client, _, item_id = setup
    res = client.post(
        f"/api/visits/{DEMO_VISIT_ID}/photo-requests",
        json={"item_id": "does-not-exist"},
        headers=AUTH,
    )
    assert res.status_code == 404
    assert res.json()["error_code"] == "ITEM_NOT_FOUND"

    res = client.post(
        "/api/visits/no-such-visit/photo-requests", json={"item_id": item_id}, headers=AUTH
    )
    assert res.status_code == 404
    assert client.get("/api/visits/no-such-visit/photo-requests", headers=AUTH).status_code == 404


def test_rejects_non_photo_item_and_bad_body(setup):
    client, pipeline, _ = setup
    view = pipeline.get_checklist_y(DEMO_VISIT_ID)
    non_photo = next(
        i.item_id
        for b in view.blocks
        for s in b.segments
        for i in s.items
        if i.item_type == "Signature"
    )
    url = f"/api/visits/{DEMO_VISIT_ID}/photo-requests"
    res = client.post(url, json={"item_id": non_photo}, headers=AUTH)
    assert res.status_code == 400
    assert res.json()["error_code"] == "NOT_A_PHOTO_ITEM"

    assert client.post(url, json={"item_id": "../etc"}, headers=AUTH).status_code == 422
    assert client.post(url, json={}, headers=AUTH).status_code == 422


def test_no_token_returns_401(setup):
    client, _, item_id = setup
    url = f"/api/visits/{DEMO_VISIT_ID}/photo-requests"
    assert client.post(url, json={"item_id": item_id}).status_code == 401
    assert client.get(url).status_code == 401
    assert (
        client.post(url, json={"item_id": item_id}, headers={"Authorization": "Bearer wrong"})
        .status_code
        == 401
    )


def test_provenance_badge_carries_candidate_value_for_conflict_cards():
    from app.pipeline.facts import FactCandidate

    def badge(value):
        return FactCandidate(
            fact_id="cand-x", canonical_key="k", value=value, source_type="photo",
            source_id="img1", confidence=0.9,
        ).to_provenance_badge()

    assert badge(["Gas", "Solar"]).candidate_value == "Gas, Solar"
    assert badge(False).candidate_value == "False"
    assert badge(None).candidate_value is None


def test_visit_list_puts_open_high_flags_first(setup):
    from app.contracts.ui_views import D1Intake

    client, pipeline, _ = setup
    # Newer visit without asbestos-era priors: no open critical flag.
    newer = pipeline.create_visit(
        D1Intake(postal_code="10115", construction_year=2018, project_scope=["pv"])
    )
    flags_by_visit = {
        v: sum(
            1
            for f in pipeline.get_checklist_y(v).flags
            if f.status == "open" and f.severity == "critical"
        )
        for v in (DEMO_VISIT_ID, newer.visit_id)
    }
    assert flags_by_visit[DEMO_VISIT_ID] > flags_by_visit[newer.visit_id]
    ids = [v["visit_id"] for v in client.get("/api/visits", headers=AUTH).json()]
    assert ids.index(DEMO_VISIT_ID) < ids.index(newer.visit_id)
