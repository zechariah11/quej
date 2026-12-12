"""In-process capture worker.

One background thread claims queued captures with FOR UPDATE SKIP LOCKED, so running more
than one server process stays safe. The API wakes it right after a capture is stored; it also
polls every few seconds and sweeps ended items once an hour.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select, text, update

from .capture.pipeline import process_capture
from .config import Settings
from .db import session_scope
from .models import Capture, Happening, Intention, utcnow

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
STALE_AFTER = timedelta(minutes=5)
# Ended items stay in the crate's "Just ended" group this long before moving to history, so
# something you save after it already ended doesn't vanish within the hour.
JUST_ENDED_DAYS = 3
POLL_SECONDS = 5.0
SWEEP_SECONDS = 3600.0

_CLAIM = text(
    """
    UPDATE captures SET status = 'processing', attempts = attempts + 1, claimed_at = now()
    WHERE id = (
        SELECT id FROM captures
        WHERE status = 'queued' AND attempts < :max_attempts
        ORDER BY created_at
        FOR UPDATE SKIP LOCKED
        LIMIT 1
    )
    RETURNING id
    """
)


def claim_next() -> uuid.UUID | None:
    with session_scope() as db:
        row = db.execute(_CLAIM, {"max_attempts": MAX_ATTEMPTS}).first()
        db.commit()
        return row[0] if row else None


def run_one(capture_id: uuid.UUID, settings: Settings) -> None:
    try:
        with session_scope() as db:
            process_capture(db, capture_id, settings)
    except Exception as e:  # noqa: BLE001 - one bad capture must not stop the worker
        log.exception("capture %s failed", capture_id)
        with session_scope() as db:
            cap = db.get(Capture, capture_id)
            if cap is not None:
                retry = cap.attempts < MAX_ATTEMPTS
                cap.status = "queued" if retry else "failed"
                cap.error = f"{type(e).__name__}"[:500]
                db.commit()


def recover_stale() -> int:
    """Captures left 'processing' by a crash go back to the queue.

    Judged by when they were claimed: an old capture that another process just picked up is
    still being worked on and must not be processed twice."""
    with session_scope() as db:
        stale = or_(Capture.claimed_at.is_(None), Capture.claimed_at < utcnow() - STALE_AFTER)
        res = db.execute(update(Capture).where(Capture.status == "processing", stale).values(status="queued"))
        db.commit()
        return res.rowcount or 0


def sweep_ended(settings: Settings) -> int:
    """Items that ended a few days ago and were never visited become 'missed' (kept, out of
    the way). The grace period also covers saves made after the end: you see "ended" first."""
    cutoff = time_today(settings) - timedelta(days=JUST_ENDED_DAYS)
    with session_scope() as db:
        ended = select(Happening.id).where(Happening.ends_on.is_not(None), Happening.ends_on < cutoff)
        res = db.execute(
            update(Intention)
            .where(
                Intention.happening_id.in_(ended),
                Intention.state.in_(("active", "inbox", "pencilled")),
                Intention.created_at < utcnow() - timedelta(days=JUST_ENDED_DAYS),
            )
            .values(state="missed", decided_at=utcnow())
        )
        db.commit()
        return res.rowcount or 0


def time_today(settings: Settings) -> date:
    return datetime.now(ZoneInfo(settings.timezone)).date()


class Worker:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_sweep = 0.0

    def start(self) -> None:
        if self._thread is not None:
            return
        try:
            n = recover_stale()
            if n:
                log.info("requeued %d stale captures", n)
        except Exception:  # noqa: BLE001
            log.exception("stale capture recovery failed")
        self._thread = threading.Thread(target=self._loop, name="quej-worker", daemon=True)
        self._thread.start()

    def wake(self) -> None:
        self._wake.set()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout)
            self._thread = None

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                if time.monotonic() - self._last_sweep > SWEEP_SECONDS:
                    self._last_sweep = time.monotonic()
                    n = sweep_ended(self.settings)
                    if n:
                        log.info("marked %d ended items as missed", n)
                while not self._stop.is_set():
                    cid = claim_next()
                    if cid is None:
                        break
                    run_one(cid, self.settings)
            except Exception:  # noqa: BLE001 - e.g. database briefly unavailable
                log.exception("worker loop error")
            self._wake.wait(POLL_SECONDS)
            self._wake.clear()


_worker: Worker | None = None


def get_worker() -> Worker | None:
    return _worker


def set_worker(w: Worker | None) -> None:
    global _worker
    _worker = w
