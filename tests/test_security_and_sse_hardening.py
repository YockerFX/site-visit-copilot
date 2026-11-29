"""Security, trust-boundary, SSE keepalive, GDPR erasure, and orchestrator hardening tests."""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from starlette.requests import Request

from app.adapters.clickhouse_store import ClickHouseStore
from app.api.routes import CLIENT_VISION_MAX_CONFIDENCE, stream_visit_events
from app.checklists import get_registry, set_registry
from app.checklists.registry import ChecklistRegistry
from app.contracts.d2_ingest import (
    D2EventEnvelope,
    SyncBatchRequest,
    VisionObservationPayload,
)
from app.contracts.reonic_schema import Checklist
from app.contracts.ui_views import D1Intake, ItemPatchRequest, SSEEventPayload
from app.main import create_app
from app.pipeline.orchestrator import ValidationDomainError, VisitPipeline
from app.uploads import erase_visit_data


def _jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), (80, 140, 200)).save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _make_app_and_pipeline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[TestClient, VisitPipeline, str]:
    token = uuid.uuid4().hex
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")
    monkeypatch.setenv("API_TOKEN", token)
    pipeline = VisitPipeline(
        storage_dir=tmp_path / "visits",
        ch_store=ClickHouseStore(force_mode="fallback_json"),
    )
    client = TestClient(
        create_app(pipeline=pipeline),
        headers={"Authorization": f"Bearer {token}"},
    )
    return client, pipeline, token


def _create_visit(client: TestClient) -> str:
    resp = client.post(
        "/api/visits",
        json={
            "postal_code": "86150",
            "construction_year": 1968,
            "project_scope": ["pv", "heat_pump"],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["visit_id"]


# ---------------------------------------------------------------------------
# 1. SSE heartbeat survival & Last-Event-ID preservation (Roast P0)
# ---------------------------------------------------------------------------


def test_sse_stream_survives_heartbeat_timeout_and_preserves_last_event_id(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Timeout emits ': keepalive' comment without killing generator or emitting synthetic id:."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")
    pipeline = VisitPipeline(
        storage_dir=tmp_path / "visits",
        ch_store=ClickHouseStore(force_mode="fallback_json"),
    )
    visit = pipeline.create_visit(
        D1Intake(postal_code="86150", construction_year=1968, project_scope=["pv"])
    )
    visit_id = visit.visit_id

    async def _run() -> list[str]:
        scope = {
            "type": "http",
            "method": "GET",
            "path": f"/api/visits/{visit_id}/events",
            "headers": [],
            "query_string": b"",
        }

        async def _receive() -> dict[str, Any]:
            await asyncio.sleep(30)
            return {"type": "http.request", "body": b"", "more_body": False}

        req = Request(scope, _receive)
        response = await stream_visit_events(
            visit_id=visit_id,
            request=req,
            pipeline=pipeline,
            last_event_id=None,
            heartbeat_seconds=0.05,
            max_events=1,
        )

        frames: list[str] = []

        async def _publish_later() -> None:
            await asyncio.sleep(0.13)
            pipeline.event_bus.publish_sync(
                SSEEventPayload(
                    event_type="y_delta",
                    visit_id=visit_id,
                    visit_revision=2,
                    changed_item_ids=["item-1"],
                    message="updated after keepalive",
                )
            )

        pub_task = asyncio.create_task(_publish_later())
        async for chunk in response.body_iterator:
            frames.append(chunk if isinstance(chunk, str) else chunk.decode("utf-8"))
        await pub_task
        return frames

    frames = asyncio.run(_run())
    keepalives = [f for f in frames if f == ": keepalive\n\n"]
    data_frames = [f for f in frames if f.startswith("event: ")]
    assert len(keepalives) >= 1
    assert all("id: hb-" not in f for f in frames)
    assert len(data_frames) == 1
    assert "event: y_delta" in data_frames[0]
    assert "updated after keepalive" in data_frames[0]


# ---------------------------------------------------------------------------
# 2. Per-visit D2Ingestor isolation (Roast P0)
# ---------------------------------------------------------------------------


def test_per_visit_d2_ingestor_isolates_idempotency_and_photo_quality(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two visits sharing the same idempotency key or photo quality observations never collide."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")
    pipeline = VisitPipeline(
        storage_dir=tmp_path / "visits",
        ch_store=ClickHouseStore(force_mode="fallback_json"),
    )
    v1 = pipeline.create_visit(
        D1Intake(postal_code="86150", construction_year=1968, project_scope=["pv"])
    )
    v2 = pipeline.create_visit(
        D1Intake(postal_code="86316", construction_year=2020, project_scope=["pv"])
    )

    state1 = pipeline._get_state(v1.visit_id)
    state2 = pipeline._get_state(v2.visit_id)
    assert state1.ingestor is not state2.ingestor

    # Visit 1 ingests a poor-quality vision observation with idempotency_key="shared-key-1"
    env1 = D2EventEnvelope(
        event_id="evt-v1",
        visit_id=v1.visit_id,
        idempotency_key="shared-key-1",
        client_seq=1,
        event_kind="vision_observation",
        payload=VisionObservationPayload(
            photo_id="p-v1",
            model_used="gemini-4-neon",
            quality_scores={
                "no_reflections": 0.2,
                "good_brightness": 0.2,
                "no_fingers_shadows": 0.2,
            },
            confidence=0.9,
        ),
    )
    res1 = pipeline.sync_events(v1.visit_id, SyncBatchRequest(events=[env1]))
    assert res1.accepted_event_ids == ["evt-v1"]
    assert state1.fact_store.get_value("photo_quality.no_reflections") is False

    # Visit 2 uses the EXACT SAME idempotency_key and good quality scores -> MUST NOT dedupe or inherit v1's scores
    env2 = D2EventEnvelope(
        event_id="evt-v2",
        visit_id=v2.visit_id,
        idempotency_key="shared-key-1",
        client_seq=1,
        event_kind="vision_observation",
        payload=VisionObservationPayload(
            photo_id="p-v2",
            model_used="gemini-4-neon",
            quality_scores={
                "no_reflections": 0.95,
                "good_brightness": 0.95,
                "no_fingers_shadows": 0.95,
            },
            confidence=0.95,
        ),
    )
    res2 = pipeline.sync_events(v2.visit_id, SyncBatchRequest(events=[env2]))
    assert res2.accepted_event_ids == ["evt-v2"]
    assert res2.deduped_event_ids == []
    assert state2.fact_store.get_value("photo_quality.no_reflections") is True
    assert state1.fact_store.get_value("photo_quality.no_reflections") is False


# ---------------------------------------------------------------------------
# 3. GDPR Erasure DELETE /api/visits/{visit_id} (Aikido #47)
# ---------------------------------------------------------------------------


def test_delete_visit_erases_disk_visit_store_registry_sse_and_clickhouse(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DELETE /api/visits/{id} requires auth and erases memory, disk, VisitStore, registry, and ClickHouse."""
    client, pipeline, _ = _make_app_and_pipeline(tmp_path, monkeypatch)

    prev_registry = get_registry()
    isolated_registry = ChecklistRegistry(visits_dir=tmp_path / "registry_visits")
    set_registry(isolated_registry)
    try:
        visit_id = _create_visit(client)
        isolated_registry.create_visit(visit_id=visit_id, template_id="default")
        assert (tmp_path / "registry_visits" / f"{visit_id}.json").is_file()

        # Upload a photo and confirm a flag so media + ClickHouse rows exist
        r_photo = client.post(
            f"/api/visits/{visit_id}/photos",
            files={"file": ("meter.jpg", _jpeg_bytes(), "image/jpeg")},
        )
        assert r_photo.status_code == 202
        visit_dir = pipeline.storage_dir / visit_id
        assert visit_dir.is_dir()
        assert pipeline.visit_store.has_visit(visit_id)

        # Unauthenticated DELETE must fail with 401
        unauth = TestClient(client.app)
        assert unauth.delete(f"/api/visits/{visit_id}").status_code == 401

        # Authenticated DELETE succeeds and cleans every layer
        r_del = client.delete(f"/api/visits/{visit_id}")
        assert r_del.status_code == 200, r_del.text
        body = r_del.json()
        assert body["deleted"] is True
        assert body["visit_id"] == visit_id
        assert body["clickhouse"]["deleted"] is True

        assert not pipeline.has_visit(visit_id)
        assert not visit_dir.exists()
        assert not pipeline.visit_store.has_visit(visit_id)
        assert not (tmp_path / "registry_visits" / f"{visit_id}.json").exists()
        assert pipeline.event_bus.get_history(visit_id) == []

        # Second DELETE returns 404
        assert client.delete(f"/api/visits/{visit_id}").status_code == 404
        assert client.get(f"/api/visits/{visit_id}/checklist-y").status_code == 404
    finally:
        set_registry(prev_registry)


# ---------------------------------------------------------------------------
# 4. Safe visit_id rejects "." and dotted IDs (Aikido B1)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_id", [".", "..", "visit.1", ".hidden", "../escape", "a/b"])
def test_unsafe_visit_ids_rejected_everywhere(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    bad_id: str,
) -> None:
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")
    pipeline = VisitPipeline(
        storage_dir=tmp_path / "visits",
        ch_store=ClickHouseStore(force_mode="fallback_json"),
    )
    with pytest.raises(ValidationDomainError):
        pipeline.create_visit(
            D1Intake(postal_code="86150", construction_year=1970, project_scope=["pv"]),
            visit_id=bad_id,
        )
    with pytest.raises(ValueError, match="Invalid visit_id"):
        erase_visit_data(bad_id, tmp_path / "visits")


# ---------------------------------------------------------------------------
# 5. /live-bundle trust-boundary hardening (Aikido #46)
# ---------------------------------------------------------------------------


def test_live_bundle_enforces_extra_forbid_strips_paths_caps_confidence_and_size(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, pipeline, _ = _make_app_and_pipeline(tmp_path, monkeypatch)
    visit_id = _create_visit(client)

    # 1. extra="forbid" rejects unknown top-level keys with 422
    r_extra = client.post(
        f"/api/visits/{visit_id}/live-bundle",
        json={"photos": [], "unexpected_field": "should_fail"},
    )
    assert r_extra.status_code == 422

    # 2. Client path/storage_uri stripped, forced_photo_id ignored, confidence capped to <= 0.6
    b64_img = base64.b64encode(_jpeg_bytes()).decode("ascii")
    r_ok = client.post(
        f"/api/visits/{visit_id}/live-bundle",
        json={
            "session": {"id": 12},
            "photos": [
                {
                    "photo_id": "client_forged_id",
                    "slot_id": "meter_cabinet",
                    "filename": "m.jpg",
                    "path": "/etc/passwd",
                    "storage_uri": "/etc/shadow",
                    "confidence": 0.99,
                    "image_base64": b64_img,
                },
                {
                    "photo_id": "unbacked_photo",
                    "filename": "ghost.jpg",
                    "path": "/etc/passwd",
                    "storage_uri": "/etc/hosts",
                    "confidence": 0.98,
                },
            ],
            "observations": [
                {
                    "item_id": "meter_cabinet_replacement_needed",
                    "value": "Yes",
                    "confidence": 0.99,
                    "photo_id": "client_forged_id",
                }
            ],
        },
    )
    assert r_ok.status_code == 200, r_ok.text
    state = pipeline._get_state(visit_id)
    assert "client_forged_id" not in state.photos
    for photo in state.photos.values():
        assert photo.storage_uri != "/etc/passwd"
        assert photo.storage_uri != "/etc/shadow"
        assert photo.storage_uri != "/etc/hosts"
    assert state.vision_observations
    assert all(
        obs.confidence <= CLIENT_VISION_MAX_CONFIDENCE for obs in state.vision_observations
    )

    # 3. Cumulative decoded byte cap (> 30 MiB) rejected with 413
    monkeypatch.setattr("app.pipeline.orchestrator._MAX_LIVE_BUNDLE_BYTES", 1024)
    big_b64 = base64.b64encode(_jpeg_bytes() + b"\x00" * 1500).decode("ascii")
    r_big = client.post(
        f"/api/visits/{visit_id}/live-bundle",
        json={"photos": [{"filename": "big.jpg", "image_base64": big_b64}]},
    )
    assert r_big.status_code == 413


# ---------------------------------------------------------------------------
# 6. /sync iOS source_photo_id verification, sanitized 422, & submit bounds
# ---------------------------------------------------------------------------


def test_sync_drops_unissued_ios_source_photo_id_and_sanitizes_422(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, pipeline, _ = _make_app_and_pipeline(tmp_path, monkeypatch)
    visit_id = _create_visit(client)

    # 1. Forged source_photo_id is dropped on iOS sync (warning logs visit_id only)
    forged_pid = "forged-client-photo-999"
    with caplog.at_level(logging.WARNING, logger="app.api.routes"):
        r_ios = client.post(
            f"/api/visits/{visit_id}/sync",
            json={
                "client_batch_id": "ios-batch-1",
                "draft_facts": [
                    {
                        "key": "pv.roof_tile_type",
                        "value": "Flat tile",
                        "confidence": 0.95,
                        "source_photo_id": forged_pid,
                    }
                ],
            },
        )
    assert r_ios.status_code == 200, r_ios.text
    state = pipeline._get_state(visit_id)
    assert all(obs.photo_id != forged_pid for obs in state.vision_observations)
    assert any(obs.photo_id == "ios-batch-ios-batch-1" for obs in state.vision_observations)
    assert any(visit_id in rec.getMessage() for rec in caplog.records)
    assert all(forged_pid not in rec.getMessage() for rec in caplog.records)

    # 2. Sanitized 422 on invalid /sync payloads (neither canonical nor iOS echoes input/ctx)
    submitted_marker = "UNEXPECTED_SYNC_INPUT_MARKER_777"
    r_bad_events = client.post(
        f"/api/visits/{visit_id}/sync",
        json={"events": [{"event_id": submitted_marker}]},
    )
    assert r_bad_events.status_code == 422
    assert submitted_marker not in r_bad_events.text
    assert r_bad_events.json()["error_code"] == "VALIDATION_ERROR"
    for err in r_bad_events.json()["detail"]["errors"]:
        assert set(err.keys()) == {"loc", "msg", "type"}

    r_bad_ios = client.post(
        f"/api/visits/{visit_id}/sync",
        json={"client_batch_id": "", "audio": [{"client_id": submitted_marker, "duration_s": -5}]},
    )
    assert r_bad_ios.status_code == 422
    assert submitted_marker not in r_bad_ios.text
    assert r_bad_ios.json()["error_code"] == "VALIDATION_ERROR"

    # 3. IOSSubmitVisitIn.overridden_issue_ids bounded to max 100 items / 128 chars
    r_too_many = client.post(
        f"/api/visits/{visit_id}/submit",
        json={
            "submission_completeness": "exception",
            "overridden_issue_ids": [f"flag-{i}" for i in range(101)],
        },
    )
    assert r_too_many.status_code == 422

    r_too_long = client.post(
        f"/api/visits/{visit_id}/submit",
        json={
            "submission_completeness": "exception",
            "overridden_issue_ids": ["x" * 129],
        },
    )
    assert r_too_long.status_code == 422


# ---------------------------------------------------------------------------
# 7. GET /health omits internals & .wav magic-byte rejection
# ---------------------------------------------------------------------------


def test_root_health_omits_internals_and_wav_rejects_spoofed_bytes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, _ = _make_app_and_pipeline(tmp_path, monkeypatch)

    # Unauthenticated GET /health returns minimal status only
    unauth = TestClient(client.app)
    r_health = unauth.get("/health")
    assert r_health.status_code == 200
    assert r_health.json() == {"status": "ok", "ok": True}

    # Spoofed .wav bytes rejected with HTTP 415 on /api/voice/transcribe and /api/visits/{id}/voice-note
    spoofed_wav = b"<html>not a real wave file</html>"
    r_voice = client.post(
        "/api/voice/transcribe",
        files={"audio": ("spoof.wav", spoofed_wav, "audio/wav")},
    )
    assert r_voice.status_code == 415

    visit_id = _create_visit(client)
    r_note = client.post(
        f"/api/visits/{visit_id}/voice-note",
        files={"audio": ("spoof.wav", spoofed_wav, "audio/wav")},
    )
    assert r_note.status_code == 415


# ---------------------------------------------------------------------------
# 8. locksSegment enforcement, unlock cleanup, & non-blocking startup recovery
# ---------------------------------------------------------------------------


def test_locks_segment_unlock_cleanup_and_non_blocking_startup_recovery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, pipeline, _ = _make_app_and_pipeline(tmp_path, monkeypatch)

    locking_checklist = Checklist.model_validate(
        {
            "name": "Locking Segment Test",
            "type": "h360Offer",
            "blocks": [
                {
                    "name": "Block 1",
                    "textColor": "#111111",
                    "backgroundColor": "#ffffff",
                    "segments": [
                        {
                            "name": "Locked Segment",
                            "textColor": "#111111",
                            "backgroundColor": "#f3f4f6",
                            "items": [
                                {
                                    "id": "item-note",
                                    "type": "Freetext",
                                    "title": "Installer note",
                                    "required": False,
                                },
                                {
                                    "id": "item-cb",
                                    "type": "Checkbox",
                                    "title": "Checks",
                                    "parts": [{"id": "cb-p1", "text": "Checked", "required": False}],
                                },
                                {
                                    "id": "item-sig-lock",
                                    "type": "Signature",
                                    "title": "Customer sign-off",
                                    "required": True,
                                    "locksSegment": True,
                                    "signingPersonType": "Customer",
                                },
                            ],
                        }
                    ],
                }
            ],
        }
    )

    visit = pipeline.create_visit(
        D1Intake(postal_code="86150", construction_year=1975, project_scope=["pv"]),
        visit_id="visit-lock-1",
        checklist_override=locking_checklist,
    )

    # 1. Patch Checkbox then unlock -> stale checked_parts cleared
    cb_patched = pipeline.patch_item(
        visit.visit_id,
        "item-cb",
        ItemPatchRequest(
            expected_item_revision=1,
            actor="consultant",
            action="set_value",
            part_id="cb-p1",
            checked=True,
        ),
    )
    assert cb_patched.parts[0].checked is True
    cb_unlocked = pipeline.patch_item(
        visit.visit_id,
        "item-cb",
        ItemPatchRequest(
            expected_item_revision=cb_patched.item_revision,
            actor="consultant",
            action="unlock",
        ),
    )
    assert cb_unlocked.locked_by_user is False
    assert "checked_parts" not in pipeline._get_state(visit.visit_id).manual_overrides["item-cb"]

    # 2. Sign the locksSegment signature -> sibling item edits rejected with 409 SEGMENT_LOCKED
    r_sign = client.patch(
        f"/api/visits/{visit.visit_id}/items/item-sig-lock",
        json={
            "expected_item_revision": 1,
            "actor": "homeowner",
            "action": "sign",
            "signer_name": "Erika Example",
        },
    )
    assert r_sign.status_code == 200, r_sign.text

    r_blocked = client.patch(
        f"/api/visits/{visit.visit_id}/items/item-note",
        json={
            "expected_item_revision": 1,
            "actor": "consultant",
            "action": "set_value",
            "text_value": "Attempted post-sign edit",
        },
    )
    assert r_blocked.status_code == 409
    assert r_blocked.json()["error_code"] == "SEGMENT_LOCKED"

    # 3. Unlocking the signature restores editing on sibling items
    sig_rev = r_sign.json()["item_revision"]
    r_unlock_sig = client.patch(
        f"/api/visits/{visit.visit_id}/items/item-sig-lock",
        json={
            "expected_item_revision": sig_rev,
            "actor": "planner",
            "action": "unlock",
        },
    )
    assert r_unlock_sig.status_code == 200, r_unlock_sig.text

    r_allowed = client.patch(
        f"/api/visits/{visit.visit_id}/items/item-note",
        json={
            "expected_item_revision": 1,
            "actor": "consultant",
            "action": "set_value",
            "text_value": "Edited after signature unlocked",
        },
    )
    assert r_allowed.status_code == 200
    assert r_allowed.json()["text_value"] == "Edited after signature unlocked"

    # 4. Startup recovery (_load_single_visit) never calls adjudicator.adjudicate
    called: list[bool] = []

    def _forbid_adjudicate(*args: Any, **kwargs: Any) -> Any:
        called.append(True)
        raise AssertionError("Startup recovery must not invoke live adjudicator")

    monkeypatch.setattr("app.pipeline.adjudicator.Decision1Adjudicator.adjudicate", _forbid_adjudicate)
    restarted = VisitPipeline(
        storage_dir=tmp_path / "visits",
        ch_store=ClickHouseStore(force_mode="fallback_json"),
    )
    assert restarted.has_visit("visit-lock-1")
    assert called == []
