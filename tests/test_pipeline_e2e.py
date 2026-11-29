"""End-to-end FastAPI ASGI test suite for Reonic Site Visit Copilot visit pipeline.

Runs 100% offline, deterministic, and isolated (`CLICKHOUSE_MODE=fallback`,
`MOCK_GEMINI=1`, per-test `tmp_path` storage dir) using `httpx.ASGITransport`
against `create_app(...)`.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from PIL import Image

from app.adapters.clickhouse_store import ClickHouseStore
from app.contracts.common import D3InsightTier, EraBucket, FieldStatus, ReviewReason
from app.contracts.d2_ingest import (
    PhotoCapturePayload,
    SyncBatchResponse,
    SyncPackResponse,
)
from app.contracts.ui_views import (
    ChecklistYView,
    CompiledDecisionBatch,
    FlagView,
    ItemView,
    ReonicStrictExport,
    VisitSummaryView,
)
from app.main import create_app
from app.pipeline.orchestrator import DEFAULT_CHECKLIST_ID, VisitPipeline

# Exact Reonic Checklist X UUIDs from app/mappings/reonic_h360_offer_en.json
HOT_WATER_ITEM_ID = "b4da743f-5a00-4b3f-b8d5-2a2760ad8a3a"
HOT_WATER_TANK_PART_ID = "9bf40ee2-5231-49c2-af35-8b44eccbd5eb"
HOT_WATER_INSTANT_PART_ID = "827fc899-04bc-45eb-856c-1256b88c168c"

# All 8 Block 2 <-> Block 3 duplicate pairs
B2_DOB_ITEM_ID = "04111cdb-40ae-4417-a193-33ded8e28e7d"
B3_DOB_ITEM_ID = "6e3005da-1499-4a57-91de-79d6f15719b5"

B2_ENWG14A_ITEM_ID = "5b22bc4f-0c46-4db2-acca-80a4c1ad48a5"
B3_ENWG14A_ITEM_ID = "493519fa-c6eb-463f-bc3b-1585317f8716"

B2_CTRL_BOX_ITEM_ID = "f44ea8c2-194d-4f0a-acb8-e9c93513b6d4"
B3_CTRL_BOX_ITEM_ID = "562091a5-de37-4c4a-93a9-500f85b53a52"

B2_METER_NUM_ITEM_ID = "02312763-1094-45f4-89a8-7df62a843f2e"
B3_METER_NUM_ITEM_ID = "8d990f28-3dc4-43fc-9476-e34b06c5bb4f"

B2_METER_LOC_ITEM_ID = "28e68255-1c6f-4cec-93a1-f13444060f26"
B3_METER_LOC_ITEM_ID = "56a5c6e3-8b48-4181-9015-1ba7b54b6282"

B2_METER_180_ITEM_ID = "2541a74d-d6fb-4c29-b866-1a159bdac688"
B3_METER_180_ITEM_ID = "8725cdfd-dd2a-4a6f-8de6-a927291132ab"
B2_METER_180_PART_ID = "99f5a523-c637-4204-a0f9-2b7cf5a1cb3f"
B3_METER_180_PART_ID = "c2cc9f8f-e808-45d9-aae5-762d7e284408"

B2_POA_ITEM_ID = "c53e0089-f574-4d16-87e6-12e4046ac946"
B3_POA_ITEM_ID = "ddae4772-80e2-452f-b0a7-d32d8fc084e9"
B2_POA_PART_ID = "e5d8e8bc-9bca-4106-be3b-8424e5bce0f4"
B3_POA_PART_ID = "90b82921-6619-43ba-a147-0b9f91d87485"

B2_PHOTO_QUALITY_ITEM_ID = "148134d0-069e-402e-8098-3799af32c279"
B3_PHOTO_QUALITY_ITEM_ID = "025b3032-678d-4113-828c-ac733e37f1cf"


class SyncASGIClient:
    """Synchronous wrapper around httpx.AsyncClient + ASGITransport (no socketpair portal)."""

    def __init__(self, app: FastAPI, default_headers: dict[str, str] | None = None) -> None:
        self.app = app
        self.default_headers = dict(default_headers or {})

    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        headers = dict(self.default_headers)
        if kwargs.get("headers"):
            headers.update(kwargs["headers"])
        kwargs["headers"] = headers

        async def _send() -> httpx.Response:
            transport = httpx.ASGITransport(app=self.app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                return await client.request(method, url, **kwargs)

        return asyncio.run(_send())

    def get(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def patch(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("PATCH", url, **kwargs)


def _make_valid_jpeg_bytes() -> bytes:
    """Create a real minimal valid JPEG buffer via Pillow."""
    buf = io.BytesIO()
    img = Image.new("RGB", (16, 16), color=(64, 128, 192))
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _make_valid_pdf_bytes() -> bytes:
    """Create a minimal valid PDF payload starting with %PDF- magic bytes."""
    return (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog >>\nendobj\n"
        b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"
    )


def _index_items(checklist_y: ChecklistYView) -> dict[str, ItemView]:
    """Flatten all ItemViews in a ChecklistYView keyed by item_id."""
    return {
        item.item_id: item
        for block in checklist_y.blocks
        for segment in block.segments
        for item in segment.items
    }


def _create_augsburg_visit(client: SyncASGIClient) -> ChecklistYView:
    """Create the canonical 86150 Augsburg (1968) visit with 4.5 m HP neighbour distance."""
    resp = client.post(
        "/api/visits",
        json={
            "postal_code": "86150",
            "construction_year": 1968,
            "project_scope": ["pv", "heat_pump"],
            "building_type": "sfh",
            "city": "Augsburg",
            "hp_neighbour_distance_m": 4.5,
            "hp_placement": "single_wall",
        },
    )
    assert resp.status_code == 201, resp.text
    return ChecklistYView.model_validate(resp.json())


def _upload_media_pair(client: SyncASGIClient, visit_id: str) -> tuple[str, str]:
    """Upload a meter JPEG and a PoA PDF; sync observations must reference server photo ids (#46)."""
    ids = []
    for name, data, mime in (
        ("meter_180.jpg", _make_valid_jpeg_bytes(), "image/jpeg"),
        ("poa.pdf", _make_valid_pdf_bytes(), "application/pdf"),
    ):
        res = client.post(
            f"/api/visits/{visit_id}/photos",
            files={"file": (name, data, mime)},
            params={"defer_recompute": "true"},
        )
        assert res.status_code == 202, res.text
        ids.append(res.json()["photo_id"])
    return ids[0], ids[1]


def _build_sync_batch_payload(visit_id: str, meter_photo_id: str, poa_photo_id: str) -> dict[str, Any]:
    """Build a VisionObservationPayload + TranscriptChunkPayload covering the sync checks."""
    return {
        "client_id": "field-pwa-test",
        "defer_recompute": False,
        "events": [
            {
                "event_id": "evt-vision-001",
                "visit_id": visit_id,
                "idempotency_key": "idem-vision-001",
                "client_seq": 1,
                "event_kind": "vision_observation",
                "payload": {
                    "photo_id": meter_photo_id,
                    "model_used": "gemini-4-neon",
                    "detected_slot_part_ids": [B2_METER_180_PART_ID],
                    "extracted_facts": {
                        "hot_water.tank_present": True,
                        "grid.meter_number": "1ESY1161204937",
                        "grid.meter_location": "Basement hallway",
                        "electrical.fuse_type": "screw_fuses",
                    },
                    "quality_scores": {
                        "no_reflections": 0.94,
                        "good_brightness": 0.91,
                        "no_fingers_shadows": 0.95,
                        "multiple_angles": 0.88,
                    },
                    "hazards_detected": ["Diazed screw fuses without SLS switch"],
                    "door_closed_detected": False,
                    "retake_recommended": False,
                    "confidence": 0.94,
                },
            },
            {
                "event_id": "evt-vision-poa-002",
                "visit_id": visit_id,
                "idempotency_key": "idem-vision-poa-002",
                "client_seq": 2,
                "event_kind": "vision_observation",
                "payload": {
                    "photo_id": poa_photo_id,
                    "model_used": "gemini-4-neon",
                    "detected_slot_part_ids": [B2_POA_PART_ID],
                    "extracted_facts": {},
                    "quality_scores": {
                        "no_reflections": 0.92,
                        "good_brightness": 0.90,
                        "no_fingers_shadows": 0.93,
                        "multiple_angles": 0.86,
                    },
                    "hazards_detected": [],
                    "door_closed_detected": False,
                    "retake_recommended": False,
                    "confidence": 0.92,
                },
            },
            {
                "event_id": "evt-transcript-003",
                "visit_id": visit_id,
                "idempotency_key": "idem-transcript-003",
                "client_seq": 3,
                "event_kind": "transcript_chunk",
                "payload": {
                    "meeting_name": "Augsburg 1968 Site Visit",
                    "source": "reonic_transcript",
                    "is_final": True,
                    "segments": [
                        {
                            "segment_index": 0,
                            "time_seconds": 12.0,
                            "speaker": "Speaker 1",
                            "speaker_role": "consultant",
                            "text": (
                                "Let me photograph the meter cabinet. What is your date of birth "
                                "for the grid operator registration?"
                            ),
                        },
                        {
                            "segment_index": 1,
                            "time_seconds": 18.5,
                            "speaker": "Speaker 2",
                            "speaker_role": "homeowner",
                            "text": "Seventeenth of March, nineteen sixty-six.",
                        },
                        {
                            "segment_index": 2,
                            "time_seconds": 35.0,
                            "speaker": "Speaker 2",
                            "speaker_role": "homeowner",
                            "text": (
                                "Our hot water is only an instantaneous water heater under the sink."
                            ),
                        },
                        {
                            "segment_index": 3,
                            "time_seconds": 52.0,
                            "speaker": "Speaker 2",
                            "speaker_role": "homeowner",
                            "text": (
                                "My heat pump... sorry, my oil heating was put in at the end of 2005."
                            ),
                        },
                        {
                            "segment_index": 4,
                            "time_seconds": 64.0,
                            "speaker": "Speaker 2",
                            "speaker_role": "homeowner",
                            "text": "For 14a grid fees let us go with Module 1.",
                        },
                        {
                            "segment_index": 5,
                            "time_seconds": 71.0,
                            "speaker": "Speaker 1",
                            "speaker_role": "consultant",
                            "text": "Great, we will connect the control box digitally, via EEBUS.",
                        },
                    ],
                },
            },
        ],
    }


@pytest.fixture()
def e2e_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[SyncASGIClient, VisitPipeline]:
    """Provide an isolated offline FastAPI client and VisitPipeline backed by tmp_path."""
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("API_TOKEN", "test-e2e-bearer-token")
    store = ClickHouseStore(force_mode="fallback_json")
    pipeline = VisitPipeline(ch_store=store, storage_dir=tmp_path / "visits")
    application = create_app(pipeline=pipeline)
    return SyncASGIClient(
        application,
        default_headers={"Authorization": "Bearer test-e2e-bearer-token"},
    ), pipeline


def test_1_health_endpoint(e2e_env: tuple[SyncASGIClient, VisitPipeline]) -> None:
    """GET /api/health returns 200 with minimal ok=True (no internals) and security headers."""
    client, _ = e2e_env
    unauth_client = SyncASGIClient(client.app)
    resp = unauth_client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body == {"ok": True}
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"


def test_2_create_visits_augsburg_1968_and_friedberg_2019(
    e2e_env: tuple[SyncASGIClient, VisitPipeline],
) -> None:
    """POST /api/visits compiles D3 insights for 86150 (1968) and Silent-by-Default for 86316 (2019)."""
    client, _ = e2e_env

    # Case A: 86150 Augsburg (1968) with 4.5 m neighbour distance -> swa Netze + active D3 cards.
    augsburg = _create_augsburg_visit(client)
    assert augsburg.compiled_batch is not None
    assert augsburg.compiled_batch.plz == "86150"
    assert augsburg.compiled_batch.era_bucket == EraBucket.ERA_1958_1968
    assert augsburg.compiled_batch.vnb_name == "swa Netze"
    assert augsburg.compiled_batch.silent_by_default is False
    assert augsburg.summary.vnb_name == "swa Netze"

    assert 2 <= len(augsburg.d3_insights) <= 4
    fact_ids = {card.d3_fact_id for card in augsburg.d3_insights}
    tiers = {card.tier for card in augsburg.d3_insights}
    assert any(fid.startswith("d3:VDE4100") for fid in fact_ids)
    assert any(fid.startswith("d3:TRGS519") for fid in fact_ids)
    assert D3InsightTier.ACOUSTIC_CHECK in tiers
    assert D3InsightTier.VNB_TAB_PROFILE in tiers

    acoustic_card = next(
        c for c in augsburg.d3_insights if c.tier == D3InsightTier.ACOUSTIC_CHECK
    )
    assert acoustic_card.acoustic_db_a_margin is not None
    assert acoustic_card.acoustic_db_a_margin < 3.0
    assert len(augsburg.compiled_batch.questions) >= 6
    assert all(1 <= len(q.q_id) <= 64 for q in augsburg.compiled_batch.questions)

    # Case B: 86316 Friedberg (2019) -> silent_by_default=True, 0 pre-visit hazard cards, safety Qs retained.
    resp_fb = client.post(
        "/api/visits",
        json={
            "postal_code": "86316",
            "construction_year": 2019,
            "project_scope": ["pv", "heat_pump"],
            "city": "Friedberg",
        },
    )
    assert resp_fb.status_code == 201, resp_fb.text
    friedberg = ChecklistYView.model_validate(resp_fb.json())
    assert friedberg.compiled_batch is not None
    assert friedberg.compiled_batch.plz == "86316"
    assert friedberg.compiled_batch.era_bucket == EraBucket.ERA_2010_PLUS
    assert friedberg.compiled_batch.vnb_name == "LEW Verteilnetz"
    assert friedberg.compiled_batch.silent_by_default is True
    assert friedberg.d3_insights == []
    assert friedberg.compiled_batch.insights == []

    # Always-on safety photo questions (prior_activation_threshold == 0.0) MUST remain compiled.
    assert len(friedberg.compiled_batch.questions) == 6
    assert all(q.always_on_safety for q in friedberg.compiled_batch.questions)
    always_on_rules = {q.rule_code for q in friedberg.compiled_batch.questions}
    assert {"TRGS519-CORRUGATED", "VDE4100-WOOD-BAKELITE", "DIN378-R290-SCHUTZBEREICH"}.issubset(
        always_on_rules
    )


def test_3_photo_and_pdf_upload_magic_bytes_idempotency_and_retrieval(
    e2e_env: tuple[SyncASGIClient, VisitPipeline],
) -> None:
    """POST /photos accepts valid JPEG/PDF, rejects spoofed HTML, dedupes retries, and GET serves exact bytes."""
    client, _ = e2e_env
    visit = _create_augsburg_visit(client)
    visit_id = visit.visit_id

    jpeg_bytes = _make_valid_jpeg_bytes()
    pdf_bytes = _make_valid_pdf_bytes()

    # 1. Valid JPEG upload -> 202
    r_jpg = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("meter_open.jpg", jpeg_bytes, "image/jpeg")},
        data={"hint_part_id": B2_METER_180_PART_ID},
        headers={"Idempotency-Key": "photo-upload-jpg-001"},
    )
    assert r_jpg.status_code == 202, r_jpg.text
    jpg_payload = PhotoCapturePayload.model_validate(r_jpg.json())
    assert jpg_payload.mime_type == "image/jpeg"
    assert jpg_payload.hint_part_id == B2_METER_180_PART_ID
    assert jpg_payload.sha256 is not None

    # 2. Idempotent retry returns exact same photo_id
    r_jpg_retry = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("meter_open.jpg", jpeg_bytes, "image/jpeg")},
        data={"hint_part_id": B2_METER_180_PART_ID},
        headers={"Idempotency-Key": "photo-upload-jpg-001"},
    )
    assert r_jpg_retry.status_code == 202, r_jpg_retry.text
    jpg_retry = PhotoCapturePayload.model_validate(r_jpg_retry.json())
    assert jpg_retry.photo_id == jpg_payload.photo_id
    assert jpg_retry.sha256 == jpg_payload.sha256

    # 3. Valid PDF upload -> 202
    r_pdf = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("power_of_attorney.pdf", pdf_bytes, "application/pdf")},
        data={"hint_part_id": B2_POA_PART_ID},
        headers={"Idempotency-Key": "photo-upload-pdf-001"},
    )
    assert r_pdf.status_code == 202, r_pdf.text
    pdf_payload = PhotoCapturePayload.model_validate(r_pdf.json())
    assert pdf_payload.mime_type == "application/pdf"

    # 4. Spoofed HTML-as-JPG rejected with 400 or 415
    spoofed_html = b"<!DOCTYPE html><html><body><script>alert(1)</script></body></html>"
    r_spoof = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("spoofed.jpg", spoofed_html, "image/jpeg")},
    )
    assert r_spoof.status_code in (400, 415), r_spoof.text
    err_body = r_spoof.json()
    assert err_body["error_code"] in {"UNSUPPORTED_MEDIA_TYPE", "SPOOFED_MEDIA", "BAD_REQUEST"}

    # 5. GET /photos/{photo_id} serves exact stored bytes for both JPEG and PDF
    r_get_jpg = client.get(f"/api/visits/{visit_id}/photos/{jpg_payload.photo_id}")
    assert r_get_jpg.status_code == 200
    assert r_get_jpg.headers["content-type"].startswith("image/jpeg")
    assert r_get_jpg.content.startswith(b"\xff\xd8\xff")
    assert len(r_get_jpg.content) == jpg_payload.byte_size
    assert hashlib.sha256(r_get_jpg.content).hexdigest() == jpg_payload.sha256

    r_get_pdf = client.get(f"/api/visits/{visit_id}/photos/{pdf_payload.photo_id}")
    assert r_get_pdf.status_code == 200
    assert r_get_pdf.headers["content-type"].startswith("application/pdf")
    assert r_get_pdf.content == pdf_bytes


def test_4_sync_vision_transcript_conflict_self_correction_photo_quality_and_8_duplicates(
    e2e_env: tuple[SyncASGIClient, VisitPipeline],
) -> None:
    """POST /sync detects hot-water conflict, handles self-correction, projects photo quality & 8 duplicates."""
    client, _ = e2e_env
    visit = _create_augsburg_visit(client)
    visit_id = visit.visit_id

    # Upload real JPEG & PDF media referenced by VisionObservationPayloads
    r_jpg = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("meter_180.jpg", _make_valid_jpeg_bytes(), "image/jpeg")},
        params={"defer_recompute": "true"},
    )
    assert r_jpg.status_code == 202
    meter_photo_id = r_jpg.json()["photo_id"]

    r_pdf = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("poa.pdf", _make_valid_pdf_bytes(), "application/pdf")},
        params={"defer_recompute": "true"},
    )
    assert r_pdf.status_code == 202
    poa_photo_id = r_pdf.json()["photo_id"]

    sync_payload = _build_sync_batch_payload(visit_id, meter_photo_id, poa_photo_id)
    r_sync = client.post(f"/api/visits/{visit_id}/sync", json=sync_payload)
    assert r_sync.status_code == 200, r_sync.text
    sync_resp = SyncBatchResponse.model_validate(r_sync.json())
    assert sync_resp.accepted_event_ids == [
        "evt-vision-001",
        "evt-vision-poa-002",
        "evt-transcript-003",
    ]
    assert sync_resp.deduped_event_ids == []
    assert sync_resp.rejected_event_ids == []
    assert sync_resp.recomputed is True
    assert sync_resp.copilot_feed is not None

    # Fetch projected Checklist Y
    r_y = client.get(f"/api/visits/{visit_id}/checklist-y")
    assert r_y.status_code == 200
    checklist_y = ChecklistYView.model_validate(r_y.json())
    items = _index_items(checklist_y)

    # 1. Hot water cross-modal conflict (Vision storage tank vs Homeowner instantaneous heater)
    hw_item = items[HOT_WATER_ITEM_ID]
    assert hw_item.status == FieldStatus.NEEDS_HUMAN
    assert ReviewReason.CONFLICT in hw_item.review_reasons
    assert any(
        f.item_id == HOT_WATER_ITEM_ID and f.reason == ReviewReason.CONFLICT
        for f in checklist_y.flags
    )
    assert any(
        c.canonical_key == "hp.hot_water_supply" and c.reason == ReviewReason.CONFLICT
        for c in sync_resp.copilot_feed.conflicts
    )

    # 2. Screw-fuse hazard detected from VisionObservationPayload
    assert any(
        f.reason == ReviewReason.HAZARD
        and (f.rule_code or "").startswith("VDE4100-SCREW")
        for f in checklist_y.flags
    )

    # 3. transcript-3 self-correction ("my heat pump... sorry, my oil heating was put in at the end of 2005")
    facts_by_key = {f.canonical_key: f for f in checklist_y.canonical_facts}
    assert facts_by_key["heating.type"].value == "oil"
    assert int(facts_by_key["heating.year"].value) == 2005

    # 4. 4-part Photo quality check projected identically onto BOTH Block 2 and Block 3
    pq_b2 = items[B2_PHOTO_QUALITY_ITEM_ID]
    pq_b3 = items[B3_PHOTO_QUALITY_ITEM_ID]
    assert len(pq_b2.parts) == 4
    assert len(pq_b3.parts) == 4
    assert all(p.checked is True for p in pq_b2.parts)
    assert all(p.checked is True for p in pq_b3.parts)
    assert pq_b2.status == FieldStatus.FILLED
    assert pq_b3.status == FieldStatus.FILLED

    # 5. All 8 Block 2 <-> Block 3 duplicate pairs stay synced
    # (a) Meter number (02312763-... == 8d990f28-...)
    assert items[B2_METER_NUM_ITEM_ID].text_value == "1ESY1161204937"
    assert items[B3_METER_NUM_ITEM_ID].text_value == "1ESY1161204937"
    # (b) Meter location
    assert items[B2_METER_LOC_ITEM_ID].text_value == "Basement hallway"
    assert items[B3_METER_LOC_ITEM_ID].text_value == "Basement hallway"
    # (c) Customer DOB
    assert items[B2_DOB_ITEM_ID].text_value == "1966-03-17"
    assert items[B3_DOB_ITEM_ID].text_value == "1966-03-17"
    # (d) §14a EnWG module (selected RadioPart label matches)
    b2_14a_label = next(
        p.label for p in items[B2_ENWG14A_ITEM_ID].parts
        if p.part_id == items[B2_ENWG14A_ITEM_ID].selected_part_id
    )
    b3_14a_label = next(
        p.label for p in items[B3_ENWG14A_ITEM_ID].parts
        if p.part_id == items[B3_ENWG14A_ITEM_ID].selected_part_id
    )
    assert b2_14a_label == "Module 1"
    assert b3_14a_label == "Module 1"
    # (e) Control box connection
    b2_ctrl_label = next(
        p.label for p in items[B2_CTRL_BOX_ITEM_ID].parts
        if p.part_id == items[B2_CTRL_BOX_ITEM_ID].selected_part_id
    )
    b3_ctrl_label = next(
        p.label for p in items[B3_CTRL_BOX_ITEM_ID].parts
        if p.part_id == items[B3_CTRL_BOX_ITEM_ID].selected_part_id
    )
    assert b2_ctrl_label == "EEBUS (digital)"
    assert b3_ctrl_label == "EEBUS (digital)"
    # (f) Meter 1.8.0 photo slot mirrored across B2 <-> B3
    b2_m180_atts = next(p.attachment_ids for p in items[B2_METER_180_ITEM_ID].parts if p.part_id == B2_METER_180_PART_ID)
    b3_m180_atts = next(p.attachment_ids for p in items[B3_METER_180_ITEM_ID].parts if p.part_id == B3_METER_180_PART_ID)
    assert meter_photo_id in b2_m180_atts
    assert b2_m180_atts == b3_m180_atts
    # (g) Power of Attorney photo slot mirrored across B2 <-> B3
    b2_poa_atts = next(p.attachment_ids for p in items[B2_POA_ITEM_ID].parts if p.part_id == B2_POA_PART_ID)
    b3_poa_atts = next(p.attachment_ids for p in items[B3_POA_ITEM_ID].parts if p.part_id == B3_POA_PART_ID)
    assert poa_photo_id in b2_poa_atts
    assert b2_poa_atts == b3_poa_atts
    # (h) Photo quality check already verified above (B2 == B3)

    # 6. Every Signature item remains NEEDS_HUMAN (never auto-signed by AI)
    signature_items = [iv for iv in items.values() if iv.item_type == "Signature"]
    assert len(signature_items) == 7
    for sig in signature_items:
        assert sig.status == FieldStatus.NEEDS_HUMAN
        assert ReviewReason.SIGNATURE_REQUIRED in sig.review_reasons
        assert sig.locked_by_user is False

    # 7. Idempotent duplicate sync event is deduped cleanly
    r_dup = client.post(f"/api/visits/{visit_id}/sync", json=sync_payload)
    assert r_dup.status_code == 200
    dup_resp = SyncBatchResponse.model_validate(r_dup.json())
    assert dup_resp.accepted_event_ids == []
    assert dup_resp.deduped_event_ids == [
        "evt-vision-001",
        "evt-vision-poa-002",
        "evt-transcript-003",
    ]


def test_5_patch_item_human_pin_revision_conflict_and_post_edit_evidence_conflict(
    e2e_env: tuple[SyncASGIClient, VisitPipeline],
) -> None:
    """PATCH /items locks human pin, rejects stale revision with 409, and guards against later sync clobber."""
    client, _ = e2e_env
    visit = _create_augsburg_visit(client)
    visit_id = visit.visit_id

    # Trigger initial hot-water conflict via sync
    r_sync = client.post(
        f"/api/visits/{visit_id}/sync",
        json=_build_sync_batch_payload(visit_id, *_upload_media_pair(client, visit_id)),
    )
    assert r_sync.status_code == 200

    y_before = ChecklistYView.model_validate(
        client.get(f"/api/visits/{visit_id}/checklist-y").json()
    )
    hw_before = _index_items(y_before)[HOT_WATER_ITEM_ID]
    assert hw_before.status == FieldStatus.NEEDS_HUMAN
    current_rev = hw_before.item_revision

    # 1. Consultant resolves conflict by pinning Hot water storage tank
    r_patch = client.patch(
        f"/api/visits/{visit_id}/items/{HOT_WATER_ITEM_ID}",
        json={
            "expected_item_revision": current_rev,
            "actor": "consultant",
            "action": "set_value",
            "part_id": HOT_WATER_TANK_PART_ID,
            "checked": True,
            "note": "Verified 300 L storage tank on site.",
        },
        headers={"Idempotency-Key": "patch-hw-001"},
    )
    assert r_patch.status_code == 200, r_patch.text
    patched_item = ItemView.model_validate(r_patch.json())
    assert patched_item.locked_by_user is True
    assert patched_item.item_revision == current_rev + 1
    assert patched_item.status == FieldStatus.FILLED
    tank_part = next(p for p in patched_item.parts if p.part_id == HOT_WATER_TANK_PART_ID)
    assert tank_part.checked is True

    # 2. Stale expected_item_revision returns 409 REVISION_CONFLICT
    r_stale = client.patch(
        f"/api/visits/{visit_id}/items/{HOT_WATER_ITEM_ID}",
        json={
            "expected_item_revision": current_rev,
            "actor": "consultant",
            "action": "set_value",
            "part_id": HOT_WATER_INSTANT_PART_ID,
            "checked": True,
        },
    )
    assert r_stale.status_code == 409, r_stale.text
    stale_err = r_stale.json()
    assert stale_err["error_code"] == "REVISION_CONFLICT"
    assert stale_err["detail"]["expected_item_revision"] == current_rev
    assert stale_err["detail"]["actual_item_revision"] == current_rev + 1

    # 3. Subsequent conflicting sync MUST NOT overwrite human pin and MUST raise post_edit_evidence_conflict
    late_photo_id = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("under_sink.jpg", _make_valid_jpeg_bytes(), "image/jpeg")},
        params={"defer_recompute": "true"},
    ).json()["photo_id"]
    r_conflict_sync = client.post(
        f"/api/visits/{visit_id}/sync",
        json={
            "client_id": "field-pwa-test",
            "defer_recompute": False,
            "events": [
                {
                    "event_id": "evt-late-conflict-004",
                    "visit_id": visit_id,
                    "idempotency_key": "idem-late-conflict-004",
                    "client_seq": 4,
                    "event_kind": "vision_observation",
                    "payload": {
                        "photo_id": late_photo_id,
                        "model_used": "gemini-4-neon",
                        "detected_slot_part_ids": [],
                        "extracted_facts": {
                            "hot_water.instantaneous_heater": True,
                        },
                        "quality_scores": {},
                        "hazards_detected": [],
                        "confidence": 0.91,
                    },
                }
            ],
        },
    )
    assert r_conflict_sync.status_code == 200, r_conflict_sync.text
    late_sync = SyncBatchResponse.model_validate(r_conflict_sync.json())
    assert late_sync.accepted_event_ids == ["evt-late-conflict-004"]

    y_after = ChecklistYView.model_validate(
        client.get(f"/api/visits/{visit_id}/checklist-y").json()
    )
    hw_after = _index_items(y_after)[HOT_WATER_ITEM_ID]
    assert hw_after.locked_by_user is True
    tank_after = next(p for p in hw_after.parts if p.part_id == HOT_WATER_TANK_PART_ID)
    instant_after = next(p for p in hw_after.parts if p.part_id == HOT_WATER_INSTANT_PART_ID)
    assert tank_after.checked is True
    assert instant_after.checked is not True
    assert ReviewReason.POST_EDIT_EVIDENCE_CONFLICT in hw_after.review_reasons
    assert any(
        f.item_id == HOT_WATER_ITEM_ID
        and f.reason == ReviewReason.POST_EDIT_EVIDENCE_CONFLICT
        for f in y_after.flags
    )
    assert late_sync.copilot_feed is not None
    assert any(
        c.canonical_key == "hp.hot_water_supply"
        and c.reason == ReviewReason.POST_EDIT_EVIDENCE_CONFLICT
        for c in late_sync.copilot_feed.conflicts
    )


def test_6_patch_flag_confirms_vde4100_and_shifts_flywheel_posterior_750_to_773(
    e2e_env: tuple[SyncASGIClient, VisitPipeline],
) -> None:
    """PATCH /flags confirms VDE4100 and drives Empirical-Bayes flywheel 0.750 -> 0.773."""
    client, _ = e2e_env
    visit = _create_augsburg_visit(client)
    visit_id = visit.visit_id

    vde_flag = next(
        f for f in visit.flags if (f.rule_code or "").startswith("VDE4100")
    )
    vde_card_before = next(
        c for c in visit.d3_insights if c.d3_fact_id == "d3:VDE4100-APZ-RFZ"
    )
    assert vde_card_before.posterior == pytest.approx(0.750, abs=0.001)

    r_flag = client.patch(
        f"/api/visits/{visit_id}/flags/{vde_flag.flag_id}",
        json={
            "status": "confirmed",
            "actor": "consultant",
            "resolution_note": "Confirmed legacy 1968 meter cabinet lacks APZ/RfZ.",
        },
    )
    assert r_flag.status_code == 200, r_flag.text
    updated_flag = FlagView.model_validate(r_flag.json())
    assert updated_flag.status == "confirmed"
    assert updated_flag.resolved_by == "consultant"
    assert updated_flag.flywheel_provenance is not None
    assert updated_flag.flywheel_provenance.alpha_prior == pytest.approx(10.0)
    assert updated_flag.flywheel_provenance.live_verified_count == 1
    assert updated_flag.flywheel_provenance.posterior_before == pytest.approx(0.750, abs=0.001)
    assert abs(updated_flag.flywheel_provenance.posterior_after - 0.7727) < 0.002

    # Verify the visit's D3 insight card updated live
    y_after = ChecklistYView.model_validate(
        client.get(f"/api/visits/{visit_id}/checklist-y").json()
    )
    vde_card_after = next(
        c for c in y_after.d3_insights if c.d3_fact_id == "d3:VDE4100-APZ-RFZ"
    )
    assert vde_card_after.status == "confirmed"
    assert abs(vde_card_after.posterior - 0.7727) < 0.002

    # Verify the flywheel posterior persists for the next preview on 86150 (1968)
    r_prev = client.post(
        "/api/d3/preview",
        json={
            "postal_code": "86150",
            "construction_year": 1968,
            "project_scope": ["pv", "heat_pump"],
        },
    )
    assert r_prev.status_code == 200
    preview_batch = CompiledDecisionBatch.model_validate(r_prev.json())
    vde_preview = next(
        c for c in preview_batch.insights if c.d3_fact_id == "d3:VDE4100-APZ-RFZ"
    )
    assert abs(vde_preview.posterior - 0.7727) < 0.002


def test_7_reonic_strict_export_zero_d3_leakage_and_zero_auto_signatures(
    e2e_env: tuple[SyncASGIClient, VisitPipeline],
) -> None:
    """GET /export/reonic strictly matches ReonicStrictExport with zero d3:* keys and zero auto-signed signatures."""
    client, pipeline = e2e_env
    visit = _create_augsburg_visit(client)
    visit_id = visit.visit_id

    # Ingest multimodal sync + confirm VDE4100 flag with a human resolution note
    r_sync = client.post(
        f"/api/visits/{visit_id}/sync",
        json=_build_sync_batch_payload(visit_id, *_upload_media_pair(client, visit_id)),
    )
    assert r_sync.status_code == 200

    vde_flag = next(f for f in visit.flags if (f.rule_code or "").startswith("VDE4100"))
    r_flag = client.patch(
        f"/api/visits/{visit_id}/flags/{vde_flag.flag_id}",
        json={
            "status": "confirmed",
            "actor": "consultant",
            "resolution_note": "Verified APZ missing on site.",
        },
    )
    assert r_flag.status_code == 200

    r_export = client.get(f"/api/visits/{visit_id}/export/reonic")
    assert r_export.status_code == 200, r_export.text
    raw_export = r_export.json()
    strict_export = ReonicStrictExport.model_validate(raw_export)

    native_item_ids = set(pipeline._checklists[DEFAULT_CHECKLIST_ID].items_by_id.keys())
    assert strict_export.checklistType == "h360Offer"
    assert len(strict_export.answers) > 0

    # Zero synthetic d3:* keys; every key must be a verbatim Checklist X UUID
    for answer_key in strict_export.answers:
        assert not answer_key.startswith("d3:")
        assert answer_key in native_item_ids

    # Zero auto-signed signatures
    sig_answers = [
        ans for ans in strict_export.answers.values() if ans.type == "Signature"
    ]
    assert len(sig_answers) == 7
    for sig in sig_answers:
        assert sig.signed is False
        assert sig.signerName is None

    # Grounded synced fields are exported cleanly across duplicate B2 <-> B3 UUIDs
    assert strict_export.answers[B2_METER_NUM_ITEM_ID].text == "1ESY1161204937"  # type: ignore[union-attr]
    assert strict_export.answers[B3_METER_NUM_ITEM_ID].text == "1ESY1161204937"  # type: ignore[union-attr]


def test_8_sync_pack_d3_preview_list_visits_and_eval(
    e2e_env: tuple[SyncASGIClient, VisitPipeline],
) -> None:
    """Verify GET /sync-pack (<150 KB), POST /d3/preview (non-persisting), GET /visits, and GET /eval."""
    client, _ = e2e_env
    visit = _create_augsburg_visit(client)
    visit_id = visit.visit_id

    # Run a sync so adjudicator logs decision calibration telemetry into ClickHouse store
    r_sync = client.post(
        f"/api/visits/{visit_id}/sync",
        json=_build_sync_batch_payload(visit_id, *_upload_media_pair(client, visit_id)),
    )
    assert r_sync.status_code == 200

    # 1. GET /api/visits/{id}/sync-pack (<150 KB)
    r_pack = client.get(f"/api/visits/{visit_id}/sync-pack")
    assert r_pack.status_code == 200, r_pack.text
    assert len(r_pack.content) < 150_000
    pack = SyncPackResponse.model_validate(r_pack.json())
    assert pack.visit_id == visit_id
    assert pack.plz == "86150"
    assert pack.vnb_name == "swa Netze"
    assert 0 < pack.estimated_bytes < 150_000
    assert len(pack.photo_slots) == 18

    # 2. POST /api/d3/preview (does NOT persist a new visit)
    r_preview = client.post(
        "/api/d3/preview",
        json={
            "postal_code": "10115",
            "construction_year": 1974,
            "project_scope": ["pv", "heat_pump"],
        },
    )
    assert r_preview.status_code == 200, r_preview.text
    preview = CompiledDecisionBatch.model_validate(r_preview.json())
    assert preview.plz == "10115"
    assert preview.vnb_name == "Stromnetz Berlin"
    assert preview.silent_by_default is False
    assert 2 <= len(preview.insights) <= 4

    # 3. GET /api/visits lists only persisted visits (preview was NOT persisted)
    r_visits = client.get("/api/visits")
    assert r_visits.status_code == 200, r_visits.text
    summaries = [VisitSummaryView.model_validate(row) for row in r_visits.json()]
    assert len(summaries) == 1
    assert summaries[0].visit_id == visit_id
    assert summaries[0].postal_code == "86150"
    assert summaries[0].vnb_name == "swa Netze"

    # 4. GET /api/eval returns calibration & leaderboard metrics from fallback ClickHouse store
    r_eval = client.get("/api/eval")
    assert r_eval.status_code == 200, r_eval.text
    eval_body = r_eval.json()
    assert eval_body["engine_mode"] == "fallback_json"
    assert isinstance(eval_body["leaderboard"], list)
    calibration = eval_body["calibration"]
    assert "ece_10bin" in calibration
    assert "bins" in calibration
    assert "total_samples" in calibration
    assert "cost_saved_usd" in calibration
    assert calibration["total_samples"] >= 1


def test_9_wave3_visit_store_idempotency_batch_and_backoffice_compat(
    e2e_env: tuple[SyncASGIClient, VisitPipeline],
) -> None:
    """Verify VisitStore audit log, create-visit idempotency, POST /visits/batch, and backoffice PATCH."""
    client, pipeline = e2e_env

    # 1. Persistent Idempotency-Key on POST /api/visits returns identical visit_id
    intake_payload = {
        "postal_code": "86150",
        "construction_year": 1972,
        "project_scope": ["pv", "heat_pump"],
    }
    r1 = client.post(
        "/api/visits",
        json=intake_payload,
        headers={"Idempotency-Key": "create-idem-001"},
    )
    assert r1.status_code == 201, r1.text
    r2 = client.post(
        "/api/visits",
        json=intake_payload,
        headers={"Idempotency-Key": "create-idem-001"},
    )
    assert r2.status_code == 201, r2.text
    visit_id = r1.json()["visit_id"]
    assert r2.json()["visit_id"] == visit_id

    # VisitStore persisted both events.jsonl and atomic snapshot.json on disk
    visit_dir = pipeline.storage_dir / visit_id
    assert (visit_dir / "events.jsonl").is_file()
    assert (visit_dir / "snapshot.json").is_file()

    # 2. Backoffice lightweight PATCH shorthand {value, resolved_by: "user"} works seamlessly
    r_compat = client.patch(
        f"/api/visits/{visit_id}/items/{B2_METER_NUM_ITEM_ID}",
        json={"value": "1ESY9988776655", "resolved_by": "user"},
    )
    assert r_compat.status_code == 200, r_compat.text
    patched = r_compat.json()
    assert patched["text_value"] == "1ESY9988776655"
    assert patched["locked_by_user"] is True

    # 3. GET /api/visits/{visit_id}/audit-events returns write-ahead events (visit_created + item_patched)
    r_audit = client.get(f"/api/visits/{visit_id}/audit-events")
    assert r_audit.status_code == 200, r_audit.text
    events = r_audit.json()
    event_types = [ev["event_type"] for ev in events]
    assert "visit_created" in event_types
    assert "item_patched" in event_types

    # 4. POST /api/visits/batch creates multiple visits in one call
    r_batch = client.post(
        "/api/visits/batch",
        json={
            "visits": [
                {"postal_code": "10115", "construction_year": 1965, "project_scope": ["pv"]},
                {"postal_code": "80331", "construction_year": 2019, "project_scope": ["pv"]},
            ]
        },
    )
    assert r_batch.status_code == 201, r_batch.text
    batch_views = [ChecklistYView.model_validate(v) for v in r_batch.json()]
    assert len(batch_views) == 2
    assert batch_views[0].summary.postal_code == "10115"
    assert batch_views[1].summary.postal_code == "80331"
    assert batch_views[1].d3_insights == []  # 2019 modern PV silent-by-default


def test_10_batch_photo_upload_and_live_bundle_routes(
    e2e_env: tuple[SyncASGIClient, VisitPipeline],
) -> None:
    """POST /photos/batch and POST /live-bundle ingest photos, observations, and transcripts over HTTP."""
    import base64

    client, _ = e2e_env
    created = _create_augsburg_visit(client)
    visit_id = created.visit_id
    jpeg_bytes = _make_valid_jpeg_bytes()

    # 1. Parallel batch photo upload endpoint
    r_batch = client.post(
        f"/api/visits/{visit_id}/photos/batch",
        files=[
            ("files", ("roof.jpg", jpeg_bytes, "image/jpeg")),
            ("files", ("hak.jpg", jpeg_bytes, "image/jpeg")),
        ],
        data={
            "hint_part_ids": [
                "842e9534-7f80-452a-b4af-4f8159b44e9a",
                "d9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0",
            ]
        },
    )
    assert r_batch.status_code == 202, r_batch.text
    uploaded = r_batch.json()
    assert len(uploaded) == 2

    # 2. Vision Duo live-bundle endpoint with embedded base64 photo
    b64_img = base64.b64encode(jpeg_bytes).decode("ascii")
    r_bundle = client.post(
        f"/api/visits/{visit_id}/live-bundle",
        json={
            "session": {"id": 99, "scope": "pv+hp"},
            "photos": [
                {
                    "photo_id": "live_meter_01",
                    "slot_id": "meter_cabinet",
                    "filename": "live_meter.jpg",
                    "sharpness": 160.0,
                    "is_blurry": False,
                    "image_base64": b64_img,
                }
            ],
            "observations": [
                {
                    "item_id": "meter_cabinet_replacement_needed",
                    "value": "Yes",
                    "confidence": "high",
                    "photo_id": "live_meter_01",
                }
            ],
            "transcript": [
                {
                    "role": "user",
                    "speaker": "Homeowner",
                    "speaker_role": "homeowner",
                    "text": "As soon as possible please.",
                    "time_seconds": 9.0,
                }
            ],
        },
    )
    assert r_bundle.status_code == 200, r_bundle.text
    sync_resp = SyncBatchResponse.model_validate(r_bundle.json())
    assert len(sync_resp.accepted_event_ids) == 4

    # Server assigns a UUID photo_id and attaches it to the meter cabinet slot.
    y_after = ChecklistYView.model_validate(
        client.get(f"/api/visits/{visit_id}/checklist-y").json()
    )
    meter_slot = next(
        part
        for blk in y_after.blocks
        for seg in blk.segments
        for item in seg.items
        for part in item.parts
        if part.part_id == "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5"
    )
    assert meter_slot.attachment_ids
    server_photo_id = meter_slot.attachment_ids[0]
    assert server_photo_id.startswith("photo-")
    assert server_photo_id != "live_meter_01"

    # Photo saved from bundle is immediately retrievable via GET /photos/{photo_id}
    r_photo = client.get(f"/api/visits/{visit_id}/photos/{server_photo_id}")
    assert r_photo.status_code == 200
    assert r_photo.headers["content-type"].startswith("image/jpeg")


def test_12_batch_and_live_bundle_security_limits(
    e2e_env: tuple[SyncASGIClient, VisitPipeline],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Batch photo and live-bundle routes enforce MAX_UPLOAD_MB, MAX_PHOTOS_PER_VISIT, and strip storage_uri."""
    client, _ = e2e_env
    visit = _create_augsburg_visit(client)
    visit_id = visit.visit_id
    jpeg = _make_valid_jpeg_bytes()

    # Batch upload omits storage_uri from JSON response
    r_ok = client.post(
        f"/api/visits/{visit_id}/photos/batch",
        files=[("files", ("p1.jpg", jpeg, "image/jpeg"))],
    )
    assert r_ok.status_code == 202, r_ok.text
    batch_items = r_ok.json()
    assert len(batch_items) == 1
    assert "storage_uri" not in batch_items[0]

    # MAX_UPLOAD_MB enforced on batch photo uploads (413)
    monkeypatch.setenv("MAX_UPLOAD_MB", "0.0001")
    r_big = client.post(
        f"/api/visits/{visit_id}/photos/batch",
        files=[("files", ("big.jpg", jpeg + b"\x00" * 512, "image/jpeg"))],
    )
    assert r_big.status_code == 413

    # MAX_PHOTOS_PER_VISIT enforced on batch and live-bundle routes (429)
    monkeypatch.delenv("MAX_UPLOAD_MB", raising=False)
    monkeypatch.setenv("MAX_PHOTOS_PER_VISIT", "1")
    r_cap = client.post(
        f"/api/visits/{visit_id}/photos/batch",
        files=[("files", ("p2.jpg", jpeg, "image/jpeg"))],
    )
    assert r_cap.status_code == 429

    r_bundle_cap = client.post(
        f"/api/visits/{visit_id}/live-bundle",
        json={"photos": [{"photo_id": "extra", "filename": "x.jpg", "image_base64": "AAAA"}]},
    )
    assert r_bundle_cap.status_code == 429

