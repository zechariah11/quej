"""ORM models. See docs/SPEC.md §5 and §10 for the concepts behind them."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_id() -> uuid.UUID:
    return uuid.uuid4()


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# --------------------------------------------------------------------------------------------
# Accounts and credentials
# --------------------------------------------------------------------------------------------


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    password_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)


class AuthSession(TimestampMixin, Base):
    __tablename__ = "auth_sessions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # SHA-256 of the cookie value; the raw token is never stored.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(256))
    ip: Mapped[str | None] = mapped_column(String(64))

    user: Mapped[User] = relationship()


class ApiToken(TimestampMixin, Base):
    __tablename__ = "api_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String(32)), nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()


# --------------------------------------------------------------------------------------------
# World model: places, happenings, sessions, schedules, facts
# --------------------------------------------------------------------------------------------


class Place(TimestampMixin, Base):
    __tablename__ = "places"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    name_en: Mapped[str | None] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(32), default="other", nullable=False)
    address: Mapped[str | None] = mapped_column(String(300))
    road_address: Mapped[str | None] = mapped_column(String(300))
    area: Mapped[str | None] = mapped_column(String(80))  # neighborhood, e.g. 성수동
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    kakao_id: Mapped[str | None] = mapped_column(String(32), unique=True)
    naver_id: Mapped[str | None] = mapped_column(String(32))
    place_url: Mapped[str | None] = mapped_column(String(500))
    phone: Mapped[str | None] = mapped_column(String(40))
    ig_handle: Mapped[str | None] = mapped_column(String(64))
    # Weekly schedule details that are not hours rules.
    closed_weekdays: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger), default=list, nullable=False)
    closed_dates: Mapped[list[date]] = mapped_column(ARRAY(Date), default=list, nullable=False)
    holiday_policy: Mapped[str] = mapped_column(String(32), default="ignore", nullable=False)
    attrs: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    hours: Mapped[list[HoursRule]] = relationship(
        primaryjoin="HoursRule.place_id == Place.id", cascade="all, delete-orphan", lazy="selectin"
    )


class Happening(TimestampMixin, Base):
    __tablename__ = "happenings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # exhibition, popup, gig, ...
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    starts_on: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    place_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("places.id", ondelete="SET NULL"))
    own_hours: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    closed_weekdays: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger), default=list, nullable=False)
    closed_dates: Mapped[list[date]] = mapped_column(ARRAY(Date), default=list, nullable=False)
    holiday_policy: Mapped[str] = mapped_column(String(32), default="ignore", nullable=False)
    booking: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    price: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list, nullable=False)
    lineup: Mapped[list[str]] = mapped_column(ARRAY(String(120)), default=list, nullable=False)
    attrs: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    place: Mapped[Place | None] = relationship(lazy="joined")
    hours: Mapped[list[HoursRule]] = relationship(
        primaryjoin="HoursRule.happening_id == Happening.id", cascade="all, delete-orphan", lazy="selectin"
    )
    sessions: Mapped[list[EventSession]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="EventSession.starts_at"
    )


class EventSession(Base):
    __tablename__ = "event_sessions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    happening_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("happenings.id", ondelete="CASCADE"), nullable=False
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sold_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class HoursRule(Base):
    """Opening hours for some weekdays. Minutes from 00:00; close may exceed 1440 (past midnight)."""

    __tablename__ = "hours_rules"
    __table_args__ = (
        CheckConstraint("(place_id IS NULL) <> (happening_id IS NULL)", name="hours_rule_one_owner"),
        CheckConstraint("open_min >= 0 AND close_min > open_min AND close_min <= 2880", name="hours_sane"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    place_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("places.id", ondelete="CASCADE"))
    happening_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("happenings.id", ondelete="CASCADE"))
    weekdays: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger), nullable=False)  # 0=Mon … 6=Sun
    open_min: Mapped[int] = mapped_column(Integer, nullable=False)
    close_min: Mapped[int] = mapped_column(Integer, nullable=False)
    last_entry_min: Mapped[int | None] = mapped_column(Integer)
    break_start_min: Mapped[int | None] = mapped_column(Integer)
    break_end_min: Mapped[int | None] = mapped_column(Integer)


class Fact(Base):
    """One observation of a field's value, with its source and age (SPEC §5.4)."""

    __tablename__ = "facts"
    __table_args__ = (Index("ix_facts_entity_field", "entity_type", "entity_id", "field", "observed_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String(16), nullable=False)  # place | happening
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    field: Mapped[str] = mapped_column(String(32), nullable=False)
    value: Mapped[Any] = mapped_column(JSONB)
    source: Mapped[str] = mapped_column(String(16), nullable=False)  # user | capture | kakao | inferred
    source_ref: Mapped[str | None] = mapped_column(String(64))
    evidence: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# --------------------------------------------------------------------------------------------
# Your side: captures and intentions
# --------------------------------------------------------------------------------------------

INTENTION_STATES = ("inbox", "active", "pencilled", "planned", "visited", "missed", "dropped")
CAPTURE_STATUSES = ("queued", "processing", "done", "failed")


class Intention(TimestampMixin, Base):
    __tablename__ = "intentions"
    __table_args__ = (
        CheckConstraint("desire BETWEEN 1 AND 3", name="desire_range"),
        CheckConstraint(f"state IN {INTENTION_STATES}", name="intention_state"),
        Index("ix_intentions_user_state", "user_id", "state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    place_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("places.id", ondelete="SET NULL"))
    happening_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("happenings.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    desire: Mapped[int] = mapped_column(SmallInteger, default=2, nullable=False)
    moods: Mapped[list[str]] = mapped_column(ARRAY(String(24)), default=list, nullable=False)
    photo_intent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(16), default="inbox", nullable=False)
    # Why it is in the inbox, e.g. ["choose_venue", "dates_unknown"].
    review_reasons: Mapped[list[str]] = mapped_column(ARRAY(String(32)), default=list, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    place: Mapped[Place | None] = relationship(lazy="joined")
    happening: Mapped[Happening | None] = relationship(lazy="joined")
    captures: Mapped[list[Capture]] = relationship(back_populates="intention", order_by="Capture.created_at")


class Capture(TimestampMixin, Base):
    __tablename__ = "captures"
    __table_args__ = (
        CheckConstraint(f"status IN {CAPTURE_STATUSES}", name="capture_status"),
        Index("ix_captures_status_created", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)  # web | shortcut
    url: Mapped[str | None] = mapped_column(String(2000))
    text: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="queued", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error: Mapped[str | None] = mapped_column(String(500))
    link_meta: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    extraction: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    venue_candidates: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    # When a worker last claimed it; a crash leaves it 'processing' and this says how long ago.
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    intention_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("intentions.id", ondelete="SET NULL"))

    intention: Mapped[Intention | None] = relationship(back_populates="captures")
    assets: Mapped[list[CaptureAsset]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="CaptureAsset.ordinal"
    )


class CaptureAsset(TimestampMixin, Base):
    __tablename__ = "capture_assets"
    __table_args__ = (UniqueConstraint("capture_id", "ordinal"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_id)
    capture_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("captures.id", ondelete="CASCADE"), nullable=False
    )
    ordinal: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    mime: Mapped[str] = mapped_column(String(32), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
