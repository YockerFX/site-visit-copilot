"""FastAPI voice transcription, synthesis, and realtime Gradium copilot endpoints.

Designed as a standalone APIRouter so `app/main.py` (Issue #1) can mount it in one line,
and also exposes a runnable `app` (`uvicorn app.voice:app`) for immediate demos and testing.
"""

from __future__ import annotations

import asyncio
import base64
import hmac
import json
import logging
import os
from pathlib import Path
from typing import Annotated

import websockets
from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from pydantic import BaseModel, Field

from app.clients.gradium import (
    ALLOWED_LANGUAGES,
    MAX_TTS_CHARS,
    SITE_VISIT_KEYWORDS_DE,
    SemanticVadTracker,
    build_copilot_reply,
    find_voice_engine_binary,
    gradium_ws_url,
    is_mock_mode,
    preprocess_audio,
    synthesize_speech,
    transcribe_audio,
)
from app.security import configure_security

log = logging.getLogger("voice")

MAX_AUDIO_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MiB
ALLOWED_AUDIO_SUFFIXES: frozenset[str] = frozenset({".wav", ".pcm"})

router = APIRouter(prefix="/api/voice", tags=["voice"])


def _verify_bearer(authorization: str | None) -> bool:
    expected = os.environ.get("API_TOKEN", "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="API_TOKEN is not configured on the server.")
    if not authorization or not authorization.startswith("Bearer "):
        return False
    token = authorization[len("Bearer ") :].strip()
    return hmac.compare_digest(token, expected)


def require_api_token(authorization: Annotated[str | None, Header()] = None) -> None:
    if not _verify_bearer(authorization):
        raise HTTPException(status_code=401, detail="Invalid or missing bearer token.")


class TranscriptSegmentOut(BaseModel):
    segment: int
    start_s: float
    stop_s: float | None = None
    text: str


class TranscribeResponse(BaseModel):
    text: str
    segments: list[TranscriptSegmentOut]
    language: str
    duration_ms: int
    rust_process_us: int
    frame_count: int
    trimmed_frames: int
    residency: str
    engine: str


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TTS_CHARS)
    voice_id: str | None = Field(default=None, min_length=4, max_length=64)
    language: str = Field(default="de")


@router.post("/transcribe", response_model=TranscribeResponse, dependencies=[Depends(require_api_token)])
async def transcribe_upload(
    audio: Annotated[UploadFile, File(...)],
    language: Annotated[str, Form()] = "de",
    sample_rate: Annotated[int, Form()] = 24_000,
    channels: Annotated[int, Form()] = 1,
    trim_silence: Annotated[bool, Form()] = True,
) -> TranscribeResponse:
    """Transcribe an uploaded WAV or raw s16le PCM voice note via Rust DSP + Gradium STT."""
    suffix = Path(audio.filename or "note.wav").suffix.lower()
    if suffix not in ALLOWED_AUDIO_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported audio format {suffix!r}; upload .wav or .pcm.",
        )

    payload = await audio.read(MAX_AUDIO_UPLOAD_BYTES + 1)
    if len(payload) > MAX_AUDIO_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Audio upload exceeds 15 MiB limit.")
    if not payload:
        raise HTTPException(status_code=400, detail="Audio file is empty.")

    try:
        result = await transcribe_audio(
            payload,
            language=language,
            sample_rate=sample_rate,
            channels=channels,
            trim_silence=trim_silence,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        log.error("transcribe failed: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return TranscribeResponse(
        text=result.text,
        segments=[
            TranscriptSegmentOut(
                segment=s.segment,
                start_s=s.start_s,
                stop_s=s.stop_s,
                text=s.text,
            )
            for s in result.segments
        ],
        language=result.language,
        duration_ms=result.duration_ms,
        rust_process_us=result.rust_process_us,
        frame_count=result.frame_count,
        trimmed_frames=result.trimmed_frames,
        residency=result.residency,
        engine=result.engine,
    )


@router.post("/speak", dependencies=[Depends(require_api_token)])
async def speak_reply(body: SpeakRequest) -> Response:
    """Synthesize a German copilot reply into a playable WAV via Gradium TTS + Rust."""
    if body.language not in ALLOWED_LANGUAGES:
        raise HTTPException(status_code=400, detail=f"Unsupported language: {body.language!r}")
    try:
        audio = await synthesize_speech(body.text, voice_id=body.voice_id, language=body.language)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        log.error("speak failed: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return Response(
        content=audio.wav_bytes,
        media_type="audio/wav",
        headers={
            "X-Voice-Engine": audio.engine,
            "X-Gradium-Residency": audio.residency,
        },
    )


@router.websocket("/live")
async def voice_live_copilot(websocket: WebSocket) -> None:
    """Realtime bidirectional voice copilot (Gradium Side Challenge).

    Client messages:
      - {"type": "start", "language": "de", "sample_rate": 24000, "missing_slots": [...], "speak_replies": true}
      - binary PCM16 chunk OR {"type": "audio", "audio": "<base64 pcm/wav>"}
      - {"type": "commit"}  (push-to-talk release: flushes turn & triggers spoken reply)
      - {"type": "stop"}
    """
    expected = os.environ.get("API_TOKEN", "").strip()
    auth = websocket.headers.get("authorization", "")
    if not expected or not auth.startswith("Bearer ") or not hmac.compare_digest(
        auth[len("Bearer ") :].strip(), expected
    ):
        await websocket.close(code=4401)
        return

    await websocket.accept()

    try:
        start_msg = await asyncio.wait_for(websocket.receive_json(), timeout=10.0)
    except (WebSocketDisconnect, TimeoutError, ValueError):
        await websocket.close(code=4400)
        return

    if start_msg.get("type") != "start":
        await websocket.send_json({"type": "error", "detail": "First message must be type='start'."})
        await websocket.close(code=4400)
        return

    language = str(start_msg.get("language", "de")).strip().lower()
    if language not in ALLOWED_LANGUAGES:
        await websocket.send_json({"type": "error", "detail": f"Unsupported language: {language!r}"})
        await websocket.close(code=4400)
        return

    sample_rate = int(start_msg.get("sample_rate", 24_000))
    missing_slots = [str(s) for s in start_msg.get("missing_slots", [])][:20]
    speak_replies = bool(start_msg.get("speak_replies", True))
    voice_id = start_msg.get("voice_id")

    if is_mock_mode():
        await _run_live_mock(
            websocket,
            language=language,
            sample_rate=sample_rate,
            missing_slots=missing_slots,
            speak_replies=speak_replies,
            voice_id=voice_id,
        )
        return

    await _run_live_gradium(
        websocket,
        language=language,
        sample_rate=sample_rate,
        missing_slots=missing_slots,
        speak_replies=speak_replies,
        voice_id=voice_id,
    )


async def _emit_reply(
    websocket: WebSocket,
    utterance: str,
    *,
    missing_slots: list[str],
    speak_replies: bool,
    voice_id: str | None,
    language: str,
) -> None:
    reply_text = build_copilot_reply(utterance, missing_slots)
    await websocket.send_json({"type": "reply_text", "text": reply_text})
    if speak_replies:
        tts = await synthesize_speech(reply_text, voice_id=voice_id, language=language)
        await websocket.send_json(
            {
                "type": "reply_audio",
                "format": "wav",
                "sample_rate": tts.sample_rate,
                "audio": base64.b64encode(tts.wav_bytes).decode("ascii"),
            }
        )


async def _run_live_mock(
    websocket: WebSocket,
    *,
    language: str,
    sample_rate: int,
    missing_slots: list[str],
    speak_replies: bool,
    voice_id: str | None,
) -> None:
    await websocket.send_json({"type": "ready", "engine": "rust-mock", "residency": "mock"})
    audio_buf = bytearray()

    try:
        while True:
            packet = await websocket.receive()
            if packet["type"] == "websocket.disconnect":
                return
            if packet.get("bytes") is not None:
                chunk = packet["bytes"]
                if len(audio_buf) + len(chunk) <= MAX_AUDIO_UPLOAD_BYTES:
                    audio_buf.extend(chunk)
                continue
            text_frame = packet.get("text")
            if not text_frame:
                continue
            msg = json.loads(text_frame)
            mtype = msg.get("type")
            if mtype == "audio":
                chunk = base64.b64decode(msg.get("audio", ""))
                if len(audio_buf) + len(chunk) <= MAX_AUDIO_UPLOAD_BYTES:
                    audio_buf.extend(chunk)
            elif mtype in ("commit", "stop"):
                if audio_buf:
                    result = await transcribe_audio(
                        bytes(audio_buf),
                        language=language,
                        sample_rate=sample_rate,
                        trim_silence=True,
                    )
                    audio_buf.clear()
                    await websocket.send_json(
                        {
                            "type": "transcript",
                            "text": result.text,
                            "segments": [
                                {
                                    "segment": s.segment,
                                    "start_s": s.start_s,
                                    "stop_s": s.stop_s,
                                    "text": s.text,
                                }
                                for s in result.segments
                            ],
                            "rust_process_us": result.rust_process_us,
                        }
                    )
                    await _emit_reply(
                        websocket,
                        result.text,
                        missing_slots=missing_slots,
                        speak_replies=speak_replies,
                        voice_id=voice_id,
                        language=language,
                    )
                if mtype == "stop":
                    await websocket.send_json({"type": "end_of_stream"})
                    return
    except WebSocketDisconnect:
        return


async def _run_live_gradium(
    websocket: WebSocket,
    *,
    language: str,
    sample_rate: int,
    missing_slots: list[str],
    speak_replies: bool,
    voice_id: str | None,
) -> None:
    api_key = os.environ.get("GRADIUM_API_KEY", "").strip()
    if not api_key:
        await websocket.send_json({"type": "error", "detail": "GRADIUM_API_KEY is not set."})
        await websocket.close(code=1011)
        return

    ws_url = gradium_ws_url("asr")
    setup_msg = {
        "type": "setup",
        "model_name": "default",
        "input_format": "pcm",
        "json_config": {
            "language": language,
            "delay_in_frames": 12,
            "keywords": {"words": list(SITE_VISIT_KEYWORDS_DE), "boost": 3},
        },
    }

    async with websockets.connect(
        ws_url,
        additional_headers={"x-api-key": api_key},
        open_timeout=10,
        close_timeout=5,
        max_size=4 * 1024 * 1024,
    ) as gradium_ws:
        await gradium_ws.send(json.dumps(setup_msg))
        ready = json.loads(await asyncio.wait_for(gradium_ws.recv(), timeout=10.0))
        if ready.get("type") != "ready":
            await websocket.send_json({"type": "error", "detail": "Gradium STT setup failed."})
            await websocket.close(code=1011)
            return

        residency = str(ready.get("residency", "unknown"))
        await websocket.send_json({"type": "ready", "engine": "rust-gradium", "residency": residency})

        vad = SemanticVadTracker()
        utterance_parts: list[str] = []
        flush_seq = 0

        async def client_to_gradium() -> None:
            nonlocal flush_seq
            try:
                while True:
                    packet = await websocket.receive()
                    if packet["type"] == "websocket.disconnect":
                        await gradium_ws.send(json.dumps({"type": "end_of_stream"}))
                        return
                    if packet.get("bytes") is not None:
                        prepared = await preprocess_audio(
                            packet["bytes"],
                            sample_rate=sample_rate,
                            trim_silence=False,
                        )
                        for frame in prepared.frames:
                            await gradium_ws.send(
                                json.dumps({"type": "audio", "audio": frame.audio_b64})
                            )
                        continue
                    raw_text = packet.get("text")
                    if not raw_text:
                        continue
                    msg = json.loads(raw_text)
                    mtype = msg.get("type")
                    if mtype == "audio":
                        raw_audio = base64.b64decode(msg.get("audio", ""))
                        prepared = await preprocess_audio(
                            raw_audio,
                            sample_rate=sample_rate,
                            trim_silence=False,
                        )
                        for frame in prepared.frames:
                            await gradium_ws.send(
                                json.dumps({"type": "audio", "audio": frame.audio_b64})
                            )
                    elif mtype == "commit":
                        flush_seq += 1
                        await gradium_ws.send(json.dumps({"type": "flush", "flush_id": flush_seq}))
                    elif mtype == "stop":
                        await gradium_ws.send(json.dumps({"type": "end_of_stream"}))
                        return
            except WebSocketDisconnect:
                await gradium_ws.send(json.dumps({"type": "end_of_stream"}))

        async def gradium_to_client() -> None:
            nonlocal flush_seq
            async for raw in gradium_ws:
                msg = json.loads(raw)
                mtype = msg.get("type")
                if mtype == "text":
                    piece = str(msg.get("text", "")).strip()
                    if piece:
                        utterance_parts.append(piece)
                        await websocket.send_json(
                            {
                                "type": "partial",
                                "text": piece,
                                "start_s": float(msg.get("start_s", 0.0)),
                            }
                        )
                elif mtype == "step":
                    if vad.observe(msg.get("vad")) and utterance_parts:
                        flush_seq += 1
                        vad.reset()
                        await gradium_ws.send(json.dumps({"type": "flush", "flush_id": flush_seq}))
                elif mtype == "flushed":
                    utterance = " ".join(utterance_parts).strip()
                    utterance_parts.clear()
                    vad.reset()
                    if utterance:
                        await websocket.send_json({"type": "transcript", "text": utterance})
                        await _emit_reply(
                            websocket,
                            utterance,
                            missing_slots=missing_slots,
                            speak_replies=speak_replies,
                            voice_id=voice_id,
                            language=language,
                        )
                elif mtype == "error":
                    await websocket.send_json(
                        {"type": "error", "detail": str(msg.get("message", "Gradium error"))}
                    )
                    return
                elif mtype == "end_of_stream":
                    utterance = " ".join(utterance_parts).strip()
                    if utterance:
                        await websocket.send_json({"type": "transcript", "text": utterance})
                        await _emit_reply(
                            websocket,
                            utterance,
                            missing_slots=missing_slots,
                            speak_replies=speak_replies,
                            voice_id=voice_id,
                            language=language,
                        )
                    await websocket.send_json({"type": "end_of_stream"})
                    return

        await asyncio.gather(client_to_gradium(), gradium_to_client())


def create_voice_app() -> FastAPI:
    """Standalone FastAPI app exposing the voice router with the repo security baseline."""
    voice_app = FastAPI(title="Site Visit Copilot — Gradium Voice Engine")
    configure_security(voice_app)
    voice_app.include_router(router)

    @voice_app.get("/health")
    def health() -> dict[str, str | bool]:
        try:
            find_voice_engine_binary()
            engine_status = "rust"
        except RuntimeError:
            engine_status = "missing"
        return {"ok": True, "voice_engine": engine_status}

    return voice_app


app = create_voice_app()
