"""Capture intake (app + iOS Shortcut), capture status, venue answers, and private images."""

from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from ..capture import images
from ..capture.links import classify
from ..capture.pipeline import place_from_candidate, resolve_place
from ..config import Settings, get_settings
from ..db import get_db
from ..models import Capture, CaptureAsset, HoursRule, Intention, Place
from ..places.match import Candidate
from ..security import ratelimit
from ..security.auth import SCOPE_CAPTURE, Principal, require_scope, require_user
from ..worker import get_worker
from .common import not_found, own_capture, rate_limit
from .serialize import capture_json

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["captures"])

MAX_TEXT = 20_000
_URL = re.compile(r"https?://[^\s<>\"']+", re.I)
_TEXT_FIELDS = ("text", "url", "input", "link", "caption", "shortcut input")
_TEXTY_MIME = ("text/", "application/json", "application/x-url", "application/octet-stream")


class CaptureCreated(BaseModel):
    id: uuid.UUID
    status: str
    message: str


def _split_url(text: str) -> tuple[str | None, str]:
    """If the text is just a link, return it as the URL."""
    t = text.strip()
    m = _URL.fullmatch(t)
    if m and len(t) <= 2000:
        return t, ""
    return None, text


async def _read_upload(f: UploadFile, limit: int) -> bytes:
    data = await f.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, f"Each image must be under {limit // 1_048_576} MB."
        )
    return data


def _maybe_text(data: bytes, content_type: str | None, filename: str | None) -> str | None:
    """iOS Shortcuts sometimes sends a shared link or caption as a small file. Accept it as text."""
    if len(data) > 64_000:
        return None
    ct = (content_type or "").lower()
    if not (ct.startswith(_TEXTY_MIME) or (filename or "").lower().endswith((".txt", ".url", ".webloc"))):
        return None
    try:
        s = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if "\x00" in s:
        return None
    # .webloc/.url wrappers: keep just the link inside.
    m = _URL.search(s)
    if m and (filename or "").lower().endswith((".url", ".webloc")):
        return m.group(0)
    return s


@router.post("/captures", response_model=CaptureCreated, status_code=202)
async def create_capture(
    request: Request,
    principal: Principal = Depends(require_scope(SCOPE_CAPTURE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CaptureCreated:
    rate_limit(f"capture:{principal.key}", ratelimit.CAPTURE_PER_PRINCIPAL, "That's a lot of saves at once. Try again later.")  # fmt: skip
    per_file = settings.max_upload_mb * 1_048_576
    max_total = per_file * settings.max_images_per_capture + 1_048_576
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > max_total:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "That's too much to save in one go.")

    texts: list[str] = []
    url: str | None = None
    blobs: list[bytes] = []
    ctype = request.headers.get("content-type", "")
    if ctype.startswith("application/json"):
        try:
            body: Any = await request.json()
        except ValueError as e:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "That isn't valid JSON.") from e
        if not isinstance(body, dict):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Send an object with text and/or url.")
        for k in ("text", "url"):
            v = body.get(k)
            if isinstance(v, str) and v.strip():
                texts.append(v)
    elif ctype.startswith(("multipart/form-data", "application/x-www-form-urlencoded")):
        form = await request.form(max_files=settings.max_images_per_capture + 4, max_fields=20, max_part_size=MAX_TEXT * 4)  # fmt: skip
        try:
            for key, value in form.multi_items():
                if isinstance(value, UploadFile):
                    data = await _read_upload(value, per_file)
                    if not data:
                        continue
                    as_text = (
                        None
                        if (value.content_type or "").startswith("image/")
                        else _maybe_text(data, value.content_type, value.filename)
                    )
                    if as_text is not None:
                        texts.append(as_text)
                    else:
                        blobs.append(data)
                elif isinstance(value, str) and value.strip() and key.lower() in _TEXT_FIELDS:
                    texts.append(value)
        finally:
            await form.close()
    elif ctype.startswith("text/plain"):
        raw = await request.body()
        if len(raw) > MAX_TEXT * 4:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "That text is too long.")
        texts.append(raw.decode("utf-8", errors="replace"))
    else:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Send a form, JSON, or plain text.")

    if len(blobs) > settings.max_images_per_capture:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, f"Up to {settings.max_images_per_capture} images per save."
        )

    # Pull out a lone link; keep everything else as the caption text.
    rest: list[str] = []
    for t in dict.fromkeys(t.strip() for t in texts if t.strip()):
        u, remainder = _split_url(t)
        if u and url is None:
            url = u
        elif remainder.strip() or u:
            rest.append(remainder or t)
    text = "\n\n".join(rest)[:MAX_TEXT] or None
    if not url and not text and not blobs:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Nothing to save. Share a link, some text, or a screenshot.",
        )

    cap = Capture(
        user_id=principal.user.id,
        channel="shortcut" if principal.via == "token" else "web",
        url=url,
        text=text,
        status="queued",
        link_meta={},
        extraction={},
        venue_candidates=[],
    )
    db.add(cap)
    db.flush()
    written: list[uuid.UUID] = []
    try:
        for i, data in enumerate(blobs):
            aid = uuid.uuid4()
            stored = images.store_image(data, settings.assets_dir, aid)
            written.append(aid)
            db.add(
                CaptureAsset(
                    id=aid, capture_id=cap.id, ordinal=i, mime="image/jpeg", width=stored.width,
                    height=stored.height, size_bytes=stored.size_bytes, sha256=stored.sha256,
                )
            )  # fmt: skip
        db.commit()
    except images.ImageRejected as e:
        db.rollback()
        for aid in written:
            images.delete_image(settings.assets_dir, aid)
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(e)) from e
    except Exception:
        db.rollback()
        for aid in written:
            images.delete_image(settings.assets_dir, aid)
        raise

    worker = get_worker()
    if worker is not None:
        worker.wake()
    what = f"{len(blobs)} image{'s' if len(blobs) != 1 else ''}" if blobs else ("link" if url else "note")
    return CaptureCreated(id=cap.id, status=cap.status, message=f"Saved {what} to your crate ✓")


@router.get("/captures")
def list_captures(
    principal: Principal = Depends(require_user),
    db: Session = Depends(get_db),
    limit: int = Query(30, ge=1, le=100),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(Capture)
        .where(Capture.user_id == principal.user.id)
        .order_by(Capture.created_at.desc())
        .limit(limit)
    )
    return [capture_json(c) for c in rows]


@router.get("/captures/{capture_id}")
def get_capture(
    capture_id: uuid.UUID, principal: Principal = Depends(require_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    return capture_json(own_capture(db, principal.user.id, capture_id))


@router.post("/captures/{capture_id}/retry", status_code=202)
def retry_capture(
    capture_id: uuid.UUID, principal: Principal = Depends(require_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    cap = own_capture(db, principal.user.id, capture_id)
    if cap.status != "failed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a capture that failed can be retried.")
    cap.status, cap.attempts, cap.error = "queued", 0, None
    db.commit()
    worker = get_worker()
    if worker is not None:
        worker.wake()
    return capture_json(cap)


@router.delete("/captures/{capture_id}", status_code=204)
def delete_capture(
    capture_id: uuid.UUID,
    principal: Principal = Depends(require_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    cap = own_capture(db, principal.user.id, capture_id)
    ids = [a.id for a in cap.assets]
    db.delete(cap)
    db.commit()
    for aid in ids:
        images.delete_image(settings.assets_dir, aid)
    return Response(status_code=204)


class VenueAnswer(BaseModel):
    source_id: str | None = Field(default=None, max_length=32)  # None = "none of these"


@router.post("/captures/{capture_id}/venue")
def answer_venue(
    capture_id: uuid.UUID,
    body: VenueAnswer,
    principal: Principal = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cap = own_capture(db, principal.user.id, capture_id)
    it: Intention | None = db.get(Intention, cap.intention_id) if cap.intention_id else None
    if it is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This capture hasn't been read yet.")
    if body.source_id is not None:
        match = next((c for c in cap.venue_candidates if c.get("source_id") == body.source_id), None)
        if match is None:
            raise not_found("That place option")
        place = place_from_candidate(db, _candidate(match))
    else:
        place = resolve_place(db, {**(cap.extraction or {}), "place_category": None}, None, [classify(cap.url)] if cap.url else [], {})  # fmt: skip
    if place is not None:
        old = it.place or (it.happening.place if it.happening else None)
        if old is not None and old.id != place.id:
            _carry_hours(db, old, place)
        it.place_id = place.id
        if it.happening is not None:
            it.happening.place_id = place.id
        if it.happening is None:
            it.title = place.name[:300]
    it.review_reasons = [r for r in it.review_reasons if r != "choose_venue"]
    if not it.review_reasons and it.state == "inbox":
        it.state = "active"
    db.commit()
    return {"intention_id": str(it.id), "place": place.name if place else None}


def _carry_hours(db: Session, src: Place, dst: Place) -> None:
    """Hours read from the post were stored on the provisional place; the place you picked
    gets them unless it already has hours of its own."""
    if dst.hours or not src.hours or src.kakao_id:
        return
    dst.hours = [
        HoursRule(
            weekdays=list(r.weekdays),
            open_min=r.open_min,
            close_min=r.close_min,
            last_entry_min=r.last_entry_min,
            break_start_min=r.break_start_min,
            break_end_min=r.break_end_min,
        )  # fmt: skip
        for r in src.hours
    ]
    if not dst.closed_weekdays:
        dst.closed_weekdays = list(src.closed_weekdays)
    if dst.holiday_policy == "ignore":
        dst.holiday_policy = src.holiday_policy


def _candidate(d: dict[str, Any]) -> Candidate:
    return Candidate(
        source=d.get("source", "kakao"),
        source_id=str(d["source_id"]),
        name=str(d.get("name", ""))[:200],
        address=d.get("lot_address") or d.get("address"),
        road_address=d.get("address"),
        category=d.get("category"),
        lat=d.get("lat"),
        lng=d.get("lng"),
        place_url=d.get("place_url"),
        phone=d.get("phone"),
        score=float(d.get("score") or 0),
    )


# ---- private images ------------------------------------------------------------------------


@router.get("/assets/{asset_id}")
def get_asset(
    asset_id: uuid.UUID,
    size: str = Query("full", pattern="^(full|thumb)$"),
    principal: Principal = Depends(require_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    owner = db.scalar(
        select(Capture.user_id)
        .join(CaptureAsset, CaptureAsset.capture_id == Capture.id)
        .where(CaptureAsset.id == asset_id)
    )
    if owner != principal.user.id:
        raise not_found("That image")
    path: Path = images.asset_path(settings.assets_dir, asset_id, thumb=size == "thumb")
    if not path.exists():
        raise not_found("That image")
    return FileResponse(
        path,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )
