"""Merge what the AI read with what the deterministic parser read, and grade each field.

The canonical extraction dict is the shape produced by korean.read_text(). Confidence rules
(SPEC §5.4 / §6.1):
  dates  AI value confirmed by re-parsing its own quote → 0.95; AI only → 0.75;
         parser only → parser's own score; disagreement → parser wins if it checked a
         weekday, flagged as a conflict at 0.55.
  hours  AI confirmed by its quote → 0.92; AI only → 0.75; parser only → 0.85.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from . import korean
from .llm import BOOKING_MODES

_HHMM = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*$")


def _hhmm(value: Any) -> int | None:
    if not isinstance(value, str):
        return None
    m = _HHMM.match(value)
    if m:
        h, mi = int(m.group(1)), int(m.group(2))
        return h * 60 + mi if h <= 30 and mi < 60 else None
    return korean.parse_time(value)


def _iso_date(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10]).isoformat()
    except ValueError:
        return None


def _weekdays(values: Any) -> list[int]:
    if not isinstance(values, list):
        return []
    return sorted({int(v) for v in values if isinstance(v, int) and 0 <= v <= 6})


def _clean_str(v: Any, limit: int = 300) -> str | None:
    if not isinstance(v, str):
        return None
    v = " ".join(v.split())
    return v[:limit] or None


def _hours_from_ai(ai: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    bs, be = _hhmm(ai.get("break_start")), _hhmm(ai.get("break_end"))
    for h in ai.get("hours") or []:
        if not isinstance(h, dict):
            continue
        o, c = _hhmm(h.get("open")), _hhmm(h.get("close"))
        if o is None or c is None:
            continue
        if c <= o:
            c += 1440
        if c - o > 22 * 60:
            continue
        le = _hhmm(h.get("last_entry"))
        if le is not None and le <= o:
            le += 1440
        if le is not None and not (o < le <= c):
            le = None
        b0, b1 = (bs, be) if bs is not None and be is not None and o < bs < be < c else (None, None)
        out.append(
            {
                "weekdays": _weekdays(h.get("weekdays")) or list(range(7)),
                "open": o,
                "close": c,
                "last_entry": le,
                "break_start": b0,
                "break_end": b1,
                "quote": None,
            }
        )
    return out


def _same_hours(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> bool:
    key = lambda hs: sorted((tuple(h["weekdays"]), h["open"], h["close"]) for h in hs)  # noqa: E731
    return bool(a) and key(a) == key(b)


ONE_NIGHT_KINDS = ("gig", "dj_set", "listening_session")


def _dates_with_sessions(
    dates: dict[str, Any] | None, sessions: list[dict[str, Any]], kind: str | None
) -> dict[str, Any] | None:
    """Make the run dates agree with timed sessions, so the item can end and be swept."""
    if sessions:
        days = sorted(s["date"] for s in sessions)
        if not dates or not (dates.get("start") or dates.get("end")):
            return {"start": days[0], "end": days[-1], "quote": sessions[0].get("quote"),
                    "confidence": 0.8, "conflict": False}  # fmt: skip
        if dates.get("start") and not dates.get("end"):
            return {**dates, "end": max(days[-1], dates["start"])}
    elif dates and dates.get("start") and not dates.get("end") and kind in ONE_NIGHT_KINDS:
        return {**dates, "end": dates["start"]}  # a gig on a date is that night only
    return dates


def merge(det: dict[str, Any], ai: dict[str, Any] | None, ref: date) -> dict[str, Any]:
    if not ai:
        out = dict(det)
        out["source"] = "text"
        return out

    out: dict[str, Any] = {"source": "ai"}
    kind = ai.get("kind")
    out["kind"] = kind if kind in ("happening", "place") else det["kind"]
    out["happening_type"] = ai.get("happening_type") or det.get("happening_type")
    if out["kind"] == "happening" and not out["happening_type"]:
        out["happening_type"] = "other"
    if out["kind"] == "place":
        out["happening_type"] = None
    out["place_category"] = ai.get("place_category") or det.get("place_category")

    title = _clean_str(ai.get("title"), 200)
    out["title"] = (
        {"value": title, "quote": _clean_str(ai.get("title_quote")), "confidence": 0.85}
        if title
        else det["title"]
    )

    venue_name = _clean_str(ai.get("venue_name"), 200)
    out["venue"] = {
        "name": venue_name or det["venue"]["name"],
        "address": _clean_str(ai.get("address")) or det["venue"]["address"],
        "area": _clean_str(ai.get("area"), 40) or det["venue"]["area"],
        "quote": _clean_str(ai.get("venue_quote")) or det["venue"]["quote"],
        "confidence": 0.75 if venue_name else det["venue"]["confidence"],
    }
    handles = [h.lstrip("@").lower() for h in ai.get("ig_handles") or [] if isinstance(h, str)]
    out["ig_handles"] = list(dict.fromkeys(handles + det.get("ig_handles", [])))[:6]

    # ---- dates
    a_start, a_end = _iso_date(ai.get("start_date")), _iso_date(ai.get("end_date"))
    quote = _clean_str(ai.get("dates_quote"))
    dates = None
    if a_start or a_end:
        check = korean.parse_date_range(korean.normalize(quote), ref) if quote else None
        if check and (check.start, check.end) != (None, None):
            c_start = check.start.isoformat() if check.start else None
            c_end = check.end.isoformat() if check.end else None
            if a_start and not a_end and c_start == a_start and c_end == a_start:
                a_end = a_start  # a one-day event read as "starts on" only
            if (c_start, c_end) == (a_start, a_end) or (c_start == a_start and c_end == a_end):
                dates = {
                    "start": a_start,
                    "end": a_end,
                    "quote": quote,
                    "confidence": 0.95,
                    "conflict": False,
                }
            elif check.weekday_checked and not check.conflict:
                dates = {"start": c_start, "end": c_end, "quote": quote, "confidence": 0.55, "conflict": True}
            else:
                dates = {"start": a_start, "end": a_end, "quote": quote, "confidence": 0.55, "conflict": True}
        else:
            dates = {"start": a_start, "end": a_end, "quote": quote, "confidence": 0.75, "conflict": False}
        if dates["start"] and dates["end"] and dates["end"] < dates["start"]:
            dates = {**dates, "confidence": 0.3, "conflict": True}
    out["dates"] = dates or det.get("dates")

    # ---- hours
    ai_hours = _hours_from_ai(ai)
    hq = _clean_str(ai.get("hours_quote"))
    if ai_hours:
        check_facts, _ = korean.parse_hours(korean.normalize(hq)) if hq else (None, None)
        confirmed = bool(check_facts) and _same_hours(
            ai_hours, [h.__dict__ for h in korean.finalize_hours(check_facts)]
        )
        for h in ai_hours:
            h["quote"] = hq
        out["hours"], out["hours_quote"] = ai_hours, hq
        out["hours_confidence"] = 0.92 if confirmed else 0.75
    else:
        out["hours"], out["hours_quote"] = det.get("hours", []), det.get("hours_quote")
        out["hours_confidence"] = det.get("hours_confidence", 0.0)

    # ---- closures
    closed = dict(det.get("closed") or {})
    ai_closed = _weekdays(ai.get("closed_weekdays"))
    if ai_closed or ai.get("closed_quote"):
        closed["weekdays"] = ai_closed
        closed["quote"] = _clean_str(ai.get("closed_quote")) or closed.get("quote")
    if ai.get("closed_on_public_holidays") is True and closed.get("holiday_policy", "ignore") == "ignore":
        closed["holiday_policy"] = "closed_on_holidays"
    closed.setdefault("weekdays", [])
    closed.setdefault("dates", [])
    closed.setdefault("holiday_policy", "ignore")
    closed.setdefault("open_daily", False)
    out["closed"] = closed

    # ---- sessions
    sessions = []
    for s in ai.get("sessions") or []:
        if not isinstance(s, dict):
            continue
        d, st = _iso_date(s.get("date")), _hhmm(s.get("start"))
        if d is None or st is None:
            continue
        en = _hhmm(s.get("end"))
        if en is not None and en <= st:
            en += 1440
        sessions.append({"date": d, "start": st, "end": en, "quote": _clean_str(s.get("quote"))})
    out["sessions"] = sessions or det.get("sessions", [])
    out["dates"] = _dates_with_sessions(out["dates"], out["sessions"], out.get("happening_type"))

    # ---- booking & price
    mode = ai.get("booking_mode")
    opens = _clean_str(ai.get("tickets_open_at"), 32)
    if opens:
        try:
            opens = datetime.fromisoformat(opens).isoformat(timespec="minutes")
        except ValueError:
            opens = None
    det_b = det.get("booking") or {}
    out["booking"] = {
        "mode": mode if mode in BOOKING_MODES and mode != "none" else det_b.get("mode", "none"),
        "platform": _clean_str(ai.get("booking_platform"), 60) or det_b.get("platform"),
        "opens_at": opens or det_b.get("opens_at"),
        "quote": _clean_str(ai.get("booking_quote")) or det_b.get("quote"),
    }
    price = ai.get("price_krw")
    is_free = ai.get("is_free")
    if isinstance(price, int) and 0 <= price <= 5_000_000 or is_free is True:
        out["price"] = {
            "amount_krw": 0 if is_free is True and not price else price,
            "is_free": bool(is_free) if is_free is not None else price == 0,
            "quote": _clean_str(ai.get("price_quote")),
        }
    else:
        out["price"] = det.get("price") or {"amount_krw": None, "is_free": None, "quote": None}

    out["urls"] = det.get("urls", [])
    tags = [t.strip().lower() for t in ai.get("tags") or [] if isinstance(t, str) and t.strip()]
    out["tags"] = list(dict.fromkeys(tags + det.get("tags", [])))[:12]
    out["lineup"] = [x.strip() for x in ai.get("lineup") or [] if isinstance(x, str) and x.strip()][:20]
    return out


def evidence(ext: dict[str, Any]) -> list[dict[str, str]]:
    """Flatten the quotes for the UI's "where did this come from?" view."""
    items = []
    for field, quote in (
        ("title", (ext.get("title") or {}).get("quote")),
        ("venue", (ext.get("venue") or {}).get("quote")),
        ("dates", (ext.get("dates") or {}).get("quote")),
        ("hours", ext.get("hours_quote")),
        ("closed", (ext.get("closed") or {}).get("quote")),
        ("booking", (ext.get("booking") or {}).get("quote")),
        ("price", (ext.get("price") or {}).get("quote")),
    ):
        if quote:
            items.append({"field": field, "quote": quote})
    return items
