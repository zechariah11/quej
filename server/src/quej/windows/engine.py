"""The window engine: when can you actually go? (SPEC §5.2, §5.5, §8.1, §8.2)

Everything here is pure and deterministic: plain dataclasses in, plain dataclasses out.
Times are local wall-clock minutes from 00:00 of the business day; values past 1440 mean
"after midnight, still the same business day" (an LP bar open 19:00–02:00 is 1140–1560).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from .holidays import is_holiday

DAY = timedelta(days=1)
HORIZON_DAYS = 60
TRAVEL_BUFFER_MIN = 30
# An item whose remaining openings are all behind you counts as ended only near its end date;
# further out it means the hours we have are wrong, and it shows as "doesn't fit" instead.
ENDED_WITHIN_DAYS = 7

HOLIDAY_POLICIES = ("ignore", "closed_on_holidays", "shift_weekday_closure")


@dataclass(frozen=True)
class Hours:
    weekdays: frozenset[int]
    open_min: int
    close_min: int
    last_entry_min: int | None = None
    break_start_min: int | None = None
    break_end_min: int | None = None


@dataclass(frozen=True)
class Schedule:
    hours: tuple[Hours, ...]
    closed_weekdays: frozenset[int] = frozenset()
    closed_dates: frozenset[date] = frozenset()
    holiday_policy: str = "ignore"


@dataclass(frozen=True)
class Slot:
    """A timed session (gig, DJ set, listening session) on a given day."""

    day: date
    start_min: int
    end_min: int | None = None
    sold_out: bool = False


@dataclass(frozen=True)
class ItemSpec:
    starts_on: date | None
    ends_on: date | None
    schedule: Schedule
    dwell_min: int
    sessions: tuple[Slot, ...] = ()
    permanent: bool = False  # a place with no end date
    dates_known: bool = True  # False for a happening whose dates we couldn't read
    hours_confirmed: bool = True  # False when the schedule is a typical-hours guess


@dataclass(frozen=True)
class Interval:
    open_min: int
    close_min: int
    latest_start_min: int  # arrive by this to get a full visit (and before last entry)


@dataclass(frozen=True)
class DayStatus:
    day: date
    status: str  # out | closed | open | session | unknown
    intervals: tuple[Interval, ...] = ()


@dataclass(frozen=True)
class Block:
    """A slice of your free time in a typical week."""

    weekday: int
    start_min: int
    end_min: int


DEFAULT_AVAILABILITY: tuple[Block, ...] = tuple(
    [Block(wd, 19 * 60, 24 * 60) for wd in range(5)] + [Block(wd, 11 * 60, 24 * 60) for wd in (5, 6)]
)


@dataclass(frozen=True)
class Outlook:
    """Everything the crate needs to know about one item's timing."""

    tier: (
        str  # last_call | soon | relaxed | fixed | conflict | impossible | unknown | later | someday | ended
    )
    chances: int | None
    days_left: int | None
    next_open: tuple[date, Interval] | None
    open_now: bool
    hours_confirmed: bool
    days: tuple[DayStatus, ...] = field(default_factory=tuple)


# ---- closures --------------------------------------------------------------------------------


def is_closed(schedule: Schedule, d: date) -> bool:
    if d in schedule.closed_dates:
        return True
    holiday = is_holiday(d)
    if schedule.holiday_policy == "closed_on_holidays" and holiday:
        return True
    if d.weekday() in schedule.closed_weekdays:
        # e.g. 월요일 휴관, 단 공휴일이면 개관하고 다음 평일 휴관
        return not (schedule.holiday_policy == "shift_weekday_closure" and holiday)
    if schedule.holiday_policy == "shift_weekday_closure" and not holiday:
        # Closed if this is the first ordinary day after a run of holidays that swallowed a
        # regular closed weekday.
        p = d - DAY
        while is_holiday(p):
            if p.weekday() in schedule.closed_weekdays:
                return True
            p -= DAY
    return False


# ---- one day -----------------------------------------------------------------------------------


def _intervals_for(schedule: Schedule, d: date, dwell: int) -> tuple[Interval, ...]:
    out: list[Interval] = []
    wd = d.weekday()
    for h in schedule.hours:
        if wd not in h.weekdays:
            continue
        pieces = [(h.open_min, h.close_min)]
        if (
            h.break_start_min is not None
            and h.break_end_min is not None
            and h.open_min < h.break_start_min < h.break_end_min < h.close_min
        ):
            pieces = [(h.open_min, h.break_start_min), (h.break_end_min, h.close_min)]
        for i, (o, c) in enumerate(pieces):
            latest = c - dwell
            if h.last_entry_min is not None and i == len(pieces) - 1:
                latest = min(latest, h.last_entry_min)
            out.append(Interval(o, c, latest))
    return tuple(sorted(out, key=lambda iv: iv.open_min))


def in_run(spec: ItemSpec, d: date) -> bool:
    if spec.starts_on and d < spec.starts_on:
        return False
    return not (spec.ends_on and d > spec.ends_on)


def day_status(spec: ItemSpec, d: date) -> DayStatus:
    if spec.sessions:
        slots = [s for s in spec.sessions if s.day == d and not s.sold_out]
        if not slots:
            return DayStatus(d, "out")
        ivs = tuple(
            Interval(max(0, s.start_min - 30), s.end_min or s.start_min + spec.dwell_min, s.start_min)
            for s in sorted(slots, key=lambda s: s.start_min)
        )
        return DayStatus(d, "session", ivs)
    if not spec.dates_known and not spec.permanent:
        return DayStatus(d, "unknown", _intervals_for(spec.schedule, d, spec.dwell_min))
    if not in_run(spec, d):
        return DayStatus(d, "out")
    if is_closed(spec.schedule, d):
        return DayStatus(d, "closed")
    ivs = _intervals_for(spec.schedule, d, spec.dwell_min)
    return DayStatus(d, "open", ivs) if ivs else DayStatus(d, "closed")


def days(spec: ItemSpec, start: date, count: int) -> tuple[DayStatus, ...]:
    return tuple(day_status(spec, start + i * DAY) for i in range(count))


# ---- your time ---------------------------------------------------------------------------------


def _fits(iv: Interval, block_start: int, block_end: int, dwell: int, buffer: int) -> bool:
    """Can you get there (after `buffer` minutes of travel) and stay long enough?

    Long enough is the usual visit length, or until a timed session ends if that's sooner:
    a one-hour set needs one hour, not the two a typical gig visit takes."""
    arrive = max(iv.open_min, block_start + buffer)
    if arrive > iv.latest_start_min:
        return False
    return arrive + min(dwell, iv.close_min - arrive) <= block_end


def free_blocks_on(availability: tuple[Block, ...], d: date) -> list[Block]:
    return [b for b in availability if b.weekday == d.weekday()]


def fits_day(
    spec: ItemSpec,
    st: DayStatus,
    availability: tuple[Block, ...],
    earliest: int | None = None,
    buffer: int = TRAVEL_BUFFER_MIN,
) -> bool:
    """Does any of your free time on st.day allow a visit? `earliest` is "now" on today."""
    if st.status not in ("open", "session"):
        return False
    for b in free_blocks_on(availability, st.day):
        start = b.start_min if earliest is None else max(b.start_min, earliest)
        if start < b.end_min and any(
            _fits(iv, start, b.end_min, spec.dwell_min, buffer) for iv in st.intervals
        ):
            return True
    return False


def chances_left(
    spec: ItemSpec,
    availability: tuple[Block, ...],
    today: date,
    now_min: int | None = None,
    horizon_days: int = HORIZON_DAYS,
    buffer: int = TRAVEL_BUFFER_MIN,
) -> int:
    """How many days you could still go: days whose open hours overlap your free time enough
    for a real visit. Two free blocks on one day are still one chance: miss the day, lose both."""
    count = 0
    if now_min is not None:
        # Last night may still be going: free until 01:00 and a bar open until 02:00.
        yesterday = day_status(spec, today - DAY)
        if fits_day(spec, yesterday, availability, now_min + 1440, buffer):
            count += 1
    for i in range(horizon_days):
        d = today + i * DAY
        if spec.ends_on and d > spec.ends_on:
            break
        earliest = now_min if i == 0 else None
        if fits_day(spec, day_status(spec, d), availability, earliest, buffer):
            count += 1
    return count


def still_open_from_last_night(spec: ItemSpec, today: date, now_min: int) -> tuple[Interval, ...]:
    """Yesterday's intervals that run past midnight and haven't closed yet (e.g. 19:00–02:00)."""
    st = day_status(spec, today - DAY)
    if st.status not in ("open", "session"):
        return ()
    return tuple(iv for iv in st.intervals if iv.close_min > now_min + 1440)


def next_open(spec: ItemSpec, today: date, now_min: int, horizon_days: int = HORIZON_DAYS):
    late = still_open_from_last_night(spec, today, now_min)
    if late:
        return today - DAY, late[0]
    for i in range(horizon_days):
        d = today + i * DAY
        st = day_status(spec, d)
        if st.status not in ("open", "session"):
            continue
        for iv in st.intervals:
            if i > 0 or iv.close_min > now_min:
                return d, iv
    return None


def outlook(
    spec: ItemSpec,
    availability: tuple[Block, ...],
    today: date,
    now_min: int,
    ribbon_days: int = 0,
) -> Outlook:
    days_left = (spec.ends_on - today).days if spec.ends_on else None
    today_status = day_status(spec, today)
    late = still_open_from_last_night(spec, today, now_min)
    open_now = (
        today_status.status in ("open", "session")
        and any(iv.open_min <= now_min < iv.close_min for iv in today_status.intervals)
    ) or any(iv.open_min <= now_min + 1440 < iv.close_min for iv in late)
    nxt = next_open(spec, today, now_min)
    ribbon = days(spec, today, ribbon_days) if ribbon_days else ()

    def make(tier: str, chances: int | None) -> Outlook:
        return Outlook(tier, chances, days_left, nxt, open_now, spec.hours_confirmed, ribbon)

    if spec.ends_on and spec.ends_on < today and not late:
        return make("ended", 0)
    if spec.sessions:
        if nxt is None:
            # No session left within the horizon: either all are behind you, or far ahead.
            if any(s.day > today + HORIZON_DAYS * DAY for s in spec.sessions):
                return make("later", None)
            return make("ended", 0)
        n = chances_left(spec, availability, today, now_min)
        return make("fixed" if n else "conflict", n)
    if spec.permanent or (spec.ends_on is None and spec.dates_known):
        return make("someday", None)
    if not spec.dates_known:
        return make("unknown", None)
    if spec.starts_on and spec.starts_on > today + HORIZON_DAYS * DAY:
        return make("later", None)
    if spec.ends_on and nxt is None and spec.ends_on <= today + ENDED_WITHIN_DAYS * DAY:
        # e.g. the last day, after closing time: there is nothing left to go to.
        return make("ended", 0)
    n = chances_left(spec, availability, today, now_min)
    if n == 0:
        tier = "impossible"
    elif n == 1:
        tier = "last_call"
    elif n <= 3:
        tier = "soon"
    else:
        tier = "relaxed"
    return make(tier, n)


TIER_RANK = {
    "last_call": 0,
    "fixed": 1,
    "soon": 1,
    "conflict": 2,
    "unknown": 3,
    "relaxed": 3,
    "impossible": 4,
    "later": 5,
    "someday": 6,
    "ended": 7,
}
