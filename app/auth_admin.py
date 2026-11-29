"""Account administration CLI: ``uv run python -m app.auth_admin <command>``.

Edits the users file (AUTH_USERS_FILE, default data/auth/users.json). Passwords are read with
getpass and never printed. ``export`` prints the AUTH_USERS JSON for a secret manager.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path
from typing import Any

from app import accounts


def _read_records(path: Path) -> list[dict[str, Any]]:
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    data = json.loads(raw)
    if not isinstance(data, list):
        raise SystemExit(f"{path} is not a JSON array")
    return data


def _write_records(path: Path, records: list[dict[str, Any]]) -> None:
    """Atomic write: temp file (0600) in a 0700 directory, fsync, rename."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(records, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def _find(records: list[dict[str, Any]], username: str) -> dict[str, Any]:
    for rec in records:
        if rec.get("username") == username:
            return rec
    raise SystemExit(f"unknown user: {username}")


def _prompt_password() -> str:
    first = getpass.getpass("Password: ")
    if first != getpass.getpass("Repeat password: "):
        raise SystemExit("passwords do not match")
    if not accounts.PASSWORD_MIN <= len(first) <= accounts.PASSWORD_MAX:
        raise SystemExit(f"password must be {accounts.PASSWORD_MIN}-{accounts.PASSWORD_MAX} characters")
    return first


def add_user(path: Path, username: str, role: str, display_name: str | None, password: str) -> None:
    username = username.strip().lower()
    if not accounts.USERNAME_RE.fullmatch(username):
        raise SystemExit("username must match ^[a-z0-9._-]{2,32}$")
    if role not in accounts.ROLES:
        raise SystemExit(f"role must be one of: {', '.join(accounts.ROLES)}")
    if not accounts.PASSWORD_MIN <= len(password) <= accounts.PASSWORD_MAX:
        raise SystemExit(f"password must be {accounts.PASSWORD_MIN}-{accounts.PASSWORD_MAX} characters")
    records = _read_records(path)
    if any(r.get("username") == username for r in records):
        raise SystemExit(f"user already exists: {username}")
    salt, digest = accounts.hash_password(password)
    records.append(
        {
            "username": username,
            "display_name": (display_name or username)[:128],
            "role": role,
            "salt": salt,
            "hash": digest,
            "disabled": False,
            "epoch": 0,
        }
    )
    _write_records(path, records)


def set_disabled(path: Path, username: str, disabled: bool) -> None:
    records = _read_records(path)
    rec = _find(records, username)
    rec["disabled"] = disabled
    rec["epoch"] = int(rec.get("epoch", 0)) + 1  # old tokens must not revive on re-enable
    _write_records(path, records)


def reset_password(path: Path, username: str, password: str) -> None:
    if not accounts.PASSWORD_MIN <= len(password) <= accounts.PASSWORD_MAX:
        raise SystemExit(f"password must be {accounts.PASSWORD_MIN}-{accounts.PASSWORD_MAX} characters")
    records = _read_records(path)
    rec = _find(records, username)
    rec["salt"], rec["hash"] = accounts.hash_password(password)
    rec["epoch"] = int(rec.get("epoch", 0)) + 1
    _write_records(path, records)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.auth_admin", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add", help="create a user (prompts for the password)")
    add.add_argument("username")
    add.add_argument("--role", required=True, choices=accounts.ROLES)
    add.add_argument("--display-name", default=None)
    for name in ("disable", "enable", "reset-password"):
        sub.add_parser(name).add_argument("username")
    sub.add_parser("list", help="list users without secrets")
    sub.add_parser("export", help="print the AUTH_USERS JSON to stdout")
    sub.add_parser("gen-secret", help="print a new SESSION_SECRET")
    args = parser.parse_args(argv)

    path = accounts.users_file_path()
    if args.cmd == "gen-secret":
        print(secrets.token_hex(32))
        return 0
    if os.environ.get("AUTH_USERS", "").strip() and args.cmd not in {"list", "export"}:
        print("note: AUTH_USERS is set and takes precedence over the file being edited", file=sys.stderr)
    if args.cmd == "add":
        add_user(path, args.username, args.role, args.display_name, _prompt_password())
        print(f"added {args.username.strip().lower()} ({args.role})")
    elif args.cmd in {"disable", "enable"}:
        set_disabled(path, args.username, args.cmd == "disable")
        print(f"{args.cmd}d {args.username}")
    elif args.cmd == "reset-password":
        reset_password(path, args.username, _prompt_password())
        print(f"password reset for {args.username}; existing sessions are revoked")
    elif args.cmd == "list":
        for rec in _read_records(path):
            state = "disabled" if rec.get("disabled") else "active"
            print(f"{rec.get('username')}\t{rec.get('role')}\t{state}\t{rec.get('display_name', '')}")
    elif args.cmd == "export":
        print(json.dumps(_read_records(path), separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
