"""Username/password accounts with stateless HMAC session tokens (stdlib only).

Users come from the AUTH_USERS env var (JSON array) or from AUTH_USERS_FILE. Tokens carry
no server-side state: revoking one means bumping the user's ``epoch``, disabling or changing
the role of the user, or rotating SESSION_SECRET. Nothing in here logs passwords, hashes or
tokens.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import logging
import math
import os
import re
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

log = logging.getLogger("app.accounts")

ROLES: tuple[str, ...] = ("consultant", "planner", "admin")
ROLE_RANK: dict[str, int] = {"consultant": 1, "planner": 2, "admin": 3}

USERNAME_RE = re.compile(r"^[a-z0-9._-]{2,32}$")
PASSWORD_MIN, PASSWORD_MAX = 12, 256
SECRET_MIN_LEN = 32

SCRYPT_N, SCRYPT_R, SCRYPT_P, SCRYPT_DKLEN = 2**14, 8, 1, 64
_SCRYPT_MAXMEM = 64 * 1024 * 1024
_SALT_BYTES = 16

SESSION_PREFIX = "v1."
DEFAULT_USERS_FILE = "data/auth/users.json"
DEFAULT_SESSION_HOURS = 12
RATE_WINDOW_S = 300.0
RATE_MAX_PER_USER = 5
RATE_MAX_PER_IP = 20
_RATE_MAX_KEYS = 10_000


def _now() -> float:
    return time.time()


@dataclass(frozen=True)
class UserRecord:
    username: str
    display_name: str
    role: str
    salt: str
    hash: str
    disabled: bool = False
    epoch: int = 0


@dataclass(frozen=True)
class Principal:
    """The authenticated caller of a request."""

    username: str
    display_name: str
    role: str
    is_service: bool = False
    expires_at: int | None = None

    @property
    def actor_role(self) -> str:
        """Value for the pipeline's actor enums (consultant | planner)."""
        return "consultant" if self.role == "consultant" else "planner"

    def public(self) -> dict[str, str]:
        return {"username": self.username, "display_name": self.display_name, "role": self.role}


SERVICE_PRINCIPAL = Principal(username="service", display_name="Service", role="admin", is_service=True)


# --- passwords ---------------------------------------------------------------------------


def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    """Return (salt_b64, hash_b64) using scrypt n=2**14, r=8, p=1, dklen=64."""
    salt = salt if salt is not None else os.urandom(_SALT_BYTES)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
        maxmem=_SCRYPT_MAXMEM,
    )
    return base64.b64encode(salt).decode("ascii"), base64.b64encode(digest).decode("ascii")


def verify_password(password: str, salt_b64: str, hash_b64: str) -> bool:
    try:
        salt = base64.b64decode(salt_b64, validate=True)
        expected = base64.b64decode(hash_b64, validate=True)
    except (binascii.Error, ValueError):
        return False
    _, candidate_b64 = hash_password(password, salt)
    return hmac.compare_digest(base64.b64decode(candidate_b64), expected)


_dummy_lock = threading.Lock()
_dummy_hash: tuple[str, str] | None = None


def _dummy() -> tuple[str, str]:
    global _dummy_hash
    with _dummy_lock:
        if _dummy_hash is None:
            _dummy_hash = hash_password(base64.b64encode(os.urandom(18)).decode("ascii"))
        return _dummy_hash


# --- configuration -----------------------------------------------------------------------


def users_file_path() -> Path:
    return Path(os.environ.get("AUTH_USERS_FILE", "").strip() or DEFAULT_USERS_FILE)


def session_secret() -> bytes | None:
    """The HMAC key, or None when unset or too short (accounts then stay disabled)."""
    raw = os.environ.get("SESSION_SECRET", "").strip()
    if len(raw) < SECRET_MIN_LEN:
        return None
    return raw.encode("utf-8")


def session_seconds() -> int:
    raw = os.environ.get("SESSION_HOURS", "").strip()
    try:
        hours = float(raw) if raw else float(DEFAULT_SESSION_HOURS)
    except ValueError:
        hours = float(DEFAULT_SESSION_HOURS)
    if math.isnan(hours):
        hours = float(DEFAULT_SESSION_HOURS)
    return int(max(1.0, min(24.0, hours)) * 3600)


def parse_users(raw: str) -> dict[str, UserRecord]:
    """Parse and validate a user list. Any invalid input yields no users (fail closed)."""
    try:
        data = json.loads(raw)
    except ValueError:
        log.warning("User list is not valid JSON; treating as no users.")
        return {}
    if not isinstance(data, list):
        log.warning("User list is not a JSON array; treating as no users.")
        return {}
    users: dict[str, UserRecord] = {}
    for entry in data:
        record = _parse_record(entry)
        if record is None or record.username in users:
            log.warning("User list contains an invalid or duplicate record; treating as no users.")
            return {}
        users[record.username] = record
    return users


def _is_b64(value: object) -> bool:
    if not isinstance(value, str) or not value:
        return False
    try:
        base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        return False
    return True


def _parse_record(entry: Any) -> UserRecord | None:
    if not isinstance(entry, dict):
        return None
    username = entry.get("username")
    role = entry.get("role")
    display = entry.get("display_name") or username
    disabled = entry.get("disabled", False)
    epoch = entry.get("epoch", 0)
    if not isinstance(username, str) or not USERNAME_RE.fullmatch(username):
        return None
    if role not in ROLES or not isinstance(display, str) or len(display) > 128:
        return None
    if not _is_b64(entry.get("salt")) or not _is_b64(entry.get("hash")):
        return None
    if not isinstance(disabled, bool) or isinstance(epoch, bool) or not isinstance(epoch, int) or epoch < 0:
        return None
    return UserRecord(username, display, role, entry["salt"], entry["hash"], disabled, epoch)


_users_lock = threading.Lock()
_users_cache: tuple[object, dict[str, UserRecord]] | None = None


def load_users() -> dict[str, UserRecord]:
    """Env AUTH_USERS wins over AUTH_USERS_FILE; parsed results are cached by content/mtime."""
    global _users_cache
    env_raw = os.environ.get("AUTH_USERS", "").strip()
    if env_raw:
        key: object = ("env", env_raw)
        raw: str | None = env_raw
    else:
        path = users_file_path()
        try:
            st = path.stat()
        except OSError:
            return {}
        key = ("file", str(path), st.st_mtime_ns, st.st_size)
        raw = None
    with _users_lock:
        if _users_cache is not None and _users_cache[0] == key:
            return _users_cache[1]
        if raw is None:
            try:
                raw = users_file_path().read_text(encoding="utf-8")
            except OSError:
                log.warning("Could not read the users file; treating as no users.")
                return {}
        users = parse_users(raw)
        _users_cache = (key, users)
        return users


# --- tokens ------------------------------------------------------------------------------


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(secret: bytes, signing_input: str) -> str:
    return _b64u(hmac.new(secret, signing_input.encode("ascii"), hashlib.sha256).digest())


def issue_token(user: UserRecord, secret: bytes) -> tuple[str, int]:
    iat = int(_now())
    exp = iat + session_seconds()
    # jti keeps two logins in the same second distinct, so logout revokes only its own token.
    jti = secrets.token_urlsafe(9)
    payload = {"sub": user.username, "role": user.role, "iat": iat, "exp": exp, "ep": user.epoch, "jti": jti}
    payload_b64 = _b64u(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signing_input = SESSION_PREFIX + payload_b64
    return f"{signing_input}.{_sign(secret, signing_input)}", exp


# ponytail: in-memory logout denylist (per instance, lost on restart); a shared store or a
# per-user epoch bump would be the upgrade path if Cloud Run scales beyond one instance.
_revoked_lock = threading.Lock()
_revoked: dict[str, int] = {}


def _token_key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8", "replace")).hexdigest()


def revoke_session_token(token: str) -> bool:
    """Deny a still-valid session token until it expires (logout). Returns True if revoked."""
    principal = verify_session_token(token)
    if principal is None or not principal.expires_at:
        return False
    now = _now()
    with _revoked_lock:
        for key in [k for k, exp in _revoked.items() if exp <= now]:
            del _revoked[key]
        _revoked[_token_key(token)] = int(principal.expires_at)
    return True


_B64URL_SEGMENT = re.compile(r"[A-Za-z0-9_-]{1,2048}")


def verify_session_token(token: str) -> Principal | None:
    """Return the principal for a valid, unexpired, unrevoked session token, else None."""
    secret = session_secret()
    if secret is None or not token.startswith(SESSION_PREFIX) or len(token) > 2048:
        return None
    parts = token.split(".")
    # Headers arrive latin-1 decoded; anything outside base64url must be rejected before
    # it reaches the ASCII-only signing/decoding code (else a crafted header gives a 500).
    if len(parts) != 3 or parts[0] != "v1" or not all(_B64URL_SEGMENT.fullmatch(p) for p in parts[1:]):
        return None
    with _revoked_lock:
        if _token_key(token) in _revoked:
            return None
    signing_input = f"v1.{parts[1]}"
    if not hmac.compare_digest(parts[2].encode("ascii", "replace"), _sign(secret, signing_input).encode("ascii")):
        return None
    try:
        payload = json.loads(_b64u_decode(parts[1]))
    except (ValueError, binascii.Error):
        return None
    if not isinstance(payload, dict):
        return None
    sub, role, exp, ep = payload.get("sub"), payload.get("role"), payload.get("exp"), payload.get("ep")
    if not isinstance(sub, str) or not isinstance(role, str):
        return None
    if isinstance(exp, bool) or not isinstance(exp, int) or isinstance(ep, bool) or not isinstance(ep, int):
        return None
    if exp <= _now() or exp > _now() + 25 * 3600:
        return None
    user = load_users().get(sub)
    if user is None or user.disabled or user.role != role or user.epoch != ep:
        return None
    return Principal(user.username, user.display_name, user.role, expires_at=exp)


# --- login rate limit (in memory, single instance) ----------------------------------------


class LoginRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._fails: dict[str, deque[float]] = {}

    def _count(self, key: str, now: float) -> int:
        bucket = self._fails.get(key)
        if bucket is None:
            return 0
        while bucket and now - bucket[0] > RATE_WINDOW_S:
            bucket.popleft()
        if not bucket:
            del self._fails[key]
            return 0
        return len(bucket)

    def locked(self, username: str, ip: str) -> bool:
        now = _now()
        with self._lock:
            return (
                self._count(f"u:{username}", now) >= RATE_MAX_PER_USER
                or self._count(f"i:{ip}", now) >= RATE_MAX_PER_IP
            )

    def fail(self, username: str, ip: str) -> None:
        now = _now()
        with self._lock:
            self._record(username, ip, now)

    def _record(self, username: str, ip: str, now: float) -> None:
        for key in (f"u:{username}", f"i:{ip}"):
            self._fails.setdefault(key, deque()).append(now)

    def reserve(self, username: str, ip: str) -> float | None:
        """Atomically check the limits and count this attempt before the slow password check.

        Returns a ticket for release() on success, or None when the caller must answer 429.
        Counting first closes the race where parallel requests all pass a separate check.
        When the key table is full, new keys fail closed instead of going uncounted.
        """
        now = _now()
        with self._lock:
            if len(self._fails) > _RATE_MAX_KEYS:
                for key in list(self._fails):
                    self._count(key, now)
            if (
                self._count(f"u:{username}", now) >= RATE_MAX_PER_USER
                or self._count(f"i:{ip}", now) >= RATE_MAX_PER_IP
            ):
                return None
            new_keys = sum(k not in self._fails for k in (f"u:{username}", f"i:{ip}"))
            if len(self._fails) + new_keys > _RATE_MAX_KEYS:
                return None
            self._record(username, ip, now)
            return now

    def release(self, username: str, ip: str, ticket: float) -> None:
        """Undo a reserved attempt after a successful login."""
        with self._lock:
            self._fails.pop(f"u:{username}", None)
            bucket = self._fails.get(f"i:{ip}")
            if bucket is not None:
                try:
                    bucket.remove(ticket)
                except ValueError:
                    pass
                if not bucket:
                    del self._fails[f"i:{ip}"]

    def clear_user(self, username: str) -> None:
        with self._lock:
            self._fails.pop(f"u:{username}", None)

    def reset(self) -> None:
        with self._lock:
            self._fails.clear()


limiter = LoginRateLimiter()


# --- roles -------------------------------------------------------------------------------

_SEG = r"[^/]+"
# (method or "*", path regex, minimum role); first match wins.
ROLE_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = tuple(
    (method, re.compile(pattern), role)
    for method, pattern, role in (
        # admin: template registration, erasure
        ("POST", r"/api/checklists", "admin"),
        ("POST", r"/api/checklists/templates(/.*)?", "admin"),
        ("DELETE", rf"/api/visits/{_SEG}", "admin"),
        # planner: backoffice corrections, sign-off, requests, exports, audit and eval reads
        ("PATCH", rf"/api/visits/{_SEG}/items/{_SEG}", "planner"),
        ("PATCH", rf"/api/visits/{_SEG}/flags/{_SEG}", "planner"),
        ("POST", rf"/api/visits/{_SEG}/photo-requests", "planner"),
        ("PATCH", rf"/api/checklists/visits/{_SEG}/items/{_SEG}", "planner"),
        ("GET", rf"/api/visits/{_SEG}/export/reonic", "planner"),
        ("GET", rf"/api/checklists/visits/{_SEG}/export/reonic", "planner"),
        ("GET", rf"/api/visits/{_SEG}/audit-events", "planner"),
        ("GET", r"/api/eval", "planner"),
        # consultant: what the iOS field app calls
        ("POST", r"/api/visits", "consultant"),
        ("POST", r"/api/visits/batch", "consultant"),
        ("POST", rf"/api/visits/{_SEG}/(photos|photos/batch|process|sync|live-bundle|submit|voice-note)", "consultant"),
        ("POST", r"/api/d3/preview", "consultant"),
        ("POST", r"/api/checklists/visits", "consultant"),
        ("POST", rf"/api/checklists/visits/{_SEG}/(autofill-transcript|voice-note)", "consultant"),
        ("POST", r"/api/voice/(transcribe|speak)", "consultant"),
        ("GET", r"/api/auth/me", "consultant"),
    )
)


def required_role(method: str, path: str) -> str:
    """Minimum role for a request. Unlisted GET is consultant; unlisted writes need planner."""
    verb = method.upper()
    # HEAD runs the GET handler, so it must need the same role as GET
    if verb == "HEAD":
        verb = "GET"
    norm = path.rstrip("/") or "/"
    for rule_method, pattern, role in ROLE_RULES:
        if rule_method in (verb, "*") and pattern.fullmatch(norm):
            return role
    return "consultant" if verb in {"GET", "HEAD"} else "planner"


def role_allows(role: str, needed: str) -> bool:
    return ROLE_RANK.get(role, 0) >= ROLE_RANK[needed]


# --- actor override ----------------------------------------------------------------------


def server_actor(principal: Principal | None, client_actor: str) -> tuple[str, str | None]:
    """Actor enum value and username to store. Sessions override the client's claim.

    The service token keeps the client-supplied actor (the iOS app acts as consultant with it)
    and records no username, so its behaviour stays as before accounts existed.
    """
    if principal is None or principal.is_service:
        return client_actor, None
    return principal.actor_role, principal.username


# --- HTTP --------------------------------------------------------------------------------

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


def _iso(ts: int) -> str:
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _detail(status_code: int, detail: str) -> JSONResponse:
    # The contract's {"detail": ...} body, not the app-wide error envelope.
    return JSONResponse({"detail": detail}, status_code=status_code)


def _client_ip(request: Request) -> str:
    # Behind Cloud Run every request arrives from Google's front end, so the socket peer
    # would put all users into one rate-limit bucket. With TRUST_FORWARDED_FOR=1 we take
    # the right-most X-Forwarded-For entry: the one the trusted proxy appended, which a
    # client cannot spoof (left-most entries are client-controlled).
    if os.environ.get("TRUST_FORWARDED_FOR", "").strip() == "1":
        # getlist: a client can send its own extra header line; join all lines so the
        # proxy-appended hop is still the right-most one
        forwarded = ",".join(request.headers.getlist("X-Forwarded-For"))
        hops = [h.strip() for h in forwarded.split(",") if h.strip()]
        if hops:
            return hops[-1][:64]
    return request.client.host if request.client else "unknown"


@router.post("/login")
def login(body: LoginBody, request: Request) -> Response:
    secret = session_secret()
    if secret is None:
        return _detail(503, "Accounts are not configured")
    username = body.username.strip().lower()
    ip = _client_ip(request)
    ticket = limiter.reserve(username, ip)
    if ticket is None:
        return _detail(429, "Too many attempts, try again later")
    user = load_users().get(username)
    salt, digest = (user.salt, user.hash) if user is not None else _dummy()
    password_ok = verify_password(body.password, salt, digest)
    if user is None or user.disabled or not password_ok:
        log.info("Login failed.")
        return _detail(401, "Invalid username or password")
    limiter.release(username, ip, ticket)
    token, exp = issue_token(user, secret)
    log.info("Login succeeded for %s.", user.username)
    return JSONResponse(
        {
            "token": token,
            "expires_at": _iso(exp),
            "user": {"username": user.username, "display_name": user.display_name, "role": user.role},
        },
        headers={"Cache-Control": "no-store"},
    )


@router.post("/logout", status_code=204)
def logout(request: Request) -> Response:
    """Revoke the caller's session token so it stops working before it expires."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        revoke_session_token(auth[7:].strip())
    return Response(status_code=204)


@router.get("/me")
def me(request: Request) -> Any:
    principal = getattr(request.state, "principal", None)
    if principal is None:  # unreachable behind the auth middleware
        return JSONResponse({"detail": "Unauthorized"}, status_code=401, headers={"WWW-Authenticate": "Bearer"})
    return {
        "user": principal.public(),
        "expires_at": _iso(principal.expires_at) if principal.expires_at else None,
    }
