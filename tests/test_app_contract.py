"""iOS app contract: sync (both shapes), packet, followups, submit, deferred photo analysis."""

from __future__ import annotations

import asyncio
import io
from pathlib import Path
from typing import Any

import httpx
import pytest
from PIL import Image

from app.adapters.clickhouse_store import ClickHouseStore
from app.contracts.ui_views import ChecklistYView, D1Intake
from app.main import create_app
from app.pipeline.orchestrator import VisitPipeline
from app.pipeline.transcript import TranscriptObservation
from app.pipeline.validate import PhotoObservation

AUTH = {"Authorization": "Bearer test-app-contract-bearer"}


def jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), (60, 120, 180)).save(buf, format="JPEG")
    return buf.getvalue()


class Client:
    def __init__(self, app: Any, headers: dict[str, str] | None = None) -> None:
        self.app, self.headers = app, headers or {}

    def request(self, method: str, url: str, **kw: Any) -> httpx.Response:
        async def go() -> httpx.Response:
            transport = httpx.ASGITransport(app=self.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
                return await c.request(method, url, headers=self.headers, **kw)

        return asyncio.run(go())

    def get(self, url: str, **kw: Any) -> httpx.Response:
        return self.request("GET", url, **kw)

    def post(self, url: str, **kw: Any) -> httpx.Response:
        return self.request("POST", url, **kw)


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Client, VisitPipeline, str]:
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("FACT_SOURCE", "ai_layer")
    monkeypatch.setenv("API_TOKEN", "test-app-contract-bearer")
    pipeline = VisitPipeline(
        ch_store=ClickHouseStore(force_mode="fallback_json"), storage_dir=tmp_path / "visits"
    )
    y = pipeline.create_visit(
        D1Intake(
            postal_code="86150",
            construction_year=1968,
            project_scope=["pv", "heat_pump"],
            city="Augsburg",
        )
    )
    return Client(create_app(pipeline=pipeline), AUTH), pipeline, y.visit_id


def facts(pipeline: VisitPipeline, visit_id: str) -> dict[str, Any]:
    y: ChecklistYView = pipeline.get_checklist_y(visit_id)
    return {f.canonical_key: f for f in y.canonical_facts}


def app_batch(**over: Any) -> dict[str, Any]:
    """Shaped exactly like SyncBatchEncoder.buildBatch + JSONEncoder output of the Swift app."""
    body: dict[str, Any] = {
        "client_batch_id": "6F1D2C1E-0000-4000-8000-000000000001",
        "answers": [
            {
                "client_id": "ans-hot_water_type",
                "slot_id": "hot_water_type",
                "value": "beides",
                "captured_at": "2026-11-29T10:00:00Z",
            },
            {
                "client_id": "ans-hp_neighbour_distance",
                "slot_id": "hp_neighbour_distance",
                "value": 7.0,
                "captured_at": "2026-11-29T10:00:00Z",
            },
            {
                "client_id": "ans-building_listed",
                "slot_id": "building_listed",
                "value": "nein",
                "captured_at": "2026-11-29T10:00:00Z",
            },
            {
                "client_id": "ans-nope",
                "slot_id": "not_a_slot",
                "value": True,
                "captured_at": "2026-11-29T10:00:00Z",
            },
        ],
        "photos": [
            {
                "client_id": "photo-1",
                "slot_id": "meter_cabinet_open",
                "filename": "IMG_0001.jpg",
                "captured_at": "2026-11-29T10:01:00Z",
                "sharpness": 0.8,
                "quality_issues": [],
            }
        ],
        "audio": [],
        "draft_facts": [],
    }
    body.update(over)
    return body


def test_app_batch_ingests_answers(env) -> None:
    client, pipeline, vid = env
    resp = client.post(f"/api/visits/{vid}/sync", json=app_batch())
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["accepted"] is True
    assert body["ingested_answers"] >= 3
    assert body["ignored_answer_client_ids"] == ["ans-nope"]
    assert isinstance(body["followups"], list) and len(body["followups"]) <= 5
    f = facts(pipeline, vid)
    assert f["hp.neighbour_distance_m"].value == 7
    assert f["hp.neighbour_distance_bucket"].value == "5-10 m"
    assert set(f["hp.hot_water_supply"].value) == {
        "Hot water storage tank",
        "Instantaneous water heater",
    }
    assert f["building.is_listed_heritage"].value == "No"
    badge = f["building.is_listed_heritage"].provenance[0]
    assert badge.source_type == "chat" and badge.speaker == "consultant"


def test_app_batch_is_idempotent_by_batch_id(env) -> None:
    client, _, vid = env
    assert client.post(f"/api/visits/{vid}/sync", json=app_batch()).json()["duplicate_batch"] is False
    again = client.post(f"/api/visits/{vid}/sync", json=app_batch()).json()
    assert again["duplicate_batch"] is True and again["ingested_answers"] == 0


def test_changed_answer_replaces_old_one(env) -> None:
    client, pipeline, vid = env
    client.post(f"/api/visits/{vid}/sync", json=app_batch())
    second = app_batch(client_batch_id="batch-2")
    second["answers"][1]["value"] = 25
    client.post(f"/api/visits/{vid}/sync", json=second)
    assert facts(pipeline, vid)["hp.neighbour_distance_bucket"].value == "20-50 m"


def test_body_matching_neither_shape_is_422(env) -> None:
    client, _, vid = env
    for bad in ({}, {"client_id": "x", "defer_recompute": False}, {"answers": []}, {"foo": 1}):
        assert client.post(f"/api/visits/{vid}/sync", json=bad).status_code == 422, bad
    both = app_batch()
    both["events"] = []
    assert client.post(f"/api/visits/{vid}/sync", json=both).status_code == 422
    broken = app_batch()
    broken["answers"][0]["slot_id"] = "../../etc/passwd"
    assert client.post(f"/api/visits/{vid}/sync", json=broken).status_code == 422
    huge = app_batch(draft_facts=[{"key": "a", "value": "x" * 5000, "confidence": 0.5,
                                   "source": "on_device", "validated": False, "source_photo_id": None}])
    assert client.post(f"/api/visits/{vid}/sync", json=huge).status_code == 422


def test_legacy_events_shape_still_works_and_returns_followups(env) -> None:
    client, _, vid = env
    resp = client.post(f"/api/visits/{vid}/sync", json={"client_id": "pwa", "events": []})
    assert resp.status_code == 200
    body = resp.json()
    assert body["visit_id"] == vid and body["accepted"] is True and "followups" in body


def test_unknown_visit_is_404(env) -> None:
    client, _, _ = env
    assert client.post("/api/visits/nope/sync", json=app_batch()).status_code == 404
    assert client.get("/api/visits/nope/packet").status_code == 404
    assert client.get("/api/visits/nope/followups").status_code == 404
    submit = {"submission_completeness": "complete", "overridden_issue_ids": []}
    assert client.post("/api/visits/nope/submit", json=submit).status_code == 404


def test_audio_transcript_becomes_transcript_event(env) -> None:
    client, pipeline, vid = env
    seen: list[str] = []

    def call(model: str, prompt: str, images: list, schema: type) -> dict:
        assert schema is TranscriptObservation
        seen.append(prompt)
        return {
            "speaker_roles": [],
            "facts": [
                {
                    "segment": 0,
                    "quote": "owner lives here",
                    "key": "customer.owner",
                    "value": "owner_resident",
                    "number": None,
                    "confidence": 0.9,
                }
            ],
        }

    pipeline.ai_call = call
    audio = {
        "client_id": "note-1",
        "zone_id": "z6_customer",
        "filename": "note-1.wav",
        "duration_s": 4.2,
        "captured_at": "2026-11-29T10:02:00Z",
        "transcript": "The owner lives here and wants it asap",
    }
    resp = client.post(f"/api/visits/{vid}/sync", json=app_batch(audio=[audio], answers=[]))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ingested_transcripts"] == 1 and body["accepted_event_ids"] == ["app-audio-note-1"]
    assert len(seen) == 1
    owner = facts(pipeline, vid)["building.ownership_status"]
    assert owner.value == "Owner and primary residence"
    assert owner.provenance[0].source_type == "transcript"
    # resending the same note does not extract twice
    again = client.post(
        f"/api/visits/{vid}/sync", json=app_batch(client_batch_id="batch-3", audio=[audio], answers=[])
    ).json()
    assert again["deduped_event_ids"] == ["app-audio-note-1"] and len(seen) == 1


def draft(key: str, value: str, conf: float = 0.99, photo: str | None = "p1") -> dict[str, Any]:
    return {"key": key, "value": value, "confidence": conf, "source": "on_device",
            "validated": False, "source_photo_id": photo}


def photo_call(observations: list[dict]) -> Any:
    def call(model: str, prompt: str, images: list, schema: type) -> dict:
        assert schema is PhotoObservation
        return {"slot_id": "meter_cabinet_open", "quality_issues": [], "observations": observations}

    return call


def obs(key: str, value: str) -> dict:
    return {"key": key, "text": "seen", "value": value, "number": None, "bbox": None, "confidence": 0.9}


def test_draft_fact_fills_a_gap_but_stays_uncertain(env) -> None:
    client, pipeline, vid = env
    body = app_batch(answers=[], draft_facts=[draft("meter_cabinet.fuse_type", "screw_fuse")])
    resp = client.post(f"/api/visits/{vid}/sync", json=body).json()
    assert resp["ingested_draft_facts"] == 1
    rec = pipeline._visits[vid].fact_store.get_record("electrical.fuse_type")
    assert rec.status == "uncertain" and rec.confidence <= 0.35


def test_draft_never_overrides_or_conflicts_with_cloud_photo(env) -> None:
    client, pipeline, vid = env
    pipeline.ai_call = photo_call([obs("meter_cabinet.fuse_type", "screw_fuse")])
    pipeline.store_photo(vid, jpeg(), "m.jpg", hint_part_id="meter_cabinet_open")
    body = app_batch(
        answers=[], draft_facts=[draft("meter_cabinet.fuse_type", "circuit_breaker", 1.0)]
    )
    client.post(f"/api/visits/{vid}/sync", json=body)
    rec = pipeline._visits[vid].fact_store.get_record("electrical.fuse_type")
    assert rec.resolved_value == "screw fuses (Diazed/Neozed)"
    assert rec.status != "conflict" and rec.source_priority == 4
    assert len(rec.candidates) == 2


def test_consultant_answer_conflicting_with_photo_surfaces_conflict(env) -> None:
    client, pipeline, vid = env
    pipeline.ai_call = photo_call([obs("hot_water.tank_present", "true")])
    pipeline.store_photo(vid, jpeg(), "h.jpg", hint_part_id="heater_photo")
    answer = app_batch(
        answers=[{"client_id": "a1", "slot_id": "hot_water_type", "value": "Durchlauferhitzer",
                  "captured_at": "2026-11-29T10:00:00Z"}]
    )
    client.post(f"/api/visits/{vid}/sync", json=answer)
    rec = pipeline._visits[vid].fact_store.get_record("hp.hot_water_supply")
    assert rec.status == "conflict"


def test_packet_matches_app_dto(env) -> None:
    client, _, vid = env
    resp = client.get(f"/api/visits/{vid}/packet", params={"job_types": "pv,heat_pump"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"visit_id", "checklist_id", "template_name", "job_types", "form"}
    assert body["job_types"] == ["pv", "heat_pump"]
    zones = body["form"]["zones"]
    assert [z["order"] for z in zones] == sorted(z["order"] for z in zones)
    slots = {s["id"]: s for z in zones for s in z["slots"]}
    assert {"id", "title", "prompt", "hint", "kind", "required", "target_category",
            "fact_keys", "choices", "unit"} == set(slots["hak_photo"])
    assert slots["hak_photo"]["target_category"] == "house_connection_box"
    assert slots["hot_water_type"]["choices"] == ["Hot water tank", "Instantaneous heater", "both", "don't know"]
    assert slots["hp_neighbour_distance"]["unit"] == "m"
    pv_only = client.get(f"/api/visits/{vid}/packet", params={"job_types": "pv"}).json()
    assert "z5_heat_pump_outdoor" not in {z["id"] for z in pv_only["form"]["zones"]}
    default = client.get(f"/api/visits/{vid}/packet").json()
    assert default["job_types"] == ["pv", "heat_pump"]
    assert client.get(f"/api/visits/{vid}/packet", params={"job_types": "pv,../x"}).status_code == 422


def test_followups_rank_and_limit(env) -> None:
    client, _pipeline, vid = env
    items = client.get(f"/api/visits/{vid}/followups").json()
    assert 1 <= len(items) <= 5
    assert [i["priority"] for i in items] == sorted(i["priority"] for i in items)
    assert items[0]["priority"] == 1 and items[0]["kind"] == "photo"  # asbestos prior, no photo yet
    for item in items:
        assert item["prompt"] and item["id"] and item["kind"] in {"retake", "photo", "confirm", "question"}
    assert any(i["slot_id"] == "roof_overview_1" for i in items)
    assert any("photo is still missing" in i["prompt"] for i in items)


def test_followup_disappears_when_photo_arrives(env) -> None:
    client, pipeline, vid = env
    before = client.get(f"/api/visits/{vid}/followups").json()
    assert any(i["slot_id"] == "access_scaffolding_photo" for i in before)
    pipeline.ai_call = None
    pipeline.store_photo(vid, jpeg(), "s.jpg", hint_part_id="806a352f-7026-44bc-9101-d8dc8f9bd449")
    after = client.get(f"/api/visits/{vid}/followups").json()
    assert not any(i["slot_id"] == "access_scaffolding_photo" for i in after)


def test_critical_flag_gap_closes_once_photo_backs_it(env) -> None:
    client, pipeline, vid = env
    assert client.get(f"/api/visits/{vid}/followups").json()[0]["id"].startswith("flag-photo-")
    pipeline.ai_call = lambda m, p, i, s: {
        "slot_id": "roof_covering_closeup",
        "quality_issues": [],
        "observations": [obs("roof.material", "corrugated_cement"), obs("roof.asbestos_suspect", "true")],
    }
    pipeline.store_photo(vid, jpeg(), "r.jpg", hint_part_id="roof_covering_closeup")
    first = client.get(f"/api/visits/{vid}/followups").json()
    assert not any(i["id"].startswith("flag-photo-") for i in first)


def test_sync_response_carries_followups(env) -> None:
    client, _, vid = env
    body = client.post(f"/api/visits/{vid}/sync", json=app_batch()).json()
    ids = {i["id"] for i in body["followups"]}
    assert ids == {i["id"] for i in client.get(f"/api/visits/{vid}/followups").json()}


def test_submit_exception_keeps_flags_open_and_marked(env) -> None:
    client, pipeline, vid = env
    flag = next(f for f in pipeline.get_checklist_y(vid).flags if f.severity == "critical")
    payload = {
        "submission_completeness": "exception",
        "exception_reason": "area_inaccessible",
        "exception_note": "Roof locked, owner sends photos tomorrow.",
        "overridden_issue_ids": [f"flag-{flag.flag_id}", "followup-photo-xyz"],
    }
    resp = client.post(f"/api/visits/{vid}/submit", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["overridden_flag_ids"] == [flag.flag_id]
    assert body["overridden_other_ids"] == ["followup-photo-xyz"]
    y = ChecklistYView.model_validate(client.get(f"/api/visits/{vid}/checklist-y").json())
    marked = next(f for f in y.flags if f.flag_id == flag.flag_id)
    assert marked.status == "open" and marked.consultant_override is True
    assert marked.override_reason == "area_inaccessible" and "locked" in (marked.override_note or "")
    assert all(not f.consultant_override for f in y.flags if f.flag_id != flag.flag_id)
    events = client.get(f"/api/visits/{vid}/audit-events").json()
    assert any(e["event_type"] == "visit_submitted" for e in events)
    # survives a restart
    reloaded = VisitPipeline(ch_store=pipeline.ch_store, storage_dir=pipeline.storage_dir)
    again = next(f for f in reloaded.get_checklist_y(vid).flags if f.flag_id == flag.flag_id)
    assert again.consultant_override is True


def test_submit_complete_and_validation(env) -> None:
    client, _, vid = env
    ok = client.post(f"/api/visits/{vid}/submit",
                     json={"submission_completeness": "complete", "overridden_issue_ids": []})
    assert ok.status_code == 200 and ok.json()["submission_completeness"] == "complete"
    bad = [
        {"submission_completeness": "exception", "overridden_issue_ids": []},
        {"submission_completeness": "complete", "overridden_issue_ids": ["flag-x"]},
        {"submission_completeness": "maybe", "overridden_issue_ids": []},
        {"submission_completeness": "exception", "exception_reason": "because", "overridden_issue_ids": []},
        {"submission_completeness": "exception", "exception_reason": "other",
         "exception_note": "x" * 3000, "overridden_issue_ids": []},
    ]
    for body in bad:
        assert client.post(f"/api/visits/{vid}/submit", json=body).status_code == 422, body


def test_new_routes_require_bearer_token(env) -> None:
    client, _, vid = env
    anon = Client(client.app)
    assert anon.get(f"/api/visits/{vid}/packet").status_code == 401
    assert anon.get(f"/api/visits/{vid}/followups").status_code == 401
    assert anon.post(f"/api/visits/{vid}/sync", json=app_batch()).status_code == 401
    assert anon.post(f"/api/visits/{vid}/submit", json={}).status_code == 401


def test_defer_recompute_still_runs_photo_analysis(env) -> None:
    _, pipeline, vid = env
    pipeline.ai_call = photo_call([obs("meter_cabinet.fuse_type", "screw_fuse")])
    before_rev = pipeline._visits[vid].visit_revision
    pipeline.store_photo(vid, jpeg(), "m.jpg", hint_part_id="meter_cabinet_open", defer_recompute=True)
    rec = pipeline._visits[vid].fact_store.get_record("electrical.fuse_type")
    assert rec is not None and rec.resolved_value == "screw fuses (Diazed/Neozed)"
    assert pipeline._visits[vid].visit_revision == before_rev  # recompute stayed deferred
    assert pipeline._visits[vid].vision_observations



def test_packet_is_english_and_english_choice_answers_are_ingested():
    from app.forms import load_form
    from app.pipeline import app_contract

    owner = next(s for z in load_form()["zones"] for s in z["slots"] if s["id"] == "customer_owner")
    assert app_contract._choice_for(owner, "yes, I live here") == "ja, ich wohne hier"
    assert app_contract._choice_for(owner, "ja, ich wohne hier") == "ja, ich wohne hier"  # older clients
    assert app_contract._choice_for(owner, "maybe") is None
    for zone in load_form()["zones"]:
        assert zone.get("title_en")
        for slot in zone["slots"]:
            assert slot.get("prompt_en") and slot.get("hint_en")
            if slot.get("choices"):
                assert len(slot["choices_en"]) == len(slot["choices"])


# --- planner photo requests -------------------------------------------------


def _create_request(client: Client, vid: str, slot: str = "hak_photo", note: str = "Cover open") -> Any:
    return client.post(f"/api/visits/{vid}/requests", json={"slot_id": slot, "note": note})


def test_photo_request_roundtrip_and_followup(env) -> None:
    client, _pipeline, vid = env
    r = _create_request(client, vid)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "requested" and body["slot_id"] == "hak_photo"
    rid = body["request_id"]

    listed = client.get(f"/api/visits/{vid}/requests").json()
    assert [x["request_id"] for x in listed] == [rid]

    followups = client.get(f"/api/visits/{vid}/followups").json()
    first = followups[0]
    assert first["id"] == f"request-{rid}"
    assert first["kind"] == "photo" and first["priority"] == 1 and first["slot_id"] == "hak_photo"
    assert first["prompt"] == "Planner needs: House connection box. Cover open"

    sync = client.post(f"/api/visits/{vid}/sync", json=app_batch(client_batch_id="req-batch-1")).json()
    assert any(f["id"] == f"request-{rid}" for f in sync["followups"])

    events = client.get(f"/api/visits/{vid}/audit-events").json()
    assert any(e["event_type"] == "photo_requested" for e in events)


def test_photo_request_closes_when_slot_photo_arrives(env) -> None:
    client, pipeline, vid = env
    rid = _create_request(client, vid).json()["request_id"]
    # a photo for another slot leaves it open
    pipeline.store_photo(vid, jpeg(), "x.jpg", hint_part_id="meter_closeup")
    assert client.get(f"/api/visits/{vid}/requests").json()[0]["status"] == "requested"
    payload, _ = pipeline.store_photo(vid, jpeg(), "h.jpg", hint_part_id="hak_photo")
    req = client.get(f"/api/visits/{vid}/requests").json()[0]
    assert req["status"] == "received" and req["received_photo_id"] == payload.photo_id
    assert req["request_id"] == rid
    assert not any(f["id"] == f"request-{rid}" for f in client.get(f"/api/visits/{vid}/followups").json())
    events = client.get(f"/api/visits/{vid}/audit-events").json()
    assert any(e["event_type"] == "photo_request_received" for e in events)


def test_photo_request_survives_reload_and_dedupes_open_slot(env) -> None:
    client, pipeline, vid = env
    a = _create_request(client, vid).json()
    b = _create_request(client, vid, note="again").json()
    assert a["request_id"] == b["request_id"]
    pipeline2 = VisitPipeline(ch_store=pipeline.ch_store, storage_dir=pipeline.storage_dir)
    assert [r.slot_id for r in pipeline2.list_photo_requests(vid)] == ["hak_photo"]


def test_photo_request_validation_and_auth(env) -> None:
    client, _pipeline, vid = env
    assert _create_request(client, vid, slot="not_a_slot").status_code in {400, 422}
    assert _create_request(client, vid, slot="building_year").status_code in {400, 422}  # not a photo slot
    assert _create_request(client, vid, note="x" * 301).status_code == 422
    assert client.post(f"/api/visits/{vid}/requests", json={}).status_code == 422
    assert _create_request(client, "no-such-visit").status_code == 404
    anon = Client(client.app)
    assert anon.post(f"/api/visits/{vid}/requests", json={"slot_id": "hak_photo"}).status_code == 401
    assert anon.get(f"/api/visits/{vid}/requests").status_code == 401


def test_flag_acknowledged_stays_visible_with_actor_and_note(env) -> None:
    client, pipeline, vid = env
    flags = pipeline.get_checklist_y(vid).flags
    assert flags, "fixture visit has regional prior flags"
    fid = flags[0].flag_id
    r = client.request(
        "PATCH",
        f"/api/visits/{vid}/flags/{fid}",
        json={"status": "acknowledged", "actor": "planner", "resolution_note": "seen, sanierer informed"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "acknowledged" and body["resolved_by"] == "service"
    assert body["resolved_at"] and body["resolution_note"] == "seen, sanierer informed"
    again = [f for f in client.get(f"/api/visits/{vid}/checklist-y").json()["flags"] if f["flag_id"] == fid]
    assert again and again[0]["status"] == "acknowledged"
    events = client.get(f"/api/visits/{vid}/audit-events").json()
    assert any(
        e["event_type"] == "flag_patched" and e["payload"].get("status") == "acknowledged" for e in events
    )


def test_photo_request_accepts_reonic_part_id_and_closes(env) -> None:
    client, pipeline, vid = env
    hak_part = "d9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0"
    body = _create_request(client, vid, slot=hak_part).json()
    assert body["slot_id"] == "hak_photo" and body["part_id"] == hak_part
    pipeline.store_photo(vid, jpeg(), "h.jpg", hint_part_id=hak_part)
    assert client.get(f"/api/visits/{vid}/requests").json()[0]["status"] == "received"


def test_item_patch_note_reaches_audit_trail(env) -> None:
    client, pipeline, vid = env
    y = pipeline.get_checklist_y(vid)
    item = next(
        i for b in y.blocks for s in b.segments for i in s.items
        if i.item_type == "Freetext" and i.visible and i.origin.value == "reonic_template"
    )
    r = client.request(
        "PATCH",
        f"/api/visits/{vid}/items/{item.item_id}",
        json={"value": "Gas-Brennwert", "resolved_by": "user", "note": "Foto zeigt Kessel"},
    )
    assert r.status_code == 200, r.text
    events = client.get(f"/api/visits/{vid}/audit-events").json()
    patched = [e for e in events if e["event_type"] == "item_patched"]
    assert patched and patched[-1]["payload"]["note"] == "Foto zeigt Kessel"
