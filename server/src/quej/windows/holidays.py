"""Korean public holidays (관공서 공휴일), including substitute holidays (대체공휴일).

Static table for now; Phase 2 replaces it with the KASI holiday API on data.go.kr (SPEC §13).
2026 reflects the 2026 amendment that made 노동절 (May 1) and 제헌절 (Jul 17) public holidays.
Entries marked "verify" were not confirmed against the official 월력요항 when this was written.
"""

from __future__ import annotations

from datetime import date

HOLIDAYS: dict[date, str] = {
    # 2026
    date(2026, 1, 1): "신정",
    date(2026, 2, 16): "설날 연휴",
    date(2026, 2, 17): "설날",
    date(2026, 2, 18): "설날 연휴",
    date(2026, 3, 1): "삼일절",
    date(2026, 3, 2): "대체공휴일(삼일절)",
    date(2026, 5, 1): "노동절",
    date(2026, 5, 5): "어린이날",
    date(2026, 5, 24): "부처님오신날",
    date(2026, 5, 25): "대체공휴일(부처님오신날)",
    date(2026, 6, 3): "전국동시지방선거",
    date(2026, 6, 6): "현충일",
    date(2026, 7, 17): "제헌절",
    date(2026, 8, 15): "광복절",
    date(2026, 8, 17): "대체공휴일(광복절)",
    date(2026, 9, 24): "추석 연휴",
    date(2026, 9, 25): "추석",
    date(2026, 9, 26): "추석 연휴",
    date(2026, 10, 3): "개천절",
    date(2026, 10, 5): "대체공휴일(개천절)",
    date(2026, 10, 9): "한글날",
    date(2026, 12, 25): "성탄절",
    # 2027
    date(2027, 1, 1): "신정",
    date(2027, 2, 6): "설날 연휴",
    date(2027, 2, 7): "설날",
    date(2027, 2, 8): "설날 연휴",
    date(2027, 2, 9): "대체공휴일(설날)",
    date(2027, 3, 1): "삼일절",
    date(2027, 5, 1): "노동절",
    date(2027, 5, 3): "대체공휴일(노동절)",
    date(2027, 5, 5): "어린이날",
    date(2027, 5, 13): "부처님오신날",  # verify
    date(2027, 6, 6): "현충일",
    date(2027, 7, 17): "제헌절",
    date(2027, 7, 19): "대체공휴일(제헌절)",
    date(2027, 8, 15): "광복절",
    date(2027, 8, 16): "대체공휴일(광복절)",
    date(2027, 9, 14): "추석 연휴",
    date(2027, 9, 15): "추석",
    date(2027, 9, 16): "추석 연휴",
    date(2027, 10, 3): "개천절",
    date(2027, 10, 4): "대체공휴일(개천절)",
    date(2027, 10, 9): "한글날",
    date(2027, 10, 11): "대체공휴일(한글날)",
    date(2027, 12, 25): "성탄절",
    date(2027, 12, 27): "대체공휴일(성탄절)",
}


def is_holiday(d: date) -> bool:
    return d in HOLIDAYS


def holiday_name(d: date) -> str | None:
    return HOLIDAYS.get(d)
