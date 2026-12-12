"""Business-logic regressions found in review: duplicates, your own corrections, sessions,
venue choice, the ended sweep and crash recovery."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from conftest import process_all
from sqlalchemy import select, update

from quej.capture import korean, normalize
from quej.models import Capture, Intention
from quej.worker import recover_stale, sweep_ended

TODAY = datetime.now(ZoneInfo("Asia/Seoul")).date()
WD = "월화수목금토일"


def fmt(d: date) -> str:
    return f"{d:%Y.%m.%d}({WD[d.weekday()]})"


def items(api) -> list[dict]:
    c = api.get("/api/crate").json()
    return c["inbox"] + c["timed"] + c["someday"]


def capture(api, settings, text: str, url: str | None = None) -> None:
    body = {"text": text, **({"url": url} if url else {})}
    assert api.post("/api/captures", json=body).status_code == 202
    process_all(settings)


# ---- duplicates ---------------------------------------------------------------------------------


def test_a_teaser_then_the_announcement_fills_in_the_dates(signed_in, settings):
    api = signed_in
    capture(api, settings, "[팝업] 네온 바이닐 마켓\n곧 오픈합니다 coming soon\n📍 성수 레코드 라운지")
    [teaser] = items(api)
    assert "dates_unknown" in teaser["review_reasons"]

    d1, d2 = TODAY + timedelta(days=3), TODAY + timedelta(days=10)
    capture(
        api, settings, f"[팝업] 네온 바이닐 마켓\n{fmt(d1)} ~ {fmt(d2)}\n12:00-20:00\n📍 성수 레코드 라운지"
    )
    [item] = items(api)
    assert item["id"] == teaser["id"]
    assert (item["starts_on"], item["ends_on"]) == (d1.isoformat(), d2.isoformat())
    assert "dates_unknown" not in item["review_reasons"]


def test_a_sequel_without_dates_is_not_merged(signed_in, settings):
    capture(signed_in, settings, "[전시] 빛의 정원\n📍 갤러리 담")
    capture(signed_in, settings, "[전시] 빛의 정원 2부\n📍 갤러리 담")
    assert sorted(i["title"] for i in items(signed_in)) == ["빛의 정원", "빛의 정원 2부"]


def test_the_same_link_with_other_tracking_is_one_item(signed_in, settings):
    api = signed_in
    capture(api, settings, "[전시] 소리의 지도", url="https://www.instagram.com/p/C0abc/?igsh=aaa")
    d1, d2 = TODAY + timedelta(days=2), TODAY + timedelta(days=30)
    capture(api, settings, f"전시 안내\n{fmt(d1)} ~ {fmt(d2)}", url="https://instagram.com/p/C0abc?igsh=bbb")
    [item] = items(api)
    assert item["title"] == "소리의 지도" and item["ends_on"] == d2.isoformat()


def test_canonical_url_drops_only_tracking():
    from quej.capture.pipeline import canonical_url

    assert canonical_url("https://www.instagram.com/p/C0abc/?igsh=x") == canonical_url(
        "https://instagram.com/p/C0abc"
    )
    assert canonical_url("https://example.com/show?id=7&utm_source=ig") == "https://example.com/show?id=7"
    assert canonical_url("https://example.com/show?id=7") != canonical_url("https://example.com/show?id=8")


# ---- your corrections win ---------------------------------------------------------------------


def test_a_later_capture_does_not_overwrite_hours_you_set(signed_in, settings):
    api = signed_in
    capture(api, settings, "성수 LP바 바이닐앤플라스틱 가보기")
    [item] = items(api)
    hours = [{"weekdays": [0, 1, 2, 3, 4, 5, 6], "open": 1080, "close": 120}]
    assert api.put(f"/api/intentions/{item['id']}/details", json={"hours": hours}).status_code == 200

    capture(api, settings, "성수 LP바 바이닐앤플라스틱 가보기\n매일 12:00-18:00")
    [again] = items(api)
    detail = api.get(f"/api/intentions/{again['id']}").json()
    assert [(h["open"], h["close"]) for h in detail["schedule"]["hours"]] == [(1080, 1560)]


def test_renaming_a_shared_venue_only_moves_this_event(signed_in, settings):
    api = signed_in
    d1, d2 = TODAY + timedelta(days=1), TODAY + timedelta(days=20)
    capture(api, settings, f"[전시] 봄의 소리\n{fmt(d1)} ~ {fmt(d2)}\n📍 갤러리 담")
    capture(api, settings, f"[전시] 겨울 정원\n{fmt(d1)} ~ {fmt(d2)}\n📍 갤러리 담")
    by_title = {i["title"]: i for i in items(api)}
    r = api.put(
        f"/api/intentions/{by_title['봄의 소리']['id']}/details", json={"venue_name": "갤러리 담 2관"}
    )
    assert r.json()["place"]["name"] == "갤러리 담 2관"
    other = api.get(f"/api/intentions/{by_title['겨울 정원']['id']}").json()
    assert other["place"]["name"] == "갤러리 담"


def test_event_hours_you_edit_leave_the_venue_alone(signed_in, settings):
    api = signed_in
    capture(api, settings, "갤러리 담\n화-일 10:00-18:00 / 월 휴관")
    d1, d2 = TODAY + timedelta(days=1), TODAY + timedelta(days=20)
    capture(api, settings, f"[전시] 봄의 소리\n{fmt(d1)} ~ {fmt(d2)}\n📍 갤러리 담")
    by_title = {i["title"]: i for i in items(api)}
    event = by_title["봄의 소리"]
    hours = [{"weekdays": [0, 1, 2, 3, 4, 5, 6], "open": 720, "close": 1200}]
    r = api.put(f"/api/intentions/{event['id']}/details", json={"hours": hours})
    assert r.json()["schedule"]["source"] == "event"
    venue = api.get(f"/api/intentions/{by_title['갤러리 담']['id']}").json()
    assert [(h["open"], h["close"]) for h in venue["schedule"]["hours"]] == [(600, 1080)]


# ---- sessions follow date edits ---------------------------------------------------------------


def test_correcting_a_gig_date_moves_its_set_time(signed_in, settings):
    api = signed_in
    d = TODAY + timedelta(days=2)
    capture(api, settings, f"밴드 소음공장 단독 공연\n{fmt(d)} 오후 7시\n롤링홀")
    [gig] = items(api)
    new = d + timedelta(days=3)
    r = api.put(
        f"/api/intentions/{gig['id']}/details",
        json={"starts_on": new.isoformat(), "ends_on": new.isoformat()},
    )
    sessions = r.json()["sessions"]
    assert [(s["date"], s["start"]) for s in sessions] == [(new.isoformat(), 19 * 60)]

    r = api.put(f"/api/intentions/{gig['id']}/details", json={"clear_dates": True})
    assert r.json()["sessions"] == [] and r.json()["outlook"]["tier"] == "unknown"


# ---- choosing a venue keeps what the post said -------------------------------------------------


def test_picking_a_map_place_keeps_the_hours_from_the_post(signed_in, settings, db):
    api = signed_in
    capture(api, settings, "을지로 LP바 '청음실'\n매일 19:00 - 02:00")
    cap = db.scalar(select(Capture))
    cap.venue_candidates = [
        {
            "source": "kakao", "source_id": "777", "name": "청음실 을지로", "address": "서울 중구 을지로 157",
            "lot_address": "서울 중구 산림동 1", "category": "음식점 > 술집", "lat": 37.56, "lng": 126.99,
            "place_url": "https://place.map.kakao.com/777", "phone": None, "score": 0.7,
        }
    ]  # fmt: skip
    db.commit()
    assert api.post(f"/api/captures/{cap.id}/venue", json={"source_id": "777"}).status_code == 200
    [item] = items(api)
    detail = api.get(f"/api/intentions/{item['id']}").json()
    assert detail["place"]["matched"] is True
    assert [(h["open"], h["close"]) for h in detail["schedule"]["hours"]] == [(1140, 1560)]


# ---- the ended sweep ------------------------------------------------------------------------


def test_something_saved_after_it_ended_stays_visible_for_a_few_days(signed_in, settings, db):
    api = signed_in
    a, b = TODAY - timedelta(days=20), TODAY - timedelta(days=10)
    capture(api, settings, f"[전시] 지난 여름\n{fmt(a)} ~ {fmt(b)}\n📍 갤러리 담")
    sweep_ended(settings)
    [item] = items(api)
    assert item["outlook"]["tier"] == "ended"

    db.execute(update(Intention).values(created_at=datetime.now(ZoneInfo("UTC")) - timedelta(days=5)))
    db.commit()
    assert sweep_ended(settings) == 1
    assert items(api) == []
    assert [i["state"] for i in api.get("/api/history").json()] == ["missed"]


# ---- crash recovery --------------------------------------------------------------------------


def test_recovery_looks_at_claim_time_not_age(signed_in, db):
    signed_in.post("/api/captures", json={"text": "아무거나"})
    now = datetime.now(ZoneInfo("UTC"))
    db.execute(
        update(Capture).values(status="processing", created_at=now - timedelta(hours=2), claimed_at=now)
    )
    db.commit()
    assert recover_stale() == 0  # old, but someone just picked it up
    db.execute(update(Capture).values(claimed_at=now - timedelta(minutes=10)))
    db.commit()
    assert recover_stale() == 1


# ---- reading dates from the model -----------------------------------------------------------


def _ai(**kw):
    return {"kind": "happening", "happening_type": "gig", **kw}


def test_a_one_day_event_read_as_start_only_ends_that_day():
    ref = date(2026, 12, 6)
    det = korean.read_text("", ref)
    out = normalize.merge(det, _ai(start_date="2026-12-20", dates_quote="12월 20일 (일) 오후 7시"), ref)
    assert (out["dates"]["start"], out["dates"]["end"], out["dates"]["conflict"]) == (
        "2026-12-20",
        "2026-12-20",
        False,
    )
    # Without a quote, a gig on a date is still that night only.
    out = normalize.merge(det, _ai(start_date="2026-12-20"), ref)
    assert out["dates"]["end"] == "2026-12-20"


def test_sessions_give_the_dates_when_none_were_read():
    ref = date(2026, 12, 6)
    det = korean.read_text("", ref)
    sessions = [{"date": "2026-12-11", "start": "20:30", "quote": "12/11 8:30pm"},
                {"date": "2026-12-13", "start": "19:30", "quote": "12/13 7:30pm"}]  # fmt: skip
    out = normalize.merge(det, _ai(sessions=sessions), ref)
    assert (out["dates"]["start"], out["dates"]["end"]) == ("2026-12-11", "2026-12-13")


def test_a_tagged_exhibition_at_a_gallery_is_an_exhibition_not_the_gallery():
    ref = date(2026, 12, 6)
    out = korean.read_text("[전시] 빛의 정원\n📍 갤러리 담", ref)
    assert (out["kind"], out["happening_type"]) == ("happening", "exhibition")
    # Without a tag, a post about a gallery is still about the place.
    assert korean.read_text("갤러리 담\n화-일 10:00-18:00", ref)["kind"] == "place"
