"""HTTP-level protections: CSRF for cookie-authenticated writes, and security headers."""

from __future__ import annotations

import logging

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from ..config import Settings
from . import tokens
from .auth import csrf_cookie_name, session_cookie_name, set_csrf_cookie

log = logging.getLogger(__name__)

_UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def _csp(settings: Settings) -> str:
    directives = [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self' blob: data:",
        "font-src 'self'",
        "connect-src 'self'",
        "manifest-src 'self'",
        "worker-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
    if settings.secure_cookies:
        directives.append("upgrade-insecure-requests")
    return "; ".join(directives)


class SecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, settings: Settings) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        self.settings = settings
        self.csp = _csp(settings)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.url.path
        is_api = path.startswith("/api/")

        if is_api and request.method in _UNSAFE:
            problem = self._csrf_problem(request)
            if problem:
                return self._secure(JSONResponse({"detail": problem}, status_code=403), is_api=True)

        response = await call_next(request)

        # Make sure the page always has a CSRF token to echo back.
        csrf_missing = is_api and csrf_cookie_name(self.settings) not in request.cookies
        if csrf_missing and not any("csrf" in v for v in response.headers.getlist("set-cookie")):
            set_csrf_cookie(response, self.settings, tokens.new_csrf_token())
        return self._secure(response, is_api=is_api)

    def _csrf_problem(self, request: Request) -> str | None:
        # Bearer-token requests carry no ambient credentials, so CSRF does not apply to them.
        if request.headers.get("authorization"):
            if session_cookie_name(self.settings) in request.cookies:
                # Don't let a request mix the two; it makes intent ambiguous.
                return "Send either a token or a session, not both."
            return None
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") not in self.settings.allowed_origins:
            log.warning(
                "Blocked a write from origin %r. If that is where you open the app, set QUEJ_PUBLIC_ORIGIN to it.",
                origin[:100],
            )
            return "Cross-origin request blocked."
        cookie = request.cookies.get(csrf_cookie_name(self.settings))
        header = request.headers.get("x-csrf-token")
        if not cookie or not header or not tokens.same(cookie, header):
            return "Missing or invalid CSRF token. Reload the page and try again."
        return None

    def _secure(self, response: Response, *, is_api: bool) -> Response:
        h = response.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("Referrer-Policy", "no-referrer")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        h.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        h.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()",
        )
        h.setdefault("Content-Security-Policy", self.csp)
        if self.settings.secure_cookies:
            h.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
        if is_api:
            h.setdefault("Cache-Control", "no-store")  # private images set their own
        return response
