from __future__ import annotations

import math
import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..models import Capture, Intention
from ..security.ratelimit import Limit, limiter


def rate_limit(
    key: str, limit: Limit, message: str = "Too many attempts. Try again in a few minutes."
) -> None:
    retry = limiter.hit(key, limit)
    if retry is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, message, headers={"Retry-After": str(math.ceil(retry))}
        )


def not_found(what: str = "That item") -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{what} doesn't exist (or isn't yours).")


def own_intention(db: Session, user_id: uuid.UUID, intention_id: uuid.UUID) -> Intention:
    it = db.get(Intention, intention_id)
    # Same answer for "missing" and "someone else's": no existence oracle.
    if it is None or it.user_id != user_id:
        raise not_found()
    return it


def own_capture(db: Session, user_id: uuid.UUID, capture_id: uuid.UUID) -> Capture:
    cap = db.get(Capture, capture_id)
    if cap is None or cap.user_id != user_id:
        raise not_found("That capture")
    return cap
