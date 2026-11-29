"""AI layer bridge: key translation, candidate conversion and orchestrator wiring (offline, fake model)."""

from __future__ import annotations

import base64
import io
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from PIL import Image

from app.adapters.clickhouse_store import ClickHouseStore
from app.contracts.d2_ingest import D2EventEnvelope, SyncBatchRequest
from app.contracts.ui_views import D1Intake
from app.forms import load_fact_keys, load_form
from app.pipeline import ai_layer_bridge as bridge
from app.pipeline.orchestrator import VisitPipeline
from app.pipeline.transcript import TranscriptObservation
from app.pipeline.validate import PhotoObservation, _prepare_vision_image


def jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), (60, 120, 180)).save(buf, format="JPEG")
    return buf.getvalue()


def sharp_jpeg() -> bytes:
    """High-contrast checkerboard JPEG so Laplacian sharpness scores high."""
    img = Image.new("RGB", (64, 64), (20, 20, 20))
    px = img.load()
    for y in range(64):
        for x in range(64):
            if ((x // 4) + (y // 4)) % 2 == 0:
                px[x, y] = (240, 240, 240)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=95)
    return buf.getvalue()


def obs(key, value=None, number=None, text="seen", confidence=0.9, bbox=None):
    return {"key": key, "text": text, "value": value, "number": number, "bbox": bbox, "confidence": confidence}


def photo_call(slot, observations, issues=()):
    def call(model, prompt, images, schema):
        assert schema is PhotoObservation
        return {"slot_id": slot, "quality_issues": list(issues), "observations": observations}

    return call


def test_every_key_is_mapped_or_listed_unmapped():
    keys = set(load_fact_keys()["keys"])
    assert set(bridge.KEY_MAP) | set(bridge.UNMAPPED_KEYS) == keys
    assert not set(bridge.KEY_MAP) & set(bridge.UNMAPPED_KEYS)


def test_translate_values_and_drops():
    assert bridge.translate("customer.desired_kwp", "max") == [("pv.desired_size_kwp", "As much as possible")]
    assert bridge.translate("customer.timeline", "later") == []  # no option for it
    assert bridge.translate("building.type", "terraced") == []
    assert bridge.translate("building.listed", "unknown") == []
    assert bridge.translate("roof.asbestos_suspect", False) == []
    assert bridge.translate("roof.material", "clay_tile") == []  # shape unknown
    assert bridge.translate("roof.existing_systems", ["pv", "solar_thermal"]) == [
        ("pv_grid.existing_pv_system", "Yes"),
        ("hp.has_solar_thermal", "Yes"),
    ]
    assert bridge.translate("meter_cabinet.meter_type", "ferraris") == [
        ("electrical.meter_type", "ferraris"),
        ("pv_grid.meter_change_needed", "Yes"),
    ]
    assert bridge.translate("heat_pump.distance_to_neighbour_m", 7) == [
        ("hp.neighbour_distance_m", 7),
        ("hp.neighbour_distance_bucket", "5-10 m"),
    ]
    assert bridge.translate("not.a.key", "x") == []


def test_every_photo_slot_is_mapped_to_reonic_parts():
    photo_slots = {
        s["id"]
        for z in load_form()["zones"]
        for s in z["slots"]
        if s["kind"] == "photo"
    }
    assert set(bridge.AI_SLOT_TO_REONIC_PART_IDS) == photo_slots


def test_reonic_uuid_hint_resolves_to_ai_slot_and_routes_photo():
    seen_prompts: list[str] = []

    def call(model, prompt, images, schema):
        assert schema is PhotoObservation
        seen_prompts.append(prompt)
        return {
            "slot_id": "meter_cabinet_open",
            "quality_issues": [],
            "observations": [obs("meter_cabinet.fuse_type", "screw_fuse")],
        }

    reonic_meter_part = "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5"
    assert bridge.resolve_ai_slot_id(reonic_meter_part) == "meter_cabinet_open"
    cands, vision_obs = bridge.analyze_photo(
        sharp_jpeg(), "photo-m1", reonic_meter_part, call=call
    )
    assert 'slot "meter_cabinet_open"' in seen_prompts[0]
    assert reonic_meter_part in vision_obs.detected_slot_part_ids
    assert vision_obs.quality_scores["sharpness"] >= 0.8
    assert "screw_fuses" in vision_obs.hazards_detected
    assert any(c.canonical_key == "electrical.fuse_type" for c in cands)


def test_laplacian_sharpness_distinguishes_sharp_and_flat():
    assert bridge.compute_image_sharpness(b"not-an-image") is None
    flat_score = bridge.compute_image_sharpness(jpeg())
    crisp_score = bridge.compute_image_sharpness(sharp_jpeg())
    assert flat_score is not None and crisp_score is not None
    assert crisp_score > 0.8 and flat_score < 0.1


def test_meter_cabinet_photo_becomes_canonical_candidates():
    call = photo_call(
        "meter_cabinet_open",
        [
            obs("meter_cabinet.board_material", "wood", text="old wooden board"),
            obs("meter_cabinet.fuse_type", "screw_fuse"),
            obs("meter_cabinet.cover_closed", "false"),
            obs("meter_cabinet.fuse_type", "bogus_value"),
        ],
        issues=["blur"],
    )
    cands = bridge.facts_from_photo(b"img", "photo-abc", "meter_cabinet_open", call=call)
    by_key = {c.canonical_key: c for c in cands}
    assert by_key["meter_cabinet.board_type"].value == "wooden board"
    assert by_key["electrical.fuse_type"].value == "screw fuses (Diazed/Neozed)"
    assert by_key["electrical.meter_cabinet_door_closed"].value is False
    c = by_key["meter_cabinet.board_type"]
    assert c.source_type == "vision_observation" and c.photo_id == "photo-abc" and c.source_id == "photo-abc"
    assert c.quality_flags == ["blurry"] and c.confidence == 0.9 and c.quote == "old wooden board"
    assert all(x.fact_id.startswith("ai:") for x in cands)
    again = bridge.facts_from_photo(b"img", "photo-abc", "meter_cabinet_open", call=call)
    assert [x.fact_id for x in again] == [x.fact_id for x in cands]


def test_photo_bbox_reaches_candidate_and_badge():
    call = photo_call(
        "meter_cabinet_open",
        [
            obs("meter_cabinet.board_material", "wood", bbox=[100, 200, 700, 900]),
            obs("meter_cabinet.fuse_type", "screw_fuse", bbox=[900, 0, 100, 50]),  # inverted: dropped
        ],
    )
    by_key = {c.canonical_key: c for c in bridge.facts_from_photo(b"img", "p1", "meter_cabinet_open", call=call)}
    board = by_key["meter_cabinet.board_type"]
    assert board.bbox == [100, 200, 700, 900]
    assert board.to_provenance_badge().bbox == [100, 200, 700, 900]
    assert by_key["electrical.fuse_type"].bbox is None


def test_hot_water_options_fold_into_one_list_value():
    call = photo_call(
        "heater_photo",
        [obs("hot_water.tank_present", "true"), obs("heating.type", "oil_boiler")],
    )
    call2 = photo_call(
        "hot_water_tank_photo", [obs("hot_water.tank_present", "true"), obs("hot_water.tank_volume_l", number=300)]
    )
    c1 = {c.canonical_key: c for c in bridge.facts_from_photo(b"i", "p1", "heater_photo", call=call)}
    assert c1["hp.hot_water_supply"].value == "Hot water storage tank" and c1["heating.type"].value == "oil"
    c2 = bridge.facts_from_photo(b"i", "p2", "hot_water_tank_photo", call=call2)
    assert [c.canonical_key for c in c2] == ["hp.hot_water_supply"]  # tank volume is unmapped


def transcript_call(facts):
    def call(model, prompt, images, schema):
        assert schema is TranscriptObservation
        return {"speaker_roles": [{"speaker": "A", "role": "consultant"}, {"speaker": "B", "role": "homeowner"}], "facts": facts}

    return call


SEGMENTS = [
    {"speaker": "A", "text": "How much power do you want?", "time_seconds": 3.5},
    {"speaker": "B", "text": "As much as fits on the roof, ten kWp at least.", "time_seconds": 8.0},
    {"speaker": "B", "text": "Actually the roof pitch is 35 degrees.", "time_seconds": 12.0},
    {"speaker": "B", "text": "No wait, pitch is 40 degrees.", "time_seconds": 20.0},
]


def test_transcript_facts_keep_quote_segment_speaker_and_supersede():
    facts = [
        {"segment": 1, "quote": "As much as fits on the roof", "key": "customer.desired_kwp", "value": "max", "number": None, "confidence": 0.8},
        {"segment": 2, "quote": "roof pitch is 35 degrees", "key": "roof.pitch_deg", "value": None, "number": 35, "confidence": 0.8},
        {"segment": 3, "quote": "pitch is 40 degrees", "key": "roof.pitch_deg", "value": None, "number": 40, "confidence": 0.8},
        {"segment": 1, "quote": "invented words", "key": "customer.smart_energy", "value": "true", "number": None, "confidence": 0.9},
    ]
    cands = bridge.facts_from_transcript({"segments": SEGMENTS}, call=transcript_call(facts), source_id="evt-1")
    assert len(cands) == 3  # ungrounded quote dropped by the extractor
    kwp = next(c for c in cands if c.canonical_key == "pv.desired_size_kwp")
    assert (kwp.value, kwp.quote, kwp.segment_index, kwp.time_seconds) == (
        "As much as possible", "As much as fits on the roof", 1, 8.0,
    )
    assert (kwp.speaker, kwp.speaker_role, kwp.source_type) == ("B", "homeowner", "transcript")
    assert kwp.fact_id == "ai:evt-1:s1:customer.desired_kwp:pv.desired_size_kwp"
    first, second = [c for c in cands if c.canonical_key == "pv.roof_pitch"]
    assert (first.value, second.value) == ("35 degrees", "40 degrees")
    assert second.supersedes_fact_id == first.fact_id and first.supersedes_fact_id is None


def make_pipeline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> VisitPipeline:
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")
    monkeypatch.setenv("MOCK_GEMINI", "1")
    store = ClickHouseStore(force_mode="fallback_json")
    return VisitPipeline(ch_store=store, storage_dir=tmp_path / "visits")


def new_visit(pipeline: VisitPipeline):
    return pipeline.create_visit(
        D1Intake(postal_code="86150", construction_year=1968, project_scope=["pv"], city="Augsburg")
    )


ASBESTOS_CALL = photo_call(
    "roof_covering_closeup",
    [
        obs("roof.material", "corrugated_cement", text="grey corrugated fibre-cement sheets"),
        obs("roof.asbestos_suspect", "true", text="grey corrugated fibre-cement sheets", bbox=[50, 0, 600, 1000]),
    ],
)


def test_asbestos_photo_and_1968_build_year_raise_flag(tmp_path, monkeypatch):
    pipeline = make_pipeline(tmp_path, monkeypatch)
    monkeypatch.setenv("FACT_SOURCE", "ai_layer")
    before = new_visit(pipeline)
    prior = next(f for f in before.flags if f.rule_code == "TRGS519-CORRUGATED")
    assert [p.source_type for p in prior.provenance] == ["d3_prior"]  # only the 1968 census prior so far
    pipeline.ai_call = ASBESTOS_CALL
    pipeline.store_photo(before.visit_id, jpeg(), "roof.jpg", hint_part_id="roof_covering_closeup")
    after = pipeline.get_checklist_y(before.visit_id)
    flag = next(f for f in after.flags if f.rule_code == "TRGS519-CORRUGATED")
    assert flag.severity == "critical" and "Statutory TRGS 519" in flag.detail
    assert {p.source_type for p in flag.provenance} == {"photo"}
    assert any(p.bbox == [50, 0, 600, 1000] for p in flag.provenance)  # backoffice can outline the roof
    keys = {f.canonical_key: f for f in after.canonical_facts}
    assert keys["roof.asbestos_suspect"].value is True
    assert keys["pv.roof_tile_type"].value == "Other"


def test_native_fact_source_leaves_behaviour_unchanged(tmp_path, monkeypatch):
    pipeline = make_pipeline(tmp_path, monkeypatch)
    monkeypatch.setenv("FACT_SOURCE", "native")

    def boom(*a, **k):
        raise AssertionError("model must not be called in native mode")

    pipeline.ai_call = boom
    v = new_visit(pipeline)
    pipeline.store_photo(v.visit_id, jpeg(), "roof.jpg", hint_part_id="roof_covering_closeup")
    after = pipeline.get_checklist_y(v.visit_id)
    flag = next(f for f in after.flags if f.rule_code == "TRGS519-CORRUGATED")
    assert "Statutory" not in flag.detail
    assert not any(f.canonical_key.startswith("roof.") for f in after.canonical_facts)


def test_model_failure_does_not_break_the_request(tmp_path, monkeypatch):
    pipeline = make_pipeline(tmp_path, monkeypatch)
    monkeypatch.setenv("FACT_SOURCE", "ai_layer")

    def down(*a, **k):
        raise RuntimeError("service down")

    pipeline.ai_call = down
    v = new_visit(pipeline)
    payload, deduped = pipeline.store_photo(v.visit_id, jpeg(), "roof.jpg")
    assert payload.photo_id and not deduped


def test_transcript_event_adds_ai_candidates(tmp_path, monkeypatch):
    pipeline = make_pipeline(tmp_path, monkeypatch)
    monkeypatch.setenv("FACT_SOURCE", "ai_layer")
    facts = [
        {"segment": 1, "quote": "ten kWp at least", "key": "customer.desired_kwp", "value": "10_15", "number": None, "confidence": 0.8},
    ]
    pipeline.ai_call = transcript_call(facts)
    v = new_visit(pipeline)
    env = D2EventEnvelope.model_validate(
        {
            "event_id": "evt-t1",
            "visit_id": v.visit_id,
            "idempotency_key": "idem-t1",
            "event_kind": "transcript_chunk",
            "payload": {
                "source": "manual",
                "segments": [
                    {"segment_index": i, "time_seconds": s["time_seconds"], "speaker": s["speaker"], "text": s["text"]}
                    for i, s in enumerate(SEGMENTS)
                ],
            },
        }
    )
    pipeline.sync_events(v.visit_id, SyncBatchRequest(events=[env]))
    y = pipeline.get_checklist_y(v.visit_id)
    fact = next(f for f in y.canonical_facts if f.canonical_key == "pv.desired_size_kwp")
    assert fact.value == "10-15 kWp"
    assert fact.fact_id.startswith("ai:evt-t1:")
    assert any(p.quote == "ten kWp at least" for p in fact.provenance)


def test_photo_auto_routes_to_reonic_image_slot_and_populates_photo_quality(tmp_path, monkeypatch):
    pipeline = make_pipeline(tmp_path, monkeypatch)
    monkeypatch.setenv("FACT_SOURCE", "ai_layer")
    pipeline.ai_call = ASBESTOS_CALL
    v = new_visit(pipeline)
    # Upload WITHOUT hint_part_id: AI layer triages to roof_covering_closeup -> Reonic Roof tile slot.
    payload, _ = pipeline.store_photo(v.visit_id, sharp_jpeg(), "roof_closeup.jpg")
    y = pipeline.get_checklist_y(v.visit_id)
    roof_tile_photo_item = next(
        item
        for blk in y.blocks
        for seg in blk.segments
        for item in seg.items
        if item.item_id == "8386b490-4831-4fd2-b8b1-2b2029872d15"
    )
    assert any(payload.photo_id in part.attachment_ids for part in roof_tile_photo_item.parts)
    # 4-part photo quality facts should be populated from the VisionObservationPayload.
    fact_keys = {f.canonical_key for f in y.canonical_facts}
    assert "photo_quality.no_reflections" in fact_keys
    assert "photo_quality.good_brightness" in fact_keys
    assert "photo_quality.no_fingers_shadows" in fact_keys


def test_plain_text_voice_note_runs_ai_transcript_extraction(tmp_path, monkeypatch):
    pipeline = make_pipeline(tmp_path, monkeypatch)
    monkeypatch.setenv("FACT_SOURCE", "ai_layer")
    facts = [
        {
            "segment": 0,
            "quote": "pitch is 35 degrees",
            "key": "roof.pitch_deg",
            "value": None,
            "number": 35,
            "confidence": 0.85,
        }
    ]
    pipeline.ai_call = transcript_call(facts)
    v = new_visit(pipeline)
    env = D2EventEnvelope.model_validate(
        {
            "event_id": "evt-vn1",
            "visit_id": v.visit_id,
            "idempotency_key": "idem-vn1",
            "event_kind": "voice_note",
            "payload": {
                "voice_note_id": "vn-1",
                "transcript_text": "Checked the south roof, pitch is 35 degrees.",
                "speaker": "Uwe",
            },
        }
    )
    pipeline.sync_events(v.visit_id, SyncBatchRequest(events=[env]))
    y = pipeline.get_checklist_y(v.visit_id)
    pitch = next(f for f in y.canonical_facts if f.canonical_key == "pv.roof_pitch")
    assert pitch.value == "35 degrees"
    assert pitch.fact_id.startswith("ai:vn-1:")


def test_defer_recompute_skips_blocking_ai_photo_call(tmp_path, monkeypatch):
    pipeline = make_pipeline(tmp_path, monkeypatch)
    monkeypatch.setenv("FACT_SOURCE", "ai_layer")

    def boom(*a, **k):
        raise AssertionError("defer_recompute=True must not block on synchronous AI vision")

    pipeline.ai_call = boom
    v = new_visit(pipeline)
    payload, deduped = pipeline.store_photo(
        v.visit_id, sharp_jpeg(), "burst.jpg", defer_recompute=True
    )
    assert payload.photo_id and not deduped


def test_facts_from_transcript_passes_visit_date():
    seen_prompts: list[str] = []

    def call(model, prompt, images, schema):
        assert schema is TranscriptObservation
        seen_prompts.append(prompt)
        return {"speaker_roles": [], "facts": []}

    bridge.facts_from_transcript(
        {"segments": SEGMENTS}, call=call, source_id="evt-date", visit_date=date(2026, 5, 10)
    )
    assert len(seen_prompts) == 1
    assert "Visit date: 2026-05-10." in seen_prompts[0]


def test_orchestrator_passes_visit_created_date_to_transcript_extraction(tmp_path, monkeypatch):
    pipeline = make_pipeline(tmp_path, monkeypatch)
    monkeypatch.setenv("FACT_SOURCE", "ai_layer")
    seen_prompts: list[str] = []

    def call(model, prompt, images, schema):
        assert schema is TranscriptObservation
        seen_prompts.append(prompt)
        return {"speaker_roles": [], "facts": []}

    pipeline.ai_call = call
    v = new_visit(pipeline)
    pipeline._visits[v.visit_id].created_at = datetime(2026, 3, 15, 10, 0, tzinfo=UTC)
    env = D2EventEnvelope.model_validate(
        {
            "event_id": "evt-t-date",
            "visit_id": v.visit_id,
            "idempotency_key": "idem-t-date",
            "event_kind": "transcript_chunk",
            "payload": {
                "source": "manual",
                "segments": [
                    {"segment_index": 0, "time_seconds": 1.0, "speaker": "B", "text": "Am liebsten vor dem Sommer."}
                ],
            },
        }
    )
    pipeline.sync_events(v.visit_id, SyncBatchRequest(events=[env]))
    assert len(seen_prompts) == 1
    assert "Visit date: 2026-03-15." in seen_prompts[0]


def test_prepare_vision_image_downscales_large_photos_and_preserves_small_bytes():
    small = sharp_jpeg()
    assert _prepare_vision_image(small) == small
    assert _prepare_vision_image(b"not-an-image") == b"not-an-image"

    big_img = Image.new("RGB", (2400, 1800), (140, 140, 140))
    buf = io.BytesIO()
    big_img.save(buf, format="JPEG", quality=95)
    raw_big = buf.getvalue()

    prepared = _prepare_vision_image(raw_big, max_edge=1024, quality=80)
    with Image.open(io.BytesIO(prepared)) as out_img:
        assert max(out_img.size) == 1024
        assert out_img.size == (1024, 768)


def test_store_photos_batch_runs_ai_concurrently_and_recomputes_once(tmp_path, monkeypatch):
    pipeline = make_pipeline(tmp_path, monkeypatch)
    monkeypatch.setenv("FACT_SOURCE", "ai_layer")

    def batch_call(model, prompt, images, schema):
        assert schema is PhotoObservation
        if 'slot "meter_cabinet_open"' in prompt:
            return {
                "slot_id": "meter_cabinet_open",
                "quality_issues": [],
                "observations": [obs("meter_cabinet.fuse_type", "screw_fuse")],
            }
        return {
            "slot_id": "roof_covering_closeup",
            "quality_issues": [],
            "observations": [obs("roof.asbestos_suspect", "true")],
        }

    pipeline.ai_call = batch_call
    v = new_visit(pipeline)
    rev_before = v.visit_revision

    payloads = pipeline.store_photos_batch(
        v.visit_id,
        [
            (sharp_jpeg(), "roof.jpg", "roof_covering_closeup", "idem-b1"),
            (sharp_jpeg(), "meter.jpg", "meter_cabinet_open", "idem-b2"),
        ],
    )
    assert len(payloads) == 2
    after = pipeline.get_checklist_y(v.visit_id)
    assert after.visit_revision == rev_before + 1
    keys = {f.canonical_key for f in after.canonical_facts}
    assert {"roof.asbestos_suspect", "electrical.fuse_type"}.issubset(keys)


def test_ingest_live_bundle_stores_base64_photos_and_projects_checklist(tmp_path, monkeypatch):
    pipeline = make_pipeline(tmp_path, monkeypatch)
    monkeypatch.setenv("FACT_SOURCE", "native")
    v = new_visit(pipeline)
    b64_img = base64.b64encode(sharp_jpeg()).decode("ascii")

    bundle = {
        "session": {"id": 7, "scope": "pv+hp"},
        "photos": [
            {
                "photo_id": "vd_photo_1",
                "slot_id": "meter_cabinet",
                "filename": "meter_live.jpg",
                "sharpness": 180.0,
                "is_blurry": False,
                "image_base64": f"data:image/jpeg;base64,{b64_img}",
            }
        ],
        "observations": [
            {
                "item_id": "meter_cabinet_replacement_needed",
                "value": "Yes",
                "confidence": "high",
                "photo_id": "vd_photo_1",
            }
        ],
        "flags": [
            {
                "kind": "hazard",
                "title": "Old screw-fuse wooden meter board",
                "photo_id": "vd_photo_1",
            }
        ],
        "transcript": [
            {
                "role": "user",
                "speaker": "Homeowner",
                "speaker_role": "homeowner",
                "text": "We want the system installed as soon as possible.",
                "time_seconds": 14.0,
            }
        ],
    }

    resp = pipeline.ingest_live_bundle(v.visit_id, bundle)
    assert resp.recomputed is True
    assert len(resp.accepted_event_ids) == 4

    # Server issues a UUID photo_id rather than trusting client-supplied forced_photo_id.
    state = pipeline._get_state(v.visit_id)
    assert "vd_photo_1" not in state.photos
    assert len(state.photos) == 1
    server_photo_id = next(iter(state.photos))
    assert server_photo_id.startswith("photo-")

    raw_bytes, mime_type, filename = pipeline.get_photo_bytes(v.visit_id, server_photo_id)
    assert mime_type == "image/jpeg" and filename == "meter_live.jpg" and len(raw_bytes) > 0

    y = pipeline.get_checklist_y(v.visit_id)
    meter_photo_slot = next(
        part
        for blk in y.blocks
        for seg in blk.segments
        for item in seg.items
        for part in item.parts
        if part.part_id == "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5"
    )
    assert server_photo_id in meter_photo_slot.attachment_ids
    assert any(f.canonical_key == "pv.target_timeline" for f in y.canonical_facts)

    # Re-sending the exact same bundle is idempotent.
    replay = pipeline.ingest_live_bundle(v.visit_id, bundle)
    assert replay.accepted_event_ids == []
    assert len(replay.deduped_event_ids) == 4


def test_photo_emits_early_event_before_vision_result(tmp_path, monkeypatch):
    pipeline = make_pipeline(tmp_path, monkeypatch)
    monkeypatch.setenv("FACT_SOURCE", "ai_layer")
    visit_id = new_visit(pipeline).visit_id
    events = []
    monkeypatch.setattr(pipeline.event_bus, "publish_sync", lambda e: events.append(e) or "1")
    pipeline.ai_call = ASBESTOS_CALL
    pipeline.store_photo(visit_id, jpeg(), "roof.jpg", hint_part_id="roof_covering_closeup")
    photo_events = [e for e in events if e.event_type == "photo_processed"]
    assert [e.message.split()[0] for e in photo_events] == ["Received", "Stored"]
    assert photo_events[0].visit_revision < photo_events[1].visit_revision
