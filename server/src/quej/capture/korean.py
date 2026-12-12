"""A deterministic reader for Korean (and some English) event text: posters, captions, notices.

It is used twice: on its own when no AI extraction is configured, and to re-check the quotes
the AI extracted (SPEC §6.1, "the AI reads; the scheduling code decides").

All results carry the exact text they were read from (`quote`).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

WEEKDAY_KO = {"월": 0, "화": 1, "수": 2, "목": 3, "금": 4, "토": 5, "일": 6}
WEEKDAY_EN = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
MONTH_EN = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}  # fmt: skip

_DASHES = dict.fromkeys(map(ord, "–—―‐‑−〜∼～"), "~")
_EM_DASH = re.compile(r"(\S?)([ \t]*)([—―])")


def _em_dash(m: re.Match[str]) -> str:
    prev = m.group(1)
    is_range = not prev or prev.isdigit() or prev in ")]）"
    return f"{prev}{m.group(2)}{'~' if is_range else '·'}"


def tidy(text: str) -> str:
    """NFKC and line endings only: what people see, keeping their dashes."""
    text = unicodedata.normalize("NFKC", text or "")
    return text.replace("​", "").replace("\r\n", "\n").replace("\r", "\n")


def normalize(text: str) -> str:
    """tidy() plus every dash-like character as "~", which the parsers rely on."""
    return _EM_DASH.sub(_em_dash, tidy(text)).translate(_DASHES)


def _mask(text: str, start: int, end: int) -> str:
    return text[:start] + " " * (end - start) + text[end:]


# ---------------------------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------------------------

_WD = r"(?:\s*\(\s*(?P<wd>[월화수목금토일]|mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?\s*\)|\s*(?P<wd2>[월화수목금토일])요일)?"

DATE_TOKEN = re.compile(
    r"(?<![\d.:/A-Za-z])(?:"
    r"(?P<y>20\d{2})\s*(?:[./-]|년)\s*(?P<m>\d{1,2})\s*(?:[./-]|월)\s*(?P<d>\d{1,2})(?:\s*일)?"
    r"|(?P<yy>\d{2})(?P<sep>[./])(?P<m4>\d{1,2})(?P=sep)(?P<d5>\d{1,2})"
    r"|(?P<m2>\d{1,2})\s*(?:[./]|월\s*)\s*(?P<d2>\d{1,2})(?:\s*일)?"
    r"|(?P<mon>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*(?P<d3>\d{1,2})(?:st|nd|rd|th)?"
    r"(?:\s*,?\s*(?P<y3>20\d{2}))?"
    r")(?![\d:])(?!\s*(?:만|천|원|%|배|km|kg|분|시간))" + _WD,
    re.IGNORECASE,
)
_BARE_DAY_AFTER = re.compile(
    r"^\s*(?:~|-|to|until)\s*(?P<d>\d{1,2})(?:\s*일)?(?![\d:.])" + _WD, re.IGNORECASE
)
_RANGE_SEP = re.compile(r"^\s*(?:~|-|to|until|부터\s*~?|에서)\s*$", re.IGNORECASE)
_UNTIL_BEFORE = re.compile(r"(?:~|until|till|까지)\s*$", re.IGNORECASE)
_UNTIL_AFTER = re.compile(r"^\s*(?:까지)")
_FROM_AFTER = re.compile(r"^\s*(?:부터|~\s*$|~\s*\n)")


@dataclass
class DateToken:
    start: int
    end: int
    year: int | None
    month: int
    day: int
    weekday: int | None

    def text(self, src: str) -> str:
        return src[self.start : self.end].strip()


def _wd(m: re.Match[str]) -> int | None:
    w = m.group("wd") or m.group("wd2")
    if not w:
        return None
    w = w.lower()
    return WEEKDAY_KO.get(w, WEEKDAY_EN.get(w[:3]))


def find_date_tokens(text: str) -> list[DateToken]:
    out: list[DateToken] = []
    for m in DATE_TOKEN.finditer(text):
        g = m.groupdict()
        if g["y"]:
            y, mo, d = int(g["y"]), int(g["m"]), int(g["d"])
        elif g["yy"]:
            y, mo, d = 2000 + int(g["yy"]), int(g["m4"]), int(g["d5"])
        elif g["m2"]:
            y, mo, d = None, int(g["m2"]), int(g["d2"])
        else:
            y = int(g["y3"]) if g["y3"] else None
            mo, d = MONTH_EN[g["mon"][:3].lower()], int(g["d3"])
        if not (1 <= mo <= 12 and 1 <= d <= 31):
            continue
        out.append(DateToken(m.start(), m.end(), y, mo, d, _wd(m)))
    return out


def _valid(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


@dataclass
class Resolved:
    value: date
    year_inferred: bool
    weekday_checked: bool
    weekday_conflict: bool


def resolve_date(tok: DateToken, ref: date, not_before: date | None = None) -> Resolved | None:
    if tok.year is not None:
        v = _valid(tok.year, tok.month, tok.day)
        if v is None:
            return None
        checked = tok.weekday is not None
        return Resolved(v, False, checked, checked and v.weekday() != tok.weekday)
    years = [ref.year - 1, ref.year, ref.year + 1, ref.year + 2]
    cands = [c for y in years if (c := _valid(y, tok.month, tok.day))]
    if not_before is not None:
        cands = [c for c in cands if c >= not_before] or cands
    if tok.weekday is not None:
        matching = [c for c in cands if c.weekday() == tok.weekday]
        if matching:
            best = min(matching, key=lambda c: _year_cost(c, ref, not_before))
            return Resolved(best, True, True, False)
    if not cands:
        return None
    best = min(cands, key=lambda c: _year_cost(c, ref, not_before))
    return Resolved(best, True, False, tok.weekday is not None)


def _year_cost(c: date, ref: date, not_before: date | None) -> int:
    if not_before is not None:
        return (c - not_before).days
    delta = (c - ref).days
    # Posters are usually about now or the coming months; something long past is unlikely.
    return -delta * 3 if delta < 0 else delta if delta <= 300 else delta * 2


@dataclass
class DateRange:
    start: date | None
    end: date | None
    quote: str
    confidence: float
    year_inferred: bool = False
    weekday_checked: bool = False
    conflict: bool = False


def _confidence(*rs: Resolved | None) -> tuple[float, bool, bool, bool]:
    rs2 = [r for r in rs if r]
    conf = 0.8
    checked = any(r.weekday_checked and not r.weekday_conflict for r in rs2)
    conflict = any(r.weekday_conflict for r in rs2)
    inferred = any(r.year_inferred for r in rs2)
    if checked:
        conf += 0.15
    if not inferred:
        conf += 0.05
    if conflict:
        conf -= 0.35
    return min(conf, 0.99), inferred, checked, conflict


def parse_date_range(text: str, ref: date) -> DateRange | None:
    toks = find_date_tokens(text)
    if not toks:
        return None
    # 1) explicit ranges: A ~ B (including "12월 5일 ~ 27일" and "Dec 5 - 27")
    for i, a in enumerate(toks):
        b_tok: DateToken | None = None
        if i + 1 < len(toks) and _RANGE_SEP.match(text[a.end : toks[i + 1].start]):
            b_tok = toks[i + 1]
        else:
            bare = _BARE_DAY_AFTER.match(text[a.end :])
            if bare:
                wd = _wd(bare)
                b_tok = DateToken(
                    a.end + bare.start("d"), a.end + bare.end(), a.year, a.month, int(bare["d"]), wd
                )
                if int(bare["d"]) < a.day:
                    b_tok.month = a.month % 12 + 1
        if b_tok is None:
            continue
        ra = resolve_date(a, ref)
        if ra is None:
            continue
        if b_tok.year is None and a.year is not None:
            b_tok = DateToken(b_tok.start, b_tok.end, None, b_tok.month, b_tok.day, b_tok.weekday)
        rb = resolve_date(b_tok, ref, not_before=ra.value)
        if rb is None or rb.value < ra.value:
            continue
        conf, inferred, checked, conflict = _confidence(ra, rb)
        return DateRange(
            ra.value, rb.value, text[a.start : b_tok.end].strip(), conf, inferred, checked, conflict
        )
    # 2) open-ended "until": "~ 12.27", "12.27까지"
    for t in toks:
        before = text[max(0, t.start - 8) : t.start]
        after = text[t.end : t.end + 4]
        if _UNTIL_BEFORE.search(before) or _UNTIL_AFTER.match(after):
            r = resolve_date(t, ref)
            if r:
                conf, inferred, checked, conflict = _confidence(r)
                q = text[max(0, t.start - 2) : t.end + (2 if _UNTIL_AFTER.match(after) else 0)].strip()
                return DateRange(None, r.value, q, conf - 0.05, inferred, checked, conflict)
    # 3) single date: a one-day event
    t = toks[0]
    r = resolve_date(t, ref)
    if r is None:
        return None
    conf, inferred, checked, conflict = _confidence(r)
    if _FROM_AFTER.match(text[t.end : t.end + 4]):
        return DateRange(r.value, None, t.text(text), conf - 0.1, inferred, checked, conflict)
    return DateRange(r.value, r.value, t.text(text), conf - 0.1, inferred, checked, conflict)


# ---------------------------------------------------------------------------------------------
# Times and hours
# ---------------------------------------------------------------------------------------------

_TIME = (
    r"(?:(?P<{p}ap>오전|오후|낮|밤|저녁|새벽|am|pm|a\.m\.|p\.m\.)\s*)?"
    r"(?P<{p}h>\d{{1,2}})(?:\s*:\s*(?P<{p}m>\d{{2}})|\s*시(?!간)(?:\s*(?P<{p}m2>\d{{1,2}})\s*분|\s*(?P<{p}half>반))?|(?=\s*(?:am|pm|a\.m\.|p\.m\.)))"
    r"(?:\s*(?P<{p}ap2>am|pm|a\.m\.|p\.m\.))?"
)
TIME = re.compile(r"(?<!\d)(?<!\d\.)" + _TIME.format(p="a") + r"(?!\d)(?!\.\d)", re.IGNORECASE)
TIME_RANGE = re.compile(
    r"(?<!\d)(?<!\d\.)"
    + _TIME.format(p="a")
    + r"\s*(?:~|-|to|부터)\s*"
    + _TIME.format(p="b")
    + r"(?!\d)(?!\.\d)",
    re.IGNORECASE,
)


def _minutes(g: dict[str, Any], p: str) -> int | None:
    h = int(g[f"{p}h"])
    mins = int(g.get(f"{p}m") or g.get(f"{p}m2") or 0) + (30 if g.get(f"{p}half") else 0)
    if h > 30 or mins > 59:
        return None
    ap = (g.get(f"{p}ap") or g.get(f"{p}ap2") or "").lower().replace(".", "")
    if ap in ("오후", "pm", "저녁", "밤") and h < 12:
        h += 12
    elif ap in ("오전", "am") and h == 12:
        h = 0
    elif ap == "낮" and h < 6:
        h += 12
    if ap == "밤" and h == 24:
        pass
    return h * 60 + mins


def parse_time(s: str) -> int | None:
    m = TIME.search(normalize(s))
    return _minutes(m.groupdict(), "a") if m else None


@dataclass
class HoursSpan:
    weekdays: list[int]
    open: int
    close: int
    last_entry: int | None = None
    break_start: int | None = None
    break_end: int | None = None
    quote: str = ""


_DAYSPEC = re.compile(
    r"(?P<spec>평일|주말|매일|daily|weekdays?|weekends?|"
    r"[월화수목금토일](?:요일)?(?:\s*(?:~|-|,|·|/|및)\s*[월화수목금토일](?:요일)?)*|"
    r"(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?(?:\s*(?:~|-|,|/|&|and)\s*(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?)*)"
    r"\s*(?:\)|:|：)?\s*$",
    re.IGNORECASE,
)


def _parse_dayspec(spec: str) -> list[int] | None:
    s = spec.strip().lower()
    if s in ("평일", "weekday", "weekdays"):
        return [0, 1, 2, 3, 4]
    if s in ("주말", "weekend", "weekends"):
        return [5, 6]
    if s in ("매일", "daily"):
        return list(range(7))
    names = re.findall(r"[월화수목금토일]|mon|tue|wed|thu|fri|sat|sun", s.replace("요일", ""))
    if not names:
        return None
    idx = [WEEKDAY_KO.get(n, WEEKDAY_EN.get(n)) for n in names]
    if len(idx) == 2 and re.search(r"[~-]", s):
        a, b = idx
        return [(a + i) % 7 for i in range(((b - a) % 7) + 1)]
    return sorted({i for i in idx if i is not None})


_BREAK = re.compile(r"(?:브레이크\s*타임|break\s*time|B\.?T\.?)\s*[:：]?\s*", re.IGNORECASE)
_LAST_ENTRY = re.compile(
    r"(?:입장\s*마감|마지막\s*입장|last\s*(?:entry|admission)|라스트\s*오더|L\.?\s*O\.?|last\s*order)\s*[:：]?\s*",
    re.IGNORECASE,
)
_LAST_ENTRY_REL = re.compile(
    r"(?:(?:입장\s*)?마감|종료|closing)\s*(?P<n>\d{1,3})\s*(?:분|min(?:utes)?)\s*전(?:\s*(?:입장\s*마감|까지\s*입장))?",
    re.IGNORECASE,
)
_LAST_ENTRY_REL2 = re.compile(r"입장\s*마감\s*[:：]?\s*(?:운영\s*)?(?:종료|마감)\s*(?P<n>\d{1,3})\s*분\s*전")
_BOOKING_OPEN = re.compile(
    r"(?:티켓\s*오픈|예매\s*(?:오픈|시작|일정|기간)|티켓팅|선\s*예매|일반\s*예매|예약\s*오픈|"
    r"예매\s*[:：]?(?=[^\n]{0,40}(?:오픈|open))|"
    r"tickets?\s*(?:open|on\s*sale)|pre-?sale)[^\n]{0,48}",
    re.IGNORECASE,
)


@dataclass
class TimeFacts:
    hours: list[HoursSpan] = field(default_factory=list)
    break_time: tuple[int, int] | None = None
    last_entry: int | None = None
    last_entry_rel: int | None = None
    quotes: list[str] = field(default_factory=list)


def parse_hours(text: str) -> tuple[TimeFacts, str]:
    """Return opening hours and the text with the consumed spans masked out."""
    facts = TimeFacts()
    # Break time first so it isn't mistaken for opening hours.
    for m in _BREAK.finditer(text):
        tr = TIME_RANGE.match(text, m.end())
        if tr:
            a, b = _minutes(tr.groupdict(), "a"), _minutes(tr.groupdict(), "b")
            if a is not None and b is not None and b > a:
                facts.break_time = (a, b)
                facts.quotes.append(text[m.start() : tr.end()].strip())
                text = _mask(text, m.start(), tr.end())
    for rx in (_LAST_ENTRY_REL2, _LAST_ENTRY_REL):
        for m in rx.finditer(text):
            facts.last_entry_rel = int(m["n"])
            facts.quotes.append(m.group(0).strip())
            text = _mask(text, m.start(), m.end())
    for m in _LAST_ENTRY.finditer(text):
        t = TIME.match(text, m.end())
        if t:
            v = _minutes(t.groupdict(), "a")
            if v is not None:
                facts.last_entry = v
                facts.quotes.append(text[m.start() : t.end()].strip())
                text = _mask(text, m.start(), t.end())

    for m in _BARE_RANGE.finditer(text):
        o, c = int(m["ah"]) * 60, int(m["bh"]) * 60 + int(m["bm"] or 0)
        pm = m["ap"].lower().startswith("p")
        if pm and c < 720:
            c += 720
        if pm and o < 720 and o + 720 <= c:
            o += 720  # "2-8pm" is 14:00-20:00; "11-6pm" stays 11:00-18:00
        if _add_hours(facts, text, m.start(), m.end(), o, c):
            text = _mask(text, m.start(), m.end())
    for m in TIME_RANGE.finditer(text):
        g = m.groupdict()
        o, c = _minutes(g, "a"), _minutes(g, "b")
        if o is None or c is None:
            continue
        _add_hours(facts, text, m.start(), m.end(), o, c)
    return facts, text


_BARE_RANGE = re.compile(
    r"(?<![\d:.])(?P<ah>\d{1,2})\s*(?:~|-)\s*(?P<bh>\d{1,2})(?::(?P<bm>\d{2}))?\s*(?P<ap>am|pm|a\.m\.|p\.m\.)",
    re.IGNORECASE,
)


def _add_hours(facts: TimeFacts, text: str, start: int, end: int, o: int, c: int) -> bool:
    if c <= o:
        c += 1440  # past midnight: 19:00 ~ 02:00
    if c - o > 22 * 60 or o >= 1440 or o > 24 * 60:
        return False
    line_start = text.rfind("\n", 0, start) + 1
    prefix = text[max(line_start, start - 24) : start]
    days = list(range(7))
    ds = _DAYSPEC.search(prefix)
    if ds:
        parsed = _parse_dayspec(ds["spec"])
        if parsed:
            days = parsed
    quote_start = start - (len(prefix) - ds.start() if ds else 0)
    facts.hours.append(HoursSpan(days, o, c, quote=text[quote_start:end].strip()))
    return True


def finalize_hours(facts: TimeFacts) -> list[HoursSpan]:
    out = []
    for h in facts.hours:
        le = facts.last_entry
        if facts.last_entry_rel is not None:
            le = h.close - facts.last_entry_rel
        if le is not None and not (h.open < le <= h.close):
            # a last entry like 01:00 for a 19:00~02:00 bar is stored past midnight
            le = le + 1440 if h.open < le + 1440 <= h.close else None
        bs, be = facts.break_time or (None, None)
        if bs is not None and not (h.open < bs < be < h.close):  # type: ignore[operator]
            bs = be = None
        out.append(HoursSpan(h.weekdays, h.open, h.close, le, bs, be, h.quote))
    return out


# ---------------------------------------------------------------------------------------------
# Closures, booking, price, people, places
# ---------------------------------------------------------------------------------------------

_DAYS_LIST = r"(?P<days>(?<![\d가-힣])(?:[월화수목금토일](?:요일)?\s*(?:[,·/&]|및|과|와)?\s*)+)"
_CLOSED_A = re.compile(
    r"(?:매주\s*)?" + _DAYS_LIST + r"\s*(?:정기\s*)?(?:휴관|휴무|휴점|쉽니다|closed)(?!\s*(?:없|no\b))", re.I
)
_CLOSED_B = re.compile(
    r"(?:휴관일?|휴무일?|정기\s*휴무)\s*[:：]?\s*(?:매주\s*)?"
    + _DAYS_LIST.replace("(?<![\\d가-힣])", "")
    + r"(?!\s*없)"
)
_CLOSED_EN = re.compile(
    r"closed\s*(?:on\s*)?(?:every\s*)?(?P<days>(?:(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?\s*(?:,|&|and|/)?\s*)+)",
    re.IGNORECASE,
)
_OPEN_DAILY = re.compile(
    r"연중\s*무휴|매일\s*(?:운영|영업|오픈)|휴(?:관|무)일?\s*(?:은\s*)?없(?:음|습니다|어요)|"
    r"open\s*(?:daily|every\s*day|7\s*days|all\s*year)|no\s*(?:closing|closed)\s*days?",
    re.I,
)
_HOLIDAY_CLOSED = re.compile(
    r"(?:법정\s*)?공휴일\s*(?:및\s*\S+\s*)?(?:휴관|휴무)|closed\s*on\s*(?:public\s*)?holidays", re.I
)
_HOLIDAY_SHIFT = re.compile(r"공휴일인?\s*경우[^\n.]{0,30}(?:다음\s*날|익일|다음\s*평일|그\s*다음)")


@dataclass
class Closures:
    weekdays: list[int] = field(default_factory=list)
    dates: list[date] = field(default_factory=list)
    holiday_policy: str = "ignore"
    open_daily: bool = False
    quote: str | None = None


def mask_dates(text: str) -> str:
    for t in find_date_tokens(text):
        text = _mask(text, t.start, t.end)
    return text


def parse_closures(text: str, ref: date) -> Closures:
    c = Closures()
    quotes: list[str] = []
    for t in find_date_tokens(text):
        if re.match(r"^\s*(?:\([^)]*\))?\s*(?:휴관|휴무|임시\s*휴무|closed)", text[t.end : t.end + 12], re.I):
            r = resolve_date(t, ref)
            if r:
                c.dates.append(r.value)
                quotes.append(text[t.start : t.end + 4].strip())
    text = mask_dates(text)
    if m := _OPEN_DAILY.search(text):
        c.open_daily = True
        quotes.append(m.group(0))
    for rx in (_CLOSED_A, _CLOSED_B):
        for m in rx.finditer(text):
            days = [WEEKDAY_KO[ch] for ch in re.findall(r"[월화수목금토일]", m["days"].replace("요일", ""))]
            c.weekdays.extend(days)
            quotes.append(m.group(0).strip())
    for m in _CLOSED_EN.finditer(text):
        for name in re.findall(r"mon|tue|wed|thu|fri|sat|sun", m["days"].lower()):
            c.weekdays.append(WEEKDAY_EN[name])
        quotes.append(m.group(0).strip())
    if _HOLIDAY_SHIFT.search(text):
        c.holiday_policy = "shift_weekday_closure"
    elif m := _HOLIDAY_CLOSED.search(text):
        c.holiday_policy = "closed_on_holidays"
        quotes.append(m.group(0))
    c.weekdays = sorted(set(c.weekdays))
    if c.open_daily and not c.weekdays:
        c.weekdays = []
    c.quote = " · ".join(dict.fromkeys(q.strip() for q in quotes)) or None
    return c


_PLATFORMS = {
    "인터파크": "Interpark", "interpark": "Interpark", "nol": "NOL", "놀티켓": "NOL",
    "멜론티켓": "Melon Ticket", "멜론 티켓": "Melon Ticket", "melon ticket": "Melon Ticket",
    "예스24": "YES24", "yes24": "YES24", "티켓링크": "Ticketlink", "ticketlink": "Ticketlink",
    "캐치테이블": "CatchTable", "catchtable": "CatchTable", "테이블링": "Tabling", "tabling": "Tabling",
    "네이버 예약": "Naver Booking", "네이버예약": "Naver Booking", "포스타입": "Postype",
    "dice": "DICE", "resident advisor": "Resident Advisor",
}  # fmt: skip

_REQUIRED = re.compile(
    r"사전\s*예약\s*(?:필수|제)|예약\s*필수|100\s*%\s*예약제|예약제(?:로)?\s*운영|reservations?\s*(?:required|only)|by\s*reservation|"
    r"DM\s*(?:으로|로)?\s*예약|예약은\s*DM|DM\s*to\s*(?:book|reserve)",
    re.I,
)
_RECOMMENDED = re.compile(r"사전\s*예약|예약\s*권장|reservations?\s*recommended", re.I)
_WALK_IN_QUEUE = re.compile(r"현장\s*(?:대기|웨이팅|접수)|웨이팅|waitlist|wait-?list", re.I)
_WALK_IN = re.compile(r"워크\s*인|walk[- ]?ins?\s*(?:welcome|only|available)?", re.I)
_FIRST_COME = re.compile(r"선착순|first[- ]come", re.I)
_TICKETED = re.compile(r"예매|티켓|ticket|입장권|advance", re.I)


@dataclass
class Booking:
    mode: str = "none"
    platform: str | None = None
    opens_at: datetime | None = None
    quote: str | None = None


def parse_booking_open(text: str, ref: date) -> tuple[Booking | None, str]:
    for m in _BOOKING_OPEN.finditer(text):
        seg = m.group(0)
        toks = find_date_tokens(seg)
        if not toks:
            continue
        r = resolve_date(toks[0], ref)
        if r is None:
            continue
        t = TIME.search(seg, toks[0].end)
        mins = _minutes(t.groupdict(), "a") if t else None
        opens = datetime.combine(r.value, datetime.min.time()) + timedelta(minutes=mins or 0)
        b = Booking(mode="ticketed", opens_at=opens if mins is not None else None, quote=seg.strip())
        if mins is None:
            b.opens_at = datetime.combine(r.value, datetime.min.time())
        return b, _mask(text, m.start(), m.end())
    return None, text


def parse_booking(text: str) -> Booking:
    b = Booking()
    low = text.lower()
    for key, name in _PLATFORMS.items():
        if key in low:
            b.platform = name
            break
    quotes = []
    if m := _REQUIRED.search(text):
        b.mode, quotes = "reservation_required", [m.group(0)]
    elif m := _WALK_IN_QUEUE.search(text):
        b.mode, quotes = "walk_in_queue", [m.group(0)]
        if r := _RECOMMENDED.search(text):
            b.mode = "reservation_or_queue"
            quotes.append(r.group(0))
    elif m := _RECOMMENDED.search(text):
        b.mode, quotes = "reservation_recommended", [m.group(0)]
    elif m := _FIRST_COME.search(text):
        b.mode, quotes = "first_come", [m.group(0)]
    elif b.platform in (
        "Interpark",
        "NOL",
        "Melon Ticket",
        "YES24",
        "Ticketlink",
        "DICE",
        "Resident Advisor",
    ) or (m := _TICKETED.search(text)):
        b.mode = "ticketed"
        if m:
            quotes = [m.group(0)]
    elif m := _WALK_IN.search(text):
        b.mode, quotes = "walk_in", [m.group(0)]
    if b.platform in ("CatchTable", "Tabling") and b.mode in ("none", "reservation_recommended"):
        b.mode = "walk_in_queue"
    b.quote = " · ".join(quotes) or None
    return b


_FREE = re.compile(
    r"무료\s*(?:입장|관람|전시|공연|행사)?|입장료\s*없음|free\s*(?:entry|admission|of\s*charge)?", re.I
)
_PRICE_KEY = re.compile(
    r"(?:입장료|관람료|티켓|가격|요금|예매가|현매|현장\s*구매|price|admission|cover|entry|door)", re.I
)
_WON = re.compile(
    r"(?:₩|￦|KRW\s*)\s*(?P<a>\d{1,3}(?:,\d{3})+|\d{3,7})|(?P<b>\d{1,3}(?:,\d{3})+|\d{3,7})\s*원|(?P<c>\d{1,3}(?:\.\d)?)\s*만\s*원?",
    re.IGNORECASE,
)


_PRICE_PLAIN = re.compile(
    r"(?:입장료|관람료|참가비|티켓|가격|cover|entry|door|admission|tickets?)\s*[:：]?\s*(?P<n>\d{1,3}(?:,\d{3})+)(?![\d,]|\s*(?:명|석|seats?|people))",
    re.IGNORECASE,
)


@dataclass
class Price:
    amount_krw: int | None = None
    is_free: bool | None = None
    quote: str | None = None


def parse_price(text: str) -> Price:
    best: tuple[int, int, str] | None = None
    for m in _WON.finditer(text):
        if m["c"]:
            amount = int(float(m["c"]) * 10000)
        else:
            amount = int((m["a"] or m["b"]).replace(",", ""))
        if not (100 <= amount <= 2_000_000):
            continue
        window = text[max(0, m.start() - 20) : m.start()]
        score = 0 if _PRICE_KEY.search(window) else 1
        if best is None or score < best[0]:
            best = (
                score,
                amount,
                text[max(0, m.start() - (len(window) if score == 0 else 0)) : m.end()].strip(),
            )
    if best is None and (m := _PRICE_PLAIN.search(text)):
        amount = int(m["n"].replace(",", ""))
        if 1000 <= amount <= 2_000_000:
            best = (0, amount, m.group(0).strip())
    if best:
        return Price(best[1], False, best[2])
    if m := _FREE.search(text):
        return Price(0, True, m.group(0).strip())
    return Price()


_HANDLE = re.compile(r"(?<![\w.@])@(?P<h>[A-Za-z0-9](?:[A-Za-z0-9._]{0,28}[A-Za-z0-9_])?)(?![\w@])")
_URL = re.compile(r"https?://[^\s<>\"'）)]+", re.I)
_HASHTAG = re.compile(r"#([^\s#]{1,40})")


def parse_handles(text: str) -> list[str]:
    return list(dict.fromkeys(m["h"].lower() for m in _HANDLE.finditer(text)))


def parse_urls(text: str) -> list[str]:
    return list(dict.fromkeys(u.rstrip(".,!?") for u in _URL.findall(text)))


AREAS = (
    "성수", "한남", "이태원", "을지로", "연남", "망원", "합정", "홍대", "서교", "상수", "연희", "서촌", "북촌",
    "삼청", "익선", "종로", "문래", "해방촌", "후암", "도산", "압구정", "청담", "신사", "가로수길", "용산",
    "한강진", "여의도", "잠실", "송리단길", "성북", "혜화", "대학로", "명동", "광화문", "신당", "약수", "상암",
    "이촌", "경리단길", "망리단길", "회현", "남산", "왕십리", "건대", "뚝섬", "서울숲", "신촌", "부암",
)  # fmt: skip

_ADDRESS = re.compile(
    r"(?:서울(?:특별시|시)?\s*)?(?P<gu>[가-힣]{1,4}구)\s+(?P<road>[가-힣0-9]+(?:로|길))\s*(?P<num>\d+(?:-\d+)?)"
    r"(?:\s*(?P<rest>(?:\d+층|B\d|지하\s*\d층|[0-9가-힣]+(?:호|층|동))(?:\s*\d+호)?))?"
)
_LOT_ADDRESS = re.compile(r"(?:서울(?:특별시|시)?\s*)?[가-힣]{1,4}구\s+[가-힣0-9]+동\d?가?\s*\d+(?:-\d+)?")
_VENUE_LINE = re.compile(
    r"^\s*(?:📍|📌|🏠|장소|위치|주소|venue|location|place|where|address|at)\s*[:：|\-]?\s*(?P<v>[^\n]{2,80})$",
    re.IGNORECASE | re.MULTILINE,
)


@dataclass
class VenueGuess:
    name: str | None = None
    address: str | None = None
    area: str | None = None
    quote: str | None = None
    confidence: float = 0.0


def parse_venue(text: str) -> VenueGuess:
    v = VenueGuess()
    if m := _ADDRESS.search(text) or _LOT_ADDRESS.search(text):
        v.address = re.sub(r"\s+", " ", m.group(0)).strip()
    for m in _VENUE_LINE.finditer(text):
        line = m["v"].strip()
        cleaned = line
        if v.address and v.address in cleaned:
            cleaned = cleaned.replace(v.address, "")
        cleaned = re.sub(r"\(?\s*(?:서울(?:특별시|시)?\s*)?[가-힣]{1,4}구\s+.*$", "", cleaned)
        cleaned = re.sub(r"[|,/·]\s*$", "", cleaned).strip()
        if paren := re.search(r"\s*[(（]([^)）]{1,20})[)）]\s*$", cleaned):
            # "롤링홀 (홍대)": the bracket is a neighbourhood note, not part of the name.
            cleaned = cleaned[: paren.start()]
        cleaned = cleaned.strip(" ()[]-|,")
        if cleaned and not _ADDRESS.fullmatch(cleaned) and not TIME.search(cleaned) and len(cleaned) >= 2:
            v.name = cleaned[:80]
            v.quote = line
            v.confidence = 0.6
            break
        if v.address is None:
            v.address = line
    hay = " ".join(filter(None, [v.address, v.name, text]))
    for area in AREAS:
        if area in hay:
            v.area = area
            break
    return v


# ---------------------------------------------------------------------------------------------
# Kind and title
# ---------------------------------------------------------------------------------------------

KIND_KEYWORDS: dict[str, tuple[str, ...]] = {
    "listening_session": ("음감회", "리스닝 세션", "listening session", "listening party", "감상회"),
    "fan_event": ("생일카페", "생카", "컵홀더", "birthday cafe", "생일 카페", "생일 이벤트"),
    "popup": ("팝업", "pop-up", "popup", "pop up"),
    "exhibition": ("전시", "exhibition", "개인전", "단체전", "기획전", "展"),
    "dj_set": ("dj", "디제이", "디제잉", "파티", "party", "b2b", "all vinyl", "올 바이닐", "vinyl set"),
    "gig": (
        "공연",
        "콘서트",
        "concert",
        "라이브",
        "live",
        "단독",
        "gig",
        "쇼케이스",
        "showcase",
        "투어",
        "라인업",
        "lineup",
        "line-up",
        "잼세션",
        "jam session",
        "트리오",
        "콰르텟",
        "퀸텟",
        "trio",
        "quartet",
        "quintet",
    ),
    "festival": ("페스티벌", "festival", "축제"),
    "market": ("플리마켓", "마켓", "market", "flea"),
    "seasonal": ("벚꽃", "단풍", "은행나무", "일루미네이션", "illumination", "빛축제", "트리 점등"),
}
PLACE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "lp_bar": ("lp바", "lp 바", "엘피바", "lp bar", "바이닐 바", "vinyl bar", "음악감상", "레코드 바",
               "record bar", "리스닝바", "listening bar", "신청곡"),
    "jazz_bar": ("재즈바", "재즈 바", "jazz bar", "jazz club", "재즈클럽", "재즈 클럽"),
    "record_store": ("레코드샵", "레코드 샵", "레코드숍", "record store", "record shop", "음반가게", "음반 가게", "중고음반"),
    "gallery": ("갤러리", "gallery"),
    "museum": ("미술관", "박물관", "museum"),
    "bookstore": ("서점", "책방", "bookstore", "book shop"),
    "cafe": ("카페", "cafe", "café", "coffee", "커피", "베이커리", "bakery"),
    "restaurant": ("식당", "레스토랑", "restaurant", "맛집", "다이닝", "dining"),
    "bar": ("칵테일", "위스키", "와인바", "wine bar", "cocktail", "pub", "펍", "하이볼"),
    "photo_spot": ("포토스팟", "포토존", "사진 맛집", "photo spot", "뷰맛집", "야경", "전망"),
}  # fmt: skip


def _score(text_low: str, words: tuple[str, ...]) -> int:
    return sum(text_low.count(w) for w in words)


def guess_kind(text: str) -> tuple[str | None, str | None]:
    low = text.lower()
    k_scores = {k: _score(low, ws) for k, ws in KIND_KEYWORDS.items()}
    p_scores = {k: _score(low, ws) for k, ws in PLACE_KEYWORDS.items()}
    kind = max(k_scores, key=k_scores.__getitem__)
    cat = max(p_scores, key=p_scores.__getitem__)
    return (kind if k_scores[kind] else None), (cat if p_scores[cat] else None)


_EMOJI = re.compile("[\U0001f000-\U0001faff\U00002600-\U000027bf\U0001f900-\U0001f9ff⭐⬆⤴⤵〰️]+")
_LEADING_LABEL = re.compile(r"^\s*[\[【<《「『(][^\]】>》」』)]{1,12}[\]】>》」』)]\s*")
_LABEL_LINE = re.compile(
    r"^\s*(?:📍|📌|🗓|📅|⏰|🕐|🎟|장소|위치|주소|일시|기간|시간|운영|입장|예약|예매|티켓|문의|가격)"
)


def label_kind(text: str) -> str | None:
    """A post that leads with a tag like [전시] or <공연> is announcing that kind of happening,
    whatever place words appear further down."""
    first = next((ln for ln in text.split("\n") if ln.strip()), "")
    m = _LEADING_LABEL.match(_EMOJI.sub("", first))
    if not m:
        return None
    low = m.group(0).lower()
    return next((k for k, ws in KIND_KEYWORDS.items() if _score(low, ws)), None)


def _strip_title(line: str) -> str:
    stripped = _HASHTAG.sub("", _HANDLE.sub("", line))
    stripped = _EMOJI.sub("", stripped)
    stripped = _LEADING_LABEL.sub("", stripped).strip(" []【】<>《》「」『』-–—~|·:")
    return re.sub(r"\s{2,}", " ", stripped)


def guess_title(text: str, display: str | None = None) -> str | None:
    """First line that reads like a name. `display` is the same text before dash folding, so the
    title keeps the poster's own punctuation (빛의 그물 — 김하늘 개인전)."""
    lines = text.split("\n")
    shown = display.split("\n") if display is not None else lines
    if len(shown) != len(lines):
        shown = lines
    for raw, seen in zip(lines, shown, strict=True):
        line = raw.strip()
        if not line or _LABEL_LINE.match(line) or _URL.search(line):
            continue
        stripped = _strip_title(line)
        if len(stripped) < 2 or find_date_tokens(stripped) or TIME_RANGE.search(stripped):
            continue
        return _strip_title(seen.strip())[:80] or stripped[:80]
    return None


_NAME_SPLIT = re.compile(r"\s+[—–\-~|·:]\s+|\s*\|\s*")


def name_from_title(title: str | None) -> str | None:
    """'서촌 카페 온도 — 창가 자리 사진 맛집' → '서촌 카페 온도'."""
    if not title:
        return None
    head = _NAME_SPLIT.split(title, maxsplit=1)[0].strip()
    return head[:80] if 2 <= len(head) <= 40 else None


# ---------------------------------------------------------------------------------------------
# Everything together
# ---------------------------------------------------------------------------------------------


@dataclass
class Session:
    day: date
    start: int
    end: int | None
    quote: str


def parse_sessions(text: str, ref: date) -> list[Session]:
    out: list[Session] = []
    for t in find_date_tokens(text):
        tail = text[t.end : t.end + 28]
        if "\n" in tail:
            tail = tail.split("\n", 1)[0]
        r = resolve_date(t, ref)
        if r is None:
            continue
        if tr := TIME_RANGE.search(tail):
            a, b = _minutes(tr.groupdict(), "a"), _minutes(tr.groupdict(), "b")
            if a is not None and b is not None:
                out.append(
                    Session(r.value, a, b if b > a else b + 1440, text[t.start : t.end + tr.end()].strip())
                )
                continue
        if tm := TIME.search(tail):
            a = _minutes(tm.groupdict(), "a")
            if a is None:
                continue
            out.append(Session(r.value, a, None, text[t.start : t.end + tm.end()].strip()))
            pos = tm.end()
            while more := _MORE_TIME.match(tail, pos):
                g = more.groupdict()
                b = _minutes(g, "a")
                if b is None:
                    break
                if a >= 720 and b < 720 and not (g.get("aap") or g.get("aap2")):
                    b += 720  # "오후 3시, 4시": the second time is in the afternoon too
                out.append(Session(r.value, b, None, text[t.start : t.end + more.end()].strip()))
                pos = more.end()
    return out


_MORE_TIME = re.compile(r"\s*(?:,|/|및|&)\s*" + _TIME.format(p="a") + r"(?!\d)", re.IGNORECASE)


def read_text(text: str, ref: date) -> dict[str, Any]:
    """Read everything we can from text. Returns the canonical extraction dict (see pipeline)."""
    src = normalize(text)
    shown = tidy(text)
    work = src
    booking_open, work = parse_booking_open(work, ref)
    times, _ = parse_hours(mask_dates(work))
    kind_guess, category_guess = guess_kind(src)
    tagged = label_kind(src)
    kind_guess = tagged or kind_guess

    sessions: list[Session] = []
    if kind_guess in ("gig", "dj_set", "listening_session"):
        sessions = parse_sessions(work, ref)
        if sessions:
            # Session times are not opening hours.
            times.hours = [
                h for h in times.hours if not any(h.quote and h.quote in s.quote for s in sessions)
            ]

    dates = parse_date_range(work, ref)
    if sessions and (dates is None or dates.start == dates.end):
        days = sorted(s.day for s in sessions)
        dates = DateRange(days[0], days[-1], sessions[0].quote, 0.85)

    closures = parse_closures(src, ref)
    booking = parse_booking(src)
    if booking_open:
        booking.mode = booking.mode if booking.mode != "none" else "ticketed"
        booking.opens_at = booking_open.opens_at
        booking.quote = " · ".join(filter(None, [booking_open.quote, booking.quote]))
    price = parse_price(work)
    venue = parse_venue(src)
    hours = finalize_hours(times)

    is_happening = (
        dates is not None
        or bool(sessions)
        or tagged is not None
        or (kind_guess is not None and category_guess is None)
    )
    kind = "happening" if is_happening else "place"
    if is_happening and kind_guess is None:
        kind_guess = "other"

    title = guess_title(src, shown)
    if kind == "place" and venue.name is None and (name := name_from_title(title)):
        # A post about a place usually leads with its name.
        venue.name, venue.quote, venue.confidence = name, title, 0.4

    return {
        "kind": kind,
        "happening_type": kind_guess if is_happening else None,
        "place_category": category_guess,
        "title": {"value": title, "quote": None, "confidence": 0.5},
        "venue": {
            "name": venue.name,
            "address": venue.address,
            "area": venue.area,
            "quote": venue.quote,
            "confidence": venue.confidence,
        },
        "ig_handles": parse_handles(src),
        "dates": None
        if dates is None
        else {
            "start": dates.start.isoformat() if dates.start else None,
            "end": dates.end.isoformat() if dates.end else None,
            "quote": dates.quote,
            "confidence": round(dates.confidence, 2),
            "year_inferred": dates.year_inferred,
            "weekday_checked": dates.weekday_checked,
            "conflict": dates.conflict,
        },
        "hours": [
            {
                "weekdays": h.weekdays,
                "open": h.open,
                "close": h.close,
                "last_entry": h.last_entry,
                "break_start": h.break_start,
                "break_end": h.break_end,
                "quote": h.quote,
            }
            for h in hours
        ],
        "hours_quote": " · ".join(dict.fromkeys([h.quote for h in hours] + times.quotes)) or None,
        "hours_confidence": 0.85 if hours else 0.0,
        "closed": {
            "weekdays": closures.weekdays,
            "dates": [d.isoformat() for d in closures.dates],
            "holiday_policy": closures.holiday_policy,
            "open_daily": closures.open_daily,
            "quote": closures.quote,
        },
        "sessions": [
            {"date": s.day.isoformat(), "start": s.start, "end": s.end, "quote": s.quote} for s in sessions
        ],
        "booking": {
            "mode": booking.mode,
            "platform": booking.platform,
            "opens_at": booking.opens_at.isoformat(timespec="minutes") if booking.opens_at else None,
            "quote": booking.quote,
        },
        "price": {"amount_krw": price.amount_krw, "is_free": price.is_free, "quote": price.quote},
        "urls": parse_urls(src),
        "tags": [t for t in dict.fromkeys(_HASHTAG.findall(src))][:12],
        "lineup": [],
    }
