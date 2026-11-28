"""Single entry point to Gradium realtime voice APIs (STT + TTS) via the official `gradium` SDK.

Audio preprocessing uses `numpy` (bundled with `gradium`) + stdlib `wave` for sub-millisecond
stereo->mono downmix, 24 kHz resampling, silence trimming, and 80 ms PCM framing.

Security:
- Never logs transcripts, API keys, or audio bytes (only lengths, latencies, and request IDs).
- Enforces an explicit region host allowlist (EU default, no SSRF).
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import re
import time
import wave
from dataclasses import dataclass

import gradium
import numpy as np

log = logging.getLogger("gradium")

TARGET_SAMPLE_RATE = 24_000
FRAME_SAMPLES = 1_920  # 80 ms at 24 kHz (Gradium ASR native frame size)
SILENCE_RMS_THRESHOLD = 0.004
MAX_TTS_CHARS = 1500

GRADIUM_BASE_URLS: dict[str, str] = {
    "eu": "https://eu.api.gradium.ai/api/",
    "us": "https://us.api.gradium.ai/api/",
    "default": "https://api.gradium.ai/api/",
}

ALLOWED_LANGUAGES: frozenset[str] = frozenset({"de", "en", "fr", "es", "pt", "any"})
ALLOWED_SPEAKERS: frozenset[str] = frozenset({"consultant", "homeowner", "other"})
VOICE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")
DEFAULT_VOICE_ID_DE = "6XwZeudK_gn719g5"  # Ronja (DE)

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
class PreparedAudio:
    input_rate: int
    input_channels: int
    output_rate: int
    frame_samples: int
    frame_count: int
    duration_ms: int
    trimmed_frames: int
    peak: float
    process_ms: float
    pcm_24k: np.ndarray  # 1-D int16 array padded to 80 ms frame boundaries


@dataclass(frozen=True)
class TranscriptSegment:
    segment: int
    speaker: str
    start_s: float
    stop_s: float | None
    text: str


@dataclass(frozen=True)
class TranscriptResult:
    text: str
    segments: tuple[TranscriptSegment, ...]
    language: str
    duration_ms: int
    process_ms: float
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
        prob = float(vad_horizons[-1].get("inactivity_prob", 0.0))
        self._high_steps = self._high_steps + 1 if prob > self.threshold else 0
        return self._high_steps >= self.required_steps

    def reset(self) -> None:
        self._high_steps = 0


def is_mock_mode() -> bool:
    return os.environ.get("MOCK_GRADIUM") == "1"


def gradium_base_url(region: str | None = None) -> str:
    chosen = (region or os.environ.get("GRADIUM_REGION", "eu")).strip().lower()
    url = GRADIUM_BASE_URLS.get(chosen)
    if not url:
        raise ValueError(f"Unsupported GRADIUM_REGION: {chosen!r}")
    return url


def make_gradium_client(*, region: str | None = None) -> gradium.client.GradiumClient:
    """Create a configured official GradiumClient pinned to the chosen region."""
    api_key = os.environ.get("GRADIUM_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GRADIUM_API_KEY is not set (set MOCK_GRADIUM=1 for offline demo mode).")
    return gradium.client.GradiumClient(base_url=gradium_base_url(region), api_key=api_key)


def _decode_pcm_to_mono_f32(raw: bytes, *, channels: int, sampwidth: int) -> np.ndarray:
    if channels not in (1, 2):
        raise ValueError(f"Unsupported channel count: {channels}")
    if sampwidth == 2:
        usable = len(raw) - (len(raw) % (2 * channels))
        arr = np.frombuffer(raw[:usable], dtype="<i2").astype(np.float32) / 32768.0
    elif sampwidth == 1:
        usable = len(raw) - (len(raw) % channels)
        arr = (np.frombuffer(raw[:usable], dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f"Unsupported PCM sample width: {sampwidth * 8}-bit (use 8 or 16-bit PCM).")
    if channels == 2:
        arr = arr.reshape(-1, 2).mean(axis=1)
    return arr


def _parse_audio(audio_bytes: bytes, *, sample_rate: int, channels: int) -> tuple[int, int, np.ndarray]:
    if len(audio_bytes) >= 12 and audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE":
        try:
            with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
                in_rate = wf.getframerate()
                in_channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                if wf.getcomptype() != "NONE":
                    raise ValueError(f"Unsupported compressed WAV type: {wf.getcomptype()!r}")
                raw = wf.readframes(wf.getnframes())
        except wave.Error as exc:
            raise ValueError(f"Invalid WAV file: {exc}") from exc
        if not (8_000 <= in_rate <= 96_000):
            raise ValueError(f"Sample rate out of bounds: {in_rate}")
        return in_rate, in_channels, _decode_pcm_to_mono_f32(raw, channels=in_channels, sampwidth=sampwidth)

    if not (8_000 <= sample_rate <= 96_000):
        raise ValueError("sample_rate must be between 8000 and 96000.")
    if channels not in (1, 2):
        raise ValueError("channels must be 1 or 2.")
    return sample_rate, channels, _decode_pcm_to_mono_f32(audio_bytes, channels=channels, sampwidth=2)


def preprocess_audio_sync(
    audio_bytes: bytes,
    *,
    sample_rate: int = TARGET_SAMPLE_RATE,
    channels: int = 1,
    trim_silence: bool = True,
) -> PreparedAudio:
    """Decode WAV/PCM, resample to 24 kHz mono via numpy, trim silence, and align to 80 ms frames."""
    if not audio_bytes:
        raise ValueError("Audio payload is empty.")

    started = time.perf_counter()
    in_rate, in_channels, mono = _parse_audio(audio_bytes, sample_rate=sample_rate, channels=channels)

    if mono.size > 0 and in_rate != TARGET_SAMPLE_RATE:
        out_len = max(1, round(mono.size * (TARGET_SAMPLE_RATE / in_rate)))
        x_old = np.linspace(0.0, 1.0, num=mono.size, endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=out_len, endpoint=False)
        mono = np.interp(x_new, x_old, mono).astype(np.float32)

    peak = float(np.max(np.abs(mono))) if mono.size else 0.0
    total_frames = (mono.size + FRAME_SAMPLES - 1) // FRAME_SAMPLES
    padded_len = total_frames * FRAME_SAMPLES
    padded = np.zeros(padded_len, dtype=np.float32)
    padded[: mono.size] = mono
    matrix = padded.reshape(total_frames, FRAME_SAMPLES) if total_frames else np.empty((0, FRAME_SAMPLES), dtype=np.float32)

    if trim_silence and total_frames > 0:
        rms_per_frame = np.sqrt(np.mean(matrix * matrix, axis=1))
        active = np.flatnonzero(rms_per_frame >= SILENCE_RMS_THRESHOLD)
        if active.size:
            start_idx = max(0, int(active[0]) - 1)
            end_idx = min(total_frames, int(active[-1]) + 2)
        else:
            start_idx, end_idx = 0, 1
        matrix = matrix[start_idx:end_idx]

    kept_frames = matrix.shape[0]
    trimmed_frames = total_frames - kept_frames
    pcm_24k = np.clip(np.rint(matrix.reshape(-1) * 32767.0), -32768, 32767).astype("<i2")
    duration_ms = (kept_frames * FRAME_SAMPLES * 1000) // TARGET_SAMPLE_RATE
    process_ms = round((time.perf_counter() - started) * 1000.0, 2)

    return PreparedAudio(
        input_rate=in_rate,
        input_channels=in_channels,
        output_rate=TARGET_SAMPLE_RATE,
        frame_samples=FRAME_SAMPLES,
        frame_count=kept_frames,
        duration_ms=duration_ms,
        trimmed_frames=trimmed_frames,
        peak=round(peak, 4),
        process_ms=process_ms,
        pcm_24k=pcm_24k,
    )


async def preprocess_audio(
    audio_bytes: bytes,
    *,
    sample_rate: int = TARGET_SAMPLE_RATE,
    channels: int = 1,
    trim_silence: bool = True,
) -> PreparedAudio:
    """Run audio preprocessing off the event loop so concurrent WebSockets stay responsive."""
    return await asyncio.to_thread(
        preprocess_audio_sync,
        audio_bytes,
        sample_rate=sample_rate,
        channels=channels,
        trim_silence=trim_silence,
    )


def wrap_pcm_to_wav(pcm_bytes: bytes, *, sample_rate: int = 48_000) -> bytes:
    """Wrap raw mono s16le PCM bytes into a standard RIFF/WAVE container."""
    if not (8_000 <= sample_rate <= 96_000):
        raise ValueError("sample_rate must be between 8000 and 96000.")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


async def transcribe_audio(
    audio_bytes: bytes,
    *,
    language: str = "de",
    speaker: str = "consultant",
    sample_rate: int = TARGET_SAMPLE_RATE,
    channels: int = 1,
    keywords: tuple[str, ...] | list[str] | None = None,
    delay_in_frames: int = 12,
    trim_silence: bool = True,
) -> TranscriptResult:
    """Preprocess audio and transcribe via the official Gradium Python SDK (`client.stt`)."""
    lang = language.strip().lower()
    if lang not in ALLOWED_LANGUAGES:
        raise ValueError(f"Unsupported language: {language!r}")
    spk = speaker.strip().lower()
    if spk not in ALLOWED_SPEAKERS:
        raise ValueError(f"Unsupported speaker: {speaker!r}")
    if not (7 <= delay_in_frames <= 48):
        raise ValueError("delay_in_frames must be between 7 and 48.")

    prepared = await preprocess_audio(
        audio_bytes,
        sample_rate=sample_rate,
        channels=channels,
        trim_silence=trim_silence,
    )

    if is_mock_mode():
        segments = tuple(
            TranscriptSegment(segment=i, speaker=spk, start_s=start, stop_s=stop, text=txt)
            for i, (start, stop, txt) in enumerate(MOCK_TRANSCRIPT_SEGMENTS)
        )
        log.info(
            "gradium stt engine=mock frames=%d duration_ms=%d process_ms=%.2f",
            prepared.frame_count,
            prepared.duration_ms,
            prepared.process_ms,
        )
        return TranscriptResult(
            text=" ".join(s.text for s in segments),
            segments=segments,
            language=lang,
            duration_ms=prepared.duration_ms,
            process_ms=prepared.process_ms,
            frame_count=prepared.frame_count,
            trimmed_frames=prepared.trimmed_frames,
            residency="mock",
            request_id=None,
            engine="mock",
        )

    region = os.environ.get("GRADIUM_REGION", "eu").strip().lower()
    client = make_gradium_client(region=region)
    boost_words = list(keywords if keywords is not None else SITE_VISIT_KEYWORDS_DE)[:500]
    setup = {
        "model_name": "default",
        "input_format": "pcm",
        "json_config": {
            "language": lang,
            "delay_in_frames": delay_in_frames,
            "keywords": {"words": boost_words, "boost": 3},
        },
    }

    sdk_res = await asyncio.wait_for(
        client.stt(setup, prepared.pcm_24k, sample_rate=TARGET_SAMPLE_RATE),
        timeout=60.0,
    )
    segments = tuple(
        TranscriptSegment(
            segment=i,
            speaker=spk,
            start_s=float(item.start_s),
            stop_s=float(item.stop_s),
            text=item.text.strip(),
        )
        for i, item in enumerate(sdk_res.text_with_timestamps)
        if item.text.strip()
    )
    residency = f"region={region}"
    log.info(
        "gradium stt engine=gradium-sdk request_id=%s region=%s frames=%d segments=%d process_ms=%.2f",
        sdk_res.request_id,
        region,
        prepared.frame_count,
        len(segments),
        prepared.process_ms,
    )
    return TranscriptResult(
        text=sdk_res.text.strip(),
        segments=segments,
        language=lang,
        duration_ms=prepared.duration_ms,
        process_ms=prepared.process_ms,
        frame_count=prepared.frame_count,
        trimmed_frames=prepared.trimmed_frames,
        residency=residency,
        request_id=sdk_res.request_id,
        engine="gradium-sdk",
    )


async def synthesize_speech(
    text: str,
    *,
    voice_id: str | None = None,
    language: str = "de",
) -> SynthesizedAudio:
    """Synthesize spoken copilot reply via the official Gradium Python SDK (`client.tts`)."""
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("TTS text must not be empty.")
    if len(cleaned) > MAX_TTS_CHARS:
        raise ValueError(f"TTS text exceeds {MAX_TTS_CHARS} character limit.")

    chosen_voice = (voice_id or os.environ.get("GRADIUM_VOICE_ID") or DEFAULT_VOICE_ID_DE).strip()
    if not VOICE_ID_RE.match(chosen_voice):
        raise ValueError("Invalid voice_id format.")

    if is_mock_mode():
        sample_rate = 48_000
        wav_bytes = wrap_pcm_to_wav(b"\x00\x00" * (sample_rate // 5), sample_rate=sample_rate)
        log.info("gradium tts engine=mock chars=%d wav_bytes=%d", len(cleaned), len(wav_bytes))
        return SynthesizedAudio(
            wav_bytes=wav_bytes,
            sample_rate=sample_rate,
            residency="mock",
            request_id=None,
            engine="mock",
        )

    region = os.environ.get("GRADIUM_REGION", "eu").strip().lower()
    client = make_gradium_client(region=region)
    setup: dict = {
        "model_name": "default",
        "voice_id": chosen_voice,
        "output_format": "wav",
    }
    if language == "de":
        setup["json_config"] = {"rewrite_rules": "de"}

    sdk_res = await asyncio.wait_for(client.tts(setup, cleaned), timeout=30.0)
    sample_rate = int(sdk_res.sample_rate or 48_000)
    log.info(
        "gradium tts engine=gradium-sdk request_id=%s region=%s chars=%d wav_bytes=%d",
        sdk_res.request_id,
        region,
        len(cleaned),
        len(sdk_res.raw_data),
    )
    return SynthesizedAudio(
        wav_bytes=sdk_res.raw_data,
        sample_rate=sample_rate,
        residency=f"region={region}",
        request_id=sdk_res.request_id,
        engine="gradium-sdk",
    )


def build_copilot_reply(utterance: str, missing_slots: list[str] | None = None) -> str:
    """Build a short German copilot voice reply (max 2 sentences) for on-site guidance.

    ponytail: deterministic rule check keeps live turn-taking sub-second without an extra LLM hop.
    """
    low = utterance.lower()
    slots = [s.strip() for s in (missing_slots or []) if s and s.strip()]

    if "asbest" in low or "faserzement" in low:
        prefix = "Achtung, möglicher Asbest-Hinweis notiert."
    elif "schraubsicherung" in low or ("alt" in low and "zähler" in low):
        prefix = "Verstanden, alten Zählerschrank habe ich markiert."
    else:
        prefix = "Verstanden, habe ich notiert."

    if slots:
        return f"{prefix} Foto vom {slots[0]} fehlt noch."
    return f"{prefix} Alle Pflichtfotos sind komplett."
