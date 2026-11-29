"""User accounts and server-side sessions (file backed, single process).

Passwords are stored as scrypt hashes. Session tokens are never stored: only
their sha256 digest is kept, in memory and in AUTH_DIR/sessions.json so that a
restart keeps users logged in. Nothing here logs passwords or tokens.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import tempfile
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

log = logging.getLogger("app.accounts")

ROLES: tuple[str, ...] = ("consultant", "planner", "admin")
ROLE_RANK: dict[str, int] = {"consultant": 1, "planner": 2, "admin": 3}

USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,64}$")
PASSWORD_MIN, PASSWORD_MAX = 8, 256

SCRYPT_N, SCRYPT_R, SCRYPT_P, SCRYPT_DKLEN = 2**14, 8, 1, 64
_SCRYPT_MAXMEM = 64 * 1024 * 1024
_SALT_BYTES = 16

DEFAULT_AUTH_DIR = "data/auth"
DEFAULT_SESSION_HOURS = 12.0

RATE_LIMIT_FAILURES = 5
RATE_LIMIT_WINDOW_S = 300.0
_RATE_LIMIT_MAX_KEYS = 10_000


class AccountError(ValueError):
    """Invalid account operation (bad username, duplicate user, weak password ...)."""


class RateLimitedError(Exception):
    """Too many failed logins for this username."""


@dataclass(frozen=True)
class Principal:
    """The authenticated caller of a request."""

    username: str
    display_name: str
    role: str
    is_service: bool = False
    expires_at: datetime | None = None

    @property
    def actor_role(self) -> str:
        """Role value used by the pipeline's actor enums (consultant | planner)."""
        return "consultant" if self.role == "consultant" else "planner"

    def public(self) -> dict[str, str]:
        return {"username": self.username, "display_name": self.display_name, "role": self.role}


SERVICE_PRINCIPAL = Principal(username="service", display_name="Service", role="admin", is_service=True)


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
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
    except ValueError:
        return False
    _, candidate_b64 = hash_password(password, salt)
    return hmac.compare_digest(base64.b64decode(candidate_b64), expected)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, UTC).isoformat().replace("+00:00", "Z")


def _write_private_atomic(path: Path, data: dict[str, Any]) -> None:
    """Write JSON next to the target with mode 0600, fsync, then rename over it."""
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(tmp_name, 0o600)
        except OSError:  # some FUSE mounts refuse chmod
            log.warning("could not set mode 0600 on %s", path.name)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
        raise


def _read_json(path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        log.error("could not read %s; treating as empty", path.name)
        return {}
    return raw if isinstance(raw, dict) else {}


def _mtime(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


class AccountStore:
    """Users plus sessions in ``auth_dir``; safe for concurrent request threads."""

    def __init__(
        self,
        auth_dir: str | Path,
        session_hours: float = DEFAULT_SESSION_HOURS,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.auth_dir = Path(auth_dir)
        self.session_seconds = max(60.0, float(session_hours) * 3600.0)
        self._clock = clock
        self._lock = threading.RLock()
        self._users: dict[str, dict[str, Any]] = {}
        self._users_mtime = -1
        self._sessions: dict[str, dict[str, Any]] = {}
        self._sessions_mtime = -1
        self._failures: dict[str, deque[float]] = {}
        self.auth_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.auth_dir, 0o700)
        except OSError:
            log.warning("could not set mode 0700 on the auth dir")

    @property
    def users_path(self) -> Path:
        return self.auth_dir / "users.json"

    @property
    def sessions_path(self) -> Path:
        return self.auth_dir / "sessions.json"

    # -- loading (the admin CLI edits users.json while the server runs) ------

    def _load_users(self) -> None:
        mtime = _mtime(self.users_path)
        if mtime != self._users_mtime:
            raw = _read_json(self.users_path).get("users", {})
            self._users = raw if isinstance(raw, dict) else {}
            self._users_mtime = mtime

    def _save_users(self) -> None:
        _write_private_atomic(self.users_path, {"users": self._users})
        self._users_mtime = _mtime(self.users_path)

    def _load_sessions(self) -> None:
        mtime = _mtime(self.sessions_path)
        if mtime != self._sessions_mtime:
            raw = _read_json(self.sessions_path).get("sessions", {})
            self._sessions = raw if isinstance(raw, dict) else {}
            self._sessions_mtime = mtime

    def _save_sessions(self) -> None:
        now = self._clock()
        self._sessions = {
            digest: rec
            for digest, rec in self._sessions.items()
            if isinstance(rec, dict) and float(rec.get("expires", 0)) > now
        }
        _write_private_atomic(self.sessions_path, {"sessions": self._sessions})
        self._sessions_mtime = _mtime(self.sessions_path)

    # -- user management (CLI and tests) ------------------------------------

    def add_user(self, username: str, password: str, role: str, display_name: str | None = None) -> None:
        if not USERNAME_RE.fullmatch(username):
            raise AccountError("Username must be 3-64 characters of a-z, 0-9, '.', '_' or '-'.")
        if role not in ROLES:
            raise AccountError(f"Role must be one of: {', '.join(ROLES)}.")
        self._check_password(password)
        with self._lock:
            self._load_users()
            if username in self._users:
                raise AccountError(f"User {username!r} already exists.")
            salt, digest = hash_password(password)
            self._users[username] = {
                "username": username,
                "display_name": (display_name or username).strip()[:128] or username,
                "role": role,
                "disabled": False,
                "salt": salt,
                "password_hash": digest,
                "session_epoch": 0,
                "created_at": _iso(self._clock()),
            }
            self._save_users()

    def list_users(self) -> list[dict[str, Any]]:
        with self._lock:
            self._load_users()
            return [
                {k: v for k, v in rec.items() if k not in ("salt", "password_hash")}
                for _, rec in sorted(self._users.items())
            ]

    def set_disabled(self, username: str, disabled: bool) -> None:
        with self._lock:
            self._load_users()
            rec = self._require_user(username)
            rec["disabled"] = disabled
            if disabled:
                rec["session_epoch"] = int(rec.get("session_epoch", 0)) + 1
            self._save_users()

    def reset_password(self, username: str, password: str) -> None:
        self._check_password(password)
        with self._lock:
            self._load_users()
            rec = self._require_user(username)
            rec["salt"], rec["password_hash"] = hash_password(password)
            # invalidates every existing session of this user
            rec["session_epoch"] = int(rec.get("session_epoch", 0)) + 1
            self._save_users()

    def _require_user(self, username: str) -> dict[str, Any]:
        rec = self._users.get(username)
        if rec is None:
            raise AccountError(f"Unknown user {username!r}.")
        return rec

    @staticmethod
    def _check_password(password: str) -> None:
        if not (PASSWORD_MIN <= len(password) <= PASSWORD_MAX):
            raise AccountError(f"Password must be {PASSWORD_MIN}-{PASSWORD_MAX} characters.")

    # -- login / sessions -----------------------------------------------------

    def _prune_failures(self, username: str, now: float) -> deque[float]:
        window = self._failures.get(username)
        if window is None:
            window = deque()
        while window and now - window[0] >= RATE_LIMIT_WINDOW_S:
            window.popleft()
        return window

    def _record_failure(self, username: str, now: float) -> None:
        if len(self._failures) >= _RATE_LIMIT_MAX_KEYS:
            for key in [k for k in self._failures if not self._prune_failures(k, now)]:
                del self._failures[key]
            if len(self._failures) >= _RATE_LIMIT_MAX_KEYS:
                self._failures.clear()
        window = self._prune_failures(username, now)
        window.append(now)
        self._failures[username] = window

    def login(self, username: str, password: str) -> tuple[str, datetime, Principal]:
        """Return (token, expires_at, principal) or raise RateLimitedError / PermissionError."""
        now = self._clock()
        with self._lock:
            if len(self._prune_failures(username, now)) >= RATE_LIMIT_FAILURES:
                raise RateLimitedError
            self._load_users()
            rec = self._users.get(username)
        if rec is None:
            # equalise timing with the known-user path
            hash_password(password, b"\x00" * _SALT_BYTES)
            ok = False
        else:
            ok = verify_password(password, rec["salt"], rec["password_hash"]) and not rec.get("disabled")
        if not ok or rec is None:
            with self._lock:
                self._record_failure(username, now)
            raise PermissionError("invalid credentials")

        token = secrets.token_urlsafe(32)
        expires = now + self.session_seconds
        with self._lock:
            self._failures.pop(username, None)
            self._load_sessions()
            self._sessions[token_digest(token)] = {
                "username": username,
                "epoch": int(rec.get("session_epoch", 0)),
                "expires": expires,
            }
            self._save_sessions()
        expires_at = datetime.fromtimestamp(expires, UTC)
        return token, expires_at, self._principal(rec, expires_at)

    def authenticate(self, token: str) -> Principal | None:
        """Resolve a session token to a principal, or None when unknown/expired/revoked."""
        digest = token_digest(token)
        now = self._clock()
        with self._lock:
            self._load_sessions()
            session = self._sessions.get(digest)
            if session is None:
                return None
            if float(session.get("expires", 0)) <= now:
                self._sessions.pop(digest, None)
                self._save_sessions()
                return None
            self._load_users()
            rec = self._users.get(str(session.get("username")))
            if (
                rec is None
                or rec.get("disabled")
                or int(rec.get("session_epoch", 0)) != int(session.get("epoch", 0))
            ):
                return None
            return self._principal(rec, datetime.fromtimestamp(float(session["expires"]), UTC))

    def logout(self, token: str) -> None:
        digest = token_digest(token)
        with self._lock:
            self._load_sessions()
            if self._sessions.pop(digest, None) is not None:
                self._save_sessions()

    @staticmethod
    def _principal(rec: dict[str, Any], expires_at: datetime) -> Principal:
        return Principal(
            username=rec["username"],
            display_name=rec.get("display_name") or rec["username"],
            role=rec["role"],
            expires_at=expires_at,
        )


_store: AccountStore | None = None
_store_key: tuple[str, str] | None = None
_store_lock = threading.Lock()


def _session_hours_from_env() -> float:
    raw = os.environ.get("SESSION_HOURS", "").strip()
    try:
        value = float(raw) if raw else DEFAULT_SESSION_HOURS
    except ValueError:
        return DEFAULT_SESSION_HOURS
    return value if value > 0 else DEFAULT_SESSION_HOURS


def get_store() -> AccountStore:
    """Process-wide store; rebuilt when AUTH_DIR or SESSION_HOURS change (tests, CLI)."""
    global _store, _store_key
    auth_dir = os.environ.get("AUTH_DIR", "").strip() or DEFAULT_AUTH_DIR
    hours = _session_hours_from_env()
    key = (auth_dir, str(hours))
    with _store_lock:
        if _store is None or _store_key != key:
            _store = AccountStore(auth_dir, hours)
            _store_key = key
        return _store


def install_store(store: AccountStore | None) -> None:
    """Test hook: force a specific store (None resets to env-driven)."""
    global _store, _store_key
    with _store_lock:
        _store = store
        _store_key = None if store is None else ("<installed>", "")
        if store is not None:
            _store_key = (os.environ.get("AUTH_DIR", "").strip() or DEFAULT_AUTH_DIR, str(_session_hours_from_env()))
