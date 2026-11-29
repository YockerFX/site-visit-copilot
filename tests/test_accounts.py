"""Accounts: stateless session tokens, roles, rate limit, actor override and the admin CLI."""

from __future__ import annotations

import base64
import json
import logging
import os
import stat
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import accounts, auth_admin
from app.adapters.clickhouse_store import ClickHouseStore
from app.main import DEMO_VISIT_ID, create_app, seed_demo_visit
from app.pipeline.orchestrator import VisitPipeline

SERVICE = "service-token-for-accounts-tests"
SECRET = "a" * 64
PW = "correct horse battery"
V = f"/api/visits/{DEMO_VISIT_ID}"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def login(client: TestClient, username: str, password: str = PW):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def token_for(client: TestClient, username: str) -> str:
    resp = login(client, username)
    assert resp.status_code == 200, resp.text
    return resp.json()["token"]


@pytest.fixture()
def users_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "auth" / "users.json"
    monkeypatch.setenv("AUTH_USERS_FILE", str(path))
    monkeypatch.delenv("AUTH_USERS", raising=False)
    monkeypatch.setenv("SESSION_SECRET", SECRET)
    monkeypatch.delenv("SESSION_HOURS", raising=False)
    accounts.limiter.reset()
    monkeypatch.setattr(accounts, "_users_cache", None)
    auth_admin.add_user(path, "uwe", "consultant", "Uwe Berger", PW)
    auth_admin.add_user(path, "lisa", "planner", "Lisa Meier", PW)
    auth_admin.add_user(path, "root", "admin", None, PW)
    return path


@pytest.fixture()
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, users_file: Path):
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")
    monkeypatch.setenv("API_TOKEN", SERVICE)
    monkeypatch.delenv("SEED_DEMO_VISIT", raising=False)
    pipeline = VisitPipeline(
        storage_dir=tmp_path / "visits", ch_store=ClickHouseStore(force_mode="fallback_json")
    )
    seed_demo_visit(pipeline)
    with TestClient(create_app(pipeline)) as client:
        yield client, pipeline, users_file


def _first_flag_id(client: TestClient) -> str:
    y = client.get(f"{V}/checklist-y", headers=bearer(SERVICE)).json()
    return y["flags"][0]["flag_id"]


def _image_item_id(pipeline: VisitPipeline) -> str:
    for block in pipeline.get_checklist_y(DEMO_VISIT_ID).blocks:
        for segment in block.segments:
            for item in segment.items:
                if item.item_type == "Image" and item.visible and not any(p.attachment_ids for p in item.parts):
                    return item.item_id
    raise AssertionError("no missing photo item")


# --- login ---------------------------------------------------------------------------------


def test_login_ok_shape_and_me(setup):
    client, *_ = setup
    resp = login(client, "Lisa")
    assert resp.status_code == 200
    body = resp.json()
    assert body["token"].startswith("v1.") and body["token"].count(".") == 2
    assert body["expires_at"].endswith("Z")
    assert body["user"] == {"username": "lisa", "display_name": "Lisa Meier", "role": "planner"}
    me = client.get("/api/auth/me", headers=bearer(body["token"]))
    assert me.status_code == 200
    assert me.json() == {"user": body["user"], "expires_at": body["expires_at"]}


def test_me_for_service_token(setup):
    client, *_ = setup
    me = client.get("/api/auth/me", headers=bearer(SERVICE))
    assert me.status_code == 200
    assert me.json() == {
        "user": {"username": "service", "display_name": "Service", "role": "admin"},
        "expires_at": None,
    }


def test_bad_password_and_unknown_user_have_identical_401(setup):
    client, *_ = setup
    wrong = login(client, "lisa", "not the password")
    unknown = login(client, "nobody", PW)
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Invalid username or password"}


def test_disabled_user_gets_same_401(setup):
    client, _, path = setup
    auth_admin.set_disabled(path, "lisa", True)
    resp = login(client, "lisa")
    assert resp.status_code == 401
    assert resp.json() == {"detail": "Invalid username or password"}


@pytest.mark.parametrize(
    "body",
    [
        {"username": "u" * 65, "password": PW},
        {"username": "lisa", "password": "p" * 257},
        {"username": "", "password": PW},
        {"username": "lisa"},
    ],
)
def test_login_validation_422(setup, body):
    client, *_ = setup
    assert client.post("/api/auth/login", json=body).status_code == 422


def test_lockout_per_user_even_with_correct_password_then_success_clears(setup, monkeypatch):
    client, *_ = setup
    clock = {"t": 1_800_000_000.0}
    monkeypatch.setattr(accounts, "_now", lambda: clock["t"])
    for _ in range(4):
        assert login(client, "lisa", "wrong password!").status_code == 401
    # success before the limit clears the username counter
    assert login(client, "lisa").status_code == 200
    for _ in range(5):
        assert login(client, "lisa", "wrong password!").status_code == 401
    locked = login(client, "lisa")
    assert locked.status_code == 429
    assert locked.json() == {"detail": "Too many attempts, try again later"}
    # other users are not affected, and the window expires
    assert login(client, "uwe").status_code == 200
    clock["t"] += accounts.RATE_WINDOW_S + 1
    assert login(client, "lisa").status_code == 200


def test_lockout_per_ip(setup):
    client, *_ = setup
    for i in range(accounts.RATE_MAX_PER_IP):
        assert login(client, f"ghost{i}", "wrong password!").status_code == 401
    assert login(client, "lisa").status_code == 429


def test_login_503_when_secret_unset_but_service_token_works(setup, monkeypatch):
    client, *_ = setup
    monkeypatch.delenv("SESSION_SECRET")
    resp = login(client, "lisa")
    assert resp.status_code == 503
    assert resp.json() == {"detail": "Accounts are not configured"}
    assert client.get("/api/visits", headers=bearer(SERVICE)).status_code == 200


def test_short_secret_counts_as_unset(setup, monkeypatch):
    client, *_ = setup
    monkeypatch.setenv("SESSION_SECRET", "short")
    assert login(client, "lisa").status_code == 503


# --- tokens --------------------------------------------------------------------------------


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def test_token_tamper_payload_signature_and_prefix(setup):
    client, *_ = setup
    token = token_for(client, "uwe")
    _, payload_b64, sig = token.split(".")
    payload = json.loads(base64.urlsafe_b64decode(payload_b64 + "=="))
    forged = _b64u(json.dumps({**payload, "role": "admin"}, separators=(",", ":")).encode())
    bad_sig = ("A" if sig[0] != "A" else "B") + sig[1:]
    for bad in (
        f"v1.{forged}.{sig}",
        f"v1.{payload_b64}.{bad_sig}",
        f"v2.{payload_b64}.{sig}",
        f"none.{payload_b64}.",
        f"v1.{payload_b64}",
        "v1..",
    ):
        resp = client.get("/api/auth/me", headers=bearer(bad))
        assert resp.status_code == 401, bad
        assert resp.headers["www-authenticate"] == "Bearer"
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 200


def test_expired_token(setup, monkeypatch):
    client, *_ = setup
    token = token_for(client, "lisa")
    real = accounts._now()
    monkeypatch.setattr(accounts, "_now", lambda: real + 12 * 3600 + 5)
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401


def test_session_hours_clamped(monkeypatch):
    for raw, expected in (("0", 3600), ("100", 24 * 3600), ("nan", 12 * 3600), ("abc", 12 * 3600), ("2", 7200)):
        monkeypatch.setenv("SESSION_HOURS", raw)
        assert accounts.session_seconds() == expected


def test_epoch_bump_revokes(setup):
    client, _, path = setup
    token = token_for(client, "lisa")
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 200
    auth_admin.reset_password(path, "lisa", "another long password")
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401
    assert login(client, "lisa").status_code == 401
    assert login(client, "lisa", "another long password").status_code == 200


def test_disable_then_enable_does_not_revive_old_token(setup):
    client, _, path = setup
    token = token_for(client, "lisa")
    auth_admin.set_disabled(path, "lisa", True)
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401
    auth_admin.set_disabled(path, "lisa", False)
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401


def test_role_change_revokes(setup):
    client, _, path = setup
    token = token_for(client, "uwe")
    records = json.loads(path.read_text())
    for rec in records:
        if rec["username"] == "uwe":
            rec["role"] = "planner"
    path.write_text(json.dumps(records))
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401


def test_rotating_secret_revokes(setup, monkeypatch):
    client, *_ = setup
    token = token_for(client, "lisa")
    monkeypatch.setenv("SESSION_SECRET", "b" * 64)
    assert client.get("/api/auth/me", headers=bearer(token)).status_code == 401


def test_env_users_win_over_file(setup, monkeypatch):
    client, *_ = setup
    salt, digest = accounts.hash_password(PW)
    env_users = [{"username": "envuser", "role": "planner", "salt": salt, "hash": digest}]
    monkeypatch.setenv("AUTH_USERS", json.dumps(env_users))
    assert login(client, "envuser").status_code == 200
    assert login(client, "lisa").status_code == 401


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        "{}",
        '[{"username":"A","role":"planner","salt":"AA==","hash":"AA=="}]',
        '[{"username":"okay","role":"boss","salt":"AA==","hash":"AA=="}]',
        '[{"username":"okay","role":"planner","salt":"!!","hash":"AA=="}]',
        '[{"username":"okay","role":"planner","salt":"AA==","hash":"AA==","epoch":-1}]',
    ],
)
def test_invalid_user_list_means_no_users(setup, monkeypatch, caplog, raw):
    client, *_ = setup
    monkeypatch.setenv("AUTH_USERS", raw)
    with caplog.at_level(logging.WARNING, logger="app.accounts"):
        assert login(client, "okay").status_code == 401
        assert login(client, "lisa").status_code == 401
    assert "not json" not in caplog.text


# --- middleware and roles ------------------------------------------------------------------


def test_no_token_still_401_with_www_authenticate(setup):
    client, *_ = setup
    for method, path in (("GET", "/api/visits"), ("GET", "/api/auth/me"), ("PATCH", f"{V}/flags/x")):
        resp = client.request(method, path)
        assert resp.status_code == 401
        assert resp.json() == {"detail": "Unauthorized"}
        assert resp.headers["www-authenticate"] == "Bearer"
    assert client.get("/api/health").status_code == 200


def test_logout_is_204_and_revokes_the_token(setup):
    client, *_ = setup
    assert client.post("/api/auth/logout").status_code == 204
    token = login(client, "lisa").json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/visits", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/visits", headers=headers).status_code == 401
    other = login(client, "lisa").json()["token"]
    assert client.get("/api/visits", headers={"Authorization": f"Bearer {other}"}).status_code == 200


def test_role_rules_table():
    needed = accounts.required_role
    assert needed("PATCH", "/api/visits/v1/items/i1") == "planner"
    assert needed("PATCH", "/api/visits/v1/flags/f1") == "planner"
    assert needed("POST", "/api/visits/v1/photo-requests") == "planner"
    assert needed("PATCH", "/api/checklists/visits/v1/items/i1") == "planner"
    assert needed("GET", "/api/visits/v1/export/reonic") == "planner"
    assert needed("GET", "/api/checklists/visits/v1/export/reonic") == "planner"
    assert needed("GET", "/api/visits/v1/audit-events") == "planner"
    assert needed("GET", "/api/eval") == "planner"
    assert needed("POST", "/api/checklists") == "admin"
    assert needed("POST", "/api/checklists/templates/t/blocks") == "admin"
    assert needed("DELETE", "/api/visits/v1") == "admin"
    assert needed("POST", "/api/visits") == "consultant"
    assert needed("POST", "/api/visits/v1/photos") == "consultant"
    assert needed("POST", "/api/visits/v1/photos/batch") == "consultant"
    assert needed("POST", "/api/visits/v1/sync") == "consultant"
    assert needed("POST", "/api/visits/v1/submit") == "consultant"
    assert needed("POST", "/api/visits/v1/voice-note") == "consultant"
    assert needed("POST", "/api/voice/transcribe") == "consultant"
    assert needed("GET", "/api/visits") == "consultant"
    assert needed("GET", "/api/visits/v1/checklist-y") == "consultant"
    assert needed("GET", "/api/visits/v1/photo-requests") == "consultant"
    # unlisted non-GET fails closed to planner; unlisted GET stays readable
    assert needed("POST", "/api/some/new/route") == "planner"
    assert needed("PUT", "/api/visits/v1/whatever") == "planner"
    assert needed("GET", "/api/some/new/route") == "consultant"
    # path tricks do not match a looser rule
    assert needed("PATCH", "/api/visits/v1/items/i1/extra") == "planner"
    assert needed("POST", "/api/visits/a/b/photos") == "planner"


def test_consultant_forbidden_on_each_planner_route(setup):
    client, _pipeline, _ = setup
    uwe = bearer(token_for(client, "uwe"))
    planner_routes = [
        (m, p) for m, p in (
            ("PATCH", f"{V}/items/i1"),
            ("PATCH", f"{V}/flags/f1"),
            ("POST", f"{V}/photo-requests"),
            ("PATCH", f"/api/checklists/visits/{DEMO_VISIT_ID}/items/i1"),
            ("GET", f"{V}/export/reonic"),
            ("GET", f"/api/checklists/visits/{DEMO_VISIT_ID}/export/reonic"),
            ("GET", f"{V}/audit-events"),
            ("GET", "/api/eval"),
            ("POST", "/api/checklists"),
            ("POST", "/api/checklists/templates"),
            ("DELETE", V),
            ("PUT", f"{V}/unlisted"),
        )
    ]
    for method, path in planner_routes:
        resp = client.request(method, path, headers=uwe, json={})
        assert resp.status_code == 403, (method, path, resp.status_code)
        assert resp.json() == {"detail": "Forbidden"}


def test_consultant_allowed_on_field_and_read_routes(setup):
    client, _pipeline, _ = setup
    uwe = bearer(token_for(client, "uwe"))
    assert client.get("/api/visits", headers=uwe).status_code == 200
    assert client.get(f"{V}/checklist-y", headers=uwe).status_code == 200
    assert client.get(f"{V}/photo-requests", headers=uwe).status_code == 200
    assert client.post(f"{V}/submit", headers=uwe, json={}).status_code != 403
    assert client.post(f"{V}/sync", headers=uwe, json={}).status_code != 403


def test_planner_allowed_admin_routes_denied(setup):
    client, _pipeline, _ = setup
    lisa = bearer(token_for(client, "lisa"))
    flag_id = _first_flag_id(client)
    resp = client.patch(f"{V}/flags/{flag_id}", headers=lisa, json={"status": "confirmed"})
    assert resp.status_code == 200, resp.text
    assert client.get(f"{V}/audit-events", headers=lisa).status_code == 200
    assert client.get("/api/eval", headers=lisa).status_code == 200
    for method, path in (("DELETE", V), ("POST", "/api/checklists"), ("POST", "/api/checklists/templates")):
        assert client.request(method, path, headers=lisa, json={}).status_code == 403


def test_admin_allowed_everywhere_and_service_token_is_admin(setup):
    client, *_ = setup
    root = bearer(token_for(client, "root"))
    assert client.post("/api/checklists", headers=root, json={}).status_code != 403
    assert client.post("/api/checklists", headers=bearer(SERVICE), json={}).status_code != 403
    assert client.delete(f"{V}x-missing", headers=root).status_code != 403


def test_unlisted_non_get_defaults_to_planner(setup):
    client, *_ = setup
    uwe = bearer(token_for(client, "uwe"))
    lisa = bearer(token_for(client, "lisa"))
    assert client.put("/api/brand/new", headers=uwe).status_code == 403
    assert client.put("/api/brand/new", headers=lisa).status_code == 404  # allowed, route absent


def test_session_accepted_on_routes_with_api_token_dependency(setup):
    client, *_ = setup
    uwe = bearer(token_for(client, "uwe"))
    resp = client.get("/api/checklists/templates", headers=uwe)
    assert resp.status_code == 200
    assert client.get("/api/checklists/templates").status_code == 401


# --- actor override ------------------------------------------------------------------------


def _events(pipeline: VisitPipeline, event_type: str):
    return [e for e in pipeline.get_audit_events(DEMO_VISIT_ID) if e.event_type == event_type]


def test_actor_override_flag_patch(setup):
    client, pipeline, _ = setup
    flag_id = _first_flag_id(client)
    lisa = bearer(token_for(client, "lisa"))
    resp = client.patch(
        f"{V}/flags/{flag_id}",
        headers=lisa,
        json={"status": "confirmed", "actor": "consultant", "actor_user": "mallory"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["resolved_by"] == "planner"
    payload = _events(pipeline, "flag_patched")[-1].payload
    assert payload["actor"] == "planner" and payload["actor_user"] == "lisa"


def test_actor_override_photo_request_stores_username(setup):
    client, pipeline, _ = setup
    item_id = _image_item_id(pipeline)
    lisa = bearer(token_for(client, "lisa"))
    resp = client.post(
        f"{V}/photo-requests", headers=lisa, json={"item_id": item_id, "actor": "consultant", "actor_user": "x"}
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["requested_by"] == "lisa"
    payload = _events(pipeline, "photo_requested")[-1].payload
    assert payload["actor"] == "planner" and payload["actor_user"] == "lisa"


def test_actor_override_item_patch_canonical_and_shorthand(setup):
    client, pipeline, _ = setup
    y = pipeline.get_checklist_y(DEMO_VISIT_ID)
    free = next(
        i for b in y.blocks for s in b.segments for i in s.items if i.item_type == "Freetext" and i.visible
    )
    root = bearer(token_for(client, "root"))
    canonical = client.patch(
        f"{V}/items/{free.item_id}",
        headers=root,
        json={
            "expected_item_revision": 1,
            "actor": "consultant",
            "actor_user": "mallory",
            "action": "set_value",
            "text_value": "from root",
        },
    )
    assert canonical.status_code == 200, canonical.text
    payload = _events(pipeline, "item_patched")[-1].payload
    assert payload["actor"] == "planner" and payload["actor_user"] == "root"

    short = client.patch(
        f"{V}/items/{free.item_id}", headers=root, json={"value": "again", "resolved_by": "x"}
    )
    assert short.status_code == 200, short.text
    payload = _events(pipeline, "item_patched")[-1].payload
    assert payload["actor"] == "planner" and payload["actor_user"] == "root"


def test_service_token_keeps_client_actor(setup):
    client, pipeline, _ = setup
    flag_id = _first_flag_id(client)
    resp = client.patch(
        f"{V}/flags/{flag_id}",
        headers=bearer(SERVICE),
        json={"status": "confirmed", "actor": "consultant", "actor_user": "mallory"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["resolved_by"] == "consultant"
    assert "actor_user" not in _events(pipeline, "flag_patched")[-1].payload


# --- logging -------------------------------------------------------------------------------


def test_logs_contain_no_password_or_token(setup, caplog):
    client, *_ = setup
    with caplog.at_level(logging.DEBUG):
        login(client, "lisa", "wrong-password-xyz")
        login(client, "ghost", "wrong-password-abc")
        token = token_for(client, "lisa")
        client.get("/api/auth/me", headers=bearer(token))
        client.get("/api/auth/me", headers=bearer(token + "x"))
        client.get("/api/visits", headers=bearer("not-a-token"))
    text = caplog.text
    for secret in ("wrong-password-xyz", "wrong-password-abc", PW, token, token.split(".")[2], SECRET, SERVICE):
        assert secret not in text


# --- CLI -----------------------------------------------------------------------------------


def _answers(monkeypatch, *values: str) -> None:
    it = iter(values)
    monkeypatch.setattr(auth_admin.getpass, "getpass", lambda prompt="": next(it))


def test_cli_add_list_disable_enable_reset_export(tmp_path, monkeypatch, capsys):
    path = tmp_path / "data" / "auth" / "users.json"
    monkeypatch.setenv("AUTH_USERS_FILE", str(path))
    monkeypatch.delenv("AUTH_USERS", raising=False)

    _answers(monkeypatch, PW, PW)
    assert auth_admin.main(["add", "Sami", "--role", "planner", "--display-name", "Sami A"]) == 0
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    out = capsys.readouterr()
    assert PW not in out.out + out.err

    assert auth_admin.main(["list"]) == 0
    listing = capsys.readouterr().out
    assert "sami\tplanner\tactive\tSami A" in listing
    assert "hash" not in listing and "salt" not in listing

    rec = json.loads(path.read_text())[0]
    assert rec["epoch"] == 0 and rec["disabled"] is False
    assert accounts.verify_password(PW, rec["salt"], rec["hash"])

    assert auth_admin.main(["disable", "sami"]) == 0
    rec = json.loads(path.read_text())[0]
    assert rec["disabled"] is True and rec["epoch"] == 1
    assert auth_admin.main(["enable", "sami"]) == 0
    rec = json.loads(path.read_text())[0]
    assert rec["disabled"] is False and rec["epoch"] == 2

    _answers(monkeypatch, "brand new password", "brand new password")
    assert auth_admin.main(["reset-password", "sami"]) == 0
    rec = json.loads(path.read_text())[0]
    assert rec["epoch"] == 3
    assert accounts.verify_password("brand new password", rec["salt"], rec["hash"])
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    capsys.readouterr()

    assert auth_admin.main(["export"]) == 0
    exported = json.loads(capsys.readouterr().out)
    assert exported == json.loads(path.read_text())
    assert accounts.parse_users(json.dumps(exported))["sami"].role == "planner"

    assert auth_admin.main(["gen-secret"]) == 0
    secret = capsys.readouterr().out.strip()
    assert len(secret) == 64 and int(secret, 16) >= 0


def test_cli_rejects_short_mismatched_duplicate_and_bad_names(tmp_path, monkeypatch):
    path = tmp_path / "users.json"
    monkeypatch.setenv("AUTH_USERS_FILE", str(path))
    _answers(monkeypatch, "short", "short")
    with pytest.raises(SystemExit):
        auth_admin.main(["add", "sami", "--role", "planner"])
    _answers(monkeypatch, PW, PW + "x")
    with pytest.raises(SystemExit):
        auth_admin.main(["add", "sami", "--role", "planner"])
    with pytest.raises(SystemExit):
        auth_admin.add_user(path, "Bad Name!", "planner", None, PW)
    auth_admin.add_user(path, "sami", "planner", None, PW)
    with pytest.raises(SystemExit):
        auth_admin.add_user(path, "sami", "planner", None, PW)
    with pytest.raises(SystemExit):
        auth_admin.set_disabled(path, "nobody", True)
    assert not list(path.parent.glob(".*.tmp"))


def test_file_mode_after_atomic_write(tmp_path):
    path = tmp_path / "d" / "users.json"
    old_umask = os.umask(0o022)
    try:
        auth_admin.add_user(path, "sami", "planner", None, PW)
    finally:
        os.umask(old_umask)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_client_ip_ignores_forwarded_for_unless_trusted(monkeypatch):
    from starlette.requests import Request

    from app.accounts import _client_ip

    scope = {
        "type": "http",
        "headers": [(b"x-forwarded-for", b"6.6.6.6, 203.0.113.7")],
        "client": ("10.0.0.1", 1234),
    }
    monkeypatch.delenv("TRUST_FORWARDED_FOR", raising=False)
    assert _client_ip(Request(scope)) == "10.0.0.1"
    monkeypatch.setenv("TRUST_FORWARDED_FOR", "1")
    # the spoofable left-most hop is ignored, the proxy-appended right-most one wins
    assert _client_ip(Request(scope)) == "203.0.113.7"


def test_limiter_reserve_counts_before_check_and_fails_closed_when_full(monkeypatch):
    from app import accounts

    lim = accounts.LoginRateLimiter()
    tickets = [lim.reserve("plan", "1.1.1.1") for _ in range(accounts.RATE_MAX_PER_USER + 3)]
    # reserved attempts count immediately, so parallel callers cannot overshoot the limit
    assert sum(t is not None for t in tickets) == accounts.RATE_MAX_PER_USER
    lim.reset()
    t = lim.reserve("plan", "1.1.1.1")
    lim.release("plan", "1.1.1.1", t)
    assert lim._fails == {}
    monkeypatch.setattr(accounts, "_RATE_MAX_KEYS", 4)
    for i in range(2):
        assert lim.reserve(f"user{i}", f"10.0.0.{i}") is not None
    # table full: an unseen username/IP is refused instead of going uncounted
    assert lim.reserve("victim", "10.9.9.9") is None


def test_client_ip_joins_multiple_forwarded_lines(monkeypatch):
    from starlette.requests import Request

    from app.accounts import _client_ip

    scope = {
        "type": "http",
        "headers": [(b"x-forwarded-for", b"9.9.9.1"), (b"x-forwarded-for", b"203.0.113.7")],
        "client": ("10.0.0.1", 1234),
    }
    monkeypatch.setenv("TRUST_FORWARDED_FOR", "1")
    assert _client_ip(Request(scope)) == "203.0.113.7"


@pytest.mark.parametrize("token", ["v1.ab\xe9cd.sig", "v1.abc.s\xffg", "v1.a+b/c.sig", "v1..sig"])
def test_non_base64url_session_token_is_rejected_not_500(token, monkeypatch):
    from app.accounts import verify_session_token

    monkeypatch.setenv("SESSION_SECRET", "a1" * 32)
    assert verify_session_token(token) is None


def test_head_needs_the_same_role_as_get():
    from app.accounts import required_role

    for path in ("/api/eval", "/api/visits/v1/audit-events", "/api/visits/v1/export/reonic"):
        assert required_role("HEAD", path) == required_role("GET", path) == "planner"
