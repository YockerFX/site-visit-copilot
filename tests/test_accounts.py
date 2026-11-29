from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import accounts
from app.accounts import AccountStore
from app.adapters.clickhouse_store import ClickHouseStore
from app.contracts.ui_views import D1Intake
from app.main import create_app
from app.pipeline.orchestrator import VisitPipeline

SERVICE = "service-token-for-tests"
PW = "correct horse battery"


class Clock:
    def __init__(self) -> None:
        self.now = 1_800_000_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture()
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("API_TOKEN", SERVICE)
    clock = Clock()
    store = AccountStore(tmp_path / "auth", session_hours=12, clock=clock)
    accounts.install_store(store)
    store.add_user("uwe", PW, "consultant", "Uwe Berger")
    store.add_user("lisa", PW, "planner", "Lisa Meier")
    store.add_user("root", PW, "admin")
    pipeline = VisitPipeline(
        ch_store=ClickHouseStore(force_mode="fallback_json"), storage_dir=tmp_path / "visits"
    )
    y = pipeline.create_visit(
        D1Intake(postal_code="86150", construction_year=1968, project_scope=["pv"], city="Augsburg")
    )
    client = TestClient(create_app(pipeline=pipeline))
    return client, store, clock, pipeline, y.visit_id


def login(client: TestClient, username: str, password: str = PW):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_login_ok_shape(ctx):
    client, *_ = ctx
    resp = login(client, "lisa")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["token"]) == 43
    assert body["expires_at"].endswith("Z")
    assert body["user"] == {"username": "lisa", "display_name": "Lisa Meier", "role": "planner"}


def test_wrong_password_and_unknown_user_are_identical_401(ctx):
    client, *_ = ctx
    wrong = login(client, "lisa", "not the password")
    unknown = login(client, "nobody", PW)
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Invalid username or password"}


def test_rate_limit_after_five_failures(ctx):
    client, _, clock, *_ = ctx
    for _ in range(5):
        assert login(client, "lisa", "bad password!").status_code == 401
    blocked = login(client, "lisa")  # even the right password is refused now
    assert blocked.status_code == 429
    assert blocked.json() == {"detail": "Too many attempts, try again later"}
    assert login(client, "uwe").status_code == 200  # per username
    clock.now += 301
    assert login(client, "lisa").status_code == 200


def test_logout_revokes_session(ctx):
    client, *_ = ctx
    token = login(client, "lisa").json()["token"]
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 200
    assert client.post("/api/auth/logout", headers=bearer(token)).status_code == 204
    resp = client.get("/api/auth/me", headers=bearer(token))
    assert resp.status_code == 401
    assert resp.json() == {"detail": "Unauthorized"}


def test_me_returns_user_and_expiry(ctx):
    client, *_ = ctx
    login_body = login(client, "uwe").json()
    me = client.get("/api/auth/me", headers=bearer(login_body["token"])).json()
    assert me == {"user": login_body["user"], "expires_at": login_body["expires_at"]}


def test_expired_session_is_401(ctx):
    client, _, clock, *_ = ctx
    token = login(client, "lisa").json()["token"]
    clock.now += 12 * 3600 + 1
    assert client.get("/api/visits", headers=bearer(token)).status_code == 401


def test_open_and_protected_paths(ctx):
    client, *_ = ctx
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/visits").status_code == 401
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/logout").status_code == 401


def test_consultant_forbidden_on_planner_routes(ctx):
    client, _, _, _, vid = ctx
    token = login(client, "uwe").json()["token"]
    resp = client.patch(
        f"/api/visits/{vid}/flags/x", json={"status": "acknowledged"}, headers=bearer(token)
    )
    assert resp.status_code == 403
    assert resp.json() == {"detail": "Forbidden"}
    assert client.get(f"/api/visits/{vid}/audit-events", headers=bearer(token)).status_code == 403
    assert client.get("/api/eval", headers=bearer(token)).status_code == 403
    assert client.post(f"/api/visits/{vid}/requests", json={"slot_id": "x"}, headers=bearer(token)).status_code == 403
    assert client.post("/api/checklists", json={}, headers=bearer(token)).status_code == 403
    assert client.get("/api/visits", headers=bearer(token)).status_code == 200
    assert client.get(f"/api/visits/{vid}/checklist-y", headers=bearer(token)).status_code == 200


def test_planner_allowed_but_not_admin_routes(ctx):
    client, _, _, _, vid = ctx
    token = login(client, "lisa").json()["token"]
    assert client.get(f"/api/visits/{vid}/audit-events", headers=bearer(token)).status_code == 200
    assert client.get("/api/visits", headers=bearer(token)).status_code == 200
    resp = client.patch(f"/api/visits/{vid}/flags/nope", json={"status": "acknowledged"}, headers=bearer(token))
    assert resp.status_code == 404  # reached the handler
    assert client.post("/api/checklists", json={}, headers=bearer(token)).status_code == 403
    admin = login(client, "root").json()["token"]
    assert client.post("/api/checklists", json={}, headers=bearer(admin)).status_code != 403


def test_service_token_is_admin(ctx):
    client, _, _, _, vid = ctx
    assert client.get(f"/api/visits/{vid}/audit-events", headers=bearer(SERVICE)).status_code == 200
    assert client.post("/api/checklists", json={}, headers=bearer(SERVICE)).status_code != 403
    me = client.get("/api/auth/me", headers=bearer(SERVICE)).json()
    assert me["user"]["username"] == "service" and me["user"]["role"] == "admin"


def _first_item(client, token, vid):
    y = client.get(f"/api/visits/{vid}/checklist-y", headers=bearer(token)).json()
    return y


def test_actor_is_overwritten_by_session(ctx):
    client, _, _, pipeline, vid = ctx
    token = login(client, "lisa").json()["token"]
    seen: dict = {}

    def fake_request(visit_id, body, *, actor_name=None):
        seen["actor_name"] = actor_name
        raise RuntimeError("stop")

    pipeline.create_photo_request = fake_request  # type: ignore[method-assign]
    c2 = TestClient(client.app, raise_server_exceptions=False)
    c2.post(f"/api/visits/{vid}/requests", json={"slot_id": "x", "actor": "mallory"}, headers=bearer(token))
    assert seen["actor_name"] == "lisa"

    captured: list = []

    def fake_patch_flag(visit_id, flag_id, patch, *, actor_name=None):
        captured.append((patch.actor, actor_name))
        raise RuntimeError("stop")

    pipeline.patch_flag = fake_patch_flag  # type: ignore[method-assign]
    c2.patch(
        f"/api/visits/{vid}/flags/f1",
        json={"status": "acknowledged", "actor": "consultant"},
        headers=bearer(token),
    )
    c2.patch(f"/api/visits/{vid}/flags/f1", json={"status": "dismissed"}, headers=bearer(SERVICE))
    assert captured == [("planner", "lisa"), ("planner", "service")]


def test_item_patch_ignores_client_actor(ctx):
    client, _, _, pipeline, vid = ctx
    token = login(client, "lisa").json()["token"]
    got: list = []

    def fake_patch_item(visit_id, item_id, patch, *, idempotency_key=None, actor_name=None):
        got.append((patch.actor, actor_name))
        raise RuntimeError("stop")

    pipeline.patch_item = fake_patch_item  # type: ignore[method-assign]
    c2 = TestClient(client.app, raise_server_exceptions=False)
    c2.patch(
        f"/api/visits/{vid}/items/i1",
        json={"expected_item_revision": 1, "action": "clear", "actor": "homeowner"},
        headers=bearer(token),
    )
    assert got == [("planner", "lisa")]


def test_password_hash_not_plaintext_and_files_private(ctx):
    client, store, *_ = ctx
    login(client, "lisa")
    text = store.users_path.read_text()
    assert PW not in text
    data = json.loads(text)["users"]["lisa"]
    assert data["password_hash"] and data["salt"]
    assert stat.S_IMODE(os.stat(store.users_path).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(store.sessions_path).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(store.auth_dir).st_mode) == 0o700


def test_sessions_store_only_digest_and_survive_restart(ctx, tmp_path):
    client, store, clock, *_ = ctx
    token = login(client, "lisa").json()["token"]
    assert token not in store.sessions_path.read_text()
    reopened = AccountStore(store.auth_dir, session_hours=12, clock=clock)
    principal = reopened.authenticate(token)
    assert principal is not None and principal.username == "lisa"


def test_disabled_user_and_password_reset_end_sessions(ctx):
    client, store, *_ = ctx
    token = login(client, "lisa").json()["token"]
    store.reset_password("lisa", "another good pass")
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401
    assert login(client, "lisa").status_code == 401
    assert login(client, "lisa", "another good pass").status_code == 200
    store.set_disabled("lisa", True)
    assert login(client, "lisa", "another good pass").status_code == 401


def test_add_user_validation(ctx):
    _, store, *_ = ctx
    with pytest.raises(accounts.AccountError):
        store.add_user("Bad Name", PW, "planner")
    with pytest.raises(accounts.AccountError):
        store.add_user("newuser", "short", "planner")
    with pytest.raises(accounts.AccountError):
        store.add_user("lisa", PW, "planner")
    with pytest.raises(accounts.AccountError):
        store.add_user("newuser", PW, "boss")


def test_cli_add_and_list(ctx, monkeypatch, capsys):
    from app import auth_admin

    monkeypatch.setattr("getpass.getpass", lambda prompt="": "cli-password-1")
    assert auth_admin.main(["add", "carl", "--role", "planner", "--display-name", "Carl"]) == 0
    assert auth_admin.main(["add", "carl", "--role", "planner"]) == 1
    assert auth_admin.main(["list"]) == 0
    out = capsys.readouterr().out
    assert "carl\tplanner\tactive\tCarl" in out
    assert "password" not in out.lower().replace("password reset", "")
