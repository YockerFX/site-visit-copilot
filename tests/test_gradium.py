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
    assert client.post("/api/voice/speak", json={"text": "Hallo Uwe"}).status_code == 401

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
