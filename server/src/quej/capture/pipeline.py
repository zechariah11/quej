"""Capture → structured place/happening → intention (SPEC §6.1 pipeline, steps 2–8)."""

from __future__ import annotations

import logging
import re
import uuid
from datetime import date, datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import Capture, EventSession, Fact, Happening, HoursRule, Intention, Place, User, utcnow
from ..places import kakao
from ..places.match import Candidate, MatchResult, choose, name_similarity, normalize_name
from ..windows.spec import session_datetimes
from . import korean, links, llm, normalize, safe_fetch
from .images import asset_path

log = logging.getLogger(__name__)

KIND_LABELS = {
    "exhibition": "Exhibition",
    "popup": "Pop-up",
    "gig": "Gig",
    "dj_set": "DJ set",
    "listening_session": "Listening session",
    "festival": "Festival",
    "market": "Market",
    "fan_event": "Fan event",
    "seasonal": "Seasonal",
    "other": "Event",
}


def _local_date(dt: datetime, tz: ZoneInfo) -> date:
    return dt.astimezone(tz).date()


# ---------------------------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------------------------


def _link_context(cap: Capture, settings: Settings) -> tuple[list[links.LinkInfo], dict[str, Any], list[str]]:
    urls = list(dict.fromkeys(([cap.url] if cap.url else []) + korean.parse_urls(cap.text or "")))[:3]
    infos = [links.classify(u) for u in urls]
    meta: dict[str, Any] = {}
    extra_text: list[str] = []
    if not settings.url_prefetch:
        return infos, meta, extra_text
    for i, info in enumerate(infos):
        if info.kind in ("instagram_post", "instagram_profile", "x_post", "x_profile"):
            continue
        try:
            preview = safe_fetch.fetch_preview(info.url)
        except safe_fetch.FetchBlocked as e:
            log.info("link preview skipped: %s", e)
            continue
        except Exception as e:  # noqa: BLE001 - previews are best-effort
            log.info("link preview failed: %s", type(e).__name__)
            continue
        if preview is None:
            continue
        if preview.final_url != info.url:
            resolved = links.classify(preview.final_url)
            if resolved.kind != "web":
                infos[i] = resolved
        meta[info.url] = {
            "final_url": preview.final_url,
            "title": preview.title,
            "description": preview.description,
            "site_name": preview.site_name,
        }
        extra_text.append("\n".join(filter(None, [preview.title, preview.description])))
    return infos, meta, extra_text


def extract(
    text: str, images: list[llm.ImageInput], settings: Settings, ref: date, *, has_images: bool | None = None
) -> dict[str, Any]:
    """Read text and images into the canonical extraction dict. No network except Claude.

    The evaluation harness calls this directly, so what it measures is what captures get.
    """
    det = korean.read_text(text, ref)
    ai_data = None
    ai_error = None
    if settings.llm_enabled and (images or has_images or text.strip()):
        try:
            ai_data = llm.extract_with_claude(settings, images, text, ref)
        except llm.ExtractionError as e:
            ai_error = str(e)
    ext = normalize.merge(det, ai_data, ref)
    ext["ai_error"] = ai_error
    ext["ai_used"] = ai_data is not None
    ext["evidence"] = normalize.evidence(ext)
    return ext


def read_capture(
    cap: Capture, settings: Settings, ref: date
) -> tuple[dict[str, Any], list[links.LinkInfo], dict]:
    infos, meta, extra_text = _link_context(cap, settings)
    text = "\n".join(filter(None, [cap.text, *extra_text]))
    images = []
    if settings.llm_enabled:
        for a in cap.assets:
            p = asset_path(settings.assets_dir, a.id)
            if p.exists():
                images.append(llm.ImageInput(f"image_{a.ordinal + 1}", p.read_bytes()))
    ext = extract(text, images, settings, ref, has_images=bool(cap.assets))
    for info in infos:
        if info.handle and info.kind in ("instagram_profile", "x_post", "x_profile"):
            ext["ig_handles"] = list(dict.fromkeys([*ext.get("ig_handles", []), info.handle]))
        if info.platform and not ext["booking"].get("platform"):
            ext["booking"]["platform"] = info.platform
    return ext, infos, meta


# ---------------------------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------------------------


def _fact(db: Session, entity: str, entity_id: uuid.UUID, field: str, value: Any, source: str,
          ref: str | None, evidence: str | None, confidence: float) -> None:  # fmt: skip
    db.add(
        Fact(
            entity_type=entity,
            entity_id=entity_id,
            field=field,
            value=value,
            source=source,
            source_ref=ref,
            evidence=(evidence or None) and evidence[:1000],
            confidence=round(float(confidence), 3),
        )
    )


def _hours_rules(ext_hours: list[dict[str, Any]], **owner: Any) -> list[HoursRule]:
    out = []
    for h in ext_hours:
        if not (0 <= h["open"] < h["close"] <= 2880):
            continue
        out.append(
            HoursRule(
                weekdays=list(h["weekdays"]),
                open_min=h["open"],
                close_min=h["close"],
                last_entry_min=h.get("last_entry"),
                break_start_min=h.get("break_start"),
                break_end_min=h.get("break_end"),
                **owner,
            )
        )
    return out


def _venue_candidates(settings: Settings, ext: dict[str, Any]) -> MatchResult | None:
    v = ext.get("venue") or {}
    name = v.get("name")
    if not name or not settings.kakao_enabled:
        return None
    query = " ".join(filter(None, [v.get("area"), name])) if v.get("area") and v["area"] not in name else name
    cands = kakao.search(settings, query)
    if not cands and query != name:
        cands = kakao.search(settings, name)
    if not cands:
        return MatchResult(None, [], False)
    category = ext.get("place_category")
    return choose(cands, name, v.get("address"), v.get("area"), category)


_AREA_TOKEN = re.compile(r"^(?P<area>[가-힣]{1,6}동)(?:\d+가)?$")


def area_from_address(*addresses: str | None) -> str | None:
    """'서울 성동구 성수동2가 277-17' → '성수동'. Road addresses carry no 동, so lot addresses go first."""
    for addr in addresses:
        for tok in (addr or "").split():
            m = _AREA_TOKEN.match(tok)
            if m:
                return m.group("area")
    for area in korean.AREAS:
        if any(area in (a or "") for a in addresses):
            return area
    return None


def place_from_candidate(db: Session, c: Candidate) -> Place:
    existing = db.scalar(select(Place).where(Place.kakao_id == c.source_id))
    if existing:
        return existing
    place = Place(
        name=c.name[:200],
        category=kakao.map_category(c.category) or "other",
        address=c.address,
        road_address=c.road_address,
        area=area_from_address(c.address, c.road_address),
        lat=c.lat,
        lng=c.lng,
        kakao_id=c.source_id,
        place_url=c.place_url,
        phone=c.phone,
        attrs={"kakao_category": c.category},
    )
    db.add(place)
    db.flush()
    return place


def _find_place_by_name(db: Session, name: str, address: str | None) -> Place | None:
    key = normalize_name(name)
    needle = name[:20].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    for p in db.scalars(select(Place).where(Place.name.ilike(f"%{needle}%", escape="\\")).limit(20)):
        if normalize_name(p.name) == key and (not address or not p.address or address[:8] in p.address):
            return p
    return None


def resolve_place(db: Session, ext: dict[str, Any], match: MatchResult | None, infos: list[links.LinkInfo],
                  meta: dict[str, Any]) -> Place | None:  # fmt: skip
    v = ext.get("venue") or {}
    kakao_link = next((i for i in infos if i.kakao_id), None)
    if kakao_link:
        existing = db.scalar(select(Place).where(Place.kakao_id == kakao_link.kakao_id))
        if existing:
            return existing
        if match and match.candidates:
            for c in match.candidates:
                if c.source_id == kakao_link.kakao_id:
                    return place_from_candidate(db, c)
    if match and match.best:
        return place_from_candidate(db, match.best)
    name = v.get("name")
    if not name and kakao_link:
        title = (meta.get(kakao_link.url) or {}).get("title")
        name = title.split("|")[0].strip() if title else None
    if not name:
        return None
    found = _find_place_by_name(db, name, v.get("address"))
    if found:
        return found
    place = Place(
        name=name[:200],
        category=ext.get("place_category") or "other",
        address=v.get("address"),
        area=v.get("area") or area_from_address(v.get("address")),
        kakao_id=kakao_link.kakao_id if kakao_link else None,
        naver_id=next((i.naver_id for i in infos if i.naver_id), None),
        ig_handle=(ext.get("ig_handles") or [None])[0],
        attrs={},
    )
    db.add(place)
    db.flush()
    return place


OPEN_STATES = ("inbox", "active", "pencilled", "planned")
_TRACKING = re.compile(r"^(?:utm_.*|igsh|igshid|fbclid|gclid|si|s|t|ref|ref_src|mibextid)$", re.I)
_SOCIAL = ("instagram_post", "instagram_profile", "x_post", "x_profile")


def canonical_url(url: str) -> str:
    """The same post shared twice differs only in tracking parameters (?igsh=…, ?utm_…)."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return url.strip()
    host = (parts.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    if links.classify(url).kind in _SOCIAL:
        query = ""  # a post is its path; every query parameter is tracking
    else:
        query = urlencode([(k, v) for k, v in parse_qsl(parts.query) if not _TRACKING.match(k)])
    return urlunsplit(("https", host, parts.path.rstrip("/") or "/", query, ""))


def _same_link(db: Session, cap: Capture) -> Intention | None:
    """An open item saved from the very same link earlier."""
    if not cap.url:
        return None
    key = canonical_url(cap.url)
    earlier = db.scalars(
        select(Capture)
        .where(
            Capture.user_id == cap.user_id,
            Capture.id != cap.id,
            Capture.url.is_not(None),
            Capture.intention_id.is_not(None),
        )  # fmt: skip
        .order_by(Capture.created_at.desc())
        .limit(500)
    )
    for c in earlier:
        if canonical_url(c.url or "") == key:
            it = db.get(Intention, c.intention_id)
            if it is not None and it.state in OPEN_STATES:
                return it
    return None


def _overlaps(h: Happening, start: date | None, end: date | None) -> bool:
    a0, a1 = h.starts_on or h.ends_on, h.ends_on or h.starts_on
    b0, b1 = start or end, end or start
    assert a0 and a1 and b0 and b1
    return b0 <= a1 and b1 >= a0


def _find_duplicate(db: Session, user: User, title: str, place: Place | None, start: date | None,
                    end: date | None) -> Intention | None:  # fmt: skip
    """The same event saved again (another account's post, a second screenshot).

    Titles must match closely and the place must be the same. When both have dates they must
    overlap; when either has none, only an identical title counts, so "빛의 정원" and
    "빛의 정원 2부" stay apart."""
    q = select(Intention).where(Intention.user_id == user.id, Intention.happening_id.is_not(None),
                                Intention.state.in_(OPEN_STATES))  # fmt: skip
    for it in db.scalars(q):
        h = it.happening
        if h is None or (h.place_id or None) != (place.id if place else None):
            continue
        if name_similarity(h.title, title) < 0.85:
            continue
        if (h.starts_on or h.ends_on) and (start or end):
            if _overlaps(h, start, end):
                return it
        elif normalize_name(h.title) == normalize_name(title):
            return it
    return None


def _set_by_user(db: Session, entity: str, entity_id: uuid.UUID, field: str) -> bool:
    """You corrected this yourself: a later capture must not overwrite it."""
    return (
        db.scalar(
            select(Fact.id)
            .where(
                Fact.entity_type == entity,
                Fact.entity_id == entity_id,
                Fact.field == field,
                Fact.source == "user",
            )  # fmt: skip
            .limit(1)
        )
        is not None
    )


def _add_sessions(h: Happening, sessions: list[dict[str, Any]], tz: ZoneInfo) -> None:
    for s in sessions:
        st, en = session_datetimes(date.fromisoformat(s["date"]), s["start"], s.get("end"), tz)
        h.sessions.append(EventSession(starts_at=st, ends_at=en))


def _fill_gaps(db: Session, it: Intention, ext: dict[str, Any], place: Place | None, tz: ZoneInfo,
               source: str, ref: str) -> None:  # fmt: skip
    """A second save of something you already have: keep what's there, add what was missing.

    The usual case is a teaser saved first ("coming soon") and the announcement later."""
    h = it.happening
    reasons = set(it.review_reasons)
    if h is not None:
        dates = ext.get("dates") or {}
        start = date.fromisoformat(dates["start"]) if dates.get("start") else None
        end = date.fromisoformat(dates["end"]) if dates.get("end") else None
        no_dates = h.starts_on is None and h.ends_on is None and not h.sessions
        if no_dates and (start or end) and not _set_by_user(db, "happening", h.id, "dates"):
            h.starts_on, h.ends_on = start, end
            _fact(db, "happening", h.id, "dates", {"start": dates.get("start"), "end": dates.get("end")}, source,
                  ref, dates.get("quote"), dates.get("confidence", 0.7))  # fmt: skip
            reasons.discard("dates_unknown")
            if dates.get("conflict") or dates.get("confidence", 1) < 0.7:
                reasons.add("check_dates")
        if not h.sessions and ext.get("sessions") and not _set_by_user(db, "happening", h.id, "dates"):
            _add_sessions(h, ext["sessions"], tz)
            reasons.discard("dates_unknown")
        if not h.own_hours and ext.get("hours") and not _set_by_user(db, "happening", h.id, "hours"):
            h.own_hours = True
            h.hours = _hours_rules(ext["hours"], happening_id=h.id)
            _fact(db, "happening", h.id, "hours", ext["hours"], source, ref, ext.get("hours_quote"),
                  ext.get("hours_confidence", 0.7))  # fmt: skip
        for f in ("booking", "price"):
            new = ext.get(f) or {}
            if new.get("quote") and not (getattr(h, f) or {}).get("quote"):
                setattr(h, f, new)
                _fact(db, "happening", h.id, f, new, source, ref, new["quote"], 0.85)
        if h.place_id is None and place is not None:
            h.place_id = place.id
    if it.place_id is None and place is not None:
        it.place_id = place.id
        reasons.discard("needs_details")
    it.review_reasons = [r for r in [*it.review_reasons, *sorted(reasons)] if r in reasons]
    it.review_reasons = list(dict.fromkeys(it.review_reasons))
    if not it.review_reasons and it.state == "inbox":
        it.state = "active"


def apply_extraction(db: Session, cap: Capture, ext: dict[str, Any], match: MatchResult | None,
                     infos: list[links.LinkInfo], meta: dict[str, Any], tz: ZoneInfo,
                     settings: Settings) -> Intention:  # fmt: skip
    user = db.get(User, cap.user_id)
    assert user is not None
    source = "ai" if ext.get("ai_used") else "text"
    ref = f"capture:{cap.id}"
    place = resolve_place(db, ext, match, infos, meta)
    same = _same_link(db, cap)
    if same is not None:
        _fill_gaps(db, same, ext, place, tz, source, ref)
        cap.intention_id = same.id
        return same
    if place and match and match.best:
        _fact(
            db, "place", place.id, "venue", place.name, "kakao", match.best.source_id, None, match.best.score
        )

    dates = ext.get("dates") or {}
    start = date.fromisoformat(dates["start"]) if dates.get("start") else None
    end = date.fromisoformat(dates["end"]) if dates.get("end") else None
    title_val = (ext.get("title") or {}).get("value")
    closed = ext.get("closed") or {}
    reasons: list[str] = []

    if ext["kind"] == "happening":
        kind = ext.get("happening_type") or "other"
        title = title_val or (f"{KIND_LABELS.get(kind, 'Event')} at {place.name}" if place else None)
        title = title or KIND_LABELS.get(kind, "Event")
        # Only a title read from the post identifies an event; "Gig" or "Gig at X" doesn't.
        dup = _find_duplicate(db, user, title, place, start, end) if title_val else None
        if dup is not None:
            _fill_gaps(db, dup, ext, place, tz, source, ref)
            cap.intention_id = dup.id
            return dup
        h = Happening(
            kind=kind,
            title=title[:300],
            starts_on=start,
            ends_on=end,
            place_id=place.id if place else None,
            own_hours=bool(ext.get("hours")),
            closed_weekdays=list(closed.get("weekdays") or []),
            closed_dates=[date.fromisoformat(d) for d in closed.get("dates") or []],
            holiday_policy=closed.get("holiday_policy") or "ignore",
            booking=ext.get("booking") or {},
            price=ext.get("price") or {},
            tags=[t[:40] for t in ext.get("tags") or []][:12],
            lineup=[x[:120] for x in ext.get("lineup") or []][:20],
            attrs={"source": source},
        )
        db.add(h)
        db.flush()
        h.hours = _hours_rules(ext.get("hours") or [], happening_id=h.id)
        _add_sessions(h, ext.get("sessions") or [], tz)
        if dates:
            _fact(db, "happening", h.id, "dates", {"start": dates.get("start"), "end": dates.get("end")}, source,
                  ref, dates.get("quote"), dates.get("confidence", 0.7))  # fmt: skip
        if ext.get("hours"):
            _fact(db, "happening", h.id, "hours", ext["hours"], source, ref, ext.get("hours_quote"),
                  ext.get("hours_confidence", 0.7))  # fmt: skip
        if closed.get("quote"):
            _fact(db, "happening", h.id, "closed", closed, source, ref, closed["quote"], 0.85)
        for f in ("booking", "price"):
            if (ext.get(f) or {}).get("quote"):
                _fact(db, "happening", h.id, f, ext[f], source, ref, ext[f]["quote"], 0.85)
        if not dates and not h.sessions:
            reasons.append("dates_unknown")
        elif dates.get("conflict") or dates.get("confidence", 1) < 0.7:
            reasons.append("check_dates")
        intention = Intention(
            user_id=user.id, happening_id=h.id, place_id=place.id if place else None, title=title[:300]
        )
    else:
        if place is not None:
            existing = db.scalar(
                select(Intention).where(
                    Intention.user_id == user.id,
                    Intention.place_id == place.id,
                    Intention.happening_id.is_(None),
                    Intention.state.in_(("inbox", "active", "pencilled", "planned")),
                )
            )
            if ext.get("hours") and not _set_by_user(db, "place", place.id, "hours"):
                place.hours = _hours_rules(ext["hours"], place_id=place.id)
                _fact(db, "place", place.id, "hours", ext["hours"], source, ref, ext.get("hours_quote"),
                      ext.get("hours_confidence", 0.7))  # fmt: skip
            if (closed.get("weekdays") or closed.get("open_daily")) and not _set_by_user(
                db, "place", place.id, "closed"
            ):
                place.closed_weekdays = list(closed.get("weekdays") or [])
                place.holiday_policy = closed.get("holiday_policy") or place.holiday_policy
                _fact(db, "place", place.id, "closed", closed, source, ref, closed.get("quote"), 0.85)
            if ext.get("place_category") and place.category == "other":
                place.category = ext["place_category"]
            if existing is not None:
                cap.intention_id = existing.id
                return existing
        title = (place.name if place else None) or title_val or _fallback_title(cap, infos, meta)
        intention = Intention(user_id=user.id, place_id=place.id if place else None, title=title[:300])
        if place is None:
            reasons.append("needs_details")

    if match is not None and not match.confident and match.candidates:
        reasons.insert(0, "choose_venue")
    if cap.assets and not ext.get("ai_used"):
        reasons.append("unread_images")
    if not title_val and place is None and ext["kind"] == "happening":
        reasons.append("needs_details")

    intention.review_reasons = list(dict.fromkeys(reasons))
    intention.state = "inbox" if intention.review_reasons else "active"
    db.add(intention)
    db.flush()
    cap.intention_id = intention.id
    return intention


def _fallback_title(cap: Capture, infos: list[links.LinkInfo], meta: dict[str, Any]) -> str:
    for info in infos:
        t = (meta.get(info.url) or {}).get("title")
        if t:
            return t[:120]
        if info.handle:
            return f"@{info.handle}"
    first = (cap.text or "").strip().split("\n", 1)[0]
    if first:
        return first[:120]
    return "Screenshot" if cap.assets else "Saved link"


def process_capture(db: Session, capture_id: uuid.UUID, settings: Settings) -> None:
    cap = db.get(Capture, capture_id)
    if cap is None:
        return
    tz = ZoneInfo(settings.timezone)
    ref = _local_date(cap.created_at, tz)
    ext, infos, meta = read_capture(cap, settings, ref)
    match = _venue_candidates(settings, ext)
    cap.extraction = ext
    cap.link_meta = meta
    cap.venue_candidates = [c.as_dict() for c in match.candidates] if match else []
    apply_extraction(db, cap, ext, match, infos, meta, tz, settings)
    cap.status = "done"
    cap.error = ext.get("ai_error")
    cap.processed_at = utcnow()
    db.commit()
