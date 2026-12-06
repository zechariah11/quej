from datetime import date

import pytest

from quej.capture import korean as k

REF = date(2026, 12, 8)  # a Tuesday


def rng(text, ref=REF):
    r = k.parse_date_range(k.normalize(text), ref)
    return (r.start, r.end) if r else None


# ---- dates ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        ("2026.12.5(토) – 12.27(일)", (date(2026, 12, 5), date(2026, 12, 27))),
        ("12.5(토) ~ 12.27(일)", (date(2026, 12, 5), date(2026, 12, 27))),
        ("12월 5일(토) ~ 27일(일)", (date(2026, 12, 5), date(2026, 12, 27))),
        ("2026년 12월 5일 - 2027년 1월 4일", (date(2026, 12, 5), date(2027, 1, 4))),
        ("12.28(월) ~ 1.4(월)", (date(2026, 12, 28), date(2027, 1, 4))),
        ("2026-11-28 ~ 2027-01-04", (date(2026, 11, 28), date(2027, 1, 4))),
        ("25.12.05 ~ 25.12.20", (date(2025, 12, 5), date(2025, 12, 20))),
        ("Dec 12 – 20", (date(2026, 12, 12), date(2026, 12, 20))),
        ("DEC 12, 2026 – JAN 10, 2027", (date(2026, 12, 12), date(2027, 1, 10))),
        ("기간: 2026. 12. 1 ~ 2026. 12. 31", (date(2026, 12, 1), date(2026, 12, 31))),
    ],
)
def test_date_ranges(text, expected):
    assert rng(text) == expected


def test_weekday_pins_year():
    # Feb 6 is a Saturday in 2027, not in 2026: the weekday decides.
    r = k.parse_date_range("2.6(토) ~ 2.9(화)", REF)
    assert (r.start, r.end) == (date(2027, 2, 6), date(2027, 2, 9))
    assert r.weekday_checked and r.year_inferred and r.confidence >= 0.9


def test_weekday_conflict_lowers_confidence():
    r = k.parse_date_range("2026.12.5(금) ~ 2026.12.27(일)", REF)  # Dec 5 2026 is a Saturday
    assert r.conflict and r.confidence < 0.7


def test_until_only():
    r = k.parse_date_range("~ 12.27(일)까지", REF)
    assert r.start is None and r.end == date(2026, 12, 27)
    r = k.parse_date_range("12월 31일까지 운영", REF)
    assert r.end == date(2026, 12, 31)


def test_single_date_is_one_day():
    assert rng("2026.12.18(금) 단 하루") == (date(2026, 12, 18), date(2026, 12, 18))


@pytest.mark.parametrize("text", ["가격 1.5만원", "3시간 소요", "010.1234.5678", "v1.30 업데이트"])
def test_not_dates(text):
    assert rng(text) is None


# ---- hours ---------------------------------------------------------------------------------


def hours(text):
    facts, _ = k.parse_hours(k.normalize(text))
    return [
        (h.weekdays, h.open, h.close, h.last_entry, h.break_start, h.break_end)
        for h in k.finalize_hours(facts)
    ]


def test_simple_hours_with_last_entry():
    assert hours("11:00 – 20:00 (입장 마감 19:30)") == [(list(range(7)), 660, 1200, 1170, None, None)]


def test_relative_last_entry():
    assert hours("10:00 ~ 18:00 (입장 마감 30분 전)") == [(list(range(7)), 600, 1080, 1050, None, None)]


def test_past_midnight_and_korean_clock():
    assert hours("오후 7시 ~ 새벽 2시") == [(list(range(7)), 1140, 1560, None, None, None)]
    assert hours("19:00-02:00") == [(list(range(7)), 1140, 1560, None, None, None)]


def test_weekday_weekend_split():
    assert hours("평일 12:00-21:00 / 주말 11:00-22:00") == [
        ([0, 1, 2, 3, 4], 720, 1260, None, None, None),
        ([5, 6], 660, 1320, None, None, None),
    ]


def test_day_range_spec():
    assert hours("화~일 12:00 - 20:00")[0][0] == [1, 2, 3, 4, 5, 6]


def test_break_time_and_last_order():
    assert hours("11:30-21:00 (브레이크타임 15:00-17:00, 라스트오더 20:30)") == [
        (list(range(7)), 690, 1260, 1230, 900, 1020)
    ]


def test_english_hours():
    assert hours("Open daily 12pm–8pm.") == [(list(range(7)), 720, 1200, None, None, None)]


def test_three_hours_is_not_a_time():
    assert hours("관람 소요 3시간") == []


# ---- closures, booking, price, handles, venue ------------------------------------------------


def test_closed_weekdays_and_holiday_shift():
    c = k.parse_closures(k.normalize("매주 월요일 휴관 (월요일이 공휴일인 경우 개관, 다음 날 휴관)"), REF)
    assert c.weekdays == [0] and c.holiday_policy == "shift_weekday_closure"


def test_closed_multiple_and_english():
    assert k.parse_closures("월,화 휴무", REF).weekdays == [0, 1]
    assert k.parse_closures("휴무일: 매주 일요일", REF).weekdays == [6]
    assert k.parse_closures("Closed on Mondays & Tuesdays", REF).weekdays == [0, 1]


def test_date_weekday_is_not_a_weekly_closure():
    c = k.parse_closures(k.normalize("12.5(토) ~ 12.27(일) 휴무 없이 운영"), REF)
    assert c.weekdays == []
    c = k.parse_closures(k.normalize("12.25(금) 휴관"), REF)
    assert c.weekdays == [] and c.dates == [date(2026, 12, 25)]


def test_open_daily():
    c = k.parse_closures("연중무휴", REF)
    assert c.open_daily and c.weekdays == []


@pytest.mark.parametrize(
    "text,mode",
    [
        ("100% 사전예약제로 운영됩니다", "reservation_required"),
        ("현장 대기 (캐치테이블)", "walk_in_queue"),
        ("사전예약 및 현장대기 가능", "reservation_or_queue"),
        ("선착순 입장", "first_come"),
        ("예매: 멜론티켓", "ticketed"),
        ("워크인 환영", "walk_in"),
        ("편하게 오세요", "none"),
    ],
)
def test_booking(text, mode):
    assert k.parse_booking(text).mode == mode


def test_booking_open_time():
    b, masked = k.parse_booking_open(k.normalize("티켓 오픈 12.11(금) 20:00 멜론티켓"), REF)
    assert b.opens_at.isoformat() == "2026-12-11T20:00:00"
    assert "12.11" not in masked


@pytest.mark.parametrize(
    "text,amount,free",
    [
        ("입장료 15,000원", 15000, False),
        ("₩35,000", 35000, False),
        ("관람료 1.5만원", 15000, False),
        ("무료 입장", 0, True),
        ("Free entry", 0, True),
    ],
)
def test_price(text, amount, free):
    p = k.parse_price(k.normalize(text))
    assert (p.amount_krw, p.is_free) == (amount, free)


def test_handles_not_emails():
    assert k.parse_handles("by @vinyl.house_seoul · 문의 hello@shop.kr") == ["vinyl.house_seoul"]


def test_venue_line_and_address():
    v = k.parse_venue("📍 오브젝트 성수 (서울 성동구 연무장길 12 2층)")
    assert v.name == "오브젝트 성수"
    assert v.address == "서울 성동구 연무장길 12 2층"
    assert v.area == "성수"


# ---- whole captions ----------------------------------------------------------------------------

POPUP = """LP 바이닐 팝업 스토어 🎶
2026.12.5(토) – 12.27(일)
11:00 – 20:00 (입장 마감 19:30)
📍 서울 성동구 연무장길 12 2층
무료 입장 · 현장 대기
#바이닐 #성수팝업 @vinyl.house_seoul"""


def test_popup_caption():
    r = k.read_text(POPUP, REF)
    assert r["kind"] == "happening" and r["happening_type"] == "popup"
    assert (r["dates"]["start"], r["dates"]["end"]) == ("2026-12-05", "2026-12-27")
    assert r["dates"]["confidence"] >= 0.9
    assert (
        r["hours"][0]["open"] == 660
        and r["hours"][0]["close"] == 1200
        and r["hours"][0]["last_entry"] == 1170
    )
    assert r["hours"][0]["weekdays"] == list(range(7))
    assert r["price"]["is_free"] is True
    assert r["booking"]["mode"] == "walk_in_queue"
    assert r["venue"]["address"].startswith("서울 성동구 연무장길 12")
    assert r["ig_handles"] == ["vinyl.house_seoul"]
    assert r["title"]["value"] == "LP 바이닐 팝업 스토어"


GIG = """재즈 트리오 단독 공연
2026.12.18(금) 21:00
예매: 멜론티켓
티켓 오픈 12.11(금) 20:00
₩35,000"""


def test_gig_caption_sessions_and_ticket_open():
    r = k.read_text(GIG, REF)
    assert r["happening_type"] == "gig"
    assert r["sessions"] == [
        {"date": "2026-12-18", "start": 1260, "end": None, "quote": "2026.12.18(금) 21:00"}
    ]
    assert r["dates"]["start"] == r["dates"]["end"] == "2026-12-18"
    assert r["booking"]["opens_at"] == "2026-12-11T20:00"
    assert r["booking"]["platform"] == "Melon Ticket"
    assert r["price"]["amount_krw"] == 35000
    assert r["hours"] == []


LP_BAR = """망원동 LP바 🎶 신청곡 가능
매일 19:00 - 02:00 (월요일 휴무)
📍 마포구 망원로 45 지하 1층"""


def test_lp_bar_is_a_place():
    r = k.read_text(LP_BAR, REF)
    assert r["kind"] == "place" and r["place_category"] == "lp_bar"
    assert r["hours"][0]["open"] == 1140 and r["hours"][0]["close"] == 1560
    assert r["closed"]["weekdays"] == [0]
    assert r["venue"]["area"] == "망원"


EXHIBITION = """[전시] 종이와 빛
2026. 11. 20 ~ 2026. 12. 20
화-일 10:00 ~ 19:00 (입장 마감 30분 전)
매주 월요일 휴관
관람료 5,000원
📍 서촌 갤러리 / 종로구 자하문로 7"""


def test_exhibition_caption():
    r = k.read_text(EXHIBITION, REF)
    assert r["happening_type"] == "exhibition"
    assert (r["dates"]["start"], r["dates"]["end"]) == ("2026-11-20", "2026-12-20")
    h = r["hours"][0]
    assert (h["weekdays"], h["open"], h["close"], h["last_entry"]) == ([1, 2, 3, 4, 5, 6], 600, 1140, 1110)
    assert r["closed"]["weekdays"] == [0]
    assert r["price"]["amount_krw"] == 5000
    assert r["title"]["value"] == "종이와 빛"
    assert r["venue"]["name"] == "서촌 갤러리"


# ---- titles and venues keep what people wrote -------------------------------------------------


def test_title_keeps_the_posters_dashes():
    ext = k.read_text("빛의 그물 — 김하늘 개인전\n2026.12.01 – 12.20", REF)
    assert ext["title"]["value"] == "빛의 그물 — 김하늘 개인전"


def test_venue_drops_a_neighbourhood_bracket():
    ext = k.read_text("공연 안내\n2026.12.11(금) 8PM\n📍 롤링홀 (홍대)", REF)
    assert ext["venue"]["name"] == "롤링홀"
    assert ext["venue"]["area"] == "홍대"


def test_place_post_is_named_after_its_title():
    ext = k.read_text("바이닐 하우스 연남 🎶\nLP 바 · 신청곡 받아요\n매일 19:00 - 02:00 / 월요일 휴무", REF)
    assert ext["kind"] == "place"
    assert ext["place_category"] == "lp_bar"
    assert ext["venue"]["name"] == "바이닐 하우스 연남"
    ext = k.read_text("서촌 카페 온도 — 창가 자리 사진 맛집 📸\n11:00~21:00 연중무휴", REF)
    assert ext["venue"]["name"] == "서촌 카페 온도"


def test_no_closing_day_is_not_sunday():
    out = k.read_text("10:30 - 19:00 (휴관일 없음)", date(2026, 12, 6))
    assert out["closed"]["weekdays"] == []
    assert out["closed"]["open_daily"] is True


def test_em_dash_after_words_is_not_until():
    out = k.read_text("Live at Strange Fruit — Jan 9 (Sat) 9PM", date(2026, 12, 6))
    assert out["dates"]["start"] == out["dates"]["end"] == "2027-01-09"
    # Between dates it still means a range.
    out = k.read_text("2026.12.10 (목) — 2027.02.28 (일)", date(2026, 12, 6))
    assert (out["dates"]["start"], out["dates"]["end"]) == ("2026-12-10", "2027-02-28")


def test_ticket_open_is_not_the_show():
    text = "단독 공연\n2026년 12월 20일 (일) 오후 7시\n예매: 멜론티켓 12/8(화) 오후 8시 오픈"
    out = k.read_text(text, date(2026, 12, 6))
    assert out["dates"]["start"] == "2026-12-20"
    assert out["booking"]["opens_at"] == "2026-12-08T20:00"
    assert [s["date"] for s in out["sessions"]] == ["2026-12-20"]


def test_several_slots_and_bare_hour_ranges():
    out = k.read_text("LP 감상회 12월 13일 일요일 오후 3시, 4시", date(2026, 12, 6))
    assert [s["start"] for s in out["sessions"]] == [900, 960]
    out = k.read_text("사진전\n수-일 12-7pm / 월화 휴무", date(2026, 12, 6))
    assert [(h["weekdays"], h["open"], h["close"]) for h in out["hours"]] == [([2, 3, 4, 5, 6], 720, 1140)]
    assert out["closed"]["weekdays"] == [0, 1]
