from __future__ import annotations

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.auth import configure_api_auth, require_api_token, verify_bearer_token


def _make_middleware_app() -> FastAPI:
    app = FastAPI()
    configure_api_auth(app)

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/api/visits")
    def list_visits():
        return {"visits": []}

    @app.post("/api/visits")
    def create_visit():
        return {"id": "v1"}

    return app


def _make_dependency_app() -> FastAPI:
    app = FastAPI()

    @app.get("/api/protected", dependencies=[Depends(require_api_token)])
    def protected():
        return {"ok": True}

    return app


def test_verify_bearer_token_uses_constant_time_and_rejects_empty(monkeypatch):
    monkeypatch.delenv("API_TOKEN", raising=False)
    assert verify_bearer_token("Bearer anything") is False
    assert verify_bearer_token("Bearer ") is False

    monkeypatch.setenv("API_TOKEN", "")
    assert verify_bearer_token("Bearer ") is False

    monkeypatch.setenv("API_TOKEN", "test-value-123")
    assert verify_bearer_token(None) is False
    assert verify_bearer_token("Basic test-value-123") is False
    assert verify_bearer_token("Bearer wrong") is False
    assert verify_bearer_token("Bearer test-value-123") is True
    assert verify_bearer_token("bearer test-value-123") is True


def test_api_routes_require_bearer_token_when_unset(monkeypatch):
    monkeypatch.delenv("API_TOKEN", raising=False)
    client = TestClient(_make_middleware_app())

    assert client.get("/health").status_code == 200
    resp = client.get("/api/visits")
    assert resp.status_code == 401
    assert resp.headers.get("www-authenticate") == "Bearer"


def test_api_routes_reject_missing_or_wrong_token_and_allow_valid_token(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "valid-demo-bearer")
    client = TestClient(_make_middleware_app())

    assert client.get("/api/visits").status_code == 401
    assert client.post("/api/visits").status_code == 401
    assert (
        client.get("/api/visits", headers={"Authorization": "Bearer nope"}).status_code == 401
    )

    ok_get = client.get("/api/visits", headers={"Authorization": "Bearer valid-demo-bearer"})
    assert ok_get.status_code == 200
    assert ok_get.json() == {"visits": []}

    ok_post = client.post("/api/visits", headers={"Authorization": "Bearer valid-demo-bearer"})
    assert ok_post.status_code == 200
    assert ok_post.json() == {"id": "v1"}


def test_options_preflight_is_not_blocked_by_auth(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "valid-demo-bearer")
    client = TestClient(_make_middleware_app())
    resp = client.options("/api/visits")
    assert resp.status_code != 401


def test_require_api_token_dependency(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "dep-bearer-xyz")
    client = TestClient(_make_dependency_app())

    assert client.get("/api/protected").status_code == 401
    ok = client.get("/api/protected", headers={"Authorization": "Bearer dep-bearer-xyz"})
    assert ok.status_code == 200
    assert ok.json() == {"ok": True}
