from __future__ import annotations

from fractions import Fraction
from io import BytesIO
from pathlib import Path

import pillow_heif
import pytest
from PIL import ExifTags, Image

from app.uploads import (
    UploadTooLargeError,
    UploadValidationError,
    detect_media_type,
    erase_visit_data,
    get_max_upload_bytes,
    validate_audio_upload,
)


def _jpeg_with_gps_exif() -> bytes:
    img = Image.new("RGB", (64, 48), color=(20, 120, 200))
    exif = Image.Exif()
    exif[ExifTags.Base.Make] = "Apple"
    exif[ExifTags.Base.Model] = "iPhone 16"
    exif[ExifTags.Base.DateTimeOriginal] = "2026:11:28 12:00:00"
    # GPS IFD tag (0x8825) with latitude/longitude entries
    exif[ExifTags.IFD.GPSInfo] = {
        1: "N",
        2: (Fraction(52, 1), Fraction(31, 1), Fraction(12, 1)),
        3: "E",
        4: (Fraction(13, 1), Fraction(24, 1), Fraction(18, 1)),
    }
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _png_rgba_bytes() -> bytes:
    img = Image.new("RGBA", (32, 32), color=(255, 0, 0, 128))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _heic_with_exif_bytes() -> bytes:
    img = Image.new("RGB", (40, 30), color=(40, 180, 90))
    exif = Image.Exif()
    exif[ExifTags.Base.Make] = "Apple"
    exif[ExifTags.IFD.GPSInfo] = {1: "N", 2: (Fraction(52, 1), Fraction(31, 1), Fraction(0, 1))}
    heif_file = pillow_heif.from_pillow(img)
    buf = BytesIO()
    heif_file.save(buf, format="HEIF", exif=exif.tobytes())
    return buf.getvalue()








def test_magic_bytes_detection_ignores_extension():
    assert detect_media_type(_jpeg_with_gps_exif()) == "image/jpeg"
    assert detect_media_type(_png_rgba_bytes()) == "image/png"
    assert detect_media_type(_heic_with_exif_bytes()) == "image/heic"
    assert detect_media_type(b"RIFF\x00\x00\x00\x00WAVEfmt ") == "audio/wav"
    assert detect_media_type(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "image/webp"
    assert detect_media_type(b"\x1a\x45\xdf\xa3\x01\x00") == "audio/webm"
    assert detect_media_type(b"\x00\x00\x00\x18ftypM4A \x00\x00") == "audio/mp4"
    assert detect_media_type(b"ID3\x04\x00\x00") == "audio/mpeg"






def test_max_upload_mb_env_and_size_limit(monkeypatch):
    monkeypatch.delenv("MAX_UPLOAD_MB", raising=False)
    assert get_max_upload_bytes() == 15 * 1024 * 1024

    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    assert get_max_upload_bytes() == 1024 * 1024



def test_validate_audio_upload_magic_bytes_and_size(monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    wav_payload = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 16
    data, mime, suffix = validate_audio_upload(wav_payload)
    assert data == wav_payload
    assert mime == "audio/wav"
    assert suffix == ".wav"

    with pytest.raises(UploadValidationError):
        validate_audio_upload(_png_rgba_bytes())

    with pytest.raises(UploadTooLargeError):
        validate_audio_upload(b"ID3" + b"\x00" * (1024 * 1024))


def test_erase_visit_data_removes_all_artifacts_and_blocks_traversal(tmp_path: Path):
    visit_dir = tmp_path / "visit-123"
    (visit_dir / "photos").mkdir(parents=True)
    (visit_dir / "photos" / "p1.jpg").write_bytes(b"img")
    (visit_dir / "transcript.json").write_text('{"text": "hi"}')
    (visit_dir / "result.json").write_text('{"items": {}}')
    flat_file = tmp_path / "visit-123.json"
    flat_file.write_text('{"id": "visit-123"}')

    other_dir = tmp_path / "visit-999"
    other_dir.mkdir()
    (other_dir / "keep.txt").write_text("keep")

    assert erase_visit_data("visit-123", tmp_path) is True
    assert not visit_dir.exists()
    assert not flat_file.exists()
    assert (other_dir / "keep.txt").exists()
    assert erase_visit_data("visit-123", tmp_path) is False

    with pytest.raises(ValueError, match="Invalid visit_id"):
        erase_visit_data("../visit-999", tmp_path)
    assert (other_dir / "keep.txt").exists()



