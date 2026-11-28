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
DEFAULT_VOICE_ID_EN = "vjFyp2BcCyTlUmYb"  # Everly (EN, verified on eu.api.gradium.ai)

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

# English HVAC/solar site-visit jargon boosted on Gradium STT for English pitch/demos.
SITE_VISIT_KEYWORDS_EN: tuple[str, ...] = (
    "house connection box",
    "meter cabinet",
    "heat pump",
    "instantaneous water heater",
    "hot water storage tank",
    "gas boiler",
    "fiber cement",
    "asbestos",
    "Reonic",
    "screw fuses",
    "scaffolding",
    "Frankfurt pan tile",
    "kWp",
    "EEBUS",
)


def keywords_for_language(language: str) -> tuple[str, ...]:
    return SITE_VISIT_KEYWORDS_EN if language.strip().lower() == "en" else SITE_VISIT_KEYWORDS_DE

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


_CLIENT_CACHE: dict[tuple[object, str, str], gradium.client.GradiumClient] = {}
_MAX_CLIENT_CACHE_ENTRIES = 8


def make_gradium_client(*, region: str | None = None) -> gradium.client.GradiumClient:
    """Create or reuse a configured official GradiumClient pinned to the chosen region."""
    api_key = os.environ.get("GRADIUM_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GRADIUM_API_KEY is not set (set MOCK_GRADIUM=1 for offline demo mode).")
    base_url = gradium_base_url(region)
    client_cls = gradium.client.GradiumClient
    cache_key = (client_cls, base_url, api_key)
    cached = _CLIENT_CACHE.get(cache_key)
    if cached is not None:
        return cached
    if len(_CLIENT_CACHE) >= _MAX_CLIENT_CACHE_ENTRIES:
        _CLIENT_CACHE.clear()
    client = client_cls(base_url=base_url, api_key=api_key)
    _CLIENT_CACHE[cache_key] = client
    return client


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


def _resample_mono_to_24k(
    audio_bytes: bytes,
    *,
    sample_rate: int = TARGET_SAMPLE_RATE,
    channels: int = 1,
) -> tuple[int, int, np.ndarray]:
    if not audio_bytes:
        raise ValueError("Audio payload is empty.")
    in_rate, in_channels, mono = _parse_audio(audio_bytes, sample_rate=sample_rate, channels=channels)
    if mono.size > 0 and in_rate != TARGET_SAMPLE_RATE:
        out_len = max(1, round(mono.size * (TARGET_SAMPLE_RATE / in_rate)))
        x_old = np.linspace(0.0, 1.0, num=mono.size, endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=out_len, endpoint=False)
        mono = np.interp(x_new, x_old, mono).astype(np.float32)
    return in_rate, in_channels, mono


def preprocess_pcm_chunk_sync(
    audio_bytes: bytes,
    *,
    sample_rate: int = TARGET_SAMPLE_RATE,
    channels: int = 1,
) -> np.ndarray:
    """Decode WAV/PCM and resample to unpadded 24 kHz mono s16le for streaming WebSockets."""
    _, _, mono = _resample_mono_to_24k(audio_bytes, sample_rate=sample_rate, channels=channels)
    return np.clip(np.rint(mono * 32767.0), -32768, 32767).astype("<i2")


async def preprocess_pcm_chunk(
    audio_bytes: bytes,
    *,
    sample_rate: int = TARGET_SAMPLE_RATE,
    channels: int = 1,
) -> np.ndarray:
    """Run unpadded streaming chunk preprocessing off the event loop."""
    return await asyncio.to_thread(
        preprocess_pcm_chunk_sync,
        audio_bytes,
        sample_rate=sample_rate,
        channels=channels,
    )


def pad_pcm_frame(pcm: np.ndarray) -> np.ndarray:
    """Zero-pad a trailing live PCM buffer to the next 80 ms Gradium frame boundary."""
    if pcm.size == 0:
        return np.empty(0, dtype="<i2")
    rem = pcm.size % FRAME_SAMPLES
    if rem == 0:
        return pcm.astype("<i2", copy=False)
    pad = np.zeros(FRAME_SAMPLES - rem, dtype="<i2")
    return np.concatenate((pcm.astype("<i2", copy=False), pad))


def preprocess_audio_sync(
    audio_bytes: bytes,
    *,
    sample_rate: int = TARGET_SAMPLE_RATE,
    channels: int = 1,
    trim_silence: bool = True,
) -> PreparedAudio:
    """Decode WAV/PCM, resample to 24 kHz mono via numpy, trim silence, and align to 80 ms frames."""
    started = time.perf_counter()
    in_rate, in_channels, mono = _resample_mono_to_24k(
        audio_bytes, sample_rate=sample_rate, channels=channels
    )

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
    delay_in_frames: int = 7,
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
    boost_words = list(keywords if keywords is not None else keywords_for_language(lang))[:500]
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

    lang = language.strip().lower()
    if voice_id:
        chosen_voice = voice_id.strip()
    elif lang == "en":
        chosen_voice = (os.environ.get("GRADIUM_VOICE_ID_EN") or DEFAULT_VOICE_ID_EN).strip()
    else:
        chosen_voice = (os.environ.get("GRADIUM_VOICE_ID") or DEFAULT_VOICE_ID_DE).strip()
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
    if lang == "de":
        setup["json_config"] = {"rewrite_rules": "de"}
    elif lang == "en":
        setup["json_config"] = {"rewrite_rules": "en", "padding_bonus": -1.2}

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


def build_copilot_reply(
    utterance: str,
    missing_slots: list[str] | None = None,
    *,
    updated_count: int = 0,
    missing_photo_slots: list[str] | None = None,
    language: str = "de",
) -> str:
    """Build a short copilot voice reply (max 2 short sentences) in English or German."""
    low = utterance.lower()
    photos = [s.strip() for s in (missing_photo_slots or []) if s and s.strip()]
    slots = [s.strip() for s in (missing_slots or []) if s and s.strip()]

    if language.strip().lower() == "en":
        if "asbest" in low or "fiber cement" in low or "fibre cement" in low or "faserzement" in low:
            prefix = "Warning: possible asbestos noted."
        elif "screw fuse" in low or ("old" in low and "meter" in low) or "schraubsicherung" in low:
            prefix = "Got it, old meter cabinet flagged."
        elif updated_count == 1:
            prefix = "Got it, 1 field saved."
        elif updated_count > 1:
            prefix = f"Got it, {updated_count} fields saved."
        else:
            prefix = "Got it, noted."

        if photos:
            return f"{prefix} Next photo: {photos[0]}."
        if slots:
            if missing_photo_slots is None:
                return f"{prefix} Next photo: {slots[0]}."
            return f"{prefix} Next up: {slots[0]}."
        return f"{prefix} All required photos done."

    if "asbest" in low or "faserzement" in low:
        prefix = "Achtung, möglicher Asbest-Hinweis notiert."
    elif "schraubsicherung" in low or ("alt" in low and "zähler" in low):
        prefix = "Verstanden, alten Zählerschrank habe ich markiert."
    elif updated_count == 1:
        prefix = "Verstanden, ein Feld eingetragen."
    elif updated_count > 1:
        prefix = f"Verstanden, {updated_count} Felder eingetragen."
    else:
        prefix = "Verstanden, habe ich notiert."

    if photos:
        return f"{prefix} Foto vom {photos[0]} fehlt noch."
    if slots:
        # Backward compatibility when caller passes photo slot names via `missing_slots`.
        if missing_photo_slots is None:
            return f"{prefix} Foto vom {slots[0]} fehlt noch."
        return f"{prefix} Als Nächstes fehlt noch {slots[0]}."
    return f"{prefix} Alle Pflichtfotos sind komplett."
