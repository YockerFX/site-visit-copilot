"""Security tests for Task A (#36 bearer auth, #41 EXIF/HEIC/PDF, #39 image bomb, #48 logs)."""

from __future__ import annotations

import logging
import struct
import uuid
import zlib
from fractions import Fraction
from io import BytesIO
from pathlib import Path

import pillow_heif
import pytest
from fastapi.testclient import TestClient
from PIL import ExifTags, Image

from app.adapters.clickhouse_store import ClickHouseStore
from app.main import create_app
from app.pipeline.orchestrator import VisitPipeline


def _make_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    bearer_value: str | None = None,
    enable_docs: str | None = None,
) -> TestClient:
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")
    monkeypatch.setenv("MOCK_GEMINI", "1")
    if bearer_value is None:
        monkeypatch.delenv("API_TOKEN", raising=False)
    else:
        monkeypatch.setenv("API_TOKEN", bearer_value)
    if enable_docs is None:
        monkeypatch.delenv("ENABLE_DOCS", raising=False)
    else:
        monkeypatch.setenv("ENABLE_DOCS", enable_docs)
    store = ClickHouseStore(force_mode="fallback_json")
    pipeline = VisitPipeline(ch_store=store, storage_dir=tmp_path / "visits")
    return TestClient(create_app(pipeline=pipeline))


def _create_visit(client: TestClient, bearer_value: str) -> str:
    resp = client.post(
        "/api/visits",
        json={
            "postal_code": "86150",
            "construction_year": 1975,
            "project_scope": ["pv"],
        },
        headers={"Authorization": f"Bearer {bearer_value}"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["visit_id"]


def _jpeg_with_gps() -> bytes:
    img = Image.new("RGB", (64, 48), color=(30, 120, 210))
    exif = Image.Exif()
    exif[ExifTags.Base.Make] = "Apple"
    exif[ExifTags.IFD.GPSInfo] = {
        1: "N",
        2: (Fraction(52, 1), Fraction(31, 1), Fraction(12, 1)),
        3: "E",
        4: (Fraction(13, 1), Fraction(24, 1), Fraction(18, 1)),
    }
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _heic_with_gps() -> bytes:
    img = Image.new("RGB", (48, 36), color=(50, 170, 90))
    exif = Image.Exif()
    exif[ExifTags.Base.Make] = "Apple"
    exif[ExifTags.IFD.GPSInfo] = {
        1: "N",
        2: (Fraction(52, 1), Fraction(31, 1), Fraction(0, 1)),
    }
    heif_file = pillow_heif.from_pillow(img)
    buf = BytesIO()
    heif_file.save(buf, format="HEIF", exif=exif.tobytes())
    return buf.getvalue()


def _huge_pixel_png(width: int = 7000, height: int = 7000) -> bytes:
    """Build a tiny valid PNG header claiming width x height (> 40M pixels) without allocating a huge buffer."""

    def _chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    idat = zlib.compress(b"\x00")
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def test_auth_protects_api_routes_and_keeps_health_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bearer_value = uuid.uuid4().hex
    client = _make_client(tmp_path, monkeypatch, bearer_value=bearer_value)

    # /api/health is open and returns no internals
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json() == {"ok": True}

    # /api/visits requires valid Bearer token
    assert client.get("/api/visits").status_code == 401
    assert (
        client.get("/api/visits", headers={"Authorization": "Bearer wrong-value"}).status_code
        == 401
    )
    ok = client.get("/api/visits", headers={"Authorization": f"Bearer {bearer_value}"})
    assert ok.status_code == 200
    assert ok.json() == []

    # SSE /events endpoint also requires Bearer token
    visit_id = _create_visit(client, bearer_value)
    assert client.get(f"/api/visits/{visit_id}/events").status_code == 401


def test_auth_fails_closed_and_warns_when_api_token_unset(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING, logger="app.auth"):
        client = _make_client(tmp_path, monkeypatch, bearer_value=None)

    assert any("API_TOKEN" in rec.getMessage() for rec in caplog.records)
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/visits").status_code == 401
    assert client.get("/api/visits", headers={"Authorization": "Bearer anything"}).status_code == 401


def test_docs_disabled_by_default_and_enabled_via_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bearer_value = uuid.uuid4().hex
    client = _make_client(tmp_path, monkeypatch, bearer_value=bearer_value, enable_docs=None)
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.get("/openapi.json").status_code == 404

    client_docs = _make_client(tmp_path, monkeypatch, bearer_value=bearer_value, enable_docs="1")
    assert client_docs.get("/docs").status_code == 200
    assert client_docs.get("/redoc").status_code == 200
    assert client_docs.get("/openapi.json").status_code == 200


def test_photo_gps_stripped_heic_converted_corrupt_415_bomb_413_pdf_attachment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bearer_value = uuid.uuid4().hex
    client = _make_client(tmp_path, monkeypatch, bearer_value=bearer_value)
    headers = {"Authorization": f"Bearer {bearer_value}"}
    visit_id = _create_visit(client, bearer_value)

    # 1. GPS JPEG in -> no GPS/EXIF out
    r_jpg = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("gps.jpg", _jpeg_with_gps(), "image/jpeg")},
        headers=headers,
    )
    assert r_jpg.status_code == 202, r_jpg.text
    jpg_id = r_jpg.json()["photo_id"]
    r_get_jpg = client.get(f"/api/visits/{visit_id}/photos/{jpg_id}", headers=headers)
    assert r_get_jpg.status_code == 200
    with Image.open(BytesIO(r_get_jpg.content)) as out_jpg:
        assert out_jpg.format == "JPEG"
        assert len(out_jpg.getexif()) == 0
        assert out_jpg.getexif().get_ifd(ExifTags.IFD.GPSInfo) == {}

    # 2. HEIC with GPS in -> JPEG out without GPS/EXIF
    r_heic = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("iphone.heic", _heic_with_gps(), "image/heic")},
        headers=headers,
    )
    assert r_heic.status_code == 202, r_heic.text
    heic_meta = r_heic.json()
    assert heic_meta["mime_type"] == "image/jpeg"
    r_get_heic = client.get(
        f"/api/visits/{visit_id}/photos/{heic_meta['photo_id']}", headers=headers
    )
    assert r_get_heic.status_code == 200
    assert r_get_heic.headers["content-type"].startswith("image/jpeg")
    with Image.open(BytesIO(r_get_heic.content)) as out_heic:
        assert out_heic.format == "JPEG"
        assert len(out_heic.getexif()) == 0
        assert out_heic.getexif().get_ifd(ExifTags.IFD.GPSInfo) == {}

    # 3. Corrupt JPEG (valid magic bytes, broken body) -> 415
    r_corrupt = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("broken.jpg", b"\xff\xd8\xff\xe0corrupt-body-bytes", "image/jpeg")},
        headers=headers,
    )
    assert r_corrupt.status_code == 415, r_corrupt.text

    # 4. Huge-pixel PNG (> 40M pixels) -> 413
    r_bomb = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("bomb.png", _huge_pixel_png(7000, 7000), "image/png")},
        headers=headers,
    )
    assert r_bomb.status_code == 413, r_bomb.text

    # 5. PDF kept and served with Content-Disposition: attachment
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
    r_pdf = client.post(
        f"/api/visits/{visit_id}/photos",
        files={"file": ("contract.pdf", pdf_bytes, "application/pdf")},
        headers=headers,
    )
    assert r_pdf.status_code == 202, r_pdf.text
    pdf_id = r_pdf.json()["photo_id"]
    r_get_pdf = client.get(f"/api/visits/{visit_id}/photos/{pdf_id}", headers=headers)
    assert r_get_pdf.status_code == 200
    assert r_get_pdf.headers["content-type"].startswith("application/pdf")
    assert r_get_pdf.headers["content-disposition"].lower().startswith("attachment")
    assert r_get_pdf.content == pdf_bytes


def test_orchestrator_corrupt_state_log_omits_exception_details(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")
    monkeypatch.setenv("MOCK_GEMINI", "1")
    visits_dir = tmp_path / "visits"
    bad_dir = visits_dir / "visit-corrupt-42"
    bad_dir.mkdir(parents=True)
    # Valid JSON that fails Pydantic validation with a synthetic sensitive marker
    (bad_dir / "state.json").write_text(
        '{"visit_id": "visit-corrupt-42", "intake": {"postal_code": "SECRET_MARKER_DO_NOT_LOG"}}',
        encoding="utf-8",
    )

    store = ClickHouseStore(force_mode="fallback_json")
    with caplog.at_level(logging.WARNING, logger="orchestrator"):
        VisitPipeline(ch_store=store, storage_dir=visits_dir)

    messages = [rec.getMessage() for rec in caplog.records]
    assert any("visit-corrupt-42" in m and "ValidationError" in m for m in messages)
    assert all("SECRET_MARKER_DO_NOT_LOG" not in m for m in messages)
