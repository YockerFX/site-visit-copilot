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
