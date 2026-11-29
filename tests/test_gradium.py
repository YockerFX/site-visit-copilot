from __future__ import annotations

import asyncio
import base64
import io
import math
import struct
import wave

import gradium.speech as gradium_speech
import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.clients import gradium as gradium_client
from app.voice import app as voice_app


def _make_wav_bytes(
    *,
    sample_rate: int = 16_000,
    channels: int = 1,
    duration_s: float = 0.4,
    freq_hz: float = 440.0,
    lead_silence_s: float = 0.0,
    trail_silence_s: float = 0.0,
) -> bytes:
    """Generate an in-memory PCM16 WAV clip using Python stdlib `wave`."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        samples: list[int] = []
        samples.extend([0] * int(sample_rate * lead_silence_s) * channels)
        total = int(sample_rate * duration_s)
        for i in range(total):
            val = int(12_000 * math.sin(2.0 * math.pi * freq_hz * (i / sample_rate)))
            for _ in range(channels):
                samples.append(val)
        samples.extend([0] * int(sample_rate * trail_silence_s) * channels)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return buf.getvalue()


def test_preprocess_resamples_stereo_and_trims_silence():
    wav = _make_wav_bytes(
        sample_rate=16_000,
        channels=2,
        duration_s=0.32,
        lead_silence_s=0.40,
        trail_silence_s=0.40,
    )
    prepared = asyncio.run(gradium_client.preprocess_audio(wav, trim_silence=True))
    assert prepared.input_rate == 16_000
    assert prepared.input_channels == 2
    assert prepared.output_rate == 24_000
    assert prepared.frame_samples == 1_920
    assert prepared.trimmed_frames > 0
    assert prepared.pcm_24k.dtype == np.dtype("<i2")
    assert prepared.pcm_24k.size == prepared.frame_count * 1_920
    assert prepared.peak > 0.3


def test_preprocess_rejects_corrupt_wav():
    with pytest.raises(ValueError, match="Invalid WAV"):
        gradium_client.preprocess_audio_sync(b"RIFF\x00\x00\x00\x00WAVEbad")


def test_wrap_pcm_produces_valid_wav():
    pcm = struct.pack("<480h", *([1000] * 480))
    wav_bytes = gradium_client.wrap_pcm_to_wav(pcm, sample_rate=48_000)
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 48_000
        assert wf.getnframes() == 480


def test_gradium_base_url_allowlist():
    assert gradium_client.gradium_base_url("eu") == "https://eu.api.gradium.ai/api/"
    assert gradium_client.gradium_base_url("us") == "https://us.api.gradium.ai/api/"
    assert gradium_client.gradium_base_url("default") == "https://api.gradium.ai/api/"
    with pytest.raises(ValueError, match="Unsupported GRADIUM_REGION"):
        gradium_client.gradium_base_url("evil.example")


def test_semantic_vad_tracker_requires_consecutive_steps():
    vad = gradium_client.SemanticVadTracker(threshold=0.5, required_steps=3)
    assert not vad.observe([{"horizon_s": 0.5, "inactivity_prob": 0.7}])
    assert not vad.observe([{"horizon_s": 0.5, "inactivity_prob": 0.8}])
    assert not vad.observe([{"horizon_s": 0.5, "inactivity_prob": 0.2}])
    assert not vad.observe([{"horizon_s": 0.5, "inactivity_prob": 0.9}])
    assert not vad.observe([{"horizon_s": 0.5, "inactivity_prob": 0.9}])
    assert vad.observe([{"horizon_s": 0.5, "inactivity_prob": 0.9}])


def test_copilot_reply_handles_hazards_and_missing_slots():
    r1 = gradium_client.build_copilot_reply("Das Dach sieht nach Faserzement aus", ["Hausanschlusskasten"])
    assert "Asbest" in r1
    assert "Hausanschlusskasten" in r1

    r2 = gradium_client.build_copilot_reply("Im Keller sind alte Schraubsicherungen", [])
    assert "Zählerschrank" in r2
    assert "komplett" in r2


class _FakeSDKClient:
    """Stub for gradium.client.GradiumClient verifying exact SDK arguments."""

    def __init__(self, *, base_url: str, api_key: str) -> None:
        self.base_url = base_url
        self.api_key = api_key
        self.stt_calls: list[tuple[dict, np.ndarray, int | None]] = []
        self.tts_calls: list[tuple[dict, str]] = []

    async def stt(self, setup: dict, audio: np.ndarray, sample_rate: int | None = None):
        self.stt_calls.append((setup, audio, sample_rate))
        return gradium_speech.STTResult(
            text="Hausanschlusskasten im Keller",
            text_with_timestamps=[
                gradium_speech.TextWithTimestamps(
                    text="Hausanschlusskasten im Keller",
                    start_s=0.24,
                    stop_s=1.60,
                )
            ],
            request_id="req-123",
        )

    async def tts(self, setup: dict, text: str):
        self.tts_calls.append((setup, text))
        wav = gradium_client.wrap_pcm_to_wav(struct.pack("<240h", *([500] * 240)), sample_rate=48_000)
        return gradium_speech.TTSResult(
            raw_data=wav,
            sample_rate=48_000,
            output_format="wav",
            request_id="tts-1",
            text_with_timestamps=[],
        )


def test_transcribe_audio_uses_official_gradium_sdk(monkeypatch):
    monkeypatch.setenv("MOCK_GRADIUM", "0")
    monkeypatch.setenv("GRADIUM_API_KEY", "test-gradium-key")
    monkeypatch.setenv("GRADIUM_REGION", "eu")

    created: list[_FakeSDKClient] = []

    def fake_sdk(*, base_url: str, api_key: str):
        inst = _FakeSDKClient(base_url=base_url, api_key=api_key)
        created.append(inst)
        return inst

    monkeypatch.setattr(gradium_client.gradium.client, "GradiumClient", fake_sdk)

    wav = _make_wav_bytes(sample_rate=16_000, duration_s=0.16)
    result = asyncio.run(gradium_client.transcribe_audio(wav, language="de"))

    assert len(created) == 1
    assert created[0].base_url == "https://eu.api.gradium.ai/api/"
    assert created[0].api_key == "test-gradium-key"
    setup, pcm, sr = created[0].stt_calls[0]
    assert setup["input_format"] == "pcm"
    assert setup["json_config"]["language"] == "de"
    assert "Hausanschlusskasten" in setup["json_config"]["keywords"]["words"]
    assert sr == 24_000
    assert pcm.dtype == np.dtype("<i2")

    assert result.text == "Hausanschlusskasten im Keller"
    assert result.segments[0].stop_s == 1.60
    assert result.request_id == "req-123"
    assert result.engine == "gradium-sdk"


def test_synthesize_speech_uses_official_gradium_sdk(monkeypatch):
    monkeypatch.setenv("MOCK_GRADIUM", "0")
    monkeypatch.setenv("GRADIUM_API_KEY", "test-gradium-key")

    created: list[_FakeSDKClient] = []

    def fake_sdk(*, base_url: str, api_key: str):
        inst = _FakeSDKClient(base_url=base_url, api_key=api_key)
        created.append(inst)
        return inst

    monkeypatch.setattr(gradium_client.gradium.client, "GradiumClient", fake_sdk)

    out = asyncio.run(gradium_client.synthesize_speech("Foto vom Hausanschlusskasten fehlt noch."))
    setup, spoken_text = created[0].tts_calls[0]
    assert setup["output_format"] == "wav"
    assert setup["json_config"] == {"rewrite_rules": "de"}
    assert spoken_text == "Foto vom Hausanschlusskasten fehlt noch."
    assert out.wav_bytes[:4] == b"RIFF"
    assert out.engine == "gradium-sdk"


def test_api_endpoints_auth_transcribe_and_speak(monkeypatch):
    client = TestClient(voice_app)
    wav = _make_wav_bytes(sample_rate=16_000, duration_s=0.24)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"ok": True, "voice_engine": "gradium-sdk"}

    monkeypatch.delenv("API_TOKEN", raising=False)
    assert client.post("/api/voice/speak", json={"text": "Hallo Uwe"}).status_code == 503

    monkeypatch.setenv("API_TOKEN", "demo-secret-token")
    monkeypatch.setenv("MOCK_GRADIUM", "1")
    headers = {"Authorization": "Bearer demo-secret-token"}

    assert client.post("/api/voice/speak", json={"text": "Hallo"}).status_code == 401
    assert (
        client.post(
            "/api/voice/speak",
            json={"text": "Hallo"},
            headers={"Authorization": "Bearer wrong"},
        ).status_code
        == 401
    )

    resp = client.post(
        "/api/voice/transcribe",
        headers=headers,
        files={"audio": ("note.wav", wav, "audio/wav")},
        data={"language": "de"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["engine"] == "mock"
    assert "Hausanschlusskasten" in body["text"]
    assert body["frame_count"] >= 1
    assert body["process_ms"] >= 0
    assert len(body["segments"]) == 2
    # Directly compatible with Sammy's `extract_transcript(resp)` on ai-layer/pipeline
    for idx, seg in enumerate(body["segments"]):
        assert seg["segment"] == idx
        assert seg["speaker"] == "consultant"
        assert isinstance(seg["text"], str) and seg["text"]

    bad_ext = client.post(
        "/api/voice/transcribe",
        headers=headers,
        files={"audio": ("evil.sh", b"echo hi", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    speak_resp = client.post(
        "/api/voice/speak",
        headers=headers,
        json={"text": "Verstanden. Foto vom Hausanschlusskasten fehlt noch."},
    )
    assert speak_resp.status_code == 200
    assert speak_resp.headers["content-type"] == "audio/wav"
    assert speak_resp.content[:4] == b"RIFF"


def test_websocket_live_copilot_auth_and_roundtrip(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "demo-secret-token")
    monkeypatch.setenv("MOCK_GRADIUM", "1")
    client = TestClient(voice_app)

    with (
        pytest.raises(WebSocketDisconnect) as exc_info,
        client.websocket_connect("/api/voice/live"),
    ):
        pass
    assert exc_info.value.code == 4401

    wav = _make_wav_bytes(sample_rate=16_000, duration_s=0.24)
    with client.websocket_connect(
        "/api/voice/live",
        headers={"Authorization": "Bearer demo-secret-token"},
    ) as ws:
        ws.send_json(
            {
                "type": "start",
                "language": "de",
                "sample_rate": 16_000,
                "missing_slots": ["Hausanschlusskasten"],
                "speak_replies": True,
            }
        )
        ready = ws.receive_json()
        assert ready["type"] == "ready"
        assert ready["engine"] == "mock"

        ws.send_bytes(wav)
        ws.send_json({"type": "commit"})

        transcript = ws.receive_json()
        assert transcript["type"] == "transcript"
        assert "Wärmepumpe" in transcript["text"]
        assert transcript["process_ms"] >= 0

        reply_text = ws.receive_json()
        assert reply_text["type"] == "reply_text"
        assert "Hausanschlusskasten" in reply_text["text"]

        reply_audio = ws.receive_json()
        assert reply_audio["type"] == "reply_audio"
        assert reply_audio["format"] == "wav"
        decoded_wav = base64.b64decode(reply_audio["audio"])
        assert decoded_wav[:4] == b"RIFF"

        ws.send_json({"type": "stop"})
        eos = ws.receive_json()
        assert eos["type"] == "end_of_stream"


def test_streaming_pcm_chunk_unpadded_and_pad_frame():
    # 1024 samples at 24 kHz must NOT be zero-padded to 1920 mid-stream.
    pcm = struct.pack("<1024h", *([2000] * 1024))
    chunk = gradium_client.preprocess_pcm_chunk_sync(pcm, sample_rate=24_000)
    assert chunk.size == 1024
    assert chunk.dtype == np.dtype("<i2")

    padded = gradium_client.pad_pcm_frame(chunk)
    assert padded.size == gradium_client.FRAME_SAMPLES
    assert int(padded[1023]) > 0
    assert int(padded[1024]) == 0


def test_make_gradium_client_caches_per_region_and_key(monkeypatch):
    monkeypatch.setenv("GRADIUM_API_KEY", "cache-key-1")
    monkeypatch.setenv("GRADIUM_REGION", "eu")
    created: list[_FakeSDKClient] = []

    class _TrackedClient(_FakeSDKClient):
        def __init__(self, *, base_url: str, api_key: str) -> None:
            super().__init__(base_url=base_url, api_key=api_key)
            created.append(self)

    monkeypatch.setattr(gradium_client.gradium.client, "GradiumClient", _TrackedClient)

    c1 = gradium_client.make_gradium_client()
    c2 = gradium_client.make_gradium_client()
    assert c1 is c2
    assert len(created) == 1

    c3 = gradium_client.make_gradium_client(region="us")
    assert c3 is not c1
    assert len(created) == 2


def test_websocket_live_validation_speaker_and_tts_resilience(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "demo-secret-token")
    monkeypatch.setenv("MOCK_GRADIUM", "1")
    client = TestClient(voice_app)
    headers = {"Authorization": "Bearer demo-secret-token"}

    # Invalid sample_rate rejected cleanly with 4400.
    with client.websocket_connect("/api/voice/live", headers=headers) as ws:
        ws.send_json({"type": "start", "sample_rate": "not-an-int"})
        err = ws.receive_json()
        assert err["type"] == "error"
        with pytest.raises(WebSocketDisconnect) as exc_info:
            ws.receive_json()
        assert exc_info.value.code == 4400

    # Invalid speaker rejected cleanly with 4400.
    with client.websocket_connect("/api/voice/live", headers=headers) as ws:
        ws.send_json({"type": "start", "speaker": "attacker"})
        err = ws.receive_json()
        assert err["type"] == "error"
        with pytest.raises(WebSocketDisconnect) as exc_info:
            ws.receive_json()
        assert exc_info.value.code == 4400

    # Malformed frames + transient TTS error must not crash the session, and speaker propagates.
    async def broken_tts(*args, **kwargs):
        raise RuntimeError("upstream tts timeout")

    from app import voice as voice_mod

    monkeypatch.setattr(voice_mod, "synthesize_speech", broken_tts)
    wav = _make_wav_bytes(sample_rate=16_000, duration_s=0.16)

    with client.websocket_connect("/api/voice/live", headers=headers) as ws:
        ws.send_json(
            {
                "type": "start",
                "language": "de",
                "sample_rate": 16_000,
                "speaker": "homeowner",
                "speak_replies": True,
            }
        )
        assert ws.receive_json()["type"] == "ready"

        ws.send_text("{bad json")
        assert ws.receive_json()["type"] == "error"

        ws.send_json({"type": "audio", "audio": "%%%not-base64%%%"})
        assert ws.receive_json()["type"] == "error"

        ws.send_bytes(wav)
        ws.send_json({"type": "commit"})

        transcript = ws.receive_json()
        assert transcript["type"] == "transcript"
        assert all(seg["speaker"] == "homeowner" for seg in transcript["segments"])

        reply_text = ws.receive_json()
        assert reply_text["type"] == "reply_text"

        tts_err = ws.receive_json()
        assert tts_err["type"] == "tts_error"

        ws.send_json({"type": "stop"})
        assert ws.receive_json()["type"] == "end_of_stream"


def test_gradium_voice_and_live_ws_wire_into_ai_layer_pipeline(monkeypatch, tmp_path):
    from app.adapters.clickhouse_store import ClickHouseStore
    from app.main import create_app
    from app.pipeline.orchestrator import VisitPipeline

    monkeypatch.setenv("API_TOKEN", "demo-secret-token")
    monkeypatch.setenv("MOCK_GRADIUM", "1")
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("FACT_SOURCE", "native")

    pipeline = VisitPipeline(
        storage_dir=tmp_path / "visits",
        ch_store=ClickHouseStore(force_mode="fallback_json"),
    )
    app = create_app(pipeline=pipeline)
    client = TestClient(app)
    headers = {"Authorization": "Bearer demo-secret-token"}

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["ai_layer"] is True
    assert health.json()["voice_engine"] == "gradium-sdk"

    created = client.post(
        "/api/visits",
        headers=headers,
        json={
            "postal_code": "10115",
            "construction_year": 1968,
            "project_scope": ["pv", "heat_pump"],
            "visit_label": "Lindenweg 7",
        },
    )
    assert created.status_code == 201
    visit_id = created.json()["visit_id"]

    wav = _make_wav_bytes(sample_rate=16_000, duration_s=0.2)
    # 1. REST voice note into AI Layer VisitPipeline
    assert client.post(
        f"/api/visits/{visit_id}/voice-note",
        files={"audio": ("n.wav", wav, "audio/wav")},
    ).status_code == 401
    vn = client.post(
        f"/api/visits/{visit_id}/voice-note",
        headers=headers,
        files={"audio": ("n.wav", wav, "audio/wav")},
        data={"language": "de", "speaker": "consultant"},
    )
    assert vn.status_code == 200
    vn_body = vn.json()
    assert vn_body["visit_id"] == visit_id
    assert vn_body["voice_engine"] == "mock"
    assert len(vn_body["accepted_event_ids"]) == 1
    assert vn_body["copilot_reply"]

    # 2. Live WebSocket into AI Layer VisitPipeline
    with client.websocket_connect("/api/voice/live", headers=headers) as ws:
        ws.send_json(
            {
                "type": "start",
                "language": "de",
                "sample_rate": 16_000,
                "visit_id": visit_id,
                "speak_replies": False,
            }
        )
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(wav)
        ws.send_json({"type": "commit"})
        assert ws.receive_json()["type"] == "transcript"
        pipe_evt = ws.receive_json()
        assert pipe_evt["type"] == "pipeline_update"
        assert pipe_evt["visit_id"] == visit_id
        assert len(pipe_evt["accepted_event_ids"]) == 1
        assert ws.receive_json()["type"] == "reply_text"
        ws.send_json({"type": "stop"})
        assert ws.receive_json()["type"] == "end_of_stream"


def test_ios_sync_batch_and_submit_compat_routes(monkeypatch, tmp_path):
    monkeypatch.setenv("API_TOKEN", "demo-secret-token")
    headers = {"Authorization": "Bearer demo-secret-token"}
    from app.adapters.clickhouse_store import ClickHouseStore
    from app.main import create_app
    from app.pipeline.orchestrator import VisitPipeline

    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("FACT_SOURCE", "native")

    pipeline = VisitPipeline(
        storage_dir=tmp_path / "visits",
        ch_store=ClickHouseStore(force_mode="fallback_json"),
    )
    client = TestClient(create_app(pipeline=pipeline))
    created = client.post(
        "/api/visits",
        headers=headers,
        json={"postal_code": "10115", "construction_year": 1968, "project_scope": ["pv", "heat_pump"]},
    )
    assert created.status_code == 201
    visit_id = created.json()["visit_id"]

    # Upload a photo first so draft_facts reference a valid server-issued photo_id (#46).
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(120, 140, 160)).save(buf, format="JPEG")
    photo_up = client.post(
        f"/api/visits/{visit_id}/photos",
        headers=headers,
        files={"file": ("meter.jpg", buf.getvalue(), "image/jpeg")},
        data={"defer_recompute": "true"},
    )
    assert photo_up.status_code in (200, 201, 202)
    issued_photo_id = photo_up.json()["photo_id"]

    # Vladi's iOS SyncBatchEncoder shape must succeed (not 422) and return SyncResponseDTO keys.
    sync = client.post(
        f"/api/visits/{visit_id}/sync",
        headers=headers,
        json={
            "client_batch_id": "ios-batch-001",
            "answers": [{"client_id": "ans-1", "slot_id": "slot-1", "value": "Yes", "captured_at": "2026-11-28T20:00:00Z"}],
            "photos": [],
            "audio": [
                {
                    "client_id": "aud-1",
                    "zone_id": "basement",
                    "filename": "note.wav",
                    "duration_s": 3.5,
                    "captured_at": "2026-11-28T20:00:00Z",
                    "transcript": "Zählerschrank hat alte Schraubsicherungen.",
                }
            ],
            "draft_facts": [
                {
                    "key": "meter_cabinet.fuse_type",
                    "value": "screw_fuse",
                    "confidence": 0.91,
                    "source": "on_device",
                    "validated": False,
                    "source_photo_id": issued_photo_id,
                }
            ],
        },
    )
    assert sync.status_code == 200
    body = sync.json()
    assert body["accepted"] is True
    assert isinstance(body["followups"], list)
    assert len(body["followups"]) > 0
    assert "readiness" in body
    assert len(body["accepted_event_ids"]) == 2

    # iOS submit route (normal + exception) must succeed (not 404).
    sub = client.post(
        f"/api/visits/{visit_id}/submit",
        headers=headers,
        json={
            "submission_completeness": "exception",
            "exception_reason": "access_blocked",
            "exception_note": "Garage locked",
            "overridden_issue_ids": [],
        },
    )
    assert sub.status_code == 200
    assert sub.json()["ok"] is True
