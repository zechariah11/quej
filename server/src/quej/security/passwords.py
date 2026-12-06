"""Password hashing with Argon2id (argon2-cffi defaults: t=3, m=64 MiB, p=4)."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 1024  # long enough for passphrases, short enough to bound hashing cost

_hasher = PasswordHasher()
# Verifying against this when the username is unknown keeps response times uniform.
_DUMMY_HASH = _hasher.hash("quej-timing-equalizer-not-a-real-password")


def password_problem(password: str) -> str | None:
    """Return a human-readable problem with a proposed new password, or None if it is acceptable."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Use at least {MIN_PASSWORD_LENGTH} characters. A short phrase works well."
    if len(password) > MAX_PASSWORD_LENGTH:
        return "That password is too long."
    if len(set(password)) < 4:
        return "That password is too repetitive."
    return None


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str | None, password: str) -> bool:
    if len(password) > MAX_PASSWORD_LENGTH:
        return False
    try:
        return _hasher.verify(stored_hash or _DUMMY_HASH, password) and stored_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    return _hasher.check_needs_rehash(stored_hash)
