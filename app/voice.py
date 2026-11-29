"""FastAPI voice transcription, synthesis, and realtime Gradium copilot endpoints.

Uses the official `gradium` Python SDK (`GradiumClient.stt`, `tts`, `stt_realtime`).
Designed as a standalone APIRouter so `app/main.py` (Issue #1) can mount it in one line,
and also exposes a runnable `app` (`uvicorn app.voice:app`) for immediate demos and testing.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
import logging
from pathlib import Path
from typing import Annotated

import numpy as np
from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from pydantic import BaseModel, Field

from app.clients.gradium import (
    ALLOWED_LANGUAGES,
    ALLOWED_SPEAKERS,
    FRAME_SAMPLES,
    MAX_TTS_CHARS,
    VOICE_ID_RE,
    SemanticVadTracker,
    build_copilot_reply,
    is_mock_mode,
    keywords_for_language,
    make_gradium_client,
    pad_pcm_frame,
    preprocess_pcm_chunk,
    synthesize_speech,
    transcribe_audio,
)
from app.security import configure_security, require_api_token, verify_bearer_token

log = logging.getLogger("voice")

MAX_AUDIO_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MiB
ALLOWED_AUDIO_SUFFIXES: frozenset[str] = frozenset({".wav", ".pcm"})

router = APIRouter(prefix="/api/voice", tags=["voice"])


_SPOOFED_AUDIO_PREFIXES: tuple[bytes, ...] = (
    b"%PDF-",
    b"\x89PNG\r\n\x1a\n",
    b"\xff\xd8\xff",
    b"<!DOCTYPE",
    b"<html",
    b"<script",
    b"#!/",
    b"\x7fELF",
    b"PK\x03\x04",
)


async def read_validated_audio_upload(audio: UploadFile) -> bytes:
    """Read and validate a `.wav` or `.pcm` upload (shared by voice and checklist routers)."""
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

    if suffix == ".wav":
        if len(payload) < 12 or payload[:4] != b"RIFF" or payload[8:12] != b"WAVE":
            raise HTTPException(
                status_code=415,
                detail="Invalid WAV header; upload a valid RIFF/WAVE audio file.",
            )
    elif suffix == ".pcm":
        head_lower = payload[:16].lstrip()
        if any(head_lower.startswith(sig) for sig in _SPOOFED_AUDIO_PREFIXES):
            raise HTTPException(
                status_code=415,
                detail="Spoofed PCM payload rejected.",
            )
        if len(payload) < 2 or len(payload) % 2 != 0:
            raise HTTPException(
                status_code=400,
                detail="Invalid s16le PCM payload length.",
            )
    return payload


class TranscriptSegmentOut(BaseModel):
    segment: int
    speaker: str
    start_s: float
    stop_s: float | None = None
    text: str


class TranscribeResponse(BaseModel):
    text: str
    segments: list[TranscriptSegmentOut]
    language: str
    duration_ms: int
    process_ms: float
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
    speaker: Annotated[str, Form()] = "consultant",
    sample_rate: Annotated[int, Form()] = 24_000,
    channels: Annotated[int, Form()] = 1,
    trim_silence: Annotated[bool, Form()] = True,
) -> TranscribeResponse:
    """Transcribe an uploaded WAV or raw s16le PCM voice note via the Gradium Python SDK.

    Response matches `app/pipeline/transcript.py` (`extract_transcript(resp)` reads `segments[*].speaker/text`).
    """
    payload = await read_validated_audio_upload(audio)

    try:
        result = await transcribe_audio(
            payload,
            language=language,
            speaker=speaker,
            sample_rate=sample_rate,
            channels=channels,
            trim_silence=trim_silence,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        log.error("transcribe failed: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Voice transcription service unavailable.") from exc

    return TranscribeResponse(
        text=result.text,
        segments=[
            TranscriptSegmentOut(
                segment=s.segment,
                speaker=s.speaker,
                start_s=s.start_s,
                stop_s=s.stop_s,
                text=s.text,
            )
            for s in result.segments
        ],
        language=result.language,
        duration_ms=result.duration_ms,
        process_ms=result.process_ms,
        frame_count=result.frame_count,
        trimmed_frames=result.trimmed_frames,
        residency=result.residency,
        engine=result.engine,
    )


@router.post("/speak", dependencies=[Depends(require_api_token)])
async def speak_reply(body: SpeakRequest) -> Response:
    """Synthesize a German copilot reply into a playable WAV via Gradium TTS."""
    if body.language not in ALLOWED_LANGUAGES:
        raise HTTPException(status_code=400, detail=f"Unsupported language: {body.language!r}")
    try:
        audio = await synthesize_speech(body.text, voice_id=body.voice_id, language=body.language)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        log.error("speak failed: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Voice synthesis service unavailable.") from exc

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
      - {"type": "start", "language": "de", "sample_rate": 24000, "visit_id": "lindenweg-7", "speaker": "consultant", "missing_slots": [...], "speak_replies": true}
      - binary PCM16/WAV chunk OR {"type": "audio", "audio": "<base64 pcm/wav>"}
      - {"type": "commit"}  (push-to-talk release: flushes turn, auto-fills checklist if visit_id set & triggers spoken reply)
      - {"type": "stop"}
    """
    if not verify_bearer_token(websocket.headers.get("authorization"), raise_on_unconfigured=False):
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

    raw_rate = start_msg.get("sample_rate", 24_000)
    if isinstance(raw_rate, bool):
        await websocket.send_json({"type": "error", "detail": "sample_rate must be an integer."})
        await websocket.close(code=4400)
        return
    try:
        sample_rate = int(raw_rate)
    except (TypeError, ValueError):
        await websocket.send_json({"type": "error", "detail": "sample_rate must be an integer."})
        await websocket.close(code=4400)
        return
    if not (8_000 <= sample_rate <= 96_000):
        await websocket.send_json({"type": "error", "detail": "sample_rate must be between 8000 and 96000."})
        await websocket.close(code=4400)
        return

    raw_slots = start_msg.get("missing_slots", [])
    missing_slots = [str(s) for s in raw_slots[:20]] if isinstance(raw_slots, list) else []
    speak_replies = bool(start_msg.get("speak_replies", True))
    auto_vad = bool(start_msg.get("auto_vad", True))

    raw_voice_id = start_msg.get("voice_id")
    voice_id: str | None = None
    if raw_voice_id is not None:
        voice_id = str(raw_voice_id).strip()
        if not VOICE_ID_RE.match(voice_id):
            await websocket.send_json({"type": "error", "detail": "Invalid voice_id format."})
            await websocket.close(code=4400)
            return

    raw_visit_id = start_msg.get("visit_id")
    visit_id = str(raw_visit_id).strip() if raw_visit_id else None
    speaker = str(start_msg.get("speaker", "consultant")).strip().lower() or "consultant"
    if speaker not in ALLOWED_SPEAKERS:
        await websocket.send_json({"type": "error", "detail": f"Unsupported speaker: {speaker!r}"})
        await websocket.close(code=4400)
        return

    if visit_id:
        pipeline = getattr(websocket.app.state, "pipeline", None)
        try:
            await asyncio.to_thread(_verify_visit_exists, visit_id, pipeline)
        except (ValueError, KeyError) as exc:
            await websocket.send_json({"type": "error", "detail": str(exc)})
            await websocket.close(code=4404)
            return

    if is_mock_mode():
        await _run_live_mock(
            websocket,
            language=language,
            sample_rate=sample_rate,
            missing_slots=missing_slots,
            speak_replies=speak_replies,
            voice_id=voice_id,
            visit_id=visit_id,
            speaker=speaker,
        )
        return

    await _run_live_gradium(
        websocket,
        language=language,
        sample_rate=sample_rate,
        missing_slots=missing_slots,
        speak_replies=speak_replies,
        auto_vad=auto_vad,
        voice_id=voice_id,
        visit_id=visit_id,
        speaker=speaker,
    )


def _verify_visit_exists(visit_id: str, pipeline: object | None = None) -> None:
    """Confirm visit_id exists in either ChecklistRegistry or AI Layer VisitPipeline."""
    from app.checklists.router import get_registry

    if pipeline is not None and hasattr(pipeline, "has_visit") and pipeline.has_visit(visit_id):
        return
    get_registry().get_visit(visit_id)


def _sync_utterance_to_ai_pipeline(
    pipeline: object,
    *,
    visit_id: str,
    utterance: str,
    speaker: str,
) -> dict[str, object] | None:
    """Ingest a live Gradium utterance into VisitPipeline so AI layer + Backoffice SSE update live."""
    import uuid

    from app.contracts.common import SyncState
    from app.contracts.d2_ingest import (
        D2EventEnvelope,
        SyncBatchRequest,
        TranscriptSegmentIn,
        VoiceNotePayload,
    )

    if not hasattr(pipeline, "has_visit") or not pipeline.has_visit(visit_id):
        return None
    note_id = f"vn-live-{uuid.uuid4().hex[:10]}"
    role = speaker if speaker in ("consultant", "homeowner", "other") else "unknown"
    envelope = D2EventEnvelope(
        event_id=f"evt-{note_id}",
        visit_id=visit_id,
        idempotency_key=f"live-voice:{visit_id}:{note_id}",
        sync_state=SyncState.SYNCED,
        event_kind="voice_note",
        payload=VoiceNotePayload(
            voice_note_id=note_id,
            transcript_text=utterance,
            speaker=speaker,
            segments=[
                TranscriptSegmentIn(
                    segment_index=0,
                    time_seconds=0.0,
                    speaker=speaker,
                    speaker_role=role,
                    text=utterance,
                )
            ],
        ),
    )
    sync_res = pipeline.sync_events(visit_id, SyncBatchRequest(events=[envelope]))
    return {
        "visit_id": visit_id,
        "visit_revision": sync_res.visit_revision,
        "accepted_event_ids": list(sync_res.accepted_event_ids),
    }


async def _autofill_visit_from_utterance(
    websocket: WebSocket,
    *,
    visit_id: str,
    utterance: str,
    speaker: str,
) -> tuple[list[str] | None, int, list[str]]:
    """Run grounded checklist autofill + optional AI-layer VisitPipeline sync for a live utterance."""
    from app.checklists.autofill import autofill_checklist_from_transcript
    from app.checklists.router import get_registry

    pipeline = getattr(websocket.app.state, "pipeline", None)
    missing_titles: list[str] | None = None
    updated_count = 0
    missing_photo_titles: list[str] = []

    # 1. Modular ChecklistRegistry (iOS live checklist view)
    registry = get_registry()
    has_checklist_visit = False
    try:
        await asyncio.to_thread(registry.get_visit, visit_id)
        has_checklist_visit = True
    except (ValueError, KeyError):
        has_checklist_visit = False

    if has_checklist_visit:
        try:
            res = await asyncio.to_thread(
                autofill_checklist_from_transcript,
                registry,
                visit_id,
                transcript_text=utterance,
                speaker=speaker,
            )
            await websocket.send_json(
                {
                    "type": "checklist_update",
                    "visit_id": visit_id,
                    "revision": res.visit.revision,
                    "updated_item_ids": res.updated_item_ids,
                    "conflict_item_ids": res.conflict_item_ids,
                    "missing_required_titles": res.missing_required_titles,
                    "summary": res.visit.summary.model_dump(mode="json"),
                    "engine": res.engine,
                }
            )
            missing_titles = res.missing_required_titles[:3]
            updated_count = len(res.updated_item_ids)
            missing_photo_titles = [
                st.title
                for st in res.visit.items.values()
                if st.item_type == "Image" and st.required and st.status == "missing"
            ][:2]
        except (ValueError, KeyError) as exc:
            log.warning("live checklist autofill failed: %s", type(exc).__name__)
            await websocket.send_json({"type": "checklist_error", "detail": str(exc)})

    # 2. AI Layer VisitPipeline (Backoffice SSE + ai_layer_bridge + Decision1Adjudicator)
    if pipeline is not None:
        try:
            pipe_update = await asyncio.to_thread(
                _sync_utterance_to_ai_pipeline,
                pipeline,
                visit_id=visit_id,
                utterance=utterance,
                speaker=speaker,
            )
            if pipe_update is not None:
                await websocket.send_json({"type": "pipeline_update", **pipe_update})
        except Exception as exc:  # noqa: BLE001 - live voice stream must stay resilient
            log.warning("live ai-layer sync failed: %s", type(exc).__name__)

    return missing_titles, updated_count, missing_photo_titles


def _get_invariant_missing_photos(visit_id: str) -> list[str] | None:
    """Read open required photo slots before Gemini runs (voice transcripts never fill Image slots)."""
    from app.checklists.router import get_registry

    try:
        visit = get_registry().get_visit(visit_id)
    except (ValueError, KeyError):
        return None
    return [
        st.title
        for st in visit.items.values()
        if st.item_type == "Image" and st.required and st.status == "missing"
    ][:2]


async def _emit_reply(
    websocket: WebSocket,
    utterance: str,
    *,
    missing_slots: list[str],
    speak_replies: bool,
    voice_id: str | None,
    language: str,
    visit_id: str | None = None,
    speaker: str = "consultant",
) -> None:
    # Run checklist autofill (Gemini) and Gradium TTS IN PARALLEL when photo slots are invariant,
    # cutting end-to-end voice reply latency nearly in half (target < 3s).
    if visit_id:
        invariant_photos = await asyncio.to_thread(_get_invariant_missing_photos, visit_id)
        if speak_replies and invariant_photos is not None:
            parallel_reply_text = build_copilot_reply(
                utterance,
                missing_slots,
                missing_photo_slots=invariant_photos,
                language=language,
            )

            async def _safe_tts():
                try:
                    return await synthesize_speech(
                        parallel_reply_text, voice_id=voice_id, language=language
                    )
                except (RuntimeError, ValueError, TimeoutError, OSError) as exc:
                    log.warning("live tts synthesis failed: %s", type(exc).__name__)
                    return None

            (_, updated_count, _), tts = await asyncio.gather(
                _autofill_visit_from_utterance(
                    websocket,
                    visit_id=visit_id,
                    utterance=utterance,
                    speaker=speaker,
                ),
                _safe_tts(),
            )
            display_reply = build_copilot_reply(
                utterance,
                missing_slots,
                updated_count=updated_count,
                missing_photo_slots=invariant_photos,
                language=language,
            )
            await websocket.send_json({"type": "reply_text", "text": display_reply})
            if tts is None:
                await websocket.send_json(
                    {"type": "tts_error", "detail": "Speech synthesis temporarily unavailable."}
                )
                return
            await websocket.send_json(
                {
                    "type": "reply_audio",
                    "format": "wav",
                    "sample_rate": tts.sample_rate,
                    "audio": base64.b64encode(tts.wav_bytes).decode("ascii"),
                }
            )
            return

    effective_missing = missing_slots
    updated_count = 0
    missing_photo_slots: list[str] | None = None
    if visit_id:
        live_missing, updated_count, live_photos = await _autofill_visit_from_utterance(
            websocket,
            visit_id=visit_id,
            utterance=utterance,
            speaker=speaker,
        )
        if live_missing is not None:
            effective_missing = live_missing
            missing_photo_slots = live_photos

    reply_text = build_copilot_reply(
        utterance,
        effective_missing,
        updated_count=updated_count,
        missing_photo_slots=missing_photo_slots,
        language=language,
    )
    await websocket.send_json({"type": "reply_text", "text": reply_text})
    if speak_replies:
        try:
            tts = await synthesize_speech(reply_text, voice_id=voice_id, language=language)
        except (RuntimeError, ValueError, TimeoutError, OSError) as exc:
            log.warning("live tts synthesis failed: %s", type(exc).__name__)
            await websocket.send_json(
                {"type": "tts_error", "detail": "Speech synthesis temporarily unavailable."}
            )
            return
        await websocket.send_json(
            {
                "type": "reply_audio",
                "format": "wav",
                "sample_rate": tts.sample_rate,
                "audio": base64.b64encode(tts.wav_bytes).decode("ascii"),
            }
        )


def _decode_ws_json_and_audio(raw_text: str) -> tuple[str | None, bytes | None]:
    """Parse a JSON WebSocket frame and optional base64 audio payload; raises ValueError/TypeError on bad input."""
    try:
        msg = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError("Malformed JSON frame.") from exc
    if not isinstance(msg, dict):
        raise TypeError("WebSocket JSON frame must be an object.")
    mtype = msg.get("type")
    if mtype == "audio":
        raw_b64 = msg.get("audio", "")
        if not isinstance(raw_b64, str):
            raise TypeError("Audio payload must be base64 string.")
        try:
            return "audio", base64.b64decode(raw_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("Invalid base64 audio payload.") from exc
    return str(mtype) if mtype is not None else None, None


async def _run_live_mock(
    websocket: WebSocket,
    *,
    language: str,
    sample_rate: int,
    missing_slots: list[str],
    speak_replies: bool,
    voice_id: str | None,
    visit_id: str | None = None,
    speaker: str = "consultant",
) -> None:
    await websocket.send_json(
        {"type": "ready", "engine": "mock", "residency": "mock", "visit_id": visit_id}
    )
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
            try:
                mtype, decoded_audio = _decode_ws_json_and_audio(text_frame)
            except (ValueError, TypeError) as exc:
                await websocket.send_json({"type": "error", "detail": str(exc)})
                continue
            if mtype == "audio" and decoded_audio is not None:
                if len(audio_buf) + len(decoded_audio) <= MAX_AUDIO_UPLOAD_BYTES:
                    audio_buf.extend(decoded_audio)
            elif mtype in ("commit", "stop"):
                if audio_buf:
                    try:
                        result = await transcribe_audio(
                            bytes(audio_buf),
                            language=language,
                            speaker=speaker,
                            sample_rate=sample_rate,
                            trim_silence=True,
                        )
                    except (ValueError, RuntimeError) as exc:
                        audio_buf.clear()
                        log.warning("mock live transcribe failed: %s", type(exc).__name__)
                        await websocket.send_json({"type": "error", "detail": "Invalid audio payload."})
                        if mtype == "stop":
                            await websocket.send_json({"type": "end_of_stream"})
                            return
                        continue
                    audio_buf.clear()
                    await websocket.send_json(
                        {
                            "type": "transcript",
                            "text": result.text,
                            "segments": [
                                {
                                    "segment": s.segment,
                                    "speaker": s.speaker,
                                    "start_s": s.start_s,
                                    "stop_s": s.stop_s,
                                    "text": s.text,
                                }
                                for s in result.segments
                            ],
                            "process_ms": result.process_ms,
                        }
                    )
                    await _emit_reply(
                        websocket,
                        result.text,
                        missing_slots=missing_slots,
                        speak_replies=speak_replies,
                        voice_id=voice_id,
                        language=language,
                        visit_id=visit_id,
                        speaker=speaker,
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
    auto_vad: bool = True,
    voice_id: str | None,
    visit_id: str | None = None,
    speaker: str = "consultant",
) -> None:
    try:
        client = make_gradium_client()
    except (RuntimeError, ValueError) as exc:
        log.error("live gradium client init failed: %s", type(exc).__name__)
        await websocket.send_json({"type": "error", "detail": "Voice service unavailable."})
        await websocket.close(code=1011)
        return

    async with client.stt_realtime(
        model_name="default",
        input_format="pcm",
        json_config={
            "language": language,
            "delay_in_frames": 7,
            "keywords": {"words": list(keywords_for_language(language)), "boost": 3},
        },
        wait_for_ready_on_start=True,
    ) as stt:
        residency = str((stt.ready or {}).get("residency", "unknown"))
        await websocket.send_json(
            {"type": "ready", "engine": "gradium-sdk", "residency": residency, "visit_id": visit_id}
        )

        vad = SemanticVadTracker()
        utterance_parts: list[str] = []
        pending_pcm = np.empty(0, dtype="<i2")
        flush_seq = 0

        async def _forward_pcm(raw_bytes: bytes) -> None:
            nonlocal pending_pcm
            if not raw_bytes:
                return
            if len(raw_bytes) > MAX_AUDIO_UPLOAD_BYTES:
                await websocket.send_json({"type": "error", "detail": "Audio chunk exceeds 15 MiB limit."})
                return
            try:
                chunk_24k = await preprocess_pcm_chunk(raw_bytes, sample_rate=sample_rate)
            except ValueError as exc:
                await websocket.send_json({"type": "error", "detail": str(exc)})
                return
            if chunk_24k.size == 0:
                return
            # Buffer partial PCM samples across chunks so no silence gaps are padded mid-stream.
            pending_pcm = np.concatenate((pending_pcm, chunk_24k)) if pending_pcm.size else chunk_24k
            full_samples = (pending_pcm.size // FRAME_SAMPLES) * FRAME_SAMPLES
            for off in range(0, full_samples, FRAME_SAMPLES):
                await stt.send_audio(pending_pcm[off : off + FRAME_SAMPLES])
            pending_pcm = pending_pcm[full_samples:]

        async def _flush_pending_pcm(*, trailing_silence_frames: int = 0) -> None:
            nonlocal pending_pcm
            if pending_pcm.size > 0:
                padded = pad_pcm_frame(pending_pcm)
                pending_pcm = np.empty(0, dtype="<i2")
                for off in range(0, padded.size, FRAME_SAMPLES):
                    await stt.send_audio(padded[off : off + FRAME_SAMPLES])
            if trailing_silence_frames > 0:
                silence = np.zeros(FRAME_SAMPLES, dtype="<i2")
                for _ in range(trailing_silence_frames):
                    await stt.send_audio(silence)

        async def _flush_utterance() -> None:
            utterance = " ".join(utterance_parts).strip()
            utterance_parts.clear()
            vad.reset()
            if not utterance:
                return
            await websocket.send_json({"type": "transcript", "text": utterance})
            await _emit_reply(
                websocket,
                utterance,
                missing_slots=missing_slots,
                speak_replies=speak_replies,
                voice_id=voice_id,
                language=language,
                visit_id=visit_id,
                speaker=speaker,
            )

        async def client_to_gradium() -> None:
            nonlocal flush_seq
            try:
                while True:
                    packet = await websocket.receive()
                    if packet["type"] == "websocket.disconnect":
                        await _flush_pending_pcm()
                        await stt.send_eos()
                        return
                    if packet.get("bytes") is not None:
                        await _forward_pcm(packet["bytes"])
                        continue
                    raw_text = packet.get("text")
                    if not raw_text:
                        continue
                    try:
                        mtype, decoded_audio = _decode_ws_json_and_audio(raw_text)
                    except (ValueError, TypeError) as exc:
                        await websocket.send_json({"type": "error", "detail": str(exc)})
                        continue
                    if mtype == "audio" and decoded_audio is not None:
                        await _forward_pcm(decoded_audio)
                    elif mtype == "commit":
                        await _flush_pending_pcm(trailing_silence_frames=2)
                        flush_seq += 1
                        await stt.send_flush(flush_id=flush_seq)
                    elif mtype == "stop":
                        # Short trailing silence ensures Gradium emits the last word without adding delay.
                        await _flush_pending_pcm(trailing_silence_frames=3)
                        await stt.send_eos()
                        return
            except WebSocketDisconnect:
                await _flush_pending_pcm()
                await stt.send_eos()

        async def gradium_to_client() -> None:
            nonlocal flush_seq
            try:
                async for msg in stt:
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
                        if auto_vad and vad.observe(msg.get("vad")) and utterance_parts:
                            flush_seq += 1
                            vad.reset()
                            await stt.send_flush(flush_id=flush_seq)
                    elif mtype == "flushed":
                        await _flush_utterance()
                    elif mtype == "error":
                        await websocket.send_json(
                            {"type": "error", "detail": str(msg.get("message", "Gradium error"))}
                        )
                        return
                    elif mtype == "end_of_stream":
                        await _flush_utterance()
                        await websocket.send_json({"type": "end_of_stream"})
                        return
            except WebSocketDisconnect:
                return

        in_task = asyncio.create_task(client_to_gradium())
        out_task = asyncio.create_task(gradium_to_client())
        done, pending = await asyncio.wait({in_task, out_task}, return_when=asyncio.FIRST_COMPLETED)
        # If the client sent stop/eos, wait briefly for Gradium to finish sending end_of_stream.
        if in_task in done and out_task in pending:
            try:
                await asyncio.wait_for(out_task, timeout=15.0)
                pending.discard(out_task)
            except TimeoutError:
                pass
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)


def create_voice_app() -> FastAPI:
    """Standalone FastAPI app exposing the voice router with the repo security baseline."""
    voice_app = FastAPI(title="Site Visit Copilot — Gradium Voice Backend")
    configure_security(voice_app)
    voice_app.include_router(router)

    @voice_app.get("/health")
    def health() -> dict[str, str | bool]:
        return {"ok": True, "voice_engine": "gradium-sdk"}

    return voice_app


app = create_voice_app()
