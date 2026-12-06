"""Setup, sign-in, sign-out, password, and Shortcut tokens."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import bootstrap
from ..config import Settings, get_settings
from ..db import get_db
from ..models import ApiToken, AuthSession, User, utcnow
from ..security import passwords, ratelimit, tokens
from ..security.auth import (
    SCOPE_CAPTURE,
    Principal,
    client_ip,
    end_session,
    optional_principal,
    require_user,
    session_cookie_name,
    start_session,
)
from .common import not_found, rate_limit

router = APIRouter(prefix="/api", tags=["auth"])

LOCK_AFTER_FAILURES = 10
LOCK_FOR = timedelta(minutes=15)
USERNAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{1,31}$"


class SessionOut(BaseModel):
    authenticated: bool
    setup_required: bool
    username: str | None = None
    features: dict[str, bool]


class SetupIn(BaseModel):
    code: str = Field(min_length=4, max_length=40)
    username: str = Field(pattern=USERNAME_PATTERN)
    password: str = Field(max_length=passwords.MAX_PASSWORD_LENGTH)


class LoginIn(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=passwords.MAX_PASSWORD_LENGTH)


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=passwords.MAX_PASSWORD_LENGTH)
    new_password: str = Field(max_length=passwords.MAX_PASSWORD_LENGTH)


class TokenIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class TokenOut(BaseModel):
    id: uuid.UUID
    name: str
    prefix: str
    scopes: list[str]
    created_at: datetime
    last_used_at: datetime | None


class NewTokenOut(TokenOut):
    token: str


def _features(settings: Settings) -> dict[str, bool]:
    return {"ai": settings.llm_enabled, "maps": settings.kakao_enabled}


@router.get("/session", response_model=SessionOut)
def get_session(
    principal: Principal | None = Depends(optional_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SessionOut:
    signed_in = principal is not None and principal.via == "session"
    return SessionOut(
        authenticated=signed_in,
        setup_required=False if signed_in else bootstrap.setup_required(db),
        username=principal.user.username if signed_in and principal else None,
        features=_features(settings),
    )


@router.post("/setup", response_model=SessionOut)
def setup(
    body: SetupIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SessionOut:
    rate_limit(f"setup:{client_ip(request, settings)}", ratelimit.SETUP_PER_IP)
    if not bootstrap.setup_required(db):
        raise HTTPException(status.HTTP_409_CONFLICT, "Setup is already done. Sign in instead.")
    if not bootstrap.check_setup_code(settings, body.code):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "That setup code isn't right. Check the server log.")
    problem = passwords.password_problem(body.password)
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    user = User(
        username=body.username.lower(), password_hash=passwords.hash_password(body.password), settings={}
    )
    db.add(user)
    db.flush()
    start_session(db, user, request, response, settings)
    return SessionOut(
        authenticated=True, setup_required=False, username=user.username, features=_features(settings)
    )


@router.post("/auth/login", response_model=SessionOut)
def login(
    body: LoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SessionOut:
    ip = client_ip(request, settings)
    rate_limit(f"login:{ip}", ratelimit.LOGIN_PER_IP)
    rate_limit("login:*", ratelimit.LOGIN_GLOBAL)
    user = db.scalar(select(User).where(User.username == body.username.strip().lower()))
    # Always verify, even for unknown users, so timing doesn't reveal which usernames exist.
    ok = passwords.verify_password(user.password_hash if user else None, body.password)
    now = utcnow()
    if user is not None and user.locked_until and user.locked_until > now:
        mins = max(1, int((user.locked_until - now).total_seconds() // 60) + 1)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Too many wrong passwords. Try again in {mins} min.",
            headers={"Retry-After": str(mins * 60)},
        )
    if user is None or not ok:
        if user is not None:
            user.failed_logins += 1
            if user.failed_logins >= LOCK_AFTER_FAILURES:
                user.locked_until = now + LOCK_FOR
                user.failed_logins = 0
            db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Username or password is wrong.")
    user.failed_logins = 0
    user.locked_until = None
    if passwords.needs_rehash(user.password_hash):
        user.password_hash = passwords.hash_password(body.password)
    # A fresh session every time: a pre-existing cookie is never promoted (no session fixation).
    old = request.cookies.get(session_cookie_name(settings))
    if old:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == tokens.digest(old)))
    start_session(db, user, request, response, settings)
    return SessionOut(
        authenticated=True, setup_required=False, username=user.username, features=_features(settings)
    )


@router.post("/auth/logout", status_code=204)
def logout(
    response: Response,
    principal: Principal = Depends(require_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    end_session(db, principal, response, settings)
    response.status_code = 204
    return response


@router.post("/auth/logout-all", status_code=204)
def logout_all(
    response: Response,
    principal: Principal = Depends(require_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    db.execute(delete(AuthSession).where(AuthSession.user_id == principal.user.id))
    db.commit()
    response.delete_cookie(session_cookie_name(settings), path="/", secure=settings.secure_cookies)
    response.status_code = 204
    return response


@router.post("/auth/password", response_model=SessionOut)
def change_password(
    body: PasswordIn,
    request: Request,
    response: Response,
    principal: Principal = Depends(require_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SessionOut:
    rate_limit(f"password:{principal.user.id}", ratelimit.PASSWORD_CHANGE)
    user = principal.user
    if not passwords.verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your current password isn't right.")
    problem = passwords.password_problem(body.new_password)
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    user.password_hash = passwords.hash_password(body.new_password)
    user.password_changed_at = utcnow()
    # Every other device is signed out; this one gets a fresh session.
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    start_session(db, user, request, response, settings)
    return SessionOut(
        authenticated=True, setup_required=False, username=user.username, features=_features(settings)
    )


# ---- Shortcut tokens -----------------------------------------------------------------------


def _token_out(t: ApiToken) -> TokenOut:
    return TokenOut(
        id=t.id, name=t.name, prefix=t.prefix, scopes=list(t.scopes), created_at=t.created_at,
        last_used_at=t.last_used_at,
    )  # fmt: skip


@router.get("/tokens", response_model=list[TokenOut])
def list_tokens(
    principal: Principal = Depends(require_user), db: Session = Depends(get_db)
) -> list[TokenOut]:
    rows = db.scalars(
        select(ApiToken)
        .where(ApiToken.user_id == principal.user.id, ApiToken.revoked_at.is_(None))
        .order_by(ApiToken.created_at.desc())
    )
    return [_token_out(t) for t in rows]


@router.post("/tokens", response_model=NewTokenOut, status_code=201)
def create_token(
    body: TokenIn, principal: Principal = Depends(require_user), db: Session = Depends(get_db)
) -> NewTokenOut:
    rate_limit(f"token:{principal.user.id}", ratelimit.TOKEN_CREATE)
    raw = tokens.new_api_token()
    t = ApiToken(
        user_id=principal.user.id,
        name=body.name.strip(),
        token_hash=tokens.digest(raw),
        prefix=tokens.display_prefix(raw),
        scopes=[SCOPE_CAPTURE],
    )
    db.add(t)
    db.commit()
    # The only time the full token is ever shown.
    return NewTokenOut(**_token_out(t).model_dump(), token=raw)


@router.delete("/tokens/{token_id}", status_code=204)
def revoke_token(
    token_id: uuid.UUID, principal: Principal = Depends(require_user), db: Session = Depends(get_db)
) -> Response:
    t = db.get(ApiToken, token_id)
    if t is None or t.user_id != principal.user.id or t.revoked_at is not None:
        raise not_found("That token")
    t.revoked_at = utcnow()
    db.commit()
    return Response(status_code=204)
