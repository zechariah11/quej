"""Test setup: a real Postgres database (quej_test), migrated with Alembic, emptied per test."""

from __future__ import annotations

import os
import tempfile

# Configure before anything imports quej.config (settings are cached).
_DATA = tempfile.mkdtemp(prefix="quej-test-")
os.environ.update(
    {
        "QUEJ_DATABASE_URL": os.environ.get(
            "QUEJ_TEST_DATABASE_URL", "postgresql+psycopg://quej:quej-dev-only@localhost:5432/quej_test"
        ),
        "QUEJ_DATA_DIR": _DATA,
        "QUEJ_SETUP_CODE": "TEST2-CODE3",
        "QUEJ_WORKER_ENABLED": "false",
        "QUEJ_URL_PREFETCH": "false",
        "QUEJ_PUBLIC_ORIGIN": "http://testserver",
    }
)
for key in ("ANTHROPIC_API_KEY", "QUEJ_ANTHROPIC_API_KEY", "QUEJ_KAKAO_REST_API_KEY", "QUEJ_STATIC_DIR"):
    os.environ.pop(key, None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from quej.config import get_settings  # noqa: E402
from quej.db import Base, get_engine, session_scope  # noqa: E402
from quej.security.ratelimit import limiter  # noqa: E402

SETUP_CODE = "TEST2-CODE3"
PASSWORD = "correct horse battery"


@pytest.fixture(scope="session", autouse=True)
def _schema() -> None:
    from alembic import command

    from quej.cli import _alembic_config

    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    command.upgrade(_alembic_config(), "head")


@pytest.fixture(autouse=True)
def _clean() -> None:
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    limiter.reset()


@pytest.fixture
def settings():
    return get_settings()


@pytest.fixture
def db():
    with session_scope() as s:
        yield s


class Api:
    """TestClient wrapper that echoes the CSRF cookie like the web app does."""

    def __init__(self, client: TestClient) -> None:
        self.c = client

    def _headers(self, headers: dict | None) -> dict:
        h = dict(headers or {})
        token = self.c.cookies.get("quej_csrf")
        if token and "authorization" not in {k.lower() for k in h}:
            h.setdefault("X-CSRF-Token", token)
        return h

    def get(self, url: str, **kw):
        return self.c.get(url, **kw)

    def post(self, url: str, headers: dict | None = None, **kw):
        return self.c.post(url, headers=self._headers(headers), **kw)

    def put(self, url: str, headers: dict | None = None, **kw):
        return self.c.put(url, headers=self._headers(headers), **kw)

    def patch(self, url: str, headers: dict | None = None, **kw):
        return self.c.patch(url, headers=self._headers(headers), **kw)

    def delete(self, url: str, headers: dict | None = None, **kw):
        return self.c.delete(url, headers=self._headers(headers), **kw)


@pytest.fixture
def client():
    from quej.main import create_app

    with TestClient(create_app(start_worker=False)) as c:
        yield c


@pytest.fixture
def api(client) -> Api:
    a = Api(client)
    a.get("/api/session")  # picks up the CSRF cookie
    return a


@pytest.fixture
def signed_in(api: Api) -> Api:
    r = api.post("/api/setup", json={"code": SETUP_CODE, "username": "me", "password": PASSWORD})
    assert r.status_code == 200, r.text
    return api


def process_all(settings) -> None:
    from quej.worker import claim_next, run_one

    while (cid := claim_next()) is not None:
        run_one(cid, settings)
