from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.security import (
    SECURITY_HEADERS,
    configure_security,
    get_allowed_origins,
    safe_upload_path,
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
    assert "Strict-Transport-Security" not in resp.headers


@pytest.mark.parametrize("path", ["/docs", "/redoc"])
def test_csp_skipped_for_docs_paths(path: str):
    client = TestClient(_make_app())
    resp = client.get(path)
    assert resp.status_code == 200
    assert "content-security-policy" not in {k.lower() for k in resp.headers}
    for header, expected in SECURITY_HEADERS.items():
        if header != "Content-Security-Policy":
            assert resp.headers[header] == expected


def test_hsts_header_added_for_https():
    client = TestClient(_make_app())
    resp = client.get("/health", headers={"x-forwarded-proto": "https"})
    assert resp.status_code == 200
    assert resp.headers["Strict-Transport-Security"] == "max-age=31536000; includeSubDomains"


def test_cors_explicit_origin_only_without_credentials(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://localhost:5173")
    client = TestClient(_make_app())

    allowed = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-credentials" not in allowed.headers

    blocked = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in blocked.headers


def test_cors_rejects_wildcard(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", "*")
    with pytest.raises(ValueError, match="Wildcard"):
        get_allowed_origins()


def test_safe_upload_path_prevents_traversal(tmp_path: Path):
    target = safe_upload_path(tmp_path, "../../etc/passwd.JPG")
    assert target.parent == tmp_path.resolve()
    assert target.suffix == ".jpg"
    assert "passwd" not in target.name


@pytest.mark.parametrize("bad_name", ["shell.sh", "payload.py", "page.html", "noext"])
def test_safe_upload_path_rejects_disallowed_extensions(tmp_path: Path, bad_name: str):
    with pytest.raises(ValueError, match="Unsupported upload extension"):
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
