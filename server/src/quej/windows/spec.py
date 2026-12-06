"""Bridge from stored rows to the pure window engine."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from ..models import Happening, HoursRule, Intention, Place
from .defaults import ALL_DAYS, typical_for
from .engine import DEFAULT_AVAILABILITY, Block, Hours, ItemSpec, Schedule, Slot


def _hours(rules: list[HoursRule]) -> tuple[Hours, ...]:
    return tuple(
        Hours(
            frozenset(r.weekdays),
            r.open_min,
            r.close_min,
            r.last_entry_min,
            r.break_start_min,
            r.break_end_min,
        )
        for r in rules
    )


def _local_slot(start: datetime, end: datetime | None, tz: ZoneInfo, sold_out: bool) -> Slot:
    s = start.astimezone(tz)
    day = s.date()
    start_min = s.hour * 60 + s.minute
    end_min = None
    if end is not None:
        e = end.astimezone(tz)
        end_min = int((e - datetime.combine(day, datetime.min.time(), tz)).total_seconds() // 60)
    return Slot(day, start_min, end_min, sold_out)


def spec_for(intention: Intention, tz: ZoneInfo) -> ItemSpec:
    h: Happening | None = intention.happening
    p: Place | None = intention.place or (h.place if h else None)
    category = p.category if p else None

    if h is not None:
        typical = typical_for(h.kind, category)
        if h.own_hours and h.hours:
            rules, closed = _hours(h.hours), set(h.closed_weekdays)
        elif p is not None and p.hours:
            rules, closed = _hours(p.hours), set(h.closed_weekdays) | set(p.closed_weekdays)
        else:
            rules, closed = (), set(h.closed_weekdays) | (set(p.closed_weekdays) if p else set())
        confirmed = bool(rules)
        if not rules:
            rules = (Hours(ALL_DAYS, typical.open_min, typical.close_min),)
            if not closed:
                closed = set(typical.closed_weekdays)
        policy = h.holiday_policy if h.holiday_policy != "ignore" else (p.holiday_policy if p else "ignore")
        closed_dates = set(h.closed_dates) | (set(p.closed_dates) if p else set())
        sessions = tuple(_local_slot(s.starts_at, s.ends_at, tz, s.sold_out) for s in h.sessions)
        return ItemSpec(
            starts_on=h.starts_on,
            ends_on=h.ends_on,
            schedule=Schedule(rules, frozenset(closed), frozenset(closed_dates), policy),
            dwell_min=typical.dwell_min,
            sessions=sessions,
            permanent=False,
            dates_known=h.starts_on is not None or h.ends_on is not None or bool(sessions),
            hours_confirmed=confirmed,
        )

    typical = typical_for(None, category)
    if p is not None:
        rules = _hours(p.hours)
        closed = set(p.closed_weekdays)
        confirmed = bool(rules)
        if not rules:
            rules = (Hours(ALL_DAYS, typical.open_min, typical.close_min),)
            closed = closed or set(typical.closed_weekdays)
        return ItemSpec(
            starts_on=None,
            ends_on=None,
            schedule=Schedule(rules, frozenset(closed), frozenset(p.closed_dates), p.holiday_policy),
            dwell_min=typical.dwell_min,
            permanent=True,
            hours_confirmed=confirmed,
        )
    # Nothing resolved yet: unknown timing.
    return ItemSpec(
        starts_on=None,
        ends_on=None,
        schedule=Schedule((Hours(ALL_DAYS, typical.open_min, typical.close_min),)),
        dwell_min=typical.dwell_min,
        dates_known=False,
        hours_confirmed=False,
    )


def availability_from(settings: dict[str, Any] | None) -> tuple[Block, ...]:
    raw = (settings or {}).get("availability")
    if not isinstance(raw, list) or not raw:
        return DEFAULT_AVAILABILITY
    blocks = []
    for b in raw:
        try:
            wd, s, e = int(b["weekday"]), int(b["start"]), int(b["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= wd <= 6 and 0 <= s < e <= 1440 + 360:
            blocks.append(Block(wd, s, e))
    return tuple(blocks)


def local_now(tz: ZoneInfo) -> tuple[date, int]:
    now = datetime.now(tz)
    return now.date(), now.hour * 60 + now.minute


def session_datetimes(
    day: date, start_min: int, end_min: int | None, tz: ZoneInfo
) -> tuple[datetime, datetime | None]:
    base = datetime.combine(day, datetime.min.time(), tz)
    start = base + timedelta(minutes=start_min)
    end = base + timedelta(minutes=end_min) if end_min is not None else None
    return start, end
