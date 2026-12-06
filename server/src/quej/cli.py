"""quej command line: serve, migrate, create-owner, reset-password."""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

from sqlalchemy import delete, select


def _alembic_config():  # type: ignore[no-untyped-def]
    from alembic.config import Config

    here = Path(__file__).resolve().parent
    cfg = Config()
    cfg.set_main_option("script_location", str(here / "migrations"))
    return cfg


def migrate() -> None:
    from alembic import command

    command.upgrade(_alembic_config(), "head")
    print("Database is up to date.")


def _ask_password() -> str:
    from .security.passwords import password_problem

    while True:
        pw = getpass.getpass("New password: ")
        problem = password_problem(pw)
        if problem:
            print(problem)
            continue
        if getpass.getpass("Repeat it: ") != pw:
            print("Those don't match.")
            continue
        return pw


def create_owner(username: str) -> None:
    from .bootstrap import setup_required
    from .db import session_scope
    from .models import User
    from .security.passwords import hash_password

    with session_scope() as db:
        if not setup_required(db):
            sys.exit("An account already exists. Use reset-password instead.")
        db.add(User(username=username.lower(), password_hash=hash_password(_ask_password()), settings={}))
    print(f"Created {username.lower()}.")


def reset_password(username: str) -> None:
    from .db import session_scope
    from .models import AuthSession, User, utcnow
    from .security.passwords import hash_password

    with session_scope() as db:
        user = db.scalar(select(User).where(User.username == username.lower()))
        if user is None:
            sys.exit("No such user.")
        user.password_hash = hash_password(_ask_password())
        user.password_changed_at = utcnow()
        user.failed_logins = 0
        user.locked_until = None
        db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    print("Password changed; every device was signed out.")


def serve(host: str, port: int, reload: bool) -> None:
    import uvicorn

    uvicorn.run(
        "quej.main:app_factory",
        factory=True,
        host=host,
        port=port,
        reload=reload,
        proxy_headers=False,
        server_header=False,
        date_header=False,
    )


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="quej")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="run the web app and API")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--reload", action="store_true")
    sub.add_parser("migrate", help="create or upgrade the database tables")
    c = sub.add_parser("create-owner", help="create the owner account from the terminal")
    c.add_argument("username")
    r = sub.add_parser("reset-password", help="set a new password and sign out everywhere")
    r.add_argument("username")
    args = p.parse_args(argv)
    if args.cmd == "serve":
        serve(args.host, args.port, args.reload)
    elif args.cmd == "migrate":
        migrate()
    elif args.cmd == "create-owner":
        create_owner(args.username)
    elif args.cmd == "reset-password":
        reset_password(args.username)


if __name__ == "__main__":
    main()
