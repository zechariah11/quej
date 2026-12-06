"""The single quej service: JSON API under /api, the built web app everywhere else."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from . import __version__, bootstrap
from .api import auth_routes, captures, crate
from .config import Settings, get_settings
from .db import session_scope
from .security.middleware import SecurityMiddleware
from .worker import Worker, set_worker

log = logging.getLogger("quej")

_NO_CACHE = {"Cache-Control": "no-cache"}
_IMMUTABLE = {"Cache-Control": "public, max-age=31536000, immutable"}


def _prepare_dirs(settings: Settings) -> None:
    settings.assets_dir.mkdir(parents=True, exist_ok=True, mode=0o750)


def create_app(settings: Settings | None = None, *, start_worker: bool | None = None) -> FastAPI:
    settings = settings or get_settings()
    run_worker = settings.worker_enabled if start_worker is None else start_worker

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        _prepare_dirs(settings)
        try:
            with session_scope() as db:
                if bootstrap.setup_required(db):
                    bootstrap.announce_setup_code(settings)
        except Exception:  # noqa: BLE001 - the API still starts; /api/session will report the error
            log.exception("could not reach the database at startup")
        worker = Worker(settings) if run_worker else None
        if worker is not None:
            set_worker(worker)
            worker.start()
        if not settings.llm_enabled:
            log.warning("No Anthropic API key: screenshots are saved but not read automatically.")
        if not settings.kakao_enabled:
            log.warning("No Kakao REST key: venues are not matched to map places.")
        try:
            yield
        finally:
            if worker is not None:
                worker.stop()
                set_worker(None)

    app = FastAPI(
        title="quej",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(SecurityMiddleware, settings=settings)
    app.include_router(auth_routes.router)
    app.include_router(captures.router)
    app.include_router(crate.router)

    @app.get("/api/health", include_in_schema=False)
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.api_route(
        "/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False
    )
    def api_not_found(rest: str) -> Response:
        return JSONResponse({"detail": "Not found."}, status_code=404)

    if settings.static_dir is not None:
        _mount_spa(app, settings.static_dir.resolve())
    return app


def _mount_spa(app: FastAPI, root: Path) -> None:
    index = root / "index.html"
    if not index.exists():
        log.warning("static_dir %s has no index.html; the web app will not be served", root)
        return

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def spa(path: str, request: Request) -> Response:
        if path:
            candidate = (root / path).resolve()
            # Never serve anything outside the build directory.
            if candidate.is_relative_to(root) and candidate.is_file():
                if path.startswith("assets/"):
                    headers = _IMMUTABLE  # content-hashed by Vite
                else:
                    headers = _NO_CACHE  # sw.js, manifest, icons: revalidate
                return FileResponse(candidate, headers=headers)
            if "." in path.rsplit("/", 1)[-1]:
                raise HTTPException(404)
        return FileResponse(index, headers=_NO_CACHE)


def app_factory() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return create_app()
