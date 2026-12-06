"""Typical hours and visit lengths by kind. Used only when real hours are unknown, and always
shown as unconfirmed ("?") in the UI."""

from __future__ import annotations

from dataclasses import dataclass

HAPPENING_KINDS = (
    "exhibition",
    "popup",
    "gig",
    "dj_set",
    "listening_session",
    "festival",
    "market",
    "fan_event",
    "seasonal",
    "other",
)

PLACE_CATEGORIES = (
    "lp_bar",
    "jazz_bar",
    "record_store",
    "gallery",
    "museum",
    "cafe",
    "bar",
    "restaurant",
    "bookstore",
    "shop",
    "photo_spot",
    "venue",
    "other",
)

ALL_DAYS = frozenset(range(7))


@dataclass(frozen=True)
class Typical:
    open_min: int
    close_min: int
    dwell_min: int
    closed_weekdays: frozenset[int] = frozenset()


_H = 60

TYPICAL_HAPPENING: dict[str, Typical] = {
    "exhibition": Typical(10 * _H, 19 * _H, 60, frozenset({0})),
    "popup": Typical(11 * _H, 20 * _H, 40),
    "gig": Typical(19 * _H, 23 * _H, 120),
    "dj_set": Typical(21 * _H, 27 * _H, 120),
    "listening_session": Typical(19 * _H, 21 * _H, 90),
    "festival": Typical(11 * _H, 21 * _H, 180),
    "market": Typical(11 * _H, 18 * _H, 60),
    "fan_event": Typical(10 * _H, 20 * _H, 40),
    "seasonal": Typical(7 * _H, 23 * _H, 40),
    "other": Typical(11 * _H, 20 * _H, 60),
}

TYPICAL_PLACE: dict[str, Typical] = {
    "lp_bar": Typical(19 * _H, 25 * _H, 90),
    "jazz_bar": Typical(19 * _H, 25 * _H, 120),
    "record_store": Typical(12 * _H, 21 * _H, 45),
    "gallery": Typical(11 * _H, 19 * _H, 45, frozenset({0})),
    "museum": Typical(10 * _H, 18 * _H, 75, frozenset({0})),
    "cafe": Typical(11 * _H, 21 * _H, 50),
    "bar": Typical(19 * _H, 26 * _H, 90),
    "restaurant": Typical(11 * _H + 30, 21 * _H, 70),
    "bookstore": Typical(11 * _H, 21 * _H, 40),
    "shop": Typical(12 * _H, 21 * _H, 30),
    "photo_spot": Typical(0, 24 * _H, 20),
    "venue": Typical(18 * _H, 23 * _H, 120),
    "other": Typical(11 * _H, 21 * _H, 45),
}


def typical_for(kind: str | None, category: str | None) -> Typical:
    if kind and kind in TYPICAL_HAPPENING:
        return TYPICAL_HAPPENING[kind]
    if category and category in TYPICAL_PLACE:
        return TYPICAL_PLACE[category]
    return TYPICAL_PLACE["other"]
