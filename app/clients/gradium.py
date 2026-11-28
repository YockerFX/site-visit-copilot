"""Single entry point to Gradium realtime voice APIs (STT + TTS) with Rust audio preprocessing.

All heavy PCM/WAV decoding, stereo-to-mono downmix, 24 kHz linear resampling, silence trimming,
80 ms framing, and base64 encoding run in the zero-dependency Rust binary (`rust/voice-engine`).
WebSocket transport uses the already-installed `websockets` package against Gradium's EU endpoints.

Security:
- Never logs transcripts, API keys, or audio bytes (only lengths, latencies, and request IDs).
- Rejects untrusted hosts (strict region allowlist) and never invokes a shell for the Rust binary.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import websockets

log = logging.getLogger("gradium")

REPO_ROOT = Path(__file__).resolve().parents[2]
RUST_ENGINE_RELEASE = REPO_ROOT / "rust" / "voice-engine" / "target" / "release" / "voice-engine"
RUST_ENGINE_DEBUG = REPO_ROOT / "rust" / "voice-engine" / "target" / "debug" / "voice-engine"

GRADIUM_HOSTS: dict[str, str] = {
    "eu": "eu.api.gradium.ai",
    "us": "us.api.gradium.ai",
    "default": "api.gradium.ai",
}

ALLOWED_LANGUAGES: frozenset[str] = frozenset({"de", "en", "fr", "es", "pt", "any"})
VOICE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")
DEFAULT_VOICE_ID_DE = "6XwZeudK_gn719g5"  # Ronja (DE)
MAX_TTS_CHARS = 1500

# German HVAC/solar site-visit jargon boosted on Gradium STT (max 500 words, boost -6..6).
SITE_VISIT_KEYWORDS_DE: tuple[str, ...] = (
    "Hausanschlusskasten",
    "Zählerschrank",
    "Wärmepumpe",
    "Durchlauferhitzer",
    "Gaskessel",
    "Faserzement",
    "Asbest",
    "Reonic",
    "Schraubsicherung",
    "Heizungskeller",
)

# Deterministic demo fallback when MOCK_GRADIUM=1 (matches Lindenweg 7 demo script).
MOCK_TRANSCRIPT_SEGMENTS: tuple[tuple[float, float, str], ...] = (
    (0.0, 2.4, "Kunde möchte eine Wärmepumpe, Warmwasser läuft über einen kleinen Durchlauferhitzer."),
    (2.4, 4.6, "Zählerschrank hat alte Schraubsicherungen, Hausanschlusskasten habe ich noch nicht fotografiert."),
)


@dataclass(frozen=True)
class PreparedFrame:
    idx: int
    rms: float
    audio_b64: str


@dataclass(frozen=True)
class PreparedAudio:
    input_rate: int
    input_channels: int
    output_rate: int
    frame_samples: int
    frame_count: int
    duration_ms: int
    trimmed_frames: int
    peak: float
    process_us: int
    frames: tuple[PreparedFrame, ...]


@dataclass(frozen=True)
class TranscriptSegment:
    segment: int
    start_s: float
    stop_s: float | None
    text: str


@dataclass(frozen=True)
class TranscriptResult:
    text: str
    segments: tuple[TranscriptSegment, ...]
    language: str
    duration_ms: int
    rust_process_us: int
    frame_count: int
    trimmed_frames: int
    residency: str
    request_id: str | None
    engine: str


@dataclass(frozen=True)
class SynthesizedAudio:
    wav_bytes: bytes
    sample_rate: int
    residency: str
    request_id: str | None
    engine: str


class SemanticVadTracker:
    """Tracks Gradium STT semantic VAD horizon probabilities to detect end-of-turn."""

    def __init__(self, *, threshold: float = 0.5, required_steps: int = 3) -> None:
        self.threshold = threshold
        self.required_steps = required_steps
        self._high_steps = 0

    def observe(self, vad_horizons: list[dict] | None) -> bool:
        """Return True once inactivity_prob exceeds threshold for required_steps in a row."""
        if not vad_horizons:
            self._high_steps = 0
            return False
        last = vad_horizons[-1]
        prob = float(last.get("inactivity_prob", 0.0))
        if prob > self.threshold:
            self._high_steps += 1
        else:
            self._high_steps = 0
        return self._high_steps >= self.required_steps

    def reset(self) -> None:
        self._high_steps = 0


def is_mock_mode() -> bool:
    return os.environ.get("MOCK_GRADIUM") == "1"


def gradium_ws_url(kind: Literal["asr", "tts"], region: str | None = None) -> str:
    chosen = (region or os.environ.get("GRADIUM_REGION", "eu")).strip().lower()
    host = GRADIUM_HOSTS.get(chosen)
    if not host:
        raise ValueError(f"Unsupported GRADIUM_REGION: {chosen!r}")
    return f"wss://{host}/api/speech/{kind}"


def find_voice_engine_binary() -> Path:
    """Locate the compiled Rust voice-engine binary inside the repository."""
    for candidate in (RUST_ENGINE_RELEASE, RUST_ENGINE_DEBUG):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    raise RuntimeError(
        "Rust voice-engine binary not found. Build it with: "
        "cargo build --release --manifest-path rust/voice-engine/Cargo.toml"
    )


async def preprocess_audio(
    audio_bytes: bytes,
    *,
    sample_rate: int = 24_000,
    channels: int = 1,
    trim_silence: bool = True,
) -> PreparedAudio:
    """Decode WAV/PCM, resample to 24 kHz mono, slice 80 ms frames, and base64-encode in Rust."""
    if not audio_bytes:
        raise ValueError("Audio payload is empty.")
    if not (8_000 <= sample_rate <= 96_000):
        raise ValueError("sample_rate must be between 8000 and 96000.")
    if channels not in (1, 2):
        raise ValueError("channels must be 1 or 2.")

    binary = find_voice_engine_binary()
    argv = [str(binary), "prep", "--rate", str(sample_rate), "--channels", str(channels)]
    if trim_silence:
        argv.append("--trim-silence")

    proc = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await asyncio.wait_for(proc.communicate(audio_bytes), timeout=15.0)
    if proc.returncode != 0:
        err = stderr.decode("utf-8", errors="replace").strip() or "unknown error"
        raise ValueError(f"Audio preprocessing failed: {err}")

    meta: dict | None = None
    frames: list[PreparedFrame] = []
    for raw_line in stdout.splitlines():
        if not raw_line:
            continue
        item = json.loads(raw_line)
        kind = item.get("type")
        if kind == "meta":
            meta = item
        elif kind == "frame":
            frames.append(
                PreparedFrame(
                    idx=int(item["idx"]),
                    rms=float(item["rms"]),
                    audio_b64=str(item["audio"]),
                )
            )

    if meta is None:
        raise RuntimeError("voice-engine produced no metadata line.")

    return PreparedAudio(
        input_rate=int(meta["input_rate"]),
        input_channels=int(meta["input_channels"]),
        output_rate=int(meta["output_rate"]),
        frame_samples=int(meta["frame_samples"]),
        frame_count=int(meta["frame_count"]),
        duration_ms=int(meta["duration_ms"]),
        trimmed_frames=int(meta["trimmed_frames"]),
        peak=float(meta["peak"]),
        process_us=int(meta["process_us"]),
        frames=tuple(frames),
    )


async def wrap_pcm_to_wav(pcm_bytes: bytes, *, sample_rate: int = 48_000) -> bytes:
    """Wrap raw mono s16le PCM bytes into a standard RIFF/WAVE container via Rust."""
    if not (8_000 <= sample_rate <= 96_000):
        raise ValueError("sample_rate must be between 8000 and 96000.")
    binary = find_voice_engine_binary()
    proc = await asyncio.create_subprocess_exec(
        str(binary),
        "wrap-wav",
        "--rate",
        str(sample_rate),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await asyncio.wait_for(proc.communicate(pcm_bytes), timeout=10.0)
    if proc.returncode != 0:
        err = stderr.decode("utf-8", errors="replace").strip() or "unknown error"
        raise RuntimeError(f"WAV wrapping failed: {err}")
    return stdout


def _require_api_key() -> str:
    key = os.environ.get("GRADIUM_API_KEY", "").strip()
    if not key:
        raise RuntimeError("GRADIUM_API_KEY is not set (set MOCK_GRADIUM=1 for offline demo mode).")
    return key


async def transcribe_audio(
    audio_bytes: bytes,
    *,
    language: str = "de",
    sample_rate: int = 24_000,
    channels: int = 1,
    keywords: tuple[str, ...] | list[str] | None = None,
    delay_in_frames: int = 12,
    trim_silence: bool = True,
) -> TranscriptResult:
    """Preprocess audio in Rust and transcribe via Gradium realtime ASR WebSocket."""
    lang = language.strip().lower()
    if lang not in ALLOWED_LANGUAGES:
        raise ValueError(f"Unsupported language: {language!r}")
    if not (7 <= delay_in_frames <= 48):
        raise ValueError("delay_in_frames must be between 7 and 48.")

    # Always run Rust preprocessing so DSP & framing are exercised in both live and mock modes.
    prepared = await preprocess_audio(
        audio_bytes,
        sample_rate=sample_rate,
        channels=channels,
        trim_silence=trim_silence,
    )

    if is_mock_mode():
        segments = tuple(
            TranscriptSegment(segment=i, start_s=start, stop_s=stop, text=txt)
            for i, (start, stop, txt) in enumerate(MOCK_TRANSCRIPT_SEGMENTS)
        )
        log.info(
            "gradium stt engine=rust-mock frames=%d duration_ms=%d rust_us=%d",
            prepared.frame_count,
            prepared.duration_ms,
            prepared.process_us,
        )
        return TranscriptResult(
            text=" ".join(s.text for s in segments),
            segments=segments,
            language=lang,
            duration_ms=prepared.duration_ms,
            rust_process_us=prepared.process_us,
            frame_count=prepared.frame_count,
            trimmed_frames=prepared.trimmed_frames,
            residency="mock",
            request_id=None,
            engine="rust-mock",
        )

    api_key = _require_api_key()
    ws_url = gradium_ws_url("asr")
    boost_words = list(keywords if keywords is not None else SITE_VISIT_KEYWORDS_DE)[:500]
    setup_msg = {
        "type": "setup",
        "model_name": "default",
        "input_format": "pcm",
        "json_config": {
            "language": lang,
            "delay_in_frames": delay_in_frames,
            "keywords": {"words": boost_words, "boost": 3},
        },
    }

    segments: list[TranscriptSegment] = []
    residency = "unknown"
    request_id: str | None = None

    async with websockets.connect(
        ws_url,
        additional_headers={"x-api-key": api_key},
        open_timeout=10,
        close_timeout=5,
        max_size=4 * 1024 * 1024,
    ) as ws:
        await ws.send(json.dumps(setup_msg))
        ready_raw = await asyncio.wait_for(ws.recv(), timeout=10.0)
        ready = json.loads(ready_raw)
        if ready.get("type") == "error":
            raise RuntimeError(f"Gradium STT setup error: {ready.get('message', 'unknown')}")
        if ready.get("type") != "ready":
            raise RuntimeError(f"Unexpected Gradium STT handshake message: {ready.get('type')!r}")
        residency = str(ready.get("residency", "unknown"))
        request_id = ready.get("request_id")

        async def sender() -> None:
            for frame in prepared.frames:
                await ws.send(json.dumps({"type": "audio", "audio": frame.audio_b64}))
            await ws.send(json.dumps({"type": "end_of_stream"}))

        async def receiver() -> None:
            async for raw in ws:
                msg = json.loads(raw)
                mtype = msg.get("type")
                if mtype == "text":
                    text_val = str(msg.get("text", "")).strip()
                    if text_val:
                        segments.append(
                            TranscriptSegment(
                                segment=len(segments),
                                start_s=float(msg.get("start_s", 0.0)),
                                stop_s=None,
                                text=text_val,
                            )
                        )
                elif mtype == "end_text" and segments:
                    prev = segments[-1]
                    segments[-1] = TranscriptSegment(
                        segment=prev.segment,
                        start_s=prev.start_s,
                        stop_s=float(msg.get("stop_s", prev.start_s)),
                        text=prev.text,
                    )
                elif mtype == "error":
                    raise RuntimeError(f"Gradium STT error: {msg.get('message', 'unknown')}")
                elif mtype == "end_of_stream":
                    return

        await asyncio.wait_for(asyncio.gather(sender(), receiver()), timeout=60.0)

    log.info(
        "gradium stt engine=rust-gradium request_id=%s residency=%s frames=%d segments=%d rust_us=%d",
        request_id,
        residency,
        prepared.frame_count,
        len(segments),
        prepared.process_us,
    )
    return TranscriptResult(
        text=" ".join(s.text for s in segments).strip(),
        segments=tuple(segments),
        language=lang,
        duration_ms=prepared.duration_ms,
        rust_process_us=prepared.process_us,
        frame_count=prepared.frame_count,
        trimmed_frames=prepared.trimmed_frames,
        residency=residency,
        request_id=request_id,
        engine="rust-gradium",
    )


async def synthesize_speech(
    text: str,
    *,
    voice_id: str | None = None,
    language: str = "de",
) -> SynthesizedAudio:
    """Synthesize spoken copilot reply via Gradium TTS WebSocket and wrap to WAV in Rust."""
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("TTS text must not be empty.")
    if len(cleaned) > MAX_TTS_CHARS:
        raise ValueError(f"TTS text exceeds {MAX_TTS_CHARS} character limit.")

    chosen_voice = (voice_id or os.environ.get("GRADIUM_VOICE_ID") or DEFAULT_VOICE_ID_DE).strip()
    if not VOICE_ID_RE.match(chosen_voice):
        raise ValueError("Invalid voice_id format.")

    if is_mock_mode():
        # 200 ms of quiet 48 kHz mono PCM wrapped through Rust voice-engine so response is valid WAV.
        sample_rate = 48_000
        pcm_bytes = b"\x00\x00" * (sample_rate // 5)
        wav_bytes = await wrap_pcm_to_wav(pcm_bytes, sample_rate=sample_rate)
        log.info("gradium tts engine=rust-mock chars=%d wav_bytes=%d", len(cleaned), len(wav_bytes))
        return SynthesizedAudio(
            wav_bytes=wav_bytes,
            sample_rate=sample_rate,
            residency="mock",
            request_id=None,
            engine="rust-mock",
        )

    api_key = _require_api_key()
    ws_url = gradium_ws_url("tts")
    setup_msg: dict = {
        "type": "setup",
        "model_name": "default",
        "voice_id": chosen_voice,
        "output_format": "pcm",
    }
    if language == "de":
        setup_msg["json_config"] = {"rewrite_rules": "de"}

    pcm_chunks: list[bytes] = []
    sample_rate = 48_000
    residency = "unknown"
    request_id: str | None = None

    async with websockets.connect(
        ws_url,
        additional_headers={"x-api-key": api_key},
        open_timeout=10,
        close_timeout=5,
        max_size=8 * 1024 * 1024,
    ) as ws:
        await ws.send(json.dumps(setup_msg))
        ready_raw = await asyncio.wait_for(ws.recv(), timeout=10.0)
        ready = json.loads(ready_raw)
        if ready.get("type") == "error":
            raise RuntimeError(f"Gradium TTS setup error: {ready.get('message', 'unknown')}")
        if ready.get("type") != "ready":
            raise RuntimeError(f"Unexpected Gradium TTS handshake message: {ready.get('type')!r}")
        sample_rate = int(ready.get("sample_rate", 48_000))
        residency = str(ready.get("residency", "unknown"))
        request_id = ready.get("request_id")

        await ws.send(json.dumps({"type": "text", "text": cleaned}))
        await ws.send(json.dumps({"type": "end_of_stream"}))

        async def receiver() -> None:
            async for raw in ws:
                msg = json.loads(raw)
                mtype = msg.get("type")
                if mtype == "audio":
                    b64_chunk = msg.get("audio")
                    if b64_chunk:
                        pcm_chunks.append(base64.b64decode(b64_chunk))
                elif mtype == "error":
                    raise RuntimeError(f"Gradium TTS error: {msg.get('message', 'unknown')}")
                elif mtype == "end_of_stream":
                    return

        await asyncio.wait_for(receiver(), timeout=30.0)

    wav_bytes = await wrap_pcm_to_wav(b"".join(pcm_chunks), sample_rate=sample_rate)
    log.info(
        "gradium tts engine=rust-gradium request_id=%s residency=%s chars=%d wav_bytes=%d",
        request_id,
        residency,
        len(cleaned),
        len(wav_bytes),
    )
    return SynthesizedAudio(
        wav_bytes=wav_bytes,
        sample_rate=sample_rate,
        residency=residency,
        request_id=request_id,
        engine="rust-gradium",
    )


def build_copilot_reply(utterance: str, missing_slots: list[str] | None = None) -> str:
    """Build a short German copilot voice reply (max 2 sentences) for on-site guidance.

    ponytail: deterministic rule check keeps live turn-taking sub-second without an extra LLM hop.
    """
    low = utterance.lower()
    slots = [s.strip() for s in (missing_slots or []) if s and s.strip()]

    if "asbest" in low or "faserzement" in low:
        prefix = "Achtung, möglicher Asbest-Hinweis notiert."
    elif "schraubsicherung" in low or "alt" in low and "zähler" in low:
        prefix = "Verstanden, alten Zählerschrank habe ich markiert."
    else:
        prefix = "Verstanden, habe ich notiert."

    if slots:
        return f"{prefix} Foto vom {slots[0]} fehlt noch."
    return f"{prefix} Alle Pflichtfotos sind komplett."
