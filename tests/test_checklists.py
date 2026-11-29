from __future__ import annotations

import io
import json
import math
import os
import struct
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.checklists import autofill as autofill_mod
from app.checklists.registry import ChecklistRegistry
from app.checklists.router import set_registry
from app.main import create_app

AUTH_HEADERS = {"Authorization": "Bearer test-secret-token"}


def _make_wav_bytes(sample_rate: int = 16_000, duration_s: float = 0.24) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        n = int(sample_rate * duration_s)
        samples = [int(10_000 * math.sin(2.0 * math.pi * 440.0 * (i / sample_rate))) for i in range(n)]
        wf.writeframes(struct.pack(f"<{n}h", *samples))
    return buf.getvalue()


@pytest.fixture()
def isolated_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("API_TOKEN", "test-secret-token")
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("MOCK_GRADIUM", "1")
    monkeypatch.setattr(autofill_mod, "MOCK_GEMINI", True)

    reonic_src = Path("data/reonic/checklist/examples/checklist.example.en.json")
    reonic_dir = tmp_path / "reonic"
    if reonic_src.exists():
        reonic_dir.mkdir(parents=True, exist_ok=True)
        (reonic_dir / reonic_src.name).write_text(reonic_src.read_text(encoding="utf-8"), encoding="utf-8")

    reg = ChecklistRegistry(
        reonic_dir=reonic_dir,
        custom_templates_dir=tmp_path / "custom_templates",
        visits_dir=tmp_path / "visits",
    )
    set_registry(reg)
    client = TestClient(create_app())
    yield client, reg
    set_registry(None)


def test_health_and_auth_guards(isolated_client, monkeypatch: pytest.MonkeyPatch):
    client, _ = isolated_client
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["ok"] is True

    assert client.get("/api/checklists/templates").status_code == 401
    assert client.get("/api/checklists/templates", headers={"Authorization": "Bearer wrong"}).status_code == 401

    monkeypatch.delenv("API_TOKEN", raising=False)
    assert client.get("/api/checklists/templates", headers=AUTH_HEADERS).status_code == 401  # #52: unset API_TOKEN fails closed with 401


def test_reonic_example_template_loaded_and_filterable(isolated_client):
    client, _ = isolated_client
    reonic_src = Path("data/reonic/checklist/examples/checklist.example.en.json")
    if not reonic_src.exists():
        pytest.skip("Gitignored data/reonic/checklist/examples/checklist.example.en.json not present.")

    resp = client.get("/api/checklists/templates", headers=AUTH_HEADERS)
    assert resp.status_code == 200
    by_id = {t["id"]: t for t in resp.json()}
    assert "reonic_h360_offer_en" in by_id
    summary = by_id["reonic_h360_offer_en"]
    assert summary["block_count"] == 4
    assert summary["segment_count"] == 9
    assert summary["item_count"] == 76
    assert summary["photo_slot_count"] == 18
    assert summary["signature_count"] == 7

    # Default alias resolves to Reonic template and supports per-block filtering for the app.
    pv_only = client.get("/api/checklists/templates/default?blocks=PV", headers=AUTH_HEADERS)
    assert pv_only.status_code == 200
    body = pv_only.json()
    assert body["id"] == "reonic_h360_offer_en"
    assert [b["name"] for b in body["blocks"]] == ["PV"]


def test_modular_extension_block_and_item_autofill(isolated_client):
    client, _ = isolated_client

    # Extend modular_starter with a brand new Wallbox block + custom Radio item.
    add_block = client.post(
        "/api/checklists/templates/modular_starter/blocks",
        headers=AUTH_HEADERS,
        json={
            "name": "Wallbox",
            "backgroundColor": "#7c3aed",
            "segments": [
                {
                    "name": "Wallbox: Basics",
                    "items": [],
                }
            ],
        },
    )
    assert add_block.status_code == 201
    blocks = add_block.json()["blocks"]
    wallbox_idx = len(blocks) - 1
    assert blocks[wallbox_idx]["name"] == "Wallbox"

    add_item = client.post(
        f"/api/checklists/templates/modular_starter/blocks/{wallbox_idx}/segments/0/items",
        headers=AUTH_HEADERS,
        json={
            "id": "11111111-2222-4333-8444-555555555555",
            "type": "Radio",
            "title": "Desired charging power",
            "required": True,
            "parts": [
                {"id": "11111111-2222-4333-8444-555555555501", "text": "11 kW"},
                {"id": "11111111-2222-4333-8444-555555555502", "text": "22 kW"},
            ],
        },
    )
    assert add_item.status_code == 201

    visit = client.post(
        "/api/checklists/visits",
        headers=AUTH_HEADERS,
        json={"visit_id": "wallbox-test", "template_id": "modular_starter"},
    )
    assert visit.status_code == 201
    assert "11111111-2222-4333-8444-555555555555" in visit.json()["items"]

    # Newly added item is auto-filled directly from transcript with verbatim quote grounding.
    filled = client.post(
        "/api/checklists/visits/wallbox-test/autofill-transcript",
        headers=AUTH_HEADERS,
        json={"transcript_text": "Wir brauchen in der Garage eine Wallbox mit 11 kW Ladeleistung."},
    )
    assert filled.status_code == 200
    data = filled.json()
    item = data["visit"]["items"]["11111111-2222-4333-8444-555555555555"]
    assert item["status"] == "filled"
    assert item["selected_part_id"] == "11111111-2222-4333-8444-555555555501"
    assert item["value"] == "11 kW"
    assert item["evidence"][0]["fact_id"].startswith("t0-")
    assert "11 kW" in item["evidence"][0]["quote"]


def test_transcript_autofill_full_reonic_and_dedup_and_signature_lock(isolated_client):
    client, _ = isolated_client
    reonic_src = Path("data/reonic/checklist/examples/checklist.example.en.json")
    template_id = "reonic_h360_offer_en" if reonic_src.exists() else "modular_starter"

    created = client.post(
        "/api/checklists/visits",
        headers=AUTH_HEADERS,
        json={"visit_id": "lindenweg-7", "template_id": template_id},
    )
    assert created.status_code == 201

    segments = [
        {"segment": 0, "speaker": "homeowner", "start_s": 1.0, "text": "Wir hätten gerne 10 bis 15 kWp auf dem Dach, Umsetzung am liebsten in 2 bis 3 Monaten vor dem Sommer."},
        {"segment": 1, "speaker": "homeowner", "start_s": 5.0, "text": "Nein, kein Denkmalschutz, das Haus ist unser Alleineigentum und wir wohnen selbst drin."},
        {"segment": 2, "speaker": "homeowner", "start_s": 9.0, "text": "Warmwasser läuft über einen kleinen Durchlauferhitzer. Abstand zum Nachbarhaus sind unter 5 Meter."},
        {"segment": 3, "speaker": "consultant", "start_s": 14.0, "text": "Für Paragraph 14a EnWG nehmen wir Modul 1 mit EEBUS Steuerung. Zählerschrank hat alte Schraubsicherungen."},
    ]
    resp = client.post(
        "/api/checklists/visits/lindenweg-7/autofill-transcript",
        headers=AUTH_HEADERS,
        json={"segments": segments},
    )
    assert resp.status_code == 200
    body = resp.json()
    items = body["visit"]["items"]

    # System size, timeline, listed building, hot water, neighbour distance filled with evidence.
    assert items["6c27d96c-a094-4a04-a792-66b929c22029"]["value"] == "10-15 kWp"
    assert items["9e6950c6-70b7-4121-acb7-f4a348826585"]["value"] == "In 2-3 months"
    assert items["e38f2040-5ad2-462f-8bc6-6a44b1dc9762"]["value"] == "No"
    assert items["b4da743f-5a00-4b3f-b8d5-2a2760ad8a3a"]["value"] == ["Instantaneous water heater"]
    assert items["a2aa5384-bca5-49f5-8528-3055955fa440"]["value"] == "< 5 m"

    # Signature MUST stay needs_human and never be auto-filled.
    assert items["e0d8bd3b-0d3e-4a17-b804-9d4e11145ecd"]["status"] == "needs_human"
    assert items["e0d8bd3b-0d3e-4a17-b804-9d4e11145ecd"]["value"] is None

    if template_id == "reonic_h360_offer_en":
        # Shared Block 2 (PV) & Block 3 (HP) §14a EnWG fields BOTH filled from the same statement.
        assert items["5b22bc4f-0c46-4db2-acca-80a4c1ad48a5"]["value"] == "Module 1"
        assert items["493519fa-c6eb-463f-bc3b-1585317f8716"]["value"] == "Module 1"
        assert items["f44ea8c2-194d-4f0a-acb8-e9c93513b6d4"]["value"] == "EEBUS (digital)"
        assert items["562091a5-de37-4c4a-93a9-500f85b53a52"]["value"] == "EEBUS (digital)"
        assert items["9e18fc3f-02f8-4064-bc94-9179ee9393de"]["value"] == "Yes"

    # Strict zero-leakage Reonic UUID export check.
    export = client.get("/api/checklists/visits/lindenweg-7/export/reonic", headers=AUTH_HEADERS)
    assert export.status_code == 200
    exp_body = export.json()
    assert exp_body["checklistType"] == "h360Offer"
    assert exp_body["answers"]["6c27d96c-a094-4a04-a792-66b929c22029"]["selectedPartId"] == (
        "9004bed8-4ef4-4be8-923c-41f18601075c"
    )
    assert exp_body["answers"]["e0d8bd3b-0d3e-4a17-b804-9d4e11145ecd"]["signed"] is False


def test_grounding_gate_rejects_hallucinations_and_respects_user_lock_and_conflicts(
    isolated_client, monkeypatch: pytest.MonkeyPatch
):
    client, _ = isolated_client
    client.post(
        "/api/checklists/visits",
        headers=AUTH_HEADERS,
        json={"visit_id": "grounding-test", "template_id": "modular_starter"},
    )

    # Lock timeline via manual user edit first.
    patch_resp = client.patch(
        "/api/checklists/visits/grounding-test/items/9e6950c6-70b7-4121-acb7-f4a348826585",
        headers=AUTH_HEADERS,
        json={"selected_part_id": "01f71abe-0b92-4e40-ba72-73718b31accf", "actor": "planner"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["items"]["9e6950c6-70b7-4121-acb7-f4a348826585"]["locked_by_user"] is True

    # Simulate live Gemini returning a mix of valid, hallucinated quote, invalid part_id, and signature attempt.
    monkeypatch.setattr(autofill_mod, "_use_live_gemini", lambda: True)

    def fake_gemini(model, prompt, images=(), schema=None):
        return {
            "answers": [
                # Valid grounded answer
                {
                    "item_id": "e38f2040-5ad2-462f-8bc6-6a44b1dc9762",
                    "segment": 0,
                    "verbatim_quote": "Kein Denkmalschutz am Gebäude",
                    "reasoning": "Homeowner says no heritage protection",
                    "selected_part_id": "5f14b66f-ab89-4d37-acaa-bddc0666d4fd",
                    "confidence": 0.95,
                },
                # Hallucinated quote (not in segment 0) -> MUST BE REJECTED
                {
                    "item_id": "6c27d96c-a094-4a04-a792-66b929c22029",
                    "segment": 0,
                    "verbatim_quote": "Wir wollen definitiv 15 kWp installieren",
                    "reasoning": "Invented",
                    "selected_part_id": "9004bed8-4ef4-4be8-923c-41f18601075c",
                    "confidence": 0.9,
                },
                # Invalid part UUID -> MUST BE REJECTED
                {
                    "item_id": "a2aa5384-bca5-49f5-8528-3055955fa440",
                    "segment": 0,
                    "verbatim_quote": "Kein Denkmalschutz am Gebäude",
                    "reasoning": "Bad UUID",
                    "selected_part_id": "00000000-0000-0000-0000-000000000000",
                    "confidence": 0.9,
                },
                # Signature target -> MUST BE REJECTED
                {
                    "item_id": "e0d8bd3b-0d3e-4a17-b804-9d4e11145ecd",
                    "segment": 0,
                    "verbatim_quote": "Kein Denkmalschutz am Gebäude",
                    "reasoning": "Attempt to sign",
                    "text_value": "AI Signed",
                    "confidence": 0.9,
                },
            ]
        }

    monkeypatch.setattr(autofill_mod, "generate_json", fake_gemini)

    res = client.post(
        "/api/checklists/visits/grounding-test/autofill-transcript",
        headers=AUTH_HEADERS,
        json={"transcript_text": "Kein Denkmalschutz am Gebäude."},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["updated_item_ids"] == ["e38f2040-5ad2-462f-8bc6-6a44b1dc9762"]
    assert body["rejected_ungrounded_count"] == 3
    assert "9e6950c6-70b7-4121-acb7-f4a348826585" in body["skipped_locked_item_ids"]
    # Locked item kept original value.
    assert body["visit"]["items"]["9e6950c6-70b7-4121-acb7-f4a348826585"]["value"] == "As soon as possible"
    # Hallucinated item stayed missing.
    assert body["visit"]["items"]["6c27d96c-a094-4a04-a792-66b929c22029"]["status"] == "missing"

    # Now trigger a conflict on the listed-building field with a contradictory statement.
    def fake_gemini_conflict(model, prompt, images=(), schema=None):
        return {
            "answers": [
                {
                    "item_id": "e38f2040-5ad2-462f-8bc6-6a44b1dc9762",
                    "segment": 1,
                    "verbatim_quote": "Eigentlich steht die Fassade doch unter Denkmalschutz",
                    "reasoning": "Contradicts earlier statement",
                    "selected_part_id": "b6059c47-9dd4-471a-9147-57167d690e28",
                    "confidence": 0.91,
                }
            ]
        }

    monkeypatch.setattr(autofill_mod, "generate_json", fake_gemini_conflict)
    res2 = client.post(
        "/api/checklists/visits/grounding-test/autofill-transcript",
        headers=AUTH_HEADERS,
        json={"transcript_text": "Eigentlich steht die Fassade doch unter Denkmalschutz."},
    )
    assert res2.status_code == 200
    b2 = res2.json()
    assert b2["conflict_item_ids"] == ["e38f2040-5ad2-462f-8bc6-6a44b1dc9762"]
    assert b2["visit"]["items"]["e38f2040-5ad2-462f-8bc6-6a44b1dc9762"]["status"] == "conflict"
    assert len(b2["visit"]["flags"]) == 1
    assert b2["visit"]["flags"][0]["kind"] == "conflict"


def test_voice_note_to_checklist_end_to_end(isolated_client):
    client, _ = isolated_client
    client.post(
        "/api/checklists/visits",
        headers=AUTH_HEADERS,
        json={"visit_id": "voice-e2e", "template_id": "modular_starter"},
    )
    wav = _make_wav_bytes()
    resp = client.post(
        "/api/checklists/visits/voice-e2e/voice-note",
        headers=AUTH_HEADERS,
        files={"audio": ("uwe_note.wav", wav, "audio/wav")},
        data={"language": "de", "speaker": "consultant"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["voice_engine"] == "mock"
    assert "Durchlauferhitzer" in body["transcript_text"]
    # Mock transcript mentions Durchlauferhitzer -> hot water checkbox auto-filled!
    hw = body["autofill"]["visit"]["items"]["b4da743f-5a00-4b3f-b8d5-2a2760ad8a3a"]
    assert hw["status"] == "filled"
    assert hw["value"] == ["Instantaneous water heater"]
    assert body["copilot_reply"]
    # Confirm persistence on disk via GET.
    persisted = client.get("/api/checklists/visits/voice-e2e", headers=AUTH_HEADERS)
    assert persisted.status_code == 200
    assert json.loads(json.dumps(persisted.json()))["items"]["b4da743f-5a00-4b3f-b8d5-2a2760ad8a3a"]["status"] == "filled"


def test_live_voice_websocket_hooks_into_checklist(isolated_client):
    client, _ = isolated_client
    client.post(
        "/api/checklists/visits",
        headers=AUTH_HEADERS,
        json={"visit_id": "live-ws-e2e", "template_id": "modular_starter"},
    )
    wav = _make_wav_bytes()

    with client.websocket_connect("/api/voice/live", headers=AUTH_HEADERS) as ws:
        ws.send_json(
            {
                "type": "start",
                "language": "de",
                "sample_rate": 16_000,
                "visit_id": "live-ws-e2e",
                "speaker": "consultant",
                "speak_replies": True,
            }
        )
        ready = ws.receive_json()
        assert ready["type"] == "ready"
        assert ready["visit_id"] == "live-ws-e2e"

        ws.send_bytes(wav)
        ws.send_json({"type": "commit"})

        transcript = ws.receive_json()
        assert transcript["type"] == "transcript"
        assert "Durchlauferhitzer" in transcript["text"]

        update = ws.receive_json()
        assert update["type"] == "checklist_update"
        assert update["visit_id"] == "live-ws-e2e"
        assert "b4da743f-5a00-4b3f-b8d5-2a2760ad8a3a" in update["updated_item_ids"]
        assert update["summary"]["filled_items"] >= 1

        reply_text = ws.receive_json()
        assert reply_text["type"] == "reply_text"
        assert reply_text["text"]

        reply_audio = ws.receive_json()
        assert reply_audio["type"] == "reply_audio"
        assert reply_audio["format"] == "wav"

        ws.send_json({"type": "stop"})
        assert ws.receive_json()["type"] == "end_of_stream"

    persisted = client.get("/api/checklists/visits/live-ws-e2e", headers=AUTH_HEADERS)
    assert persisted.status_code == 200
    assert persisted.json()["items"]["b4da743f-5a00-4b3f-b8d5-2a2760ad8a3a"]["status"] == "filled"


def test_clearing_item_unlocks_and_local_segment_index_grounding(
    isolated_client, monkeypatch: pytest.MonkeyPatch
):
    client, _ = isolated_client
    client.post(
        "/api/checklists/visits",
        headers=AUTH_HEADERS,
        json={"visit_id": "unlock-seg-test", "template_id": "modular_starter"},
    )
    # Seed 2 earlier segments so the next turn has global segment index 2.
    client.post(
        "/api/checklists/visits/unlock-seg-test/autofill-transcript",
        headers=AUTH_HEADERS,
        json={"transcript_text": "Hallo zusammen. Wir schauen uns das Dach an."},
    )

    # Manually set then clear checkbox -> clearing must unlock so AI can fill it again.
    hot_water_id = "b4da743f-5a00-4b3f-b8d5-2a2760ad8a3a"
    part_tank = "9bf40ee2-5231-49c2-af35-8b44eccbd5eb"
    r_set = client.patch(
        f"/api/checklists/visits/unlock-seg-test/items/{hot_water_id}",
        headers=AUTH_HEADERS,
        json={"selected_part_ids": [part_tank]},
    )
    assert r_set.status_code == 200
    assert r_set.json()["items"][hot_water_id]["locked_by_user"] is True

    r_clear = client.patch(
        f"/api/checklists/visits/unlock-seg-test/items/{hot_water_id}",
        headers=AUTH_HEADERS,
        json={"selected_part_ids": []},
    )
    assert r_clear.status_code == 200
    assert r_clear.json()["items"][hot_water_id]["status"] == "missing"
    assert r_clear.json()["items"][hot_water_id]["locked_by_user"] is False

    # Simulate Gemini returning local index 0 instead of global segment index 2,
    # with an exact verbatim quote from the new turn -> must ground cleanly.
    monkeypatch.setattr(autofill_mod, "_use_live_gemini", lambda: True)

    def fake_gemini(model, prompt, images=(), schema=None):
        return {
            "answers": [
                {
                    "item_id": hot_water_id,
                    "segment": 0,
                    "verbatim_quote": "I have a hot water storage tank",
                    "reasoning": "Speaker explicitly mentions hot water storage tank",
                    "selected_part_ids": [part_tank],
                    "confidence": 0.94,
                }
            ]
        }

    monkeypatch.setattr(autofill_mod, "generate_json", fake_gemini)
    r_fill = client.post(
        "/api/checklists/visits/unlock-seg-test/autofill-transcript",
        headers=AUTH_HEADERS,
        json={"transcript_text": "I have a hot water storage tank in the basement."},
    )
    assert r_fill.status_code == 200
    body = r_fill.json()
    assert hot_water_id in body["updated_item_ids"]
    assert body["visit"]["items"][hot_water_id]["status"] == "filled"
    assert body["visit"]["items"][hot_water_id]["evidence"][-1]["segment"] == 2


def test_offline_autofill_latest_correction_wins_and_private_file_mode(isolated_client):
    client, reg = isolated_client
    client.post(
        "/api/checklists/visits",
        headers=AUTH_HEADERS,
        json={"visit_id": "correction-test", "template_id": "modular_starter"},
    )
    resp = client.post(
        "/api/checklists/visits/correction-test/autofill-transcript",
        headers=AUTH_HEADERS,
        json={
            "segments": [
                {"segment": 0, "speaker": "homeowner", "text": "Erst dachte ich an 4 kWp auf dem Dach."},
                {"segment": 1, "speaker": "homeowner", "text": "Nein, lieber doch 12 kWp für das ganze Dach."},
            ]
        },
    )
    assert resp.status_code == 200
    kwp_item = resp.json()["visit"]["items"]["6c27d96c-a094-4a04-a792-66b929c22029"]
    assert kwp_item["value"] == "10-15 kWp"
    assert kwp_item["evidence"][0]["segment"] == 1

    visit_file = reg.visits_dir / "correction-test.json"
    if os.name == "posix":
        assert (visit_file.stat().st_mode & 0o777) == 0o600
