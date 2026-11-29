"""Security tests for checklist protection (#37), request limits (#38), and leak prevention (#49)."""

from __future__ import annotations

import asyncio
import io
import logging
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.adapters.clickhouse_store import ClickHouseStore
from app.api.routes import _read_upload_bounded, register_exception_handlers, router
from app.contracts.d2_ingest import (
    ChatMessagePayload,
    D2EventEnvelope,
    SyncBatchRequest,
    TranscriptChunkPayload,
    TranscriptSegmentIn,
    VisionObservationPayload,
    VoiceNotePayload,
)
from app.contracts.ui_views import D1Intake
from app.pipeline.orchestrator import VisitPipeline


def _real_jpeg() -> bytes:
    # a decodable image: uploads that cannot be re-encoded are rejected (EXIF hygiene)
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (90, 120, 150)).save(buf, format="JPEG")
    return buf.getvalue()


_MINIMAL_JPEG = _real_jpeg()


def _make_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(router)
    app.state.pipeline = VisitPipeline(
        storage_dir=tmp_path / "visits",
        ch_store=ClickHouseStore(force_mode="fallback_json"),
    )
    return TestClient(app)


def _minimal_checklist(
    *,
    name: str = "custom_tpl",
    num_blocks: int = 1,
    items_per_block: int = 1,
) -> dict[str, Any]:
    blocks = []
    idx = 0
    for b in range(num_blocks):
        items = []
        for _ in range(items_per_block):
            idx += 1
            items.append(
                {
                    "id": f"item-{idx}",
                    "type": "Freetext",
                    "title": f"Question {idx}",
                    "required": False,
                }
            )
        blocks.append(
            {
                "name": f"Block {b}",
                "textColor": "#000000",
                "backgroundColor": "#FFFFFF",
                "segments": [
                    {
                        "name": f"Seg {b}",
                        "textColor": "#000000",
                        "backgroundColor": "#FFFFFF",
                        "items": items,
                    }
                ],
            }
        )
    return {"name": name, "type": "h360Offer", "blocks": blocks}


def _create_visit(client: TestClient) -> str:
    resp = client.post(
        "/api/visits",
        json={
            "postal_code": "86150",
            "construction_year": 1972,
            "project_scope": ["heat_pump"],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["visit_id"]


# ---------------------------------------------------------------------------
# Issue #37: POST /api/checklists protection
# ---------------------------------------------------------------------------


def test_register_checklist_rejects_default_id_with_409(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _make_client(tmp_path, monkeypatch)
    body = _minimal_checklist(name="reonic_h360_offer_en")

    resp1 = client.post("/api/checklists", json=body)
    assert resp1.status_code == 409
    assert resp1.json()["error_code"] == "CHECKLIST_EXISTS"

    resp2 = client.post(
        "/api/checklists?checklist_id=reonic_h360_offer_en",
        json=_minimal_checklist(name="other_name"),
    )
    assert resp2.status_code == 409
    assert resp2.json()["error_code"] == "CHECKLIST_EXISTS"


def test_register_checklist_rejects_existing_id_with_409(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _make_client(tmp_path, monkeypatch)
    body = _minimal_checklist(name="installer_v1")

    first = client.post("/api/checklists?checklist_id=installer_v1", json=body)
    assert first.status_code == 200, first.text

    second = client.post("/api/checklists?checklist_id=installer_v1", json=body)
    assert second.status_code == 409
    assert second.json()["error_code"] == "CHECKLIST_EXISTS"


def test_register_checklist_caps_blocks_and_items_with_413(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _make_client(tmp_path, monkeypatch)

    too_many_blocks = _minimal_checklist(name="big_blocks", num_blocks=101, items_per_block=1)
    r_blocks = client.post("/api/checklists?checklist_id=big_blocks", json=too_many_blocks)
    assert r_blocks.status_code == 413
    assert r_blocks.json()["error_code"] == "PAYLOAD_TOO_LARGE"

    too_many_items = _minimal_checklist(name="big_items", num_blocks=2, items_per_block=501)
    r_items = client.post("/api/checklists?checklist_id=big_items", json=too_many_items)
    assert r_items.status_code == 413
    assert r_items.json()["error_code"] == "PAYLOAD_TOO_LARGE"


# ---------------------------------------------------------------------------
# Issue #38: Contract max_length, chunked upload cap, and max photos per visit
# ---------------------------------------------------------------------------


def test_contract_max_length_limits() -> None:
    # SyncBatchRequest.events > 100
    event = D2EventEnvelope(
        event_id="e1",
        visit_id="v1",
        idempotency_key="k1",
        event_kind="chat_message",
        payload=ChatMessagePayload(message_id="m1", text="hi"),
    )
    with pytest.raises(ValidationError):
        SyncBatchRequest(events=[event] * 101)

    # TranscriptChunkPayload.segments > 2000
    seg = TranscriptSegmentIn(time_seconds=0.0, speaker="S1", text="ok")
    with pytest.raises(ValidationError):
        TranscriptChunkPayload(segments=[seg] * 2001)

    # TranscriptSegmentIn.text > 2000
    with pytest.raises(ValidationError):
        TranscriptSegmentIn(time_seconds=0.0, speaker="S1", text="x" * 2001)

    # VoiceNotePayload.transcript_text > 8000
    with pytest.raises(ValidationError):
        VoiceNotePayload(voice_note_id="vn1", transcript_text="a" * 8001)

    # ChatMessagePayload.text > 8000
    with pytest.raises(ValidationError):
        ChatMessagePayload(message_id="m1", text="b" * 8001)

    # IDs / idempotency keys > 128
    with pytest.raises(ValidationError):
        D2EventEnvelope(
            event_id="e1",
            visit_id="v1",
            idempotency_key="k" * 129,
            event_kind="chat_message",
            payload=ChatMessagePayload(message_id="m1", text="hi"),
        )

    # Free-text intake strings > 256
    with pytest.raises(ValidationError):
        D1Intake(
            postal_code="86150",
            construction_year=1980,
            project_scope=["pv"],
            street_address="s" * 257,
        )

    # VisionObservationPayload.extracted_facts > 50 entries
    with pytest.raises(ValidationError):
        VisionObservationPayload(
            photo_id="p1",
            model_used="gemini-4-neon",
            extracted_facts={f"k{i}": i for i in range(51)},
        )


def test_read_upload_bounded_stops_early_on_oversized_stream() -> None:
    class _CountingUpload:
        def __init__(self, chunk_size: int, total_chunks: int) -> None:
            self._chunk = b"a" * chunk_size
            self._remaining = total_chunks
            self.reads = 0

        async def read(self, size: int = -1) -> bytes:
            if self._remaining <= 0:
                return b""
            self._remaining -= 1
            self.reads += 1
            return self._chunk[:size] if size > 0 else self._chunk

    fake_file = _CountingUpload(chunk_size=64 * 1024, total_chunks=100)
    with pytest.raises(Exception) as exc_info:
        asyncio.run(_read_upload_bounded(fake_file, max_bytes=100 * 1024))  # type: ignore[arg-type]
    assert getattr(exc_info.value, "status_code", None) == 413
    # Stopped on the 2nd 64 KiB chunk (128 KiB > 100 KiB), never read all 100 chunks.
    assert fake_file.reads == 2


def test_photo_upload_enforces_max_upload_mb_with_413(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MAX_UPLOAD_MB", "0.001")  # ~1048 bytes
    client = _make_client(tmp_path, monkeypatch)
    visit_id = _create_visit(client)

    big_payload = _MINIMAL_JPEG + b"\x00" * 4096
    resp = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("meter.jpg", io.BytesIO(big_payload), "image/jpeg")},
    )
    assert resp.status_code == 413
    assert resp.json()["error_code"] == "PAYLOAD_TOO_LARGE"


def test_photo_upload_enforces_max_photos_per_visit_with_429(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MAX_PHOTOS_PER_VISIT", "2")
    client = _make_client(tmp_path, monkeypatch)
    visit_id = _create_visit(client)

    for idx in range(2):
        r = client.post(
            f"/api/visits/{visit_id}/photos",
            files={"file": (f"p{idx}.jpg", io.BytesIO(_MINIMAL_JPEG), "image/jpeg")},
        )
        assert r.status_code == 202, r.text

    r_over = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("p3.jpg", io.BytesIO(_MINIMAL_JPEG), "image/jpeg")},
    )
    assert r_over.status_code == 429
    assert r_over.json()["error_code"] == "TOO_MANY_PHOTOS"


# ---------------------------------------------------------------------------
# Issue #49: No storage_uri leak, generic ValueError, no validation input/ctx
# ---------------------------------------------------------------------------


def test_photo_upload_response_excludes_storage_uri(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _make_client(tmp_path, monkeypatch)
    visit_id = _create_visit(client)

    resp = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("meter.jpg", io.BytesIO(_MINIMAL_JPEG), "image/jpeg")},
    )
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert "storage_uri" not in body
    assert str(tmp_path) not in resp.text


def test_value_error_handler_returns_generic_message_and_logs_only_type(
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/boom")
    def boom() -> dict[str, Any]:
        raise ValueError("secret internal path /Users/alice/private.db")

    client = TestClient(app)
    with caplog.at_level(logging.WARNING, logger="app.api.routes"):
        resp = client.get("/boom")

    assert resp.status_code == 400
    body = resp.json()
    assert body["error_code"] == "BAD_REQUEST"
    assert body["message"] == "Invalid request."
    assert "/Users/alice" not in resp.text
    assert "private.db" not in resp.text

    logged = " ".join(record.getMessage() for record in caplog.records)
    assert "ValueError" in logged
    assert "private.db" not in logged


def test_validation_error_does_not_echo_input_or_ctx(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _make_client(tmp_path, monkeypatch)
    submitted_value = "UNEXPECTED_SUBMITTED_VALUE_999"

    resp = client.post(
        "/api/visits",
        json={
            "postal_code": submitted_value,
            "construction_year": 1980,
            "project_scope": ["pv"],
        },
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["error_code"] == "VALIDATION_ERROR"
    assert submitted_value not in resp.text
    errors = body["detail"]["errors"]
    assert len(errors) >= 1
    for err in errors:
        assert "input" not in err
        assert "ctx" not in err
        assert set(err.keys()) == {"loc", "msg", "type"}
