"""Comprehensive tests for T-01..T-04 backend pipeline, readiness, SQLite, seeding, and #46/#47 security."""

from __future__ import annotations

import io
import os
import stat
import struct
import uuid
import wave

from fastapi.testclient import TestClient
from PIL import Image

from app.adapters.clickhouse_store import ClickHouseStore
from app.contracts.d2_ingest import VisionObservationPayload
from app.contracts.ui_views import D1Intake, ItemPatchRequest
from app.main import create_app
from app.pipeline.orchestrator import ValidationDomainError, VisitPipeline
from app.seed import DEMO_VISIT_ID, seed_demo_visits

TOKEN = uuid.uuid4().hex


def _jpeg(color: tuple[int, int, int] = (110, 120, 130)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (96, 96), color).save(buf, format="JPEG")
    return buf.getvalue()


def _valid_wav(seconds: float = 0.25, rate: int = 24_000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        n = int(rate * seconds)
        wf.writeframes(struct.pack("<" + "h" * n, *([500] * n)))
    return buf.getvalue()


def _pipeline(tmp_path) -> VisitPipeline:
    return VisitPipeline(
        storage_dir=tmp_path / "visits",
        ch_store=ClickHouseStore(force_mode="fallback_json"),
    )


def test_per_visit_ingestor_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_GEMINI", "1")
    pipeline = _pipeline(tmp_path)
    v1 = pipeline.create_visit(D1Intake(postal_code="86150", construction_year=1968, project_scope=["pv"]))
    v2 = pipeline.create_visit(D1Intake(postal_code="86316", construction_year=2020, project_scope=["pv"]))

    p1, _ = pipeline.store_photo(v1.visit_id, data=_jpeg(), filename="blurry.jpg", defer_recompute=True)
    p2, _ = pipeline.store_photo(v2.visit_id, data=_jpeg(), filename="clean.jpg", defer_recompute=True)

    st1 = pipeline._get_state(v1.visit_id)
    st2 = pipeline._get_state(v2.visit_id)
    assert pipeline._ingestor_for(st1) is not pipeline._ingestor_for(st2)

    obs_bad = VisionObservationPayload(
        photo_id=p1.photo_id,
        model_used="test",
        quality_scores={"no_reflections": 0.1, "good_brightness": 0.1, "no_fingers_shadows": 0.1},
        retake_recommended=True,
        confidence=0.9,
    )
    obs_good = VisionObservationPayload(
        photo_id=p2.photo_id,
        model_used="test",
        quality_scores={"no_reflections": 0.95, "good_brightness": 0.95, "no_fingers_shadows": 0.95},
        retake_recommended=False,
        confidence=0.95,
    )
    pipeline._ingestor_for(st1).ingest_vision_observation(obs_bad, st1.fact_store)
    pipeline._ingestor_for(st2).ingest_vision_observation(obs_good, st2.fact_store)

    rec2 = st2.fact_store.get_record("photo_quality.no_reflections")
    assert rec2 is not None and rec2.resolved_value is True


def test_deferred_photo_batch_process_and_readiness(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("API_TOKEN", TOKEN)
    pipeline = _pipeline(tmp_path)

    def fake_model(*_args, **_kwargs):
        return {
            "slot_id": "roof_covering_closeup",
            "quality_issues": [],
            "observations": [
                {
                    "key": "roof.tile_type",
                    "value": "flat_tile",
                    "number": None,
                    "confidence": 0.92,
                    "text": "flat tile visible",
                    "bbox": [100, 100, 600, 600],
                }
            ],
        }

    pipeline.ai_call = fake_model
    client = TestClient(create_app(pipeline=pipeline), headers={"Authorization": f"Bearer {TOKEN}"})

    vid = client.post(
        "/api/visits",
        json={
            "postal_code": "86150",
            "construction_year": 1968,
            "project_scope": ["pv"],
            "street_address": "Testweg 1",
            "homeowner_name": "Familie Test",
            "scheduled_date": "2026-11-29",
            "scheduled_window": "10:00 - 11:00",
        },
    ).json()["visit_id"]

    # Upload with defer_recompute=true and backoffice alias part_id
    up = client.post(
        f"/api/visits/{vid}/photos?defer_recompute=true",
        files={"file": ("roof.jpg", _jpeg(), "image/jpeg")},
        data={"part_id": "a21f5534-2048-4635-9a47-4786677b58da"},
    )
    assert up.status_code == 202
    photo_id = up.json()["photo_id"]

    # Readiness sees pending deferred photo
    r_before = client.get(f"/api/visits/{vid}/readiness").json()
    assert r_before["pending_photo_analysis"] == 1
    assert r_before["is_ready_to_leave"] is False

    # Process batch runs vision + clears deferred queue
    proc = client.post(f"/api/visits/{vid}/process")
    assert proc.status_code == 200
    body = proc.json()
    assert photo_id in body["processed_photo_ids"]
    assert body["readiness"]["pending_photo_analysis"] == 0
    assert body["checklist_y"]["summary"]["street_address"] == "Testweg 1"
    assert body["checklist_y"]["summary"]["homeowner_name"] == "Familie Test"


def test_analysis_failed_photos_and_submit_persist_across_sqlite_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("API_TOKEN", TOKEN)
    storage = tmp_path / "visits"
    p1 = VisitPipeline(storage_dir=storage, ch_store=ClickHouseStore(force_mode="fallback_json"))

    def broken(*_args, **_kwargs):
        raise RuntimeError("boom")

    p1.ai_call = broken
    v = p1.create_visit(
        D1Intake(
            postal_code="86150",
            construction_year=1968,
            project_scope=["pv"],
            street_address="Persistweg 5",
        )
    )
    p1.store_photo(v.visit_id, data=_jpeg(), filename="bad.jpg")
    p1.submit_visit(
        v.visit_id,
        submission_completeness="exception",
        exception_reason="locked_room",
        exception_note="Basement locked by tenant",
    )

    # Verify strict 0600 file permissions on SQLite DB & state.json (#47)
    db_mode = stat.S_IMODE(os.stat(storage / "site_visit.db").st_mode)
    state_mode = stat.S_IMODE(os.stat(storage / v.visit_id / "state.json").st_mode)
    assert db_mode == 0o600
    assert state_mode == 0o600

    # Reload a brand-new VisitPipeline instance from the same storage_dir
    p2 = VisitPipeline(storage_dir=storage, ch_store=ClickHouseStore(force_mode="fallback_json"))
    reloaded = p2.get_checklist_y(v.visit_id)
    assert reloaded.summary.submission_status == "exception"
    assert reloaded.summary.submitted_at is not None
    assert "PHOTO-NOT-ANALYSED" in [f.rule_code for f in reloaded.flags]


def test_ios_sync_applies_answers_and_voice_note_persists_audio(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("MOCK_GRADIUM", "1")
    monkeypatch.setenv("API_TOKEN", TOKEN)
    pipeline = _pipeline(tmp_path)
    client = TestClient(create_app(pipeline=pipeline), headers={"Authorization": f"Bearer {TOKEN}"})

    created = client.post(
        "/api/visits",
        json={"postal_code": "86150", "construction_year": 1968, "project_scope": ["pv"]},
    ).json()
    vid = created["visit_id"]

    # Pick a Freetext item from checklist-y
    freetext_id = next(
        item["item_id"]
        for block in created["blocks"]
        for seg in block["segments"]
        for item in seg["items"]
        if item["item_type"] == "Freetext"
    )

    sync = client.post(
        f"/api/visits/{vid}/sync",
        json={
            "client_batch_id": "b-1",
            "answers": [{"item_id": freetext_id, "value": "Checked on site"}],
            "photos": [],
            "audio": [],
            "draft_facts": [],
        },
    )
    assert sync.status_code == 200
    assert freetext_id in sync.json()["applied_answer_ids"]

    y = client.get(f"/api/visits/{vid}/checklist-y").json()
    updated_item = next(
        item
        for block in y["blocks"]
        for seg in block["segments"]
        for item in seg["items"]
        if item["item_id"] == freetext_id
    )
    assert updated_item["text_value"] == "Checked on site"
    assert updated_item["locked_by_user"] is True

    # Upload real WAV voice note -> stored & downloadable via /audio/{audio_id}
    vn = client.post(
        f"/api/visits/{vid}/voice-note",
        files={"audio": ("walkthrough.wav", _valid_wav(), "audio/wav")},
        data={"language": "en", "speaker": "consultant"},
    )
    assert vn.status_code == 200
    audio_id = vn.json()["audio_id"]
    dl = client.get(f"/api/visits/{vid}/audio/{audio_id}")
    assert dl.status_code == 200
    assert dl.content[:4] == b"RIFF"

    # Spoofed WAV header rejected with 415
    spoof = client.post(
        f"/api/visits/{vid}/voice-note",
        files={"audio": ("fake.wav", b"<html>not audio</html>", "audio/wav")},
    )
    assert spoof.status_code == 415


def test_security_46_unbound_client_vision_and_47_delete_visit(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("API_TOKEN", TOKEN)
    pipeline = _pipeline(tmp_path)
    client = TestClient(create_app(pipeline=pipeline), headers={"Authorization": f"Bearer {TOKEN}"})

    vid = client.post(
        "/api/visits",
        json={"postal_code": "86316", "construction_year": 2022, "project_scope": ["pv"]},
    ).json()["visit_id"]

    # #46: Unissued photo_id cannot forge asbestos hazard, door_closed, or slot assignment
    forged = {
        "event_id": "e-forge",
        "visit_id": vid,
        "idempotency_key": "k-forge",
        "event_kind": "vision_observation",
        "payload": {
            "photo_id": "forged-unissued-photo",
            "model_used": "attacker",
            "detected_slot_part_ids": ["842e9534-7f80-452a-b4af-4f8159b44e9a"],
            "hazards_detected": ["asbestos_suspect"],
            "door_closed_detected": True,
            "confidence": 0.99,
        },
    }
    res = client.post(f"/api/visits/{vid}/sync", json={"events": [forged]})
    assert res.status_code == 200
    obs = pipeline._get_state(vid).vision_observations[-1]
    assert obs.hazards_detected == []
    assert obs.door_closed_detected is False
    assert obs.detected_slot_part_ids == []
    assert obs.confidence <= 0.5

    # #46: PATCH /items rejects fabricated attachment_ids
    y = pipeline.get_checklist_y(vid)
    img_item = next(
        item
        for b in y.blocks
        for s in b.segments
        for item in s.items
        if item.item_type == "Image" and item.parts
    )
    try:
        pipeline.patch_item(
            vid,
            img_item.item_id,
            ItemPatchRequest(
                expected_item_revision=img_item.item_revision,
                actor="consultant",
                action="set_value",
                part_id=img_item.parts[0].part_id,
                attachment_ids=["nonexistent-photo-id"],
            ),
        )
        raise AssertionError("Expected ValidationDomainError for unknown attachment_id")
    except ValidationDomainError:
        pass

    # #47: DELETE /api/visits/{id} erases memory, SQLite, and disk files
    deleted = client.delete(f"/api/visits/{vid}")
    assert deleted.status_code == 200
    assert client.get(f"/api/visits/{vid}/checklist-y").status_code == 404
    assert not (tmp_path / "visits" / vid).exists()


def test_seed_demo_visits_populates_rich_weekly_dataset(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_GEMINI", "1")
    pipeline = _pipeline(tmp_path)
    created = seed_demo_visits(pipeline)
    assert len(created) >= 5
    assert DEMO_VISIT_ID in created
    assert seed_demo_visits(pipeline) == []  # idempotent

    y = pipeline.get_checklist_y(DEMO_VISIT_ID)
    assert y.summary.title == "Lindenweg 7"
    assert y.summary.homeowner_name == "Familie Weber"
    assert y.summary.photo_count == 8
    rule_codes = {f.rule_code for f in y.flags if f.rule_code}
    assert any("TRGS519" in rc or "ASBESTOS" in rc for rc in rule_codes)
    assert any("VDE4100" in rc for rc in rule_codes)

    readiness = pipeline.get_readiness_report(DEMO_VISIT_ID)
    assert readiness.is_ready_to_leave is False
    assert readiness.open_critical_flags >= 1

    # Multi-part roof image slots must NOT fan out asbestos garage photos into "Roof surfaces to cover".
    part_attachments: dict[str, list[str]] = {}
    for blk in y.blocks:
        for seg in blk.segments:
            for item in seg.items:
                for part in item.parts:
                    if part.part_id in (
                        "842e9534-7f80-452a-b4af-4f8159b44e9a",
                        "c917b002-098d-4a22-bc66-b1846b33a641",
                    ):
                        part_attachments[part.part_id] = list(part.attachment_ids)

    to_cover = set(part_attachments["842e9534-7f80-452a-b4af-4f8159b44e9a"])
    not_to_cover = set(part_attachments["c917b002-098d-4a22-bc66-b1846b33a641"])
    assert len(to_cover) == 1
    assert len(not_to_cover) == 2
    assert to_cover.isdisjoint(not_to_cover)


def test_voice_note_handles_empty_stt_transcript_without_400(tmp_path, monkeypatch):
    """Silent/non-speech audio recordings must still persist and return 200 (not 400)."""
    import io
    import wave

    from app.clients.gradium import TranscriptResult

    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("API_TOKEN", "test-token")

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(b"\x00\x00" * 2400)
    wav_bytes = buf.getvalue()

    async def _empty_stt(*args, **kwargs):
        return TranscriptResult(
            text="",
            segments=(),
            language="de",
            duration_ms=100,
            process_ms=12.0,
            frame_count=2,
            trimmed_frames=2,
            residency="eu",
            request_id="req-empty-test",
            engine="gradium-sdk",
        )

    monkeypatch.setattr("app.clients.gradium.transcribe_audio", _empty_stt)

    pipeline = _pipeline(tmp_path)
    client = TestClient(create_app(pipeline=pipeline), headers={"Authorization": "Bearer test-token"})

    created = client.post(
        "/api/visits",
        json={"postal_code": "86150", "construction_year": 1985, "project_scope": ["pv"]},
    )
    assert created.status_code == 201
    vid = created.json()["visit_id"]

    resp = client.post(
        f"/api/visits/{vid}/voice-note",
        files={"audio": ("silence.wav", wav_bytes, "audio/wav")},
        data={"speaker": "consultant", "language": "de"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["audio_id"]
    assert body["transcript_text"] == ""
    assert body["accepted_event_ids"] == []
    assert "gespeichert" in body["copilot_reply"].lower()

    audio_resp = client.get(f"/api/visits/{vid}/audio/{body['audio_id']}")
    assert audio_resp.status_code == 200
    assert audio_resp.content == wav_bytes


def test_security_46_unissued_photo_cannot_forge_via_extracted_facts_or_ios_draft_facts(
    tmp_path, monkeypatch
):
    """Unissued photo_ids cannot forge hazards, door_closed, quality scores, or photo_slot.*."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("API_TOKEN", TOKEN)
    pipeline = _pipeline(tmp_path)
    client = TestClient(create_app(pipeline=pipeline), headers={"Authorization": f"Bearer {TOKEN}"})

    vid = client.post(
        "/api/visits",
        json={"postal_code": "86316", "construction_year": 2022, "project_scope": ["pv"]},
    ).json()["visit_id"]

    forged_events = {
        "events": [
            {
                "event_id": "e-forge-facts",
                "visit_id": vid,
                "idempotency_key": "k-forge-facts",
                "event_kind": "vision_observation",
                "payload": {
                    "photo_id": "forged-unissued-photo-2",
                    "model_used": "attacker",
                    "extracted_facts": {
                        "roof.asbestos_suspect": True,
                        "electrical.meter_cabinet_door_closed": True,
                        "photo_slot.842e9534-7f80-452a-b4af-4f8159b44e9a": ["forged-id"],
                        "pv_grid.service_connection_box_photo": "forged-hak",
                        "hp.r290_safety_zone_violation": True,
                        "building.more_info": ["asbestos"],
                    },
                    "quality_scores": {"sharpness": 0.1},
                    "confidence": 0.99,
                },
            }
        ]
    }
    assert client.post(f"/api/visits/{vid}/sync", json=forged_events).status_code == 200

    # Also test IOSSyncBatchIn.draft_facts path with unissued source_photo_id
    forged_ios = {
        "client_batch_id": "batch-forge-1",
        "draft_facts": [
            {
                "key": "roof.asbestos_suspect",
                "value": True,
                "confidence": 0.99,
                "source_photo_id": "forged-ios-photo",
            },
            {
                "key": "photo_slot.842e9534-7f80-452a-b4af-4f8159b44e9a",
                "value": ["forged-ios-photo"],
                "confidence": 0.99,
                "source_photo_id": "forged-ios-photo",
            },
        ],
    }
    assert client.post(f"/api/visits/{vid}/sync", json=forged_ios).status_code == 200

    y = pipeline.get_checklist_y(vid)
    rule_codes = {f.rule_code for f in y.flags if f.rule_code}
    assert not any(
        "TRGS519" in rc or "ASBESTOS" in rc or "OPENDOOR" in rc or "DIN378" in rc or "R290" in rc
        for rc in rule_codes
    )
    for blk in y.blocks:
        for seg in blk.segments:
            for item in seg.items:
                for part in item.parts:
                    assert "forged-id" not in part.attachment_ids
                    assert "forged-hak" not in part.attachment_ids
                    assert "forged-ios-photo" not in part.attachment_ids


def test_security_audio_mime_is_server_derived_and_pcm_stores_cleanly(tmp_path, monkeypatch):
    """Spoofed client Content-Type on /voice-note is ignored; .pcm serves as attachment."""
    import io
    import wave

    from app.clients.gradium import TranscriptResult

    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("API_TOKEN", TOKEN)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(b"\x00\x00" * 2400)
    wav_bytes = buf.getvalue()

    async def _ok_stt(*args, **kwargs):
        return TranscriptResult(
            text="Testaufnahme",
            segments=(),
            language="de",
            duration_ms=100,
            process_ms=5.0,
            frame_count=2,
            trimmed_frames=0,
            residency="eu",
            request_id="req-mime-test",
            engine="gradium-sdk",
        )

    monkeypatch.setattr("app.clients.gradium.transcribe_audio", _ok_stt)
    pipeline = _pipeline(tmp_path)
    client = TestClient(create_app(pipeline=pipeline), headers={"Authorization": f"Bearer {TOKEN}"})

    vid = client.post(
        "/api/visits",
        json={"postal_code": "86150", "construction_year": 1995, "project_scope": ["pv"]},
    ).json()["visit_id"]

    resp = client.post(
        f"/api/visits/{vid}/voice-note",
        files={"audio": ("polyglot.wav", wav_bytes, "text/html")},
        data={"speaker": "consultant", "language": "de"},
    )
    assert resp.status_code == 200
    audio_id = resp.json()["audio_id"]

    served = client.get(f"/api/visits/{vid}/audio/{audio_id}")
    assert served.status_code == 200
    assert served.headers["content-type"].startswith("audio/wav")

    # Direct .pcm storage & safe attachment serving
    rec = pipeline.store_audio_asset(
        vid,
        audio_id="pcm-test-1",
        data=b"\x00\x00" * 64,
        filename="chunk.pcm",
        mime_type="text/html",  # untrusted caller value must be overridden server-side
    )
    assert rec.mime_type == "application/octet-stream"
    served_pcm = client.get(f"/api/visits/{vid}/audio/pcm-test-1")
    assert served_pcm.status_code == 200
    assert served_pcm.headers["content-type"].startswith("application/octet-stream")
    assert served_pcm.headers["content-disposition"].startswith("attachment;")


def test_security_47_delete_visit_erases_visit_store_and_event_bus_ram(tmp_path, monkeypatch):
    """DELETE /api/visits/{id} purges VisitStore RAM indexes and InMemoryEventBus replay buffer."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("API_TOKEN", TOKEN)
    pipeline = _pipeline(tmp_path)
    client = TestClient(create_app(pipeline=pipeline), headers={"Authorization": f"Bearer {TOKEN}"})

    created = client.post(
        "/api/visits",
        headers={"Idempotency-Key": "create-erase-check-1"},
        json={"postal_code": "86150", "construction_year": 1985, "project_scope": ["pv"]},
    )
    assert created.status_code == 201
    vid = created.json()["visit_id"]

    assert vid in pipeline.visit_store._visits
    assert len(pipeline.event_bus.get_history(vid)) >= 1

    deleted = client.delete(f"/api/visits/{vid}")
    assert deleted.status_code == 200
    assert vid not in pipeline.visit_store._visits
    assert vid not in pipeline.visit_store._events
    assert vid not in pipeline.visit_store._idempotency_keys
    assert "create-erase-check-1" not in pipeline.visit_store._create_idempotency_index
    assert pipeline.event_bus.get_history(vid) == []
