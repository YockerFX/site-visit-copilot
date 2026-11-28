from __future__ import annotations

import asyncio
import base64
import io
import json
import math
import struct
import wave

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.clients import gradium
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


def test_rust_preprocess_resamples_stereo_and_trims_silence():
    wav = _make_wav_bytes(
        sample_rate=16_000,
        channels=2,
        duration_s=0.32,
        lead_silence_s=0.40,
        trail_silence_s=0.40,
    )
    prepared = asyncio.run(gradium.preprocess_audio(wav, trim_silence=True))
    assert prepared.input_rate == 16_000
    assert prepared.input_channels == 2
    assert prepared.output_rate == 24_000
    assert prepared.frame_samples == 1_920
    assert prepared.trimmed_frames > 0
    assert prepared.frame_count == len(prepared.frames)
    assert prepared.peak > 0.3
    # Every frame must decode to exactly 1920 * 2 bytes (80 ms at 24 kHz s16le)
    first_pcm = base64.b64decode(prepared.frames[0].audio_b64)
    assert len(first_pcm) == 3_840


def test_rust_wrap_pcm_produces_valid_wav():
    pcm = struct.pack("<480h", *([1000] * 480))
    wav_bytes = asyncio.run(gradium.wrap_pcm_to_wav(pcm, sample_rate=48_000))
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 48_000
        assert wf.getnframes() == 480


def test_gradium_ws_url_allowlist():
    assert gradium.gradium_ws_url("asr", "eu") == "wss://eu.api.gradium.ai/api/speech/asr"
    assert gradium.gradium_ws_url("tts", "us") == "wss://us.api.gradium.ai/api/speech/tts"
    assert gradium.gradium_ws_url("asr", "default") == "wss://api.gradium.ai/api/speech/asr"
    with pytest.raises(ValueError, match="Unsupported GRADIUM_REGION"):
        gradium.gradium_ws_url("asr", "evil.example")


def test_semantic_vad_tracker_requires_consecutive_steps():
    vad = gradium.SemanticVadTracker(threshold=0.5, required_steps=3)
    assert not vad.observe([{"horizon_s": 0.5, "inactivity_prob": 0.7}])
    assert not vad.observe([{"horizon_s": 0.5, "inactivity_prob": 0.8}])
    # Interruption resets counter
    assert not vad.observe([{"horizon_s": 0.5, "inactivity_prob": 0.2}])
    assert not vad.observe([{"horizon_s": 0.5, "inactivity_prob": 0.9}])
    assert not vad.observe([{"horizon_s": 0.5, "inactivity_prob": 0.9}])
    assert vad.observe([{"horizon_s": 0.5, "inactivity_prob": 0.9}])


def test_copilot_reply_handles_hazards_and_missing_slots():
    r1 = gradium.build_copilot_reply("Das Dach sieht nach Faserzement aus", ["Hausanschlusskasten"])
    assert "Asbest" in r1
    assert "Hausanschlusskasten" in r1

    r2 = gradium.build_copilot_reply("Im Keller sind alte Schraubsicherungen", [])
    assert "Zählerschrank" in r2
    assert "komplett" in r2


class _FakeGradiumWS:
    """In-memory stub verifying exact Gradium STT/TTS JSON wire frames."""

    def __init__(self, responses: list[dict], captured: list[dict]) -> None:
        self._responses = list(responses)
        self._captured = captured

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def send(self, raw: str) -> None:
        self._captured.append(json.loads(raw))

    async def recv(self) -> str:
        return json.dumps(self._responses.pop(0))

    def __aiter__(self):
        return self

    async def __anext__(self) -> str:
        if not self._responses:
            raise StopAsyncIteration
        return json.dumps(self._responses.pop(0))


def test_transcribe_audio_live_wire_protocol(monkeypatch):
    monkeypatch.setenv("MOCK_GRADIUM", "0")
    monkeypatch.setenv("GRADIUM_API_KEY", "test-gradium-key")
    monkeypatch.setenv("GRADIUM_REGION", "eu")

    sent: list[dict] = []
    connect_calls: list[tuple[str, dict]] = []
    server_events = [
        {"type": "ready", "request_id": "req-123", "residency": "pinned; zone=eu"},
        {"type": "text", "text": "Hausanschlusskasten im Keller", "start_s": 0.24},
        {"type": "end_text", "stop_s": 1.60},
        {"type": "end_of_stream"},
    ]

    def fake_connect(url, **kwargs):
        connect_calls.append((url, kwargs))
        return _FakeGradiumWS(server_events, sent)

    monkeypatch.setattr(gradium.websockets, "connect", fake_connect)

    wav = _make_wav_bytes(sample_rate=24_000, duration_s=0.16)
    result = asyncio.run(gradium.transcribe_audio(wav, language="de"))

    assert connect_calls[0][0] == "wss://eu.api.gradium.ai/api/speech/asr"
    assert connect_calls[0][1]["additional_headers"] == {"x-api-key": "test-gradium-key"}
    assert sent[0]["type"] == "setup"
    assert sent[0]["input_format"] == "pcm"
    assert sent[0]["json_config"]["language"] == "de"
    assert "Hausanschlusskasten" in sent[0]["json_config"]["keywords"]["words"]
    assert any(m["type"] == "audio" for m in sent)
    assert sent[-1] == {"type": "end_of_stream"}

    assert result.text == "Hausanschlusskasten im Keller"
    assert result.segments[0].stop_s == 1.60
    assert result.residency == "pinned; zone=eu"
    assert result.engine == "rust-gradium"


def test_synthesize_speech_live_wire_protocol(monkeypatch):
    monkeypatch.setenv("MOCK_GRADIUM", "0")
    monkeypatch.setenv("GRADIUM_API_KEY", "test-gradium-key")

    sent: list[dict] = []
    raw_pcm = struct.pack("<240h", *([500] * 240))
    server_events = [
        {"type": "ready", "request_id": "tts-1", "sample_rate": 48_000, "residency": "pinned; zone=eu"},
        {"type": "audio", "audio": base64.b64encode(raw_pcm).decode("ascii")},
        {"type": "end_of_stream"},
    ]

    monkeypatch.setattr(
        gradium.websockets, "connect", lambda url, **kwargs: _FakeGradiumWS(server_events, sent)
    )

    out = asyncio.run(gradium.synthesize_speech("Foto vom Hausanschlusskasten fehlt noch."))
    assert sent[0]["type"] == "setup"
    assert sent[0]["json_config"] == {"rewrite_rules": "de"}
    assert sent[1] == {"type": "text", "text": "Foto vom Hausanschlusskasten fehlt noch."}
    assert sent[2] == {"type": "end_of_stream"}
    assert out.wav_bytes[:4] == b"RIFF"
    assert out.residency == "pinned; zone=eu"


def test_api_endpoints_auth_transcribe_and_speak(monkeypatch):
    client = TestClient(voice_app)
    wav = _make_wav_bytes(sample_rate=16_000, duration_s=0.24)

    # Health works without token and sees the compiled Rust binary
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"ok": True, "voice_engine": "rust"}

    # Fail-closed when API_TOKEN is unset
    monkeypatch.delenv("API_TOKEN", raising=False)
    res_unconfigured = client.post(
        "/api/voice/speak",
        json={"text": "Hallo Uwe"},
    )
    assert res_unconfigured.status_code == 503

    monkeypatch.setenv("API_TOKEN", "demo-secret-token")
    monkeypatch.setenv("MOCK_GRADIUM", "1")
    headers = {"Authorization": "Bearer demo-secret-token"}

    # Reject missing/wrong token
    assert client.post("/api/voice/speak", json={"text": "Hallo"}).status_code == 401
    assert (
        client.post(
            "/api/voice/speak",
            json={"text": "Hallo"},
            headers={"Authorization": "Bearer wrong"},
        ).status_code
        == 401
    )

    # Transcribe valid WAV
    resp = client.post(
        "/api/voice/transcribe",
        headers=headers,
        files={"audio": ("note.wav", wav, "audio/wav")},
        data={"language": "de"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["engine"] == "rust-mock"
    assert "Hausanschlusskasten" in body["text"]
    assert body["frame_count"] >= 1
    assert body["rust_process_us"] >= 0
    assert len(body["segments"]) == 2

    # Reject disallowed extension
    bad_ext = client.post(
        "/api/voice/transcribe",
        headers=headers,
        files={"audio": ("evil.sh", b"echo hi", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Speak returns playable WAV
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

    # Unauthorized WS connection rejected with 4401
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
        assert ready["engine"] == "rust-mock"

        ws.send_bytes(wav)
        ws.send_json({"type": "commit"})

        transcript = ws.receive_json()
        assert transcript["type"] == "transcript"
        assert "Wärmepumpe" in transcript["text"]
        assert transcript["rust_process_us"] >= 0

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
