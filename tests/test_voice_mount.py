"""Voice routes mounted on the main app: auth, DTO shape, TTS cap, upload validation."""

from __future__ import annotations

import io
import wave

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import create_app

TOKEN = "voice-test-token"  # noqa: S105 - test fixture value, not a secret
AUTH = {"Authorization": f"Bearer {TOKEN}"}

# Field names the iOS TranscribeResponseDTO / TranscriptSegmentDTO decode.
DTO_FIELDS = {
    "text", "segments", "language", "duration_ms", "process_ms",
    "frame_count", "trimmed_frames", "residency", "engine",
}
SEGMENT_FIELDS = {"segment", "speaker", "start_s", "stop_s", "text"}


def _wav(seconds: float = 0.3, rate: int = 24_000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x10\x20" * int(rate * seconds))
    return buf.getvalue()


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("API_TOKEN", TOKEN)
    monkeypatch.setenv("MOCK_GRADIUM", "1")
    return TestClient(create_app())


def test_transcribe_requires_token(client):
    files = {"audio": ("note.wav", _wav(), "audio/wav")}
    assert client.post("/api/voice/transcribe", files=files).status_code == 401
    assert client.post("/api/voice/speak", json={"text": "Hallo"}).status_code == 401


def test_transcribe_matches_ios_dto(client):
    resp = client.post(
        "/api/voice/transcribe",
        headers=AUTH,
        files={"audio": ("note.wav", _wav(), "audio/wav")},
        data={"language": "de", "speaker": "consultant", "sample_rate": "24000", "channels": "1", "trim_silence": "true"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == DTO_FIELDS
    assert body["engine"] == "mock"
    assert body["segments"] and all(set(s) == SEGMENT_FIELDS for s in body["segments"])


def test_health_open_and_shaped(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True, "voice_engine": "mock"}


def test_speak_caps_text_length(client):
    ok = client.post("/api/voice/speak", headers=AUTH, json={"text": "a" * 500})
    assert ok.status_code == 200
    assert ok.content[:4] == b"RIFF"
    too_long = client.post("/api/voice/speak", headers=AUTH, json={"text": "a" * 501})
    assert too_long.status_code == 422


def test_garbage_and_oversized_audio_rejected(client, monkeypatch):
    garbage = client.post(
        "/api/voice/transcribe", headers=AUTH, files={"audio": ("note.wav", b"not audio at all", "audio/wav")}
    )
    assert garbage.status_code == 400
    spoofed = client.post(
        "/api/voice/transcribe", headers=AUTH, files={"audio": ("note.wav", b"\x89PNG\r\n\x1a\n" + b"0" * 64, "audio/wav")}
    )
    assert spoofed.status_code == 400
    monkeypatch.setattr("app.voice.MAX_AUDIO_UPLOAD_BYTES", 1024)
    big = client.post(
        "/api/voice/transcribe", headers=AUTH, files={"audio": ("note.wav", _wav(1.0), "audio/wav")}
    )
    assert big.status_code == 413


def test_live_websocket_requires_token(client):
    with pytest.raises(WebSocketDisconnect) as exc, client.websocket_connect("/api/voice/live"):
        pass
    assert exc.value.code == 4401
