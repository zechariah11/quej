"""Kakao Local keyword search (https://developers.kakao.com/docs/latest/ko/local/dev-guide)."""

from __future__ import annotations

import logging

import httpx

from ..config import Settings
from .match import Candidate

log = logging.getLogger(__name__)
ENDPOINT = "https://dapi.kakao.com/v2/local/search/keyword.json"

# Kakao category names → our place categories (first match wins).
_CATEGORY_MAP = (
    ("LP", "lp_bar"),
    ("음악감상", "lp_bar"),
    ("재즈", "jazz_bar"),
    ("음반", "record_store"),
    ("레코드", "record_store"),
    ("미술관", "museum"),
    ("박물관", "museum"),
    ("갤러리", "gallery"),
    ("화랑", "gallery"),
    ("서점", "bookstore"),
    ("카페", "cafe"),
    ("술집", "bar"),
    ("공연장", "venue"),
    ("음식점", "restaurant"),
)


def map_category(kakao_category: str | None) -> str | None:
    if not kakao_category:
        return None
    for needle, cat in _CATEGORY_MAP:
        if needle in kakao_category:
            return cat
    return None


def search(settings: Settings, query: str, size: int = 5) -> list[Candidate]:
    if not settings.kakao_enabled or not query.strip():
        return []
    key = settings.kakao_rest_api_key.get_secret_value()  # type: ignore[union-attr]
    try:
        resp = httpx.get(
            ENDPOINT,
            params={"query": query.strip()[:100], "size": size},
            headers={"Authorization": f"KakaoAK {key}"},
            timeout=5.0,
        )
        resp.raise_for_status()
        docs = resp.json().get("documents", [])
    except (httpx.HTTPError, ValueError) as e:
        log.warning("Kakao search failed: %s", type(e).__name__)
        return []
    out = []
    for d in docs:
        try:
            lat, lng = float(d.get("y")), float(d.get("x"))
        except (TypeError, ValueError):
            lat = lng = None
        out.append(
            Candidate(
                source="kakao",
                source_id=str(d.get("id", "")),
                name=d.get("place_name", ""),
                address=d.get("address_name") or None,
                road_address=d.get("road_address_name") or None,
                category=d.get("category_name") or None,
                lat=lat,
                lng=lng,
                place_url=d.get("place_url") or None,
                phone=d.get("phone") or None,
            )
        )
    return out
