"""Match a captured venue to real map places (SPEC §8.6).

Names are compared at the jamo level: each Hangul syllable is split into its letters, so
spacing and small spelling differences still match (성수바이닐 ≈ 성수 바이닐).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

_HANGUL_BASE, _HANGUL_END = 0xAC00, 0xD7A3
_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"


def to_jamo(text: str) -> str:
    out = []
    for ch in text:
        code = ord(ch)
        if _HANGUL_BASE <= code <= _HANGUL_END:
            idx = code - _HANGUL_BASE
            out.append(_CHO[idx // 588])
            out.append(_JUNG[(idx % 588) // 28])
            if idx % 28:
                out.append(_JONG[idx % 28])
        else:
            out.append(ch)
    return "".join(out)


_NOISE = re.compile(r"[\s\-_·.,'\"()\[\]/&@!?]+")
_BRANCH = re.compile(r"(본점|지점|점)$")


def normalize_name(name: str) -> str:
    n = unicodedata.normalize("NFKC", name or "").lower()
    n = _NOISE.sub("", n)
    return n


def name_similarity(a: str, b: str) -> float:
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    # A captured name is often the map name minus a branch suffix, or vice versa.
    if na in nb or nb in na:
        shorter, longer = sorted((na, nb), key=len)
        if len(shorter) >= 2:
            return 0.85 + 0.1 * len(shorter) / len(longer)
    return SequenceMatcher(None, to_jamo(na), to_jamo(nb)).ratio()


def _addr_tokens(addr: str | None) -> set[str]:
    if not addr:
        return set()
    return {t for t in re.split(r"[\s,]+", unicodedata.normalize("NFKC", addr)) if len(t) >= 2}


def address_similarity(hint: str | None, *candidates: str | None) -> float:
    h = _addr_tokens(hint)
    if not h:
        return 0.0
    best = 0.0
    for c in candidates:
        ct = _addr_tokens(c)
        if ct:
            best = max(best, len(h & ct) / len(h))
    return best


@dataclass
class Candidate:
    source: str  # kakao
    source_id: str
    name: str
    address: str | None
    road_address: str | None
    category: str | None
    lat: float | None
    lng: float | None
    place_url: str | None = None
    phone: str | None = None
    score: float = 0.0

    def as_dict(self) -> dict[str, object]:
        return {
            "source": self.source,
            "source_id": self.source_id,
            "name": self.name,
            "address": self.road_address or self.address,
            "lot_address": self.address,
            "category": self.category,
            "lat": self.lat,
            "lng": self.lng,
            "place_url": self.place_url,
            "phone": self.phone,
            "score": round(self.score, 3),
        }


def score(
    c: Candidate, name: str | None, address: str | None, area: str | None, category: str | None
) -> float:
    ns = name_similarity(name or "", c.name)
    if address:
        s = 0.55 * ns + 0.30 * address_similarity(address, c.address, c.road_address)
    else:
        s = 0.85 * ns
    if category and c.category and category in c.category:
        s += 0.10
    if area and area in " ".join(filter(None, [c.address, c.road_address, c.name])):
        s += 0.05
    return min(s, 1.0)


@dataclass
class MatchResult:
    best: Candidate | None
    candidates: list[Candidate]
    confident: bool


def choose(candidates: list[Candidate], name: str | None, address: str | None, area: str | None,
           category: str | None) -> MatchResult:  # fmt: skip
    for c in candidates:
        c.score = score(c, name, address, area, category)
    ranked = sorted(candidates, key=lambda c: c.score, reverse=True)[:5]
    if not ranked:
        return MatchResult(None, [], False)
    top = ranked[0]
    second = ranked[1].score if len(ranked) > 1 else 0.0
    confident = (top.score >= 0.80 and top.score - second >= 0.15) or (
        len(ranked) == 1 and name_similarity(name or "", top.name) >= 0.85
    )
    return MatchResult(top if confident else None, ranked, confident)
