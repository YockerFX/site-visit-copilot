"""Upload validation, EXIF/GPS stripping, and GDPR visit erasure."""

from __future__ import annotations

import os
import re
import shutil
from io import BytesIO
from pathlib import Path

import pillow_heif
from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

pillow_heif.register_heif_opener()

# Guard against decompression bombs on untrusted image uploads.
Image.MAX_IMAGE_PIXELS = 40_000_000

DEFAULT_MAX_UPLOAD_MB = 15
_BYTES_PER_MB = 1024 * 1024
_VISIT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")

IMAGE_MEDIA_TYPES: frozenset[str] = frozenset(
    {"image/jpeg", "image/png", "image/webp", "image/heic"}
)
AUDIO_MEDIA_TYPES: dict[str, str] = {
    "audio/wav": ".wav",
    "audio/mp4": ".m4a",
    "audio/webm": ".webm",
    "audio/mpeg": ".mp3",
}
_HEIC_BRANDS: frozenset[bytes] = frozenset(
    {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1", b"heif"}
)
_MP4_AUDIO_BRANDS: frozenset[bytes] = frozenset({b"M4A ", b"M4B ", b"mp42", b"isom"})


class UploadValidationError(ValueError):
    """Raised when an uploaded file fails type, integrity, or size checks."""


class UploadTooLargeError(UploadValidationError):
    """Raised when an uploaded file exceeds MAX_UPLOAD_MB."""


def get_max_upload_bytes() -> int:
    """Return the maximum permitted upload size in bytes from MAX_UPLOAD_MB."""
    raw = os.environ.get("MAX_UPLOAD_MB", str(DEFAULT_MAX_UPLOAD_MB)).strip()
    try:
        mb = float(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid MAX_UPLOAD_MB value: {raw!r}") from exc
    if mb <= 0:
        raise ValueError("MAX_UPLOAD_MB must be positive.")
    return int(mb * _BYTES_PER_MB)


def detect_media_type(data: bytes) -> str | None:
    """Identify an image or audio MIME type strictly from magic bytes."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF":
        if data[8:12] == b"WEBP":
            return "image/webp"
        if data[8:12] == b"WAVE":
            return "audio/wav"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        brand = data[8:12]
        if brand in _HEIC_BRANDS:
            return "image/heic"
        if brand in _MP4_AUDIO_BRANDS:
            return "audio/mp4"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "audio/webm"
    if data.startswith(b"ID3") or (
        len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0 and (data[1] & 0x06) != 0x00
    ):
        return "audio/mpeg"
    return None


def _check_size(data: bytes, max_bytes: int | None) -> None:
    if not data:
        raise UploadValidationError("Uploaded file is empty.")
    limit = get_max_upload_bytes() if max_bytes is None else max_bytes
    if len(data) > limit:
        raise UploadTooLargeError(f"Upload size {len(data)} bytes exceeds limit of {limit} bytes.")


async def read_bounded_upload(
    upload: UploadFile,
    *,
    max_bytes: int | None = None,
    chunk_size: int = 65_536,
) -> bytes:
    """Read an UploadFile in chunks, aborting before exceeding max_bytes."""
    limit = get_max_upload_bytes() if max_bytes is None else max_bytes
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise UploadTooLargeError(f"Upload size exceeds limit of {limit} bytes.")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise UploadValidationError("Uploaded file is empty.")
    return data


def _to_rgb(img: Image.Image) -> Image.Image:
    if img.mode in ("RGBA", "LA", "PA"):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    if img.mode != "RGB":
        return img.convert("RGB")
    return img


def sanitize_image_upload(
    data: bytes,
    *,
    max_bytes: int | None = None,
    quality: int = 90,
) -> bytes:
    """Validate image magic bytes, strip all EXIF/GPS metadata, and re-encode as JPEG."""
    _check_size(data, max_bytes)
    media_type = detect_media_type(data)
    if media_type not in IMAGE_MEDIA_TYPES:
        raise UploadValidationError(f"Unsupported or unrecognized image type: {media_type!r}")

    max_pixels = Image.MAX_IMAGE_PIXELS or 40_000_000
    try:
        with Image.open(BytesIO(data)) as raw_img:
            width, height = raw_img.size
            if width * height > max_pixels:
                raise UploadTooLargeError(
                    f"Image dimensions {width}x{height} exceed pixel limit ({max_pixels})."
                )
            raw_img.load()
            # Preserve visual orientation from EXIF before stripping all metadata tags.
            oriented = ImageOps.exif_transpose(raw_img)
            rgb = _to_rgb(oriented)
    except Image.DecompressionBombError as exc:
        raise UploadTooLargeError("Image exceeds maximum allowed pixel count.") from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise UploadValidationError("Invalid or corrupted image file.") from exc

    rgb.info.clear()
    out = BytesIO()
    rgb.save(out, format="JPEG", quality=quality)
    return out.getvalue()


def validate_audio_upload(
    data: bytes,
    *,
    max_bytes: int | None = None,
) -> tuple[bytes, str, str]:
    """Validate an audio note upload by size and magic bytes."""
    _check_size(data, max_bytes)
    media_type = detect_media_type(data)
    suffix = AUDIO_MEDIA_TYPES.get(media_type or "")
    if suffix is None or media_type is None:
        raise UploadValidationError(f"Unsupported or unrecognized audio type: {media_type!r}")
    return data, media_type, suffix


def erase_visit_data(visit_id: str, visits_root: Path) -> bool:
    """Delete all stored photos, transcripts, and results for a visit (GDPR erasure)."""
    if not _VISIT_ID_RE.match(visit_id) or ".." in visit_id:
        raise ValueError(f"Invalid visit_id: {visit_id!r}")

    root = visits_root.resolve()
    visit_dir = (root / visit_id).resolve()
    visit_json = (root / f"{visit_id}.json").resolve()
    if not visit_dir.is_relative_to(root) or not visit_json.is_relative_to(root):
        raise ValueError("Resolved visit path escapes visits root directory.")

    removed = False
    if visit_dir.is_dir():
        shutil.rmtree(visit_dir)
        removed = True
    if visit_json.is_file():
        visit_json.unlink()
        removed = True
    return removed
