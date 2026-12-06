from __future__ import annotations

import json
from pathlib import Path

import pytest

from quej.config import Settings
from quej.evaluation import CaseError, Report, load_cases, parse_days, run, score_case

CASES = Path(__file__).resolve().parents[2] / "eval" / "cases"


def test_parse_days():
    assert parse_days("tue-sun") == [1, 2, 3, 4, 5, 6]
    assert parse_days("fri-mon") == [0, 4, 5, 6]
    assert parse_days("mon,wed") == [0, 2]
    assert parse_days(["sat", "sunday"]) == [5, 6]
    assert parse_days([5, 6]) == [5, 6]
    assert parse_days("daily") == list(range(7))
    assert parse_days("none") == [] and parse_days(None) == []
    with pytest.raises(CaseError):
        parse_days("someday")


def _ext(**kw):
    base = {"kind": "place", "dates": None, "hours": [], "closed": {"weekdays": []}, "venue": {"name": None}}
    base.update(kw)
    return base


def test_hours_compare_the_real_week():
    case = {
        "id": "c",
        "expect": {"hours": [{"days": "wed-mon", "open": "11:00", "close": "21:00"}], "closed": "tue"},
    }
    ext = _ext(hours=[{"weekdays": list(range(7)), "open": 660, "close": 1260}], closed={"weekdays": [1]})
    r = Report(mode="t")
    score_case(case, ext, r)
    assert r.accuracy("hours") == 1.0 and r.accuracy("closed") == 1.0


def test_hours_past_midnight_and_venue_aliases():
    case = {
        "id": "c",
        "expect": {
            "hours": [{"days": "daily", "open": "19:00", "close": "02:00"}],
            "venue": ["DDP", "동대문디자인플라자"],
        },
    }
    ext = _ext(
        hours=[{"weekdays": list(range(7)), "open": 1140, "close": 1560}],
        venue={"name": "DDP 디자인랩"},
    )
    r = Report(mode="t")
    score_case(case, ext, r)
    assert r.accuracy("hours") == 1.0 and r.accuracy("venue") == 1.0


def test_dates_need_both_ends():
    case = {"id": "c", "expect": {"start": "2026-12-10", "end": "2027-02-28"}}
    r = Report(mode="t")
    score_case(case, _ext(dates={"start": "2026-12-10", "end": "2026-02-28"}), r)
    assert r.accuracy("dates") == 0.0 and r.accuracy("start") == 1.0
    assert r.misses[-1].field == "dates"


def test_load_cases_validates(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps([{"id": "x", "captured_on": "2026-12-06", "expect": {}}]))
    (tmp_path / "b.json").write_text(json.dumps({"id": "x", "captured_on": "2026-12-06", "expect": {}}))
    with pytest.raises(CaseError, match="duplicate"):
        load_cases([tmp_path])
    (tmp_path / "b.json").write_text(json.dumps({"id": "y", "expect": {}}))
    with pytest.raises(CaseError, match="captured_on"):
        load_cases([tmp_path])


def test_image_cases_are_skipped_without_the_model(tmp_path):
    (tmp_path / "c.json").write_text(
        json.dumps({"id": "img", "captured_on": "2026-12-06", "images": ["p.jpg"], "expect": {"start": None}})
    )
    report = run(load_cases([tmp_path]), Settings(), use_ai=False)
    assert report.cases == 0 and "run with --ai" in report.errors[0]


def test_parser_reads_every_date_in_the_sample_cases():
    """The parser also re-checks the dates Claude reads, so it must not slip on these."""
    report = run(load_cases([CASES / "text.json"]), Settings(), use_ai=False)
    misses = [m for m in report.misses if m.field in ("dates", "hours", "closed", "sessions", "kind")]
    assert report.accuracy("dates") == 1.0, misses
    assert not misses, misses
