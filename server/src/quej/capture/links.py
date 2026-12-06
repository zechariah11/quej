"""Recognise well-known links: map places, Instagram/X posts, ticketing pages."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

_KAKAO_PLACE = re.compile(r"^(?:m\.)?place\.map\.kakao\.com$")
_NAVER_PLACE_PATH = re.compile(r"/(?:entry/)?place/(\d{5,})")
_TICKET_HOSTS = {
    "tickets.interpark.com": "Interpark",
    "ticket.interpark.com": "Interpark",
    "nol.interpark.com": "NOL",
    "nolticket.com": "NOL",
    "ticket.melon.com": "Melon Ticket",
    "ticket.yes24.com": "YES24",
    "www.ticketlink.co.kr": "Ticketlink",
    "ticketlink.co.kr": "Ticketlink",
    "dice.fm": "DICE",
    "ra.co": "Resident Advisor",
    "app.catchtable.co.kr": "CatchTable",
    "tabling.co.kr": "Tabling",
}
_IG_RESERVED = {"p", "reel", "reels", "stories", "explore", "tv", "accounts", "direct"}


@dataclass
class LinkInfo:
    url: str
    kind: str = (
        "web"  # web | instagram_post | instagram_profile | x_post | kakao_place | naver_place | ticketing
    )
    kakao_id: str | None = None
    naver_id: str | None = None
    handle: str | None = None
    platform: str | None = None
    notes: list[str] = field(default_factory=list)


def classify(url: str) -> LinkInfo:
    info = LinkInfo(url=url)
    try:
        parts = urlsplit(url)
    except ValueError:
        return info
    host = (parts.hostname or "").lower()
    path = parts.path or "/"
    segs = [s for s in path.split("/") if s]

    if host.endswith("instagram.com"):
        if segs and segs[0] in ("p", "reel", "reels", "tv"):
            info.kind = "instagram_post"
        elif segs and segs[0] not in _IG_RESERVED:
            info.kind = "instagram_profile"
            info.handle = segs[0].lower()
        return info
    if host in ("x.com", "twitter.com", "www.x.com", "www.twitter.com", "mobile.twitter.com"):
        if segs:
            info.handle = segs[0].lower()
        info.kind = "x_post" if "status" in segs else "x_profile"
        return info
    if _KAKAO_PLACE.match(host) and segs and segs[0].isdigit():
        info.kind, info.kakao_id = "kakao_place", segs[0]
        return info
    if host == "map.kakao.com":
        item = parse_qs(parts.query).get("itemId", [None])[0]
        if item and item.isdigit():
            info.kind, info.kakao_id = "kakao_place", item
        return info
    if host.endswith("naver.com") and (m := _NAVER_PLACE_PATH.search(path)):
        info.kind, info.naver_id = "naver_place", m.group(1)
        return info
    if host in _TICKET_HOSTS:
        info.kind, info.platform = "ticketing", _TICKET_HOSTS[host]
        return info
    return info


def needs_redirect_resolution(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return host in ("naver.me", "kko.to", "kko.kakao.com", "bit.ly", "han.gl", "url.kr", "me2.do")
