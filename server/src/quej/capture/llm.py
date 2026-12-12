"""Read screenshots and posters with Claude (vision + structured outputs). SPEC §6.1, §9.4.

The model is asked only for what is written, with verbatim quotes. Deterministic code then
re-reads those quotes and decides (see normalize.py).
"""

from __future__ import annotations

import base64
import json
import logging
from dataclasses import dataclass
from datetime import date
from typing import Any

import anthropic

from ..config import Settings
from ..windows.defaults import HAPPENING_KINDS, PLACE_CATEGORIES

log = logging.getLogger(__name__)

_WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
BOOKING_MODES = (
    "none",
    "walk_in",
    "walk_in_queue",
    "first_come",
    "reservation_recommended",
    "reservation_required",
    "reservation_or_queue",
    "ticketed",
)

SYSTEM_PROMPT = """\
You read things a person in Seoul saved because they might want to go: event posters, \
Instagram or X post screenshots, captions, venue pages, flyers. Your job is to copy out the \
facts that are actually written, so a scheduler can work out when the place or event is open.

Rules:
- Only report what the images or text say. Never guess opening hours, dates, prices or \
addresses from general knowledge. If something is not written, use null (or an empty list).
- For every field you fill from the material, put the exact original wording (Korean or \
English, as written) in the matching *_quote field. Quotes are checked against your values.
- Dates: write ISO dates (YYYY-MM-DD). When the year is not written, choose the year that \
makes any written weekday match; otherwise the next occurrence on or after a month before \
today. Keep run dates (기간/일시) separate from ticket-opening dates (티켓 오픈/예매). \
A one-day event has end_date equal to start_date; leave end_date null only when the material \
gives a start and no end (e.g. "12.20 OPEN"). "~12.27" or "12.27까지" is an end_date with no start_date.
- Times: 24-hour HH:MM as written. A closing time after midnight stays as written (e.g. 02:00).
- weekdays and closed_weekdays use 0=Monday … 6=Sunday. Hours that apply every day list all 7.
- kind is "happening" for anything with dates (exhibition, pop-up, gig, DJ set, listening \
session, festival, market, fan event such as a birthday café, seasonal sight), "place" for a \
permanent venue (LP bar, jazz bar, record store, café, gallery itself), "unknown" if unclear.
- sessions are for timed performances (a set at 21:00 on a date), not for opening hours.
- area is the Seoul neighbourhood if written or obvious from the address (e.g. 성수, 을지로).
- tags: up to 8 short lowercase words about genre, medium or vibe (e.g. jazz, vinyl, city pop, \
print, photography). lineup: performer, DJ or artist names as written.
"""


def _nullable(schema: dict[str, Any]) -> dict[str, Any]:
    return {"anyOf": [schema, {"type": "null"}]}


def _obj(props: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


_STR = {"type": "string"}
_NSTR = _nullable(_STR)
_NDATE = _nullable({"type": "string", "format": "date"})
_INTS = {"type": "array", "items": {"type": "integer"}}

SCHEMA: dict[str, Any] = _obj(
    {
        "kind": {"type": "string", "enum": ["happening", "place", "unknown"]},
        "happening_type": _nullable({"type": "string", "enum": list(HAPPENING_KINDS)}),
        "place_category": _nullable({"type": "string", "enum": list(PLACE_CATEGORIES)}),
        "title": _NSTR,
        "title_quote": _NSTR,
        "venue_name": _NSTR,
        "venue_quote": _NSTR,
        "address": _NSTR,
        "area": _NSTR,
        "ig_handles": {"type": "array", "items": _STR},
        "start_date": _NDATE,
        "end_date": _NDATE,
        "dates_quote": _NSTR,
        "hours": {
            "type": "array",
            "items": _obj({"weekdays": _INTS, "open": _STR, "close": _STR, "last_entry": _NSTR}),
        },
        "hours_quote": _NSTR,
        "break_start": _NSTR,
        "break_end": _NSTR,
        "closed_weekdays": _INTS,
        "closed_on_public_holidays": _nullable({"type": "boolean"}),
        "closed_quote": _NSTR,
        "sessions": {
            "type": "array",
            "items": _obj(
                {"date": {"type": "string", "format": "date"}, "start": _STR, "end": _NSTR, "quote": _STR}
            ),
        },
        "booking_mode": {"type": "string", "enum": list(BOOKING_MODES)},
        "booking_platform": _NSTR,
        "tickets_open_at": _NSTR,
        "booking_quote": _NSTR,
        "price_krw": _nullable({"type": "integer"}),
        "is_free": _nullable({"type": "boolean"}),
        "price_quote": _NSTR,
        "lineup": {"type": "array", "items": _STR},
        "tags": {"type": "array", "items": _STR},
    }
)


class ExtractionError(Exception):
    pass


@dataclass
class ImageInput:
    label: str  # e.g. "image_1"
    data: bytes
    media_type: str = "image/jpeg"


def _client(settings: Settings) -> anthropic.Anthropic:
    key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
    return anthropic.Anthropic(api_key=key, timeout=90.0, max_retries=2)


def build_user_content(images: list[ImageInput], text: str | None, today: date) -> list[dict[str, Any]]:
    content: list[dict[str, Any]] = []
    for img in images:
        content.append({"type": "text", "text": f"[{img.label}]"})
        content.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": img.media_type,
                    "data": base64.standard_b64encode(img.data).decode("ascii"),
                },
            }
        )
    tail = f"Today in Seoul is {today.isoformat()} ({_WEEKDAY_NAMES[today.weekday()]})."
    if text and text.strip():
        tail += (
            "\n\nText shared with the screenshots (caption, link preview, or notes):\n" + text.strip()[:6000]
        )
    content.append({"type": "text", "text": tail})
    return content


def extract_with_claude(
    settings: Settings, images: list[ImageInput], text: str | None, today: date, client: Any = None
) -> dict[str, Any]:
    if not images and not (text and text.strip()):
        raise ExtractionError("Nothing to read.")
    client = client or _client(settings)
    try:
        response = client.beta.messages.create(
            model=settings.anthropic_model,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            output_config={
                "effort": settings.anthropic_effort,
                "format": {"type": "json_schema", "schema": SCHEMA},
            },
            messages=[{"role": "user", "content": build_user_content(images, text, today)}],
        )
    except anthropic.RateLimitError as e:
        raise ExtractionError("The AI reader is busy. Try again in a minute.") from e
    except anthropic.APIStatusError as e:
        log.warning("Claude API error %s (request %s)", e.status_code, getattr(e, "request_id", None))
        raise ExtractionError("The AI reader returned an error.") from e
    except anthropic.APIConnectionError as e:
        raise ExtractionError("Couldn't reach the AI reader.") from e

    if response.stop_reason == "refusal":
        raise ExtractionError("The AI reader declined to read this.")
    if response.stop_reason == "max_tokens":
        raise ExtractionError("The AI reader ran out of room.")
    text_block = next((b for b in response.content if getattr(b, "type", None) == "text"), None)
    if text_block is None:
        raise ExtractionError("The AI reader returned nothing.")
    try:
        data = json.loads(text_block.text)
    except json.JSONDecodeError as e:
        raise ExtractionError("The AI reader returned malformed output.") from e
    if not isinstance(data, dict):
        raise ExtractionError("The AI reader returned malformed output.")
    usage = getattr(response, "usage", None)
    if usage is not None:
        log.info(
            "extraction usage: in=%s out=%s cache_read=%s",
            getattr(usage, "input_tokens", None),
            getattr(usage, "output_tokens", None),
            getattr(usage, "cache_read_input_tokens", None),
        )
    return data
