from __future__ import annotations

from datetime import date

from quej.windows import engine
from quej.windows.defaults import ALL_DAYS
from quej.windows.engine import Block, Hours, ItemSpec, Schedule, Slot

MON = date(2026, 12, 7)  # a Monday
DAILY_11_19 = Schedule((Hours(ALL_DAYS, 11 * 60, 19 * 60),))


def exhibition(ends: date, schedule: Schedule = DAILY_11_19, **kw) -> ItemSpec:
    return ItemSpec(starts_on=date(2026, 11, 1), ends_on=ends, schedule=schedule, dwell_min=60, **kw)


# ---- closures ---------------------------------------------------------------------------------


def test_monday_closure_shifts_after_a_monday_holiday():
    s = Schedule(DAILY_11_19.hours, frozenset({0}), holiday_policy="shift_weekday_closure")
    assert not engine.is_closed(s, date(2026, 3, 2))  # substitute holiday (Mon): open
    assert engine.is_closed(s, date(2026, 3, 3))  # …so closed Tuesday instead
    assert engine.is_closed(s, date(2026, 3, 9))  # ordinary Monday: closed
    # Seollal Mon–Wed: first ordinary day after the run is closed.
    assert not engine.is_closed(s, date(2026, 2, 16))
    assert engine.is_closed(s, date(2026, 2, 19))
    assert not engine.is_closed(s, date(2026, 2, 20))


def test_plain_weekly_closure_ignores_holidays():
    s = Schedule(DAILY_11_19.hours, frozenset({0}))
    assert engine.is_closed(s, date(2026, 3, 2))
    assert not engine.is_closed(s, date(2026, 3, 3))


def test_closed_on_holidays_and_closed_dates():
    s = Schedule(
        DAILY_11_19.hours, closed_dates=frozenset({date(2026, 12, 24)}), holiday_policy="closed_on_holidays"
    )
    assert engine.is_closed(s, date(2026, 12, 25))  # Christmas
    assert engine.is_closed(s, date(2026, 12, 24))
    assert not engine.is_closed(s, date(2026, 12, 23))


def test_new_2026_holidays_are_known():
    s = Schedule(DAILY_11_19.hours, holiday_policy="closed_on_holidays")
    assert engine.is_closed(s, date(2026, 5, 1))  # 노동절
    assert engine.is_closed(s, date(2026, 7, 17))  # 제헌절


# ---- one day -------------------------------------------------------------------------------------


def test_past_midnight_hours_and_last_entry():
    bar = Schedule((Hours(ALL_DAYS, 18 * 60, 26 * 60, last_entry_min=25 * 60),))
    st = engine.day_status(ItemSpec(None, None, bar, 90, permanent=True), MON)
    assert st.status == "open"
    (iv,) = st.intervals
    assert (iv.open_min, iv.close_min, iv.latest_start_min) == (1080, 1560, 1470)


def test_break_time_splits_the_day():
    s = Schedule((Hours(ALL_DAYS, 11 * 60, 21 * 60, break_start_min=15 * 60, break_end_min=17 * 60),))
    st = engine.day_status(ItemSpec(None, None, s, 60, permanent=True), MON)
    assert [(i.open_min, i.close_min) for i in st.intervals] == [(660, 900), (1020, 1260)]


def test_outside_the_run_is_out():
    spec = exhibition(date(2026, 12, 10))
    assert engine.day_status(spec, date(2026, 12, 11)).status == "out"
    assert engine.day_status(spec, date(2026, 10, 31)).status == "out"


# ---- chances and tiers ---------------------------------------------------------------------------
# Default free time: weekday evenings from 19:00, weekends from 11:00. A gallery that closes at 19:00
# only fits on weekends.


def test_chances_count_only_free_time_that_fits():
    assert engine.chances_left(exhibition(date(2026, 12, 13)), engine.DEFAULT_AVAILABILITY, MON) == 2


def test_tiers():
    avail = engine.DEFAULT_AVAILABILITY
    assert engine.outlook(exhibition(date(2026, 12, 12)), avail, MON, 600).tier == "last_call"
    assert engine.outlook(exhibition(date(2026, 12, 13)), avail, MON, 600).tier == "soon"
    assert engine.outlook(exhibition(date(2026, 12, 11)), avail, MON, 600).tier == "impossible"
    assert engine.outlook(exhibition(date(2027, 1, 31)), avail, MON, 600).tier == "relaxed"
    assert engine.outlook(exhibition(date(2026, 12, 1)), avail, MON, 600).tier == "ended"
    unknown = ItemSpec(None, None, DAILY_11_19, 60, dates_known=False)
    assert engine.outlook(unknown, avail, MON, 600).tier == "unknown"
    place = ItemSpec(None, None, DAILY_11_19, 60, permanent=True)
    assert engine.outlook(place, avail, MON, 600).tier == "someday"


def test_more_free_time_means_more_chances():
    weekday_afternoons = tuple(Block(d, 13 * 60, 18 * 60) for d in range(5))
    spec = exhibition(date(2026, 12, 11))
    assert engine.chances_left(spec, weekday_afternoons, MON) == 5


def test_today_only_counts_time_still_ahead():
    sat = date(2026, 12, 12)
    spec = exhibition(sat)
    assert engine.chances_left(spec, engine.DEFAULT_AVAILABILITY, sat, now_min=12 * 60) == 1
    assert engine.chances_left(spec, engine.DEFAULT_AVAILABILITY, sat, now_min=18 * 60 + 30) == 0


def test_sessions_are_fixed_or_conflicting():
    avail = engine.DEFAULT_AVAILABILITY
    gig = ItemSpec(None, None, DAILY_11_19, 120, sessions=(Slot(date(2026, 12, 11), 20 * 60, 22 * 60),))
    assert engine.outlook(gig, avail, MON, 600).tier == "fixed"
    matinee = ItemSpec(None, None, DAILY_11_19, 120, sessions=(Slot(date(2026, 12, 9), 14 * 60, 16 * 60),))
    assert engine.outlook(matinee, avail, MON, 600).tier == "conflict"
    sold = ItemSpec(None, None, DAILY_11_19, 120, sessions=(Slot(date(2026, 12, 11), 20 * 60, None, True),))
    assert engine.day_status(sold, date(2026, 12, 11)).status == "out"
    past = ItemSpec(None, None, DAILY_11_19, 120, sessions=(Slot(date(2026, 12, 1), 20 * 60),))
    assert engine.outlook(past, avail, MON, 600).tier == "ended"


def test_next_open_skips_closed_days():
    s = Schedule(DAILY_11_19.hours, frozenset({0}))
    nxt = engine.next_open(exhibition(date(2026, 12, 31), s), MON, 600)
    assert nxt is not None and nxt[0] == date(2026, 12, 8)


# ---- review fixes ------------------------------------------------------------------------------

FRI = date(2026, 12, 11)
SAT = date(2026, 12, 12)


def test_a_short_set_fits_an_evening_you_are_free():
    # 20:00-21:00 is one hour; a typical gig visit is two, but the set itself is what matters.
    gig = ItemSpec(FRI, FRI, Schedule(()), 120, sessions=(Slot(FRI, 20 * 60, 21 * 60),))
    o = engine.outlook(gig, engine.DEFAULT_AVAILABILITY, MON, 600)
    assert o.tier == "fixed" and o.chances == 1


def test_a_show_that_already_happened_tonight_has_ended():
    gig = ItemSpec(FRI, FRI, Schedule(()), 120, sessions=(Slot(FRI, 20 * 60, 21 * 60),))
    assert engine.outlook(gig, engine.DEFAULT_AVAILABILITY, FRI, 23 * 60).tier == "ended"


def test_the_last_day_after_closing_is_ended_not_impossible():
    o = engine.outlook(exhibition(SAT), engine.DEFAULT_AVAILABILITY, SAT, 20 * 60)
    assert o.tier == "ended"
    # Still impossible (not ended) when the end is far away and the hours never fit.
    mornings = Schedule((Hours(ALL_DAYS, 8 * 60, 10 * 60),))
    assert engine.outlook(
        exhibition(date(2027, 1, 31), mornings), engine.DEFAULT_AVAILABILITY, MON, 600
    ).tier == ("impossible")


def test_today_needs_travel_time_from_now():
    # Closes 19:00, a 60-minute visit: at 17:45 you'd arrive 18:15, too late for a full visit.
    assert engine.chances_left(exhibition(SAT), engine.DEFAULT_AVAILABILITY, SAT, now_min=17 * 60 + 45) == 0
    assert engine.chances_left(exhibition(SAT), engine.DEFAULT_AVAILABILITY, SAT, now_min=17 * 60) == 1


def test_a_bar_open_past_midnight_is_open_at_half_past_midnight():
    bar = ItemSpec(None, None, Schedule((Hours(ALL_DAYS, 19 * 60, 26 * 60),)), 90, permanent=True)
    o = engine.outlook(bar, engine.DEFAULT_AVAILABILITY, SAT, 30)
    assert o.open_now and o.next_open is not None and o.next_open[0] == FRI
    # And last night still counts as a chance when your free time runs late too.
    late = (Block(4, 19 * 60, 27 * 60),)
    party = ItemSpec(FRI, FRI, Schedule((Hours(ALL_DAYS, 22 * 60, 28 * 60),)), 120)
    assert engine.chances_left(party, late, SAT, now_min=30) == 1
    assert engine.outlook(party, late, SAT, 30).tier == "last_call"


def test_two_free_blocks_on_one_day_are_one_chance():
    lunch_and_evening = (Block(5, 11 * 60, 14 * 60), Block(5, 18 * 60, 23 * 60))
    spec = exhibition(SAT, Schedule((Hours(ALL_DAYS, 10 * 60, 21 * 60),)))
    o = engine.outlook(spec, lunch_and_evening, SAT, 9 * 60)
    assert (o.tier, o.chances) == ("last_call", 1)
