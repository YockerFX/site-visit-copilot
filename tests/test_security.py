import asyncio
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.clients.gemini import decide, decide_async
from app.config import load_dotenv_file, parse_env_line
from app.security import (
    ALLOWED_UPLOAD_SUFFIXES,
    SECURITY_HEADERS,
    configure_security,
    get_allowed_origins,
    maybe_enable_aikido_zen,
    redact_pii_dict,
    safe_upload_path,
    sniff_media_mime,
    validate_upload_bytes,
)


def _make_app() -> FastAPI:
    app = FastAPI()
    configure_security(app)

    @app.get("/health")
    def health():
        return {"ok": True}

    return app


def test_security_headers_present():
    client = TestClient(_make_app())
    resp = client.get("/health")
    assert resp.status_code == 200
    for header, expected in SECURITY_HEADERS.items():
        assert resp.headers[header] == expected
    assert resp.headers["Permissions-Policy"] == "camera=(self), microphone=(self), geolocation=()"
    assert "Strict-Transport-Security" not in resp.headers


def test_hsts_header_added_for_https():
    client = TestClient(_make_app())
    resp = client.get("/health", headers={"x-forwarded-proto": "https"})
    assert resp.status_code == 200
    assert resp.headers["Strict-Transport-Security"] == "max-age=31536000; includeSubDomains"


def test_cors_explicit_origin_only(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://localhost:5173")
    client = TestClient(_make_app())

    allowed = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"

    blocked = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in blocked.headers


def test_cors_allows_pipeline_headers(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://localhost:5173")
    client = TestClient(_make_app())

    requested = "Authorization, Content-Type, Idempotency-Key, Last-Event-ID, X-Request-Id, X-Client-Surface"
    preflight = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": requested,
        },
    )
    assert preflight.status_code == 200
    allowed_headers = {
        h.strip().lower()
        for h in preflight.headers.get("access-control-allow-headers", "").split(",")
        if h.strip()
    }
    for required in ("idempotency-key", "last-event-id", "x-request-id", "x-client-surface"):
        assert required in allowed_headers


def test_cors_rejects_wildcard(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", "*")
    with pytest.raises(ValueError, match="Wildcard"):
        get_allowed_origins()


def test_safe_upload_path_prevents_traversal(tmp_path: Path):
    target = safe_upload_path(tmp_path, "../../etc/passwd.JPG")
    assert target.parent == tmp_path.resolve()
    assert target.suffix == ".jpg"
    assert "passwd" not in target.name


def test_pdf_and_ogg_allowed_extensions(tmp_path: Path):
    assert ".pdf" in ALLOWED_UPLOAD_SUFFIXES
    assert ".ogg" in ALLOWED_UPLOAD_SUFFIXES
    assert safe_upload_path(tmp_path, "offer_plan.pdf").suffix == ".pdf"
    assert safe_upload_path(tmp_path, "voice_note.ogg").suffix == ".ogg"


@pytest.mark.parametrize("bad_name", ["shell.sh", "payload.py", "page.html", "noext", "._foo.jpg"])
def test_safe_upload_path_rejects_disallowed_extensions(tmp_path: Path, bad_name: str):
    with pytest.raises(ValueError):
        safe_upload_path(tmp_path, bad_name)


def test_verify_bearer_token_case_insensitive_and_ws_mode(monkeypatch):
    from app.security import verify_bearer_token

    monkeypatch.delenv("API_TOKEN", raising=False)
    assert verify_bearer_token("Bearer any", raise_on_unconfigured=False) is False

    monkeypatch.setenv("API_TOKEN", "top-token-123")
    assert verify_bearer_token("Bearer top-token-123") is True
    assert verify_bearer_token("bearer top-token-123") is True
    assert verify_bearer_token("Basic top-token-123") is False
    assert verify_bearer_token("Bearer wrong") is False
    assert verify_bearer_token(None) is False
@pytest.mark.parametrize(
    ("filename", "payload", "expected_mime"),
    [
        ("meter.jpg", b"\xff\xd8\xff\xe0" + b"\x00" * 16, "image/jpeg"),
        ("plan.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 16, "image/png"),
        ("roof.webp", b"RIFF\x24\x00\x00\x00WEBP" + b"\x00" * 8, "image/webp"),
        ("photo.heic", b"\x00\x00\x00\x18ftypheic" + b"\x00" * 12, "image/heic"),
        ("datasheet.pdf", b"%PDF-1.7\n1 0 obj\n", "application/pdf"),
        ("clip.wav", b"RIFF\x24\x00\x00\x00WAVE" + b"\x00" * 8, "audio/wav"),
        ("note.ogg", b"OggS\x00\x02" + b"\x00" * 12, "audio/ogg"),
        ("memo.mp3", b"ID3\x03\x00" + b"\x00" * 12, "audio/mpeg"),
        ("memo_frame.mp3", b"\xff\xfb\x90\x00" + b"\x00" * 12, "audio/mpeg"),
        ("voice.webm", b"\x1a\x45\xdf\xa3" + b"\x00" * 12, "audio/webm"),
    ],
)
def test_sniff_media_mime_valid(filename: str, payload: bytes, expected_mime: str):
    assert sniff_media_mime(payload, filename) == expected_mime
    assert validate_upload_bytes(payload, filename) == expected_mime


def test_sniff_media_mime_rejects_spoofed_html_as_jpg():
    spoofed = b"<html><script>alert('xss')</script></html>"
    with pytest.raises(ValueError, match="Unrecognized"):
        sniff_media_mime(spoofed, "meter_cabinet.jpg")


def test_sniff_media_mime_rejects_extension_mismatch():
    pdf_bytes = b"%PDF-1.7\n%fake-image\n"
    with pytest.raises(ValueError, match="Spoofed or mismatched"):
        sniff_media_mime(pdf_bytes, "meter_cabinet.jpg")


def test_sniff_media_mime_rejects_appledouble_sidecar():
    valid_jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 16
    with pytest.raises(ValueError, match="AppleDouble"):
        sniff_media_mime(valid_jpeg, "._foo.jpg")


def test_validate_upload_bytes_enforces_size_limit():
    valid_jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 100
    with pytest.raises(ValueError, match="maximum allowed size"):
        validate_upload_bytes(valid_jpeg, "small.jpg", max_bytes=32)


def test_redact_pii_dict_scrubs_nested_fields():
    original = {
        "visit_id": "v-101",
        "postal_code": "86150",
        "customer_name": "Max Mustermann",
        "customer_dob": "1975-04-12",
        "email": "max@example.de",
        "nested": {
            "homeowner_name": "Erika Mustermann",
            "street_address": "Maximilianstr. 12",
            "phone": "+49 821 123456",
            "date_of_birth": "1978-01-01",
            "era_bucket": "1969_1978",
        },
        "items": [{"street_address": "Secret 1", "status": "filled"}],
    }
    redacted = redact_pii_dict(original)

    assert redacted["postal_code"] == "86150"
    assert redacted["customer_name"] == "[REDACTED]"
    assert redacted["customer_dob"] == "[REDACTED]"
    assert redacted["email"] == "[REDACTED]"
    assert redacted["nested"]["homeowner_name"] == "[REDACTED]"
    assert redacted["nested"]["street_address"] == "[REDACTED]"
    assert redacted["nested"]["phone"] == "[REDACTED]"
    assert redacted["nested"]["date_of_birth"] == "[REDACTED]"
    assert redacted["nested"]["era_bucket"] == "1969_1978"
    assert redacted["items"][0]["street_address"] == "[REDACTED]"
    assert redacted["items"][0]["status"] == "filled"
    # Original input must not be mutated
    assert original["customer_name"] == "Max Mustermann"


def test_redact_pii_dict_matches_key_patterns():
    payload = {
        "visit_id": "v-202",
        "postal_code": "86150",
        "owner_name": "Erika Example",
        "mobile_phone": "+49 170 5550101",
        "billing_mail": "billing@example.invalid",
        "mailing_addr": "Testweg 9",
        "home_street": "Musterstr. 4",
        "applicant_dob": "1980-05-05",
        "birth_date": "1980-05-05",
        "emergency_contact": "Alex Example",
        "customer_iban": "DE00123456789012345678",
    }
    redacted = redact_pii_dict(payload)

    assert redacted["visit_id"] == "v-202"
    assert redacted["postal_code"] == "86150"
    for key in (
        "owner_name",
        "mobile_phone",
        "billing_mail",
        "mailing_addr",
        "home_street",
        "applicant_dob",
        "birth_date",
        "emergency_contact",
        "customer_iban",
    ):
        assert redacted[key] == "[REDACTED]"


def test_redact_pii_dict_scrubs_free_text_email_and_phone():
    payload = {
        "notes": "Reach out via test.user@example.invalid or +49 821 5550199 before 2026-11-28.",
        "items": ["Callback on 0170-5550123 in postal 86150"],
    }
    redacted = redact_pii_dict(payload)

    assert "test.user@example.invalid" not in redacted["notes"]
    assert "5550199" not in redacted["notes"]
    assert "2026-11-28" in redacted["notes"]
    assert redacted["notes"].count("[REDACTED]") == 2
    assert "5550123" not in redacted["items"][0]
    assert "86150" in redacted["items"][0]
    assert "[REDACTED]" in redacted["items"][0]


def test_maybe_enable_aikido_zen_noop_without_token(monkeypatch):
    monkeypatch.delenv("AIKIDO_TOKEN", raising=False)
    assert maybe_enable_aikido_zen() is False


def test_dotenv_parser_supports_equals_and_colon(tmp_path: Path, monkeypatch):
    assert parse_env_line("MOCK_GEMINI: 1") == ("MOCK_GEMINI", "1")
    assert parse_env_line("ALLOWED_ORIGINS=http://localhost:5173,http://localhost:3000") == (
        "ALLOWED_ORIGINS",
        "http://localhost:5173,http://localhost:3000",
    )
    assert parse_env_line("# comment") is None

    env_file = tmp_path / ".env"
    env_file.write_text(
        "TEST_DOTENV_A=hello\nTEST_DOTENV_B: http://localhost:8123\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("TEST_DOTENV_A", "keep_existing")
    monkeypatch.delenv("TEST_DOTENV_B", raising=False)

    loaded = load_dotenv_file(env_file, override=False)
    assert loaded == 1
    assert "TEST_DOTENV_B" in __import__("os").environ
    assert __import__("os").environ["TEST_DOTENV_A"] == "keep_existing"
    assert __import__("os").environ["TEST_DOTENV_B"] == "http://localhost:8123"


def test_gemini_decide_mock_mode_deterministic(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setattr("app.clients.gemini.CACHE", tmp_path / "gemini_cache")

    questions = {
        "is_sharp": {
            "type": "noul",
            "instructions": "Is the photo sharp and legible?",
        },
        "slot_category": {
            "type": "choice",
            "instructions": "Classify the site visit photo slot.",
            "criteria": {
                "meter_cabinet": "Electrical distribution board / Zaehlerschrank",
                "boiler_room": "Existing heating boiler or basement manifold",
                "outdoor_unit": "Exterior wall or garden placement site",
            },
        },
        "photo_quality": {
            "type": "score",
            "instructions": "Rate photo usability.",
            "criteria": ["Unusable", "Acceptable", "Crisp"],
        },
    }

    res1 = decide("Meter cabinet photo in basement", questions)
    res2 = decide("Meter cabinet photo in basement", questions)

    assert res1 == res2
    assert res1["mock"] is True
    assert res1["usage"]["output_tokens"] == 0
    assert res1["usage"]["total_output_tokens"] == 0

    noul_ans = res1["answers"]["is_sharp"]
    assert noul_ans["type"] == "noul"
    assert 0.01 <= noul_ans["noul"] <= 0.99
    assert noul_ans["confidence"] == pytest.approx(max(noul_ans["noul"], 1.0 - noul_ans["noul"]))

    choice_ans = res1["answers"]["slot_category"]
    assert choice_ans["type"] == "choice"
    assert choice_ans["choice"] in {"meter_cabinet", "boiler_room", "outdoor_unit"}
    assert sum(choice_ans["probabilities"].values()) == pytest.approx(1.0, abs=1e-3)

    score_ans = res1["answers"]["photo_quality"]
    assert score_ans["type"] == "score"
    assert 0.0 <= score_ans["score"] <= 2.0
    assert sum(score_ans["probabilities"].values()) == pytest.approx(1.0, abs=1e-3)

    # Async wrapper parity with semaphore
    async def _run_async():
        sem = asyncio.Semaphore(8)
        return await decide_async("Meter cabinet photo in basement", questions, semaphore=sem)

    res_async = asyncio.run(_run_async())
    assert res_async["answers"] == res1["answers"]
    assert res_async["usage"]["output_tokens"] == 0


def test_redact_pii_dict_keeps_schema_keys_and_nested_structures():
    snapshot = {
        "name": "PV block",
        "filename": "roof.jpg",
        "vnb_name": "Netze BW",
        "meeting_name": "Lindenweg 7",
        "street_twin": {"gitter_id": "1kmN123E456", "share": 0.4},
        "customer_name": "Erika Example",
        "homeowner_phone": "+49 170 5550101",
        "contact": {"email": "erika@example.invalid"},
    }
    out = redact_pii_dict(snapshot)
    for key in ("name", "filename", "vnb_name", "meeting_name"):
        assert out[key] == snapshot[key]
    assert out["street_twin"] == snapshot["street_twin"]
    assert out["customer_name"] == "[REDACTED]"
    assert out["homeowner_phone"] == "[REDACTED]"
    # containers under a PII key are recursed into, never replaced by a string
    assert out["contact"] == {"email": "[REDACTED]"}
