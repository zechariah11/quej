"""The Crate (Last call / Someday / Inbox), the Ribbon, item detail and edits, availability."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..capture import images
from ..config import Settings, get_settings
from ..db import get_db
from ..models import Capture, Fact, Happening, HoursRule, Intention, Place, utcnow
from ..security.auth import Principal, require_user
from ..windows import engine
from ..windows.defaults import HAPPENING_KINDS
from ..windows.spec import availability_from, local_now, session_datetimes
from . import serialize
from .common import own_intention

router = APIRouter(prefix="/api", tags=["crate"])

OPEN_STATES = ("inbox", "active", "pencilled", "planned")
DONE_STATES = ("visited", "missed", "dropped")


def _ctx(principal: Principal, settings: Settings) -> tuple[ZoneInfo, tuple[engine.Block, ...], date, int]:
    tz = ZoneInfo(settings.timezone)
    today, now_min = local_now(tz)
    return tz, availability_from(principal.user.settings), today, now_min


def _sort_key(item: dict[str, Any]) -> tuple:
    o = item["outlook"]
    days_left = o["days_left"] if o["days_left"] is not None else 10_000
    return (engine.TIER_RANK.get(o["tier"], 9), days_left, -item["desire"], item["title"])


@router.get("/crate")
def crate(
    principal: Principal = Depends(require_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    tz, avail, today, now_min = _ctx(principal, settings)
    rows = db.scalars(
        select(Intention)
        .where(Intention.user_id == principal.user.id, Intention.state.in_(OPEN_STATES))
        .options(selectinload(Intention.captures))
    ).unique()
    inbox, timed, someday = [], [], []
    for it in rows:
        data, o, _ = serialize.summary(it, tz, avail, today, now_min)
        if it.state == "inbox":
            inbox.append(data)
        elif o.tier in ("someday",):
            someday.append(data)
        else:
            timed.append(data)
    processing = db.scalars(
        select(Capture)
        .where(Capture.user_id == principal.user.id, Capture.status.in_(("queued", "processing", "failed")))
        .order_by(Capture.created_at.desc())
        .limit(20)
    )
    inbox.sort(key=lambda d: d["created_at"], reverse=True)
    timed.sort(key=_sort_key)
    someday.sort(key=lambda d: (-d["desire"], (d["place"] or {}).get("area") or "~", d["title"]))
    return {
        "today": today.isoformat(),
        "now": now_min,
        "processing": [serialize.capture_json(c) for c in processing],
        "inbox": inbox,
        "timed": timed,
        "someday": someday,
    }


@router.get("/ribbon")
def ribbon(
    days: int = Query(35, ge=7, le=60),
    principal: Principal = Depends(require_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    tz, avail, today, now_min = _ctx(principal, settings)
    rows = db.scalars(
        select(Intention).where(
            Intention.user_id == principal.user.id,
            Intention.state.in_(("active", "pencilled", "planned")),
            Intention.happening_id.is_not(None),
        )
    ).unique()
    out = []
    for it in rows:
        data, o, spec = serialize.summary(it, tz, avail, today, now_min)
        if o.tier in ("ended", "someday", "unknown"):
            continue
        out.append({**data, "cells": serialize.ribbon_cells(spec, today, days)})
    out.sort(key=_sort_key)
    return {"today": today.isoformat(), "days": serialize.ribbon_days(avail, today, days), "rows": out}


@router.get("/history")
def history(
    principal: Principal = Depends(require_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    tz, avail, today, now_min = _ctx(principal, settings)
    rows = db.scalars(
        select(Intention)
        .where(Intention.user_id == principal.user.id, Intention.state.in_(DONE_STATES))
        .order_by(Intention.updated_at.desc())
        .limit(100)
    ).unique()
    return [serialize.summary(it, tz, avail, today, now_min)[0] for it in rows]


@router.get("/intentions/{intention_id}")
def get_intention(
    intention_id: uuid.UUID,
    principal: Principal = Depends(require_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    tz, avail, today, now_min = _ctx(principal, settings)
    it = own_intention(db, principal.user.id, intention_id)
    return serialize.detail(db, it, tz, avail, today, now_min)


class IntentionPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    desire: int | None = Field(default=None, ge=1, le=3)
    notes: str | None = Field(default=None, max_length=4000)
    state: Literal["active", "pencilled", "planned", "visited", "dropped"] | None = None
    photo_intent: bool | None = None
    confirm: bool = False  # "Looks right": clear review flags


@router.patch("/intentions/{intention_id}")
def patch_intention(
    intention_id: uuid.UUID,
    body: IntentionPatch,
    principal: Principal = Depends(require_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    it = own_intention(db, principal.user.id, intention_id)
    if body.title is not None:
        it.title = body.title.strip()
    if body.desire is not None:
        it.desire = body.desire
    if body.notes is not None:
        it.notes = body.notes.strip() or None
    if body.photo_intent is not None:
        it.photo_intent = body.photo_intent
    if body.confirm:
        it.review_reasons = []
        if it.state == "inbox":
            it.state = "active"
    if body.state is not None:
        it.state = body.state
        if body.state in DONE_STATES:
            it.decided_at = utcnow()
            it.review_reasons = []
    db.commit()
    tz, avail, today, now_min = _ctx(principal, settings)
    return serialize.detail(db, it, tz, avail, today, now_min)


@router.delete("/intentions/{intention_id}", status_code=204)
def delete_intention(
    intention_id: uuid.UUID,
    principal: Principal = Depends(require_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    it = own_intention(db, principal.user.id, intention_id)
    asset_ids = [a.id for c in it.captures for a in c.assets]
    for c in list(it.captures):
        db.delete(c)
    happening = it.happening
    db.delete(it)
    db.flush()
    if happening is not None:
        still_used = db.scalar(select(Intention.id).where(Intention.happening_id == happening.id).limit(1))
        if still_used is None:
            db.query(Fact).filter(Fact.entity_type == "happening", Fact.entity_id == happening.id).delete()
            db.delete(happening)
    db.commit()
    for aid in asset_ids:
        images.delete_image(settings.assets_dir, aid)
    return Response(status_code=204)


# ---- corrections ---------------------------------------------------------------------------


class HoursIn(BaseModel):
    weekdays: list[int] = Field(min_length=1, max_length=7)
    open: int = Field(ge=0, le=1440)
    close: int = Field(ge=1, le=2880)
    last_entry: int | None = Field(default=None, ge=0, le=2880)

    @field_validator("weekdays")
    @classmethod
    def _wd(cls, v: list[int]) -> list[int]:
        if any(d < 0 or d > 6 for d in v):
            raise ValueError("weekdays are 0 (Mon) to 6 (Sun)")
        return sorted(set(v))


class DetailsIn(BaseModel):
    """Only the fields that are sent change. Each change is recorded as a fact from you."""

    kind: str | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    clear_dates: bool = False
    hours: list[HoursIn] | None = Field(default=None, max_length=7)
    closed_weekdays: list[int] | None = Field(default=None, max_length=7)
    closed_on_holidays: bool | None = None
    booking_mode: str | None = Field(default=None, max_length=32)
    tickets_open_at: str | None = Field(default=None, max_length=32)
    price_krw: int | None = Field(default=None, ge=0, le=5_000_000)
    is_free: bool | None = None
    venue_name: str | None = Field(default=None, min_length=1, max_length=200)


def _user_fact(db: Session, etype: str, eid: uuid.UUID, field: str, value: Any) -> None:
    db.add(Fact(entity_type=etype, entity_id=eid, field=field, value=value, source="user", confidence=1.0))


def _place_shared(db: Session, place: Place, it: Intention, h: Happening | None) -> bool:
    """Is this place also the venue of another save? Then renaming it would move that one too."""
    other_it = db.scalar(
        select(Intention.id).where(Intention.place_id == place.id, Intention.id != it.id).limit(1)
    )
    q = select(Happening.id).where(Happening.place_id == place.id)
    if h is not None:
        q = q.where(Happening.id != h.id)
    return other_it is not None or db.scalar(q.limit(1)) is not None


def _redate_sessions(h: Happening, start: date | None, end: date | None, tz: ZoneInfo) -> None:
    """Timed sessions decide when a gig is on, so a date correction has to move them too."""
    if not h.sessions or not (start or end):
        return
    lo, hi = start or end, end or start
    assert lo is not None and hi is not None
    local = [(s, s.starts_at.astimezone(tz)) for s in h.sessions]
    inside = [s for s, t in local if lo <= t.date() <= hi]
    if len(inside) == len(local):
        return
    if lo == hi and not inside:
        # One night, moved to another day: keep the times.
        for s, t in local:
            start_min = t.hour * 60 + t.minute
            end_min = start_min + int((s.ends_at - s.starts_at).total_seconds() // 60) if s.ends_at else None
            s.starts_at, s.ends_at = session_datetimes(lo, start_min, end_min, tz)
        return
    h.sessions = inside


@router.put("/intentions/{intention_id}/details")
def put_details(
    intention_id: uuid.UUID,
    body: DetailsIn,
    principal: Principal = Depends(require_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    it = own_intention(db, principal.user.id, intention_id)
    h: Happening | None = it.happening
    place: Place | None = it.place or (h.place if h else None)
    sent = body.model_fields_set
    reasons = set(it.review_reasons)

    if "venue_name" in sent and body.venue_name:
        if place is None or place.kakao_id or _place_shared(db, place, it, h):
            # Don't rename a map-matched place or one another save uses; attach a new one instead.
            place = Place(
                name=body.venue_name.strip(), category=(place.category if place else "other"), attrs={}
            )
            db.add(place)
            db.flush()
        else:
            place.name = body.venue_name.strip()
        it.place_id = place.id
        if h is not None:
            h.place_id = place.id
        _user_fact(db, "place", place.id, "venue", place.name)
        reasons.discard("choose_venue")
        reasons.discard("needs_details")

    if h is None and ({"kind", "starts_on", "ends_on"} & sent) and not body.clear_dates:
        # Turning a plain place into a time-boxed happening at that place.
        h = Happening(kind=body.kind or "other", title=it.title, place_id=place.id if place else None, booking={},
                      price={}, attrs={"source": "user"})  # fmt: skip
        db.add(h)
        db.flush()
        it.happening_id = h.id

    if h is not None:
        if "kind" in sent and body.kind:
            if body.kind not in HAPPENING_KINDS:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown kind.")
            h.kind = body.kind
        if body.clear_dates:
            h.starts_on = h.ends_on = None
            h.sessions = []  # sessions would keep showing the old dates
        if {"starts_on", "ends_on"} & sent:
            start = body.starts_on if "starts_on" in sent else h.starts_on
            end = body.ends_on if "ends_on" in sent else h.ends_on
            if start and end and end < start:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, "The end date is before the start date."
                )
            h.starts_on, h.ends_on = start, end
            _redate_sessions(h, start, end, ZoneInfo(settings.timezone))
            _user_fact(db, "happening", h.id, "dates", {"start": start and start.isoformat(),
                                                        "end": end and end.isoformat()})  # fmt: skip
            reasons.discard("dates_unknown")
            reasons.discard("check_dates")
        if "booking_mode" in sent or "tickets_open_at" in sent:
            b = dict(h.booking or {})
            if "booking_mode" in sent:
                b["mode"] = body.booking_mode or "none"
            if "tickets_open_at" in sent:
                b["opens_at"] = body.tickets_open_at
            h.booking = b
            _user_fact(db, "happening", h.id, "booking", b)
        if "price_krw" in sent or "is_free" in sent:
            pr = dict(h.price or {})
            if "price_krw" in sent:
                pr["amount_krw"] = body.price_krw
            if "is_free" in sent:
                pr["is_free"] = body.is_free
            h.price = pr
            _user_fact(db, "happening", h.id, "price", pr)

    if h is None and place is None and ({"hours", "closed_weekdays", "closed_on_holidays"} & sent):
        # A saved spot we couldn't place yet: hours make it a place of its own (unmatched to a map).
        category = next(
            (
                c.extraction.get("place_category")
                for c in it.captures
                if (c.extraction or {}).get("place_category")
            ),
            None,
        )
        place = Place(name=it.title[:200], category=category or "other", attrs={})
        db.add(place)
        db.flush()
        it.place_id = place.id

    # Hours and closures you set on an event are that event's: the venue's own hours (and every
    # other event there) stay as they are. On a plain place they are the place's.
    owner_is_event = h is not None
    if "hours" in sent and body.hours is not None:
        rules = [
            HoursRule(
                weekdays=r.weekdays,
                open_min=r.open,
                close_min=r.close if r.close > r.open else r.close + 1440,
                last_entry_min=r.last_entry,
            )  # fmt: skip
            for r in body.hours
        ]
        for r in rules:
            if r.close_min - r.open_min > 22 * 60 or r.close_min > 2880:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Those hours don't look right.")
        value = [{"weekdays": r.weekdays, "open": r.open_min, "close": r.close_min, "last_entry": r.last_entry_min}
                 for r in rules]  # fmt: skip
        if owner_is_event and h is not None:
            h.own_hours = bool(rules)
            h.hours = rules
            _user_fact(db, "happening", h.id, "hours", value)
        elif place is not None:
            place.hours = rules
            _user_fact(db, "place", place.id, "hours", value)
        reasons.discard("needs_details")
    if {"closed_weekdays", "closed_on_holidays"} & sent:
        target: Happening | Place | None = h if owner_is_event else place
        if target is not None:
            if "closed_weekdays" in sent:
                target.closed_weekdays = sorted({d for d in body.closed_weekdays or [] if 0 <= d <= 6})
            if "closed_on_holidays" in sent:
                target.holiday_policy = "closed_on_holidays" if body.closed_on_holidays else "ignore"
            _user_fact(db, "happening" if target is h else "place", target.id, "closed",
                       {"weekdays": target.closed_weekdays, "holiday_policy": target.holiday_policy})  # fmt: skip

    it.review_reasons = [r for r in it.review_reasons if r in reasons]
    if not it.review_reasons and it.state == "inbox":
        it.state = "active"
    db.commit()
    db.refresh(it)
    tz, avail, today, now_min = _ctx(principal, settings)
    return serialize.detail(db, it, tz, avail, today, now_min)


# ---- availability --------------------------------------------------------------------------


class BlockIn(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start: int = Field(ge=0, le=1440)
    end: int = Field(ge=1, le=1800)


class AvailabilityIn(BaseModel):
    blocks: list[BlockIn] = Field(min_length=1, max_length=28)


@router.get("/settings/availability")
def get_availability(principal: Principal = Depends(require_user)) -> dict[str, Any]:
    blocks = availability_from(principal.user.settings)
    return {
        "blocks": [{"weekday": b.weekday, "start": b.start_min, "end": b.end_min} for b in blocks],
        "is_default": "availability" not in (principal.user.settings or {}),
    }


@router.put("/settings/availability")
def put_availability(
    body: AvailabilityIn, principal: Principal = Depends(require_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    for b in body.blocks:
        if b.end <= b.start:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Each free block must end after it starts."
            )
    user = principal.user
    user.settings = {**(user.settings or {}), "availability": [b.model_dump() for b in body.blocks]}
    db.commit()
    return get_availability(principal)
