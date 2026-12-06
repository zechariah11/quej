"""Random secrets and how they are stored (only SHA-256 digests ever reach the database).

High-entropy random tokens do not need a slow hash: SHA-256 is enough to make a leaked
database useless for impersonation, and it keeps lookups by hash cheap.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

API_TOKEN_PREFIX = "qj_"  # noqa: S105 - a public marker, not a secret
_SETUP_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I confusion


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def new_csrf_token() -> str:
    return secrets.token_urlsafe(24)


def new_api_token() -> str:
    return API_TOKEN_PREFIX + secrets.token_urlsafe(32)


def new_setup_code() -> str:
    raw = "".join(secrets.choice(_SETUP_ALPHABET) for _ in range(10))
    return f"{raw[:5]}-{raw[5:]}"


def digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def display_prefix(api_token: str) -> str:
    return api_token[: len(API_TOKEN_PREFIX) + 6]
