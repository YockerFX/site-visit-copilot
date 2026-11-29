"""Admin CLI for accounts: add / list / disable / enable / reset-password.

    uv run python -m app.auth_admin add lisa --role planner --display-name "Lisa Meier"

Passwords are read with getpass (twice); there are no default accounts.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from app import accounts


def _ask_password() -> str:
    first = getpass.getpass("Password: ")
    if first != getpass.getpass("Repeat password: "):
        raise accounts.AccountError("Passwords do not match.")
    return first


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="app.auth_admin", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="create a user")
    add.add_argument("username")
    add.add_argument("--role", required=True, choices=accounts.ROLES)
    add.add_argument("--display-name", default=None)
    sub.add_parser("list", help="list users")
    for name in ("disable", "enable"):
        sub.add_parser(name, help=f"{name} a user").add_argument("username")
    sub.add_parser("reset-password", help="set a new password and end all sessions").add_argument("username")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = accounts.get_store()
    try:
        if args.command == "add":
            store.add_user(args.username, _ask_password(), args.role, args.display_name)
            print(f"created {args.username} ({args.role})")
        elif args.command == "list":
            for user in store.list_users():
                state = "disabled" if user.get("disabled") else "active"
                print(f"{user['username']}\t{user['role']}\t{state}\t{user.get('display_name', '')}")
        elif args.command in ("disable", "enable"):
            store.set_disabled(args.username, args.command == "disable")
            print(f"{args.command}d {args.username}")
        elif args.command == "reset-password":
            store.reset_password(args.username, _ask_password())
            print(f"password reset for {args.username}; existing sessions ended")
    except accounts.AccountError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
