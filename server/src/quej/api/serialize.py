"""ORM rows → JSON for the app. Times are minutes since local midnight (may exceed 1440)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Capture, Fact, Happening, Intention, Place
from ..windows import engine
from ..windows.holidays import holiday_name
from ..windows.spec import spec_for

MUSIC_KINDS = {"gig", "dj_set", "listening_session", "festival", "fan_event"}
MUSIC_PLACES = {"lp_bar", "jazz_bar", "record_store", "venue"}
ART_KINDS = {"exhibition"}
ART_PLACES = {"gallery", "museum"}
FOOD_PLACES = {"cafe", "bar", "restaurant", "bookstore"}

DAY_CODES = {"out": "-", "closed": "c", "open": "o", "session": "s", "unknown": "?"}


MUSIC_WORDS = ("lp", "vinyl", "바이닐", "레코드", "record", "재즈", "jazz", "listening", "음감", "dj", "funk", "펑크",
               "공연", "live", "인디", "indie", "k-pop", "케이팝", "앨범", "album")  # fmt: skip
ART_WORDS = ("전시", "exhibition", "갤러리", "gallery", "미술", "art", "작가", "개인전", "사진전")
PHOTO_WORDS = ("사진 맛집", "포토", "photo", "뷰맛집", "야경", "📸")


def _has(text: str, words: tuple[str, ...]) -> bool:
    return any(w in text for w in words)


def lane(intention: Intention) -> str:
    """The colour family a card wears: music, art, photo, food or other."""
    h, p = intention.happening, intention.place
    kind = h.kind if h else None
    cat = p.category if p else (h.place.category if h and h.place else None)
    if kind in MUSIC_KINDS or (kind is None and cat in MUSIC_PLACES):
        return "music"
    if kind in ART_KINDS or (kind is None and cat in ART_PLACES):
        return "art"
    if cat == "photo_spot" or intention.photo_intent:
        return "photo"
    words = " ".join([intention.title, *(h.tags if h else [])]).lower()
    if cat in MUSIC_PLACES or _has(words, MUSIC_WORDS):
        return "music"
    if _has(words, ART_WORDS):
        return "art"
    if _has(words, PHOTO_WORDS):
        return "photo"
    if cat in FOOD_PLACES:
        return "food"
    return "other"


def _place(intention: Intention) -> Place | None:
    return intention.place or (intention.happening.place if intention.happening else None)


def thumb_id(intention: Intention) -> str | None:
    for cap in intention.captures:
        if cap.assets:
            return str(cap.assets[0].id)
    return None


def interval_json(iv: engine.Interval) -> dict[str, int]:
    return {"open": iv.open_min, "close": iv.close_min, "latest_start": iv.latest_start_min}


def outlook_json(o: engine.Outlook) -> dict[str, Any]:
    nxt = None
    if o.next_open:
        d, iv = o.next_open
        nxt = {"date": d.isoformat(), **interval_json(iv)}
    return {
        "tier": o.tier,
        "chances": o.chances,
        "days_left": o.days_left,
        "open_now": o.open_now,
        "hours_confirmed": o.hours_confirmed,
        "next_open": nxt,
    }


def summary(
    intention: Intention, tz: ZoneInfo, availability: tuple[engine.Block, ...], today: date, now_min: int
) -> tuple[dict[str, Any], engine.Outlook, engine.ItemSpec]:
    spec = spec_for(intention, tz)
    o = engine.outlook(spec, availability, today, now_min)
    h = intention.happening
    p = _place(intention)
    data = {
        "id": str(intention.id),
        "title": intention.title,
        "state": intention.state,
        "desire": intention.desire,
        "review_reasons": list(intention.review_reasons),
        "kind": h.kind if h else None,
        "category": p.category if p else None,
        "lane": lane(intention),
        "place": {"name": p.name, "area": p.area} if p else None,
        "starts_on": h.starts_on.isoformat() if h and h.starts_on else None,
        "ends_on": h.ends_on.isoformat() if h and h.ends_on else None,
        "booking": {"mode": (h.booking or {}).get("mode"), "opens_at": (h.booking or {}).get("opens_at")}
        if h
        else None,
        "thumb": thumb_id(intention),
        "outlook": outlook_json(o),
        "created_at": intention.created_at.isoformat(),
    }
    return data, o, spec


def _hours_json(rules: Any) -> list[dict[str, Any]]:
    return [
        {
            "weekdays": sorted(r.weekdays),
            "open": r.open_min,
            "close": r.close_min,
            "last_entry": r.last_entry_min,
            "break_start": r.break_start_min,
            "break_end": r.break_end_min,
        }
        for r in sorted(rules, key=lambda r: (min(r.weekdays) if r.weekdays else 7, r.open_min))
    ]


def schedule_json(intention: Intention, spec: engine.ItemSpec) -> dict[str, Any]:
    h, p = intention.happening, _place(intention)
    if h is not None and h.own_hours and h.hours:
        source, hours = "event", _hours_json(h.hours)
    elif p is not None and p.hours:
        source, hours = "place", _hours_json(p.hours)
    else:
        source = "typical"
        hours = [
            {
                "weekdays": sorted(x.weekdays),
                "open": x.open_min,
                "close": x.close_min,
                "last_entry": x.last_entry_min,
                "break_start": x.break_start_min,
                "break_end": x.break_end_min,
            }  # fmt: skip
            for x in spec.schedule.hours
        ]
    return {
        "hours": hours,
        "source": source,
        "confirmed": spec.hours_confirmed,
        "closed_weekdays": sorted(spec.schedule.closed_weekdays),
        "closed_dates": sorted(d.isoformat() for d in spec.schedule.closed_dates),
        "holiday_policy": spec.schedule.holiday_policy,
        "dwell": spec.dwell_min,
    }


def strip_json(
    spec: engine.ItemSpec,
    availability: tuple[engine.Block, ...],
    today: date,
    n: int,
    now_min: int | None = None,
) -> list[dict]:
    out = []
    for st in engine.days(spec, today, n):
        blocks = engine.free_blocks_on(availability, st.day)
        earliest = now_min if st.day == today else None
        out.append(
            {
                "date": st.day.isoformat(),
                "status": st.status,
                "intervals": [interval_json(iv) for iv in st.intervals],
                "free": [{"start": b.start_min, "end": b.end_min} for b in blocks],
                # Same rule as the chance count, so the dots and the number always agree.
                "fits": engine.fits_day(spec, st, availability, earliest),
                "holiday": holiday_name(st.day),
            }
        )
    return out


def latest_facts(db: Session, intention: Intention) -> dict[str, dict[str, Any]]:
    ids = []
    if intention.happening_id:
        ids.append(("happening", intention.happening_id))
    p = _place(intention)
    if p is not None:
        ids.append(("place", p.id))
    out: dict[str, dict[str, Any]] = {}
    for etype, eid in ids:
        rows = db.scalars(
            select(Fact)
            .where(Fact.entity_type == etype, Fact.entity_id == eid)
            .order_by(Fact.observed_at.desc())
        )
        for f in rows:
            key = f.field
            # Happening facts win over place facts of the same name; within an entity, newest wins.
            if key in out:
                continue
            out[key] = {
                "value": f.value,
                "source": f.source,
                "confidence": f.confidence,
                "evidence": f.evidence,
                "observed_at": f.observed_at.isoformat(),
            }
    return out


def capture_json(cap: Capture) -> dict[str, Any]:
    ext = cap.extraction or {}
    return {
        "id": str(cap.id),
        "created_at": cap.created_at.isoformat(),
        "channel": cap.channel,
        "status": cap.status,
        "url": cap.url,
        "text": cap.text,
        "error": cap.error,
        "assets": [str(a.id) for a in cap.assets],
        "venue_candidates": cap.venue_candidates or [],
        "read_by": "ai" if ext.get("ai_used") else ("text" if ext else None),
        "evidence": ext.get("evidence", []),
        "intention_id": str(cap.intention_id) if cap.intention_id else None,
    }


def map_links(p: Place | None) -> dict[str, str] | None:
    if p is None:
        return None
    q = quote(" ".join(filter(None, [p.name, p.area])))
    return {
        "kakao": p.place_url or f"https://map.kakao.com/?q={q}",
        "naver": f"https://map.naver.com/p/search/{q}",
    }


def detail(
    db: Session,
    intention: Intention,
    tz: ZoneInfo,
    availability: tuple[engine.Block, ...],
    today: date,
    now_min: int,
) -> dict[str, Any]:
    data, o, spec = summary(intention, tz, availability, today, now_min)
    h: Happening | None = intention.happening
    p = _place(intention)
    data.update(
        {
            "notes": intention.notes,
            "moods": list(intention.moods),
            "photo_intent": intention.photo_intent,
            "place": None
            if p is None
            else {
                "id": str(p.id),
                "name": p.name,
                "category": p.category,
                "address": p.road_address or p.address,
                "lot_address": p.address,
                "area": p.area,
                "lat": p.lat,
                "lng": p.lng,
                "phone": p.phone,
                "ig_handle": p.ig_handle,
                "matched": bool(p.kakao_id),
            },
            "happening": None
            if h is None
            else {
                "id": str(h.id),
                "kind": h.kind,
                "title": h.title,
                "starts_on": h.starts_on.isoformat() if h.starts_on else None,
                "ends_on": h.ends_on.isoformat() if h.ends_on else None,
                "booking": h.booking or {},
                "price": h.price or {},
                "tags": list(h.tags),
                "lineup": list(h.lineup),
            },
            "sessions": [
                {"date": s.day.isoformat(), "start": s.start_min, "end": s.end_min, "sold_out": s.sold_out}
                for s in sorted(spec.sessions, key=lambda s: (s.day, s.start_min))
            ],
            "schedule": schedule_json(intention, spec),
            "strip": strip_json(spec, availability, today, 14, now_min),
            "facts": latest_facts(db, intention),
            "captures": [capture_json(c) for c in intention.captures],
            "maps": map_links(p),
        }
    )
    return data


def ribbon_days(availability: tuple[engine.Block, ...], today: date, n: int) -> list[dict[str, Any]]:
    out = []
    for i in range(n):
        d = today + timedelta(days=i)
        blocks = engine.free_blocks_on(availability, d)
        out.append(
            {
                "date": d.isoformat(),
                "weekday": d.weekday(),
                "holiday": holiday_name(d),
                "free_minutes": sum(b.end_min - b.start_min for b in blocks),
            }
        )
    return out


def ribbon_cells(spec: engine.ItemSpec, today: date, n: int) -> str:
    return "".join(DAY_CODES.get(st.status, "?") for st in engine.days(spec, today, n))
