"""First-run setup: the owner account can only be created with a one-time code.

The code comes from QUEJ_SETUP_CODE, or is generated and printed to the server log at
startup. It stops working as soon as an account exists.
"""

from __future__ import annotations

import logging
import threading

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import Settings
from .models import User
from .security import tokens

log = logging.getLogger(__name__)
_lock = threading.Lock()
_generated: str | None = None


def normalize_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


def setup_required(db: Session) -> bool:
    return (db.scalar(select(func.count()).select_from(User)) or 0) == 0


def setup_code(settings: Settings) -> str:
    global _generated
    if settings.setup_code:
        return settings.setup_code.get_secret_value()
    with _lock:
        if _generated is None:
            _generated = tokens.new_setup_code()
        return _generated


def announce_setup_code(settings: Settings) -> None:
    code = setup_code(settings)
    if settings.setup_code:
        log.warning("No account yet. Open the app and create one with the setup code from QUEJ_SETUP_CODE.")
    else:
        bar = "=" * 56
        # Printed once, to the server's own log only; it is useless after the first account exists.
        log.warning("\n%s\n  No account yet. Setup code: %s\n%s", bar, code, bar)


def check_setup_code(settings: Settings, candidate: str) -> bool:
    return tokens.same(normalize_code(setup_code(settings)), normalize_code(candidate))
