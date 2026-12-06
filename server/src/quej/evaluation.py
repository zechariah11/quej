"""Measure how well capture extraction reads posts (SPEC §9.5).

Run it before changing the prompt, the model, the effort level or the parser:

    quej eval eval/cases            # parser only: free, offline, deterministic
    quej eval eval/cases --ai       # parser + Claude, exactly as captures are read

A case file holds one case or a list of them:

    {
      "id": "ddp-winter-exhibit",
      "captured_on": "2026-12-06",          # the day you saved it; relative dates use it
      "text": "caption / link preview / anything you'd paste",
      "images": ["poster.jpg"],              # optional, next to the case file; read with --ai
      "expect": {                            # label only what the post itself says
        "kind": "happening",                 # or "place"
        "start": "2026-12-10", "end": "2027-02-28",   # null when the post gives none
        "hours": [{"days": "tue-sun", "open": "11:00", "close": "19:00"}],
        "closed": "mon",
        "venue": ["DDP", "동대문디자인플라자"],   # any of these names counts
        "price_krw": 15000, "is_free": false,
        "booking": "reservation_required",
        "sessions": [{"date": "2026-12-20", "start": "19:00"}]
      }
    }

Fields you leave out of "expect" are not scored, so partial labels are fine.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from .capture import images as image_store
from .capture import llm
from .capture.pipeline import extract
from .config import Settings

DAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
FIELDS = ["kind", "dates", "start", "end", "hours", "closed", "venue", "price", "booking", "sessions"]


class CaseError(ValueError):
    pass


# ---------------------------------------------------------------------------------------------
# Labels → comparable values
# ---------------------------------------------------------------------------------------------


def parse_days(spec: Any) -> list[int]:
    """ "tue-sun", "mon,wed", ["sat", "sun"] or [5, 6] → sorted weekday numbers (Mon = 0)."""
    if spec is None:
        return []
    parts: list[Any] = spec if isinstance(spec, list) else re.split(r"\s*,\s*", str(spec).strip())
    out: set[int] = set()
    for part in parts:
        if isinstance(part, int):
            if not 0 <= part <= 6:
                raise CaseError(f"weekday out of range: {part}")
            out.add(part)
            continue
        token = str(part).strip().lower()
        if not token:
            continue
        if token in ("none", "no"):
            continue
        if token in ("daily", "every day", "all"):
            out.update(range(7))
            continue
        if "-" in token:
            a, b = (t.strip()[:3] for t in token.split("-", 1))
            if a not in DAY_NAMES or b not in DAY_NAMES:
                raise CaseError(f"unknown weekday range: {token}")
            i, j = DAY_NAMES.index(a), DAY_NAMES.index(b)
            out.update(range(i, j + 1) if i <= j else [*range(i, 7), *range(0, j + 1)])
            continue
        if token[:3] not in DAY_NAMES:
            raise CaseError(f"unknown weekday: {token}")
        out.add(DAY_NAMES.index(token[:3]))
    return sorted(out)


def parse_hhmm(value: Any) -> int:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(value).strip())
    if not m:
        raise CaseError(f"time must look like 19:30, got {value!r}")
    return int(m.group(1)) * 60 + int(m.group(2))


def _hours_key(rows: Iterable[tuple[list[int], int, int]]) -> list[tuple[tuple[int, ...], int, int]]:
    """Comparable form of opening hours: closing past midnight counts from the same day."""
    out = []
    for days, o, c in rows:
        if c <= o:
            c += 1440
        out.append((tuple(sorted(days)), o, c))
    return sorted(out)


def _by_day(rows: list[tuple[tuple[int, ...], int, int]]) -> dict[int, list[tuple[int, int]]]:
    """Hours per weekday, so "Mon–Fri + Sat–Sun same hours" equals "every day"."""
    out: dict[int, list[tuple[int, int]]] = {}
    for days, o, c in rows:
        for d in days:
            out.setdefault(d, []).append((o, c))
    return {d: sorted(v) for d, v in out.items()}


def _effective(
    rows: list[tuple[tuple[int, ...], int, int]], closed: set[int]
) -> dict[int, list[tuple[int, int]]]:
    return {d: v for d, v in _by_day(rows).items() if d not in closed}


def _name_key(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    return re.sub(r"[\s\W_]+", "", s)


# ---------------------------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------------------------


@dataclass
class Miss:
    case: str
    field: str
    expected: Any
    got: Any


@dataclass
class Report:
    mode: str
    cases: int = 0
    scored: dict[str, int] = field(default_factory=dict)
    correct: dict[str, int] = field(default_factory=dict)
    misses: list[Miss] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def add(self, case: str, name: str, ok: bool, expected: Any, got: Any) -> None:
        self.scored[name] = self.scored.get(name, 0) + 1
        if ok:
            self.correct[name] = self.correct.get(name, 0) + 1
        else:
            self.misses.append(Miss(case, name, expected, got))

    def accuracy(self, name: str) -> float | None:
        n = self.scored.get(name, 0)
        return None if n == 0 else self.correct.get(name, 0) / n

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "cases": self.cases,
            "fields": {
                f: {"correct": self.correct.get(f, 0), "scored": self.scored[f], "accuracy": self.accuracy(f)}
                for f in FIELDS
                if f in self.scored
            },
            "misses": [m.__dict__ for m in self.misses],
            "errors": self.errors,
        }


def score_case(case: dict[str, Any], ext: dict[str, Any], report: Report) -> None:
    cid = case["id"]
    exp = case["expect"]

    if "kind" in exp:
        report.add(cid, "kind", ext.get("kind") == exp["kind"], exp["kind"], ext.get("kind"))

    if "start" in exp or "end" in exp:
        got_dates = ext.get("dates") or {}
        got_start, got_end = got_dates.get("start"), got_dates.get("end")
        want_start, want_end = exp.get("start"), exp.get("end")
        if "start" in exp:
            report.add(cid, "start", got_start == want_start, want_start, got_start)
        if "end" in exp:
            report.add(cid, "end", got_end == want_end, want_end, got_end)
        # The headline number (SPEC: ≥ 97 %): every labelled date in the case is right.
        ok = ("start" not in exp or got_start == want_start) and ("end" not in exp or got_end == want_end)
        report.add(cid, "dates", ok, [want_start, want_end], [got_start, got_end])

    if "hours" in exp:
        want = _hours_key(
            (parse_days(h.get("days", "daily")), parse_hhmm(h["open"]), parse_hhmm(h["close"]))
            for h in exp["hours"] or []
        )
        got = _hours_key((h["weekdays"], h["open"], h["close"]) for h in ext.get("hours") or [])
        # Compare the week as it really is: "11-21, closed Tuesdays" equals "Wed–Mon 11-21".
        want_off = set(parse_days(exp.get("closed")))
        got_off = set((ext.get("closed") or {}).get("weekdays") or [])
        ok = _effective(want, want_off) == _effective(got, got_off)
        report.add(cid, "hours", ok, _show_hours(want), _show_hours(got))

    if "closed" in exp:
        want_closed = parse_days(exp["closed"])
        got_closed = sorted((ext.get("closed") or {}).get("weekdays") or [])
        report.add(cid, "closed", got_closed == want_closed, _show_days(want_closed), _show_days(got_closed))

    if "venue" in exp:
        names = exp["venue"] if isinstance(exp["venue"], list) else [exp["venue"]]
        got_name = (ext.get("venue") or {}).get("name")
        if not names or names == [None]:
            ok = got_name is None
        else:
            g = _name_key(got_name or "")
            ok = bool(g) and any((k := _name_key(n)) and (k in g or g in k) for n in names if n)
        report.add(cid, "venue", ok, names, got_name)

    if "price_krw" in exp or "is_free" in exp:
        price = ext.get("price") or {}
        want_p = (exp.get("price_krw"), exp.get("is_free"))
        got_p = (price.get("amount_krw"), price.get("is_free"))
        ok = ("price_krw" not in exp or got_p[0] == want_p[0]) and (
            "is_free" not in exp or bool(got_p[1]) == bool(want_p[1])
        )
        report.add(cid, "price", ok, want_p, got_p)

    if "booking" in exp:
        got_mode = (ext.get("booking") or {}).get("mode")
        report.add(cid, "booking", got_mode == exp["booking"], exp["booking"], got_mode)

    if "sessions" in exp:
        want_s = sorted((s["date"], parse_hhmm(s["start"])) for s in exp["sessions"] or [])
        got_s = sorted((s["date"], s["start"]) for s in ext.get("sessions") or [])
        report.add(cid, "sessions", want_s == got_s, _show_sessions(want_s), _show_sessions(got_s))


def _hm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def _show_days(days: Iterable[int]) -> str:
    return ",".join(DAY_NAMES[d] for d in days) or "-"


def _show_hours(rows: list[tuple[tuple[int, ...], int, int]]) -> list[str]:
    return [f"{_show_days(d)} {_hm(o)}-{_hm(c)}" for d, o, c in rows]


def _show_sessions(rows: list[tuple[str, int]]) -> list[str]:
    return [f"{d} {_hm(t)}" for d, t in rows]


# ---------------------------------------------------------------------------------------------
# Loading and running
# ---------------------------------------------------------------------------------------------


def load_cases(paths: Iterable[Path]) -> list[tuple[dict[str, Any], Path]]:
    files: list[Path] = []
    for p in paths:
        if p.is_dir():
            files.extend(sorted(p.rglob("*.json")))
        elif p.exists():
            files.append(p)
        else:
            raise CaseError(f"{p} does not exist")
    out: list[tuple[dict[str, Any], Path]] = []
    seen: set[str] = set()
    for f in files:
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise CaseError(f"{f}: not valid JSON ({e})") from e
        for case in raw if isinstance(raw, list) else [raw]:
            if not isinstance(case, dict) or "id" not in case or "expect" not in case:
                raise CaseError(f"{f}: each case needs an id and an expect object")
            if case["id"] in seen:
                raise CaseError(f"{f}: duplicate case id {case['id']!r}")
            seen.add(case["id"])
            try:
                date.fromisoformat(case.get("captured_on", ""))
            except ValueError as e:
                raise CaseError(f"{f}: case {case['id']!r} needs captured_on as YYYY-MM-DD") from e
            out.append((case, f.parent))
    return out


def _images(case: dict[str, Any], base: Path) -> list[llm.ImageInput]:
    out = []
    for i, name in enumerate(case.get("images") or []):
        path = (base / name).resolve()
        if not path.is_relative_to(base.resolve()):
            raise CaseError(f"{case['id']}: image path must stay next to the case file")
        out.append(llm.ImageInput(f"image_{i + 1}", image_store.to_jpeg(path.read_bytes())))
    return out


def run(
    cases: list[tuple[dict[str, Any], Path]],
    settings: Settings,
    *,
    use_ai: bool,
    progress: Callable[[str], None] | None = None,
) -> Report:
    report = Report(mode="parser + Claude" if use_ai else "parser only")
    if not use_ai:
        settings = settings.model_copy(update={"anthropic_api_key": None})
    for case, base in cases:
        report.cases += 1
        has_images = bool(case.get("images"))
        if has_images and not use_ai:
            # Without the model nothing reads the image, so text-only scoring would mislead.
            report.errors.append(f"{case['id']}: skipped (has images; run with --ai)")
            report.cases -= 1
            continue
        if progress:
            progress(case["id"])
        try:
            imgs = _images(case, base) if use_ai else []
            ext = extract(case.get("text") or "", imgs, settings, date.fromisoformat(case["captured_on"]))
        except (CaseError, image_store.ImageRejected, OSError) as e:
            report.errors.append(f"{case['id']}: {e}")
            continue
        if use_ai and ext.get("ai_error"):
            report.errors.append(
                f"{case['id']}: AI reader failed ({ext['ai_error']}); scored the parser's read"
            )
        score_case(case, ext, report)
    return report


def print_report(report: Report, out: Any = sys.stdout) -> None:
    print(f"\nExtraction eval · {report.mode} · {report.cases} cases\n", file=out)
    print(f"  {'field':<10} {'correct':>8} {'accuracy':>9}", file=out)
    for f in FIELDS:
        if f not in report.scored:
            continue
        acc = report.accuracy(f) or 0.0
        mark = "  ◀ headline" if f == "dates" else ""
        print(f"  {f:<10} {report.correct.get(f, 0):>3}/{report.scored[f]:<4} {acc:>8.1%}{mark}", file=out)
    if report.misses:
        print("\nMisses", file=out)
        for m in report.misses:
            if m.field in ("start", "end"):
                continue  # already shown under "dates"
            print(f"  {m.case} · {m.field}: expected {m.expected!r}, got {m.got!r}", file=out)
    if report.errors:
        print("\nNotes", file=out)
        for e in report.errors:
            print(f"  {e}", file=out)
    print(file=out)
