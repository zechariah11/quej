"""A small in-process sliding-window rate limiter.

Quej runs as a single process for one person, so in-memory state is enough. If it is ever
scaled out, move this to Postgres or Redis.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Limit:
    max_events: int
    per_seconds: int


LOGIN_PER_IP = Limit(8, 15 * 60)
LOGIN_GLOBAL = Limit(30, 60 * 60)
SETUP_PER_IP = Limit(5, 15 * 60)
CAPTURE_PER_PRINCIPAL = Limit(120, 60 * 60)
TOKEN_CREATE = Limit(10, 60 * 60)
PASSWORD_CHANGE = Limit(5, 15 * 60)


class RateLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: Limit, now: float | None = None) -> float | None:
        """Record an event. Returns None if allowed, otherwise seconds until the next slot frees up."""
        now = time.monotonic() if now is None else now
        with self._lock:
            q = self._events[key]
            while q and q[0] <= now - limit.per_seconds:
                q.popleft()
            if len(q) >= limit.max_events:
                return max(1.0, q[0] + limit.per_seconds - now)
            q.append(now)
            return None

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._events.clear()
            else:
                self._events.pop(key, None)


limiter = RateLimiter()
