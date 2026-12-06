"""Who is calling: session cookies for the app, bearer tokens for the iOS Shortcut."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import timedelta

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_db
from ..models import ApiToken, AuthSession, User, utcnow
from . import tokens

SCOPE_CAPTURE = "capture:create"
TOKEN_SCOPES = (SCOPE_CAPTURE,)
_TOUCH_EVERY = timedelta(minutes=5)


def session_cookie_name(settings: Settings) -> str:
    # The __Host- prefix makes browsers reject the cookie unless it is Secure, host-only and Path=/.
    return "__Host-quej_session" if settings.secure_cookies else "quej_session"


def csrf_cookie_name(settings: Settings) -> str:
    return "__Host-quej_csrf" if settings.secure_cookies else "quej_csrf"


def client_ip(request: Request, settings: Settings) -> str:
    if settings.trust_proxy_headers:
        # Use the entry your own proxy added (the last one). Entries to its left come from the
        # client and can be forged. This assumes exactly one proxy in front of the app.
        fwd = request.headers.get("x-forwarded-for")
        if fwd and (last := fwd.split(",")[-1].strip()):
            return last[:64]
    return (request.client.host if request.client else "unknown")[:64]


@dataclass
class Principal:
    user: User
    via: str  # "session" | "token"
    scopes: frozenset[str] = field(default_factory=frozenset)
    session_id: uuid.UUID | None = None
    token_id: uuid.UUID | None = None

    @property
    def key(self) -> str:
        return f"{self.via}:{self.token_id or self.user.id}"


# ---- sessions -------------------------------------------------------------------------------


def start_session(db: Session, user: User, request: Request, response: Response, settings: Settings) -> None:
    raw = tokens.new_session_token()
    now = utcnow()
    db.add(
        AuthSession(
            user_id=user.id,
            token_hash=tokens.digest(raw),
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(days=settings.session_ttl_days),
            user_agent=(request.headers.get("user-agent") or "")[:256],
            ip=client_ip(request, settings),
        )
    )
    db.commit()
    response.set_cookie(
        session_cookie_name(settings),
        raw,
        max_age=settings.session_ttl_days * 86400,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/",
    )
    # Rotate the CSRF token whenever the session changes.
    set_csrf_cookie(response, settings, tokens.new_csrf_token())


def end_session(db: Session, principal: Principal, response: Response, settings: Settings) -> None:
    if principal.session_id:
        db.query(AuthSession).filter(AuthSession.id == principal.session_id).delete()
        db.commit()
    response.delete_cookie(session_cookie_name(settings), path="/", secure=settings.secure_cookies)


def set_csrf_cookie(response: Response, settings: Settings, value: str) -> None:
    # Readable by the page's own script (double-submit pattern), never sent cross-site.
    response.set_cookie(
        csrf_cookie_name(settings),
        value,
        max_age=settings.session_ttl_days * 86400,
        httponly=False,
        secure=settings.secure_cookies,
        samesite="strict",
        path="/",
    )


def _session_principal(db: Session, raw: str, settings: Settings) -> Principal | None:
    row = db.scalar(select(AuthSession).where(AuthSession.token_hash == tokens.digest(raw)))
    if row is None:
        return None
    now = utcnow()
    idle_limit = row.last_seen_at + timedelta(days=settings.session_idle_days)
    if now >= row.expires_at or now >= idle_limit:
        db.delete(row)
        db.commit()
        return None
    if now - row.last_seen_at > _TOUCH_EVERY:
        row.last_seen_at = now
        db.commit()
    return Principal(user=row.user, via="session", scopes=frozenset({"*"}), session_id=row.id)


def _token_principal(db: Session, raw: str) -> Principal | None:
    if not raw.startswith(tokens.API_TOKEN_PREFIX) or len(raw) > 128:
        return None
    row = db.scalar(select(ApiToken).where(ApiToken.token_hash == tokens.digest(raw)))
    if row is None or row.revoked_at is not None:
        return None
    now = utcnow()
    if row.last_used_at is None or now - row.last_used_at > _TOUCH_EVERY:
        row.last_used_at = now
        db.commit()
    return Principal(user=row.user, via="token", scopes=frozenset(row.scopes), token_id=row.id)


def optional_principal(
    request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> Principal | None:
    auth = request.headers.get("authorization")
    if auth:
        # A request that presents a token is judged by the token alone, never by cookies.
        scheme, _, value = auth.partition(" ")
        if scheme.lower() != "bearer" or not value:
            return None
        return _token_principal(db, value.strip())
    raw = request.cookies.get(session_cookie_name(settings))
    if not raw or len(raw) > 128:
        return None
    return _session_principal(db, raw, settings)


_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Sign in to continue.",
    headers={"WWW-Authenticate": "Bearer"},
)


def require_user(principal: Principal | None = Depends(optional_principal)) -> Principal:
    """Full access: only an interactive session qualifies."""
    if principal is None or principal.via != "session":
        raise _UNAUTHORIZED
    return principal


def require_scope(scope: str):
    def dep(principal: Principal | None = Depends(optional_principal)) -> Principal:
        if principal is None:
            raise _UNAUTHORIZED
        if "*" not in principal.scopes and scope not in principal.scopes:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This token cannot do that.")
        return principal

    return dep
