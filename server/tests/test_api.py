from __future__ import annotations

import io
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from conftest import PASSWORD, SETUP_CODE, process_all
from PIL import Image
from sqlalchemy import select

from quej.capture.images import asset_path
from quej.models import AuthSession, Capture, User
from quej.security import passwords, tokens

_TODAY = datetime.now(ZoneInfo("Asia/Seoul")).date()
_START, _END = _TODAY - timedelta(days=5), _TODAY + timedelta(days=14)
_WD = "월화수목금토일"
# Built around today so the run is always current when the tests run.
CAPTION = f"""[전시] 종이와 빛
{_START:%Y.%m.%d}({_WD[_START.weekday()]}) ~ {_END:%Y.%m.%d}({_WD[_END.weekday()]})
화–일 11:00–19:00 (입장 마감 18:30) / 월요일 휴관
📍 성수 갤러리 오프닝
무료 관람
"""


# ---- setup & sign-in ----------------------------------------------------------------------------


def test_session_reports_setup_required(api):
    r = api.get("/api/session")
    assert r.status_code == 200
    body = r.json()
    assert body == {
        "authenticated": False,
        "setup_required": True,
        "username": None,
        "features": body["features"],
    }
    assert r.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_setup_needs_the_code_and_only_works_once(api):
    bad = api.post("/api/setup", json={"code": "WRONG-CODE0", "username": "me", "password": PASSWORD})
    assert bad.status_code == 403
    weak = api.post("/api/setup", json={"code": SETUP_CODE, "username": "me", "password": "short"})
    assert weak.status_code == 422
    ok = api.post(
        "/api/setup",
        json={"code": SETUP_CODE.lower().replace("-", ""), "username": "Me", "password": PASSWORD},
    )
    assert ok.status_code == 200
    assert ok.json()["username"] == "me"
    again = api.post("/api/setup", json={"code": SETUP_CODE, "username": "you", "password": PASSWORD})
    assert again.status_code == 409


def test_session_cookie_is_httponly_and_rotates_csrf(api):
    old_csrf = api.c.cookies.get("quej_csrf")
    r = api.post("/api/setup", json={"code": SETUP_CODE, "username": "me", "password": PASSWORD})
    cookies = r.headers.get_list("set-cookie")
    session = next(c for c in cookies if c.startswith("quej_session="))
    assert "HttpOnly" in session and "SameSite=lax" in session
    assert api.c.cookies.get("quej_csrf") != old_csrf


def test_login_logout(signed_in):
    api = signed_in
    assert api.post("/api/auth/logout").status_code == 204
    assert api.get("/api/session").json()["authenticated"] is False
    assert (
        api.post("/api/auth/login", json={"username": "me", "password": "wrong password!"}).status_code == 401
    )
    assert api.post("/api/auth/login", json={"username": "nobody", "password": PASSWORD}).status_code == 401
    r = api.post("/api/auth/login", json={"username": "ME ", "password": PASSWORD})
    assert r.status_code == 200
    assert api.get("/api/crate").status_code == 200


def test_login_is_rate_limited_per_ip(signed_in):
    api = signed_in
    codes = [
        api.post("/api/auth/login", json={"username": "me", "password": f"wrong-{i}-password"}).status_code
        for i in range(9)
    ]
    assert codes[:8] == [401] * 8
    assert codes[8] == 429


def test_account_locks_after_repeated_failures(signed_in, db):
    from quej.security.ratelimit import limiter

    api = signed_in
    for i in range(10):
        limiter.reset()
        api.post("/api/auth/login", json={"username": "me", "password": f"wrong-{i}-password"})
    limiter.reset()
    r = api.post("/api/auth/login", json={"username": "me", "password": PASSWORD})
    assert r.status_code == 429
    assert "Try again" in r.json()["detail"]


def test_password_change_signs_out_other_sessions(signed_in, client, db):
    api = signed_in
    user = db.scalar(select(User))
    db.add(AuthSession(user_id=user.id, token_hash="x" * 64, expires_at=user.created_at.replace(year=2099)))
    db.commit()
    r = api.post(
        "/api/auth/password", json={"current_password": PASSWORD, "new_password": "another long phrase"}
    )
    assert r.status_code == 200
    db.expire_all()
    assert len(db.scalars(select(AuthSession)).all()) == 1  # just this device's new session
    assert api.get("/api/crate").status_code == 200
    assert passwords.verify_password(db.scalar(select(User)).password_hash, "another long phrase")


# ---- CSRF and origin --------------------------------------------------------------------------


def test_writes_need_the_csrf_header(signed_in):
    c = signed_in.c
    r = c.post("/api/auth/logout")
    assert r.status_code == 403
    r = c.post("/api/auth/logout", headers={"X-CSRF-Token": "nope"})
    assert r.status_code == 403


def test_cross_origin_writes_are_blocked(signed_in):
    r = signed_in.post("/api/auth/logout", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert "Cross-origin" in r.json()["detail"]


def test_api_needs_a_session(api):
    assert api.get("/api/crate").status_code == 401
    assert api.get("/api/tokens").status_code == 401


def test_unknown_api_path_is_json_404(api):
    r = api.get("/api/nope")
    assert r.status_code == 404
    assert r.json() == {"detail": "Not found."}


# ---- Shortcut tokens ------------------------------------------------------------------------------


def _new_token(api) -> str:
    r = api.post("/api/tokens", json={"name": "iPhone Shortcut"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["token"].startswith(tokens.API_TOKEN_PREFIX)
    assert body["prefix"] == body["token"][:9]
    return body["token"]


def test_token_can_capture_but_nothing_else(signed_in, client):
    token = _new_token(signed_in)
    listed = signed_in.get("/api/tokens").json()
    assert len(listed) == 1 and "token" not in listed[0]

    client.cookies.clear()
    auth = {"Authorization": f"Bearer {token}"}
    r = client.post("/api/captures", headers=auth, data={"text": CAPTION})
    assert r.status_code == 202, r.text
    assert "Saved" in r.json()["message"]
    assert client.get("/api/crate", headers=auth).status_code == 401
    assert client.get("/api/tokens", headers=auth).status_code == 401
    assert client.post("/api/tokens", headers=auth, json={"name": "x"}).status_code == 401


def test_token_and_session_cannot_be_mixed(signed_in):
    token = _new_token(signed_in)
    r = signed_in.c.post("/api/captures", headers={"Authorization": f"Bearer {token}"}, data={"text": "hi"})
    assert r.status_code == 403


def test_revoked_token_stops_working(signed_in, client):
    token = _new_token(signed_in)
    tid = signed_in.get("/api/tokens").json()[0]["id"]
    assert signed_in.delete(f"/api/tokens/{tid}").status_code == 204
    client.cookies.clear()
    r = client.post("/api/captures", headers={"Authorization": f"Bearer {token}"}, data={"text": "hi"})
    assert r.status_code == 401


def test_bad_bearer_is_rejected(client):
    for value in ("Bearer qj_nope", "Basic abc", "Bearer " + "x" * 300):
        assert (
            client.post("/api/captures", headers={"Authorization": value}, data={"text": "x"}).status_code
            == 401
        )


# ---- capture → crate ----------------------------------------------------------------------------


def test_text_capture_becomes_a_timed_item(signed_in, settings):
    api = signed_in
    r = api.post("/api/captures", json={"text": CAPTION})
    assert r.status_code == 202
    crate = api.get("/api/crate").json()
    assert crate["processing"][0]["status"] == "queued"

    process_all(settings)
    crate = api.get("/api/crate").json()
    assert crate["processing"] == []
    items = crate["timed"] + crate["inbox"]
    assert len(items) == 1
    item = items[0]
    assert item["title"] == "종이와 빛"
    assert item["kind"] == "exhibition"
    assert item["lane"] == "art"
    assert item["ends_on"] == _END.isoformat()

    detail = api.get(f"/api/intentions/{item['id']}").json()
    assert detail["schedule"]["closed_weekdays"] == [0]
    assert detail["schedule"]["confirmed"] is True
    assert detail["facts"]["dates"]["evidence"]
    assert len(detail["strip"]) == 14
    assert detail["captures"][0]["read_by"] == "text"


def test_same_post_twice_is_one_item(signed_in, settings):
    for _ in range(2):
        assert signed_in.post("/api/captures", json={"text": CAPTION}).status_code == 202
    process_all(settings)
    crate = signed_in.get("/api/crate").json()
    assert len(crate["timed"] + crate["inbox"]) == 1


def test_lone_link_is_stored_as_url(signed_in, db):
    r = signed_in.post("/api/captures", data={"text": "  https://www.instagram.com/p/abc123/  "})
    assert r.status_code == 202
    cap = db.scalar(select(Capture))
    assert cap.url == "https://www.instagram.com/p/abc123/"
    assert cap.text is None


def test_empty_capture_is_rejected(signed_in):
    assert signed_in.post("/api/captures", data={"text": "   "}).status_code == 422


def _png_with_gps() -> bytes:
    im = Image.new("RGB", (64, 48), (200, 120, 40))
    exif = Image.Exif()
    exif[0x8825] = {2: (37, 33, 0), 4: (127, 2, 0)}  # GPS IFD
    exif[0x010F] = "PhoneMaker"
    buf = io.BytesIO()
    im.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def test_image_capture_is_reencoded_without_metadata(signed_in, settings, db):
    raw = _png_with_gps()
    assert b"PhoneMaker" in raw
    r = signed_in.post("/api/captures", files=[("file", ("shot.jpg", raw, "image/jpeg"))])
    assert r.status_code == 202, r.text
    cap = db.scalar(select(Capture))
    asset = cap.assets[0]
    stored = asset_path(settings.assets_dir, asset.id).read_bytes()
    assert b"PhoneMaker" not in stored
    assert Image.open(io.BytesIO(stored)).getexif() == {}

    process_all(settings)
    item = signed_in.get("/api/crate").json()["inbox"][0]
    assert "unread_images" in item["review_reasons"]  # no AI key in tests
    assert item["thumb"] == str(asset.id)
    img = signed_in.get(f"/api/assets/{asset.id}?size=thumb")
    assert img.status_code == 200
    assert img.headers["content-type"] == "image/jpeg"
    assert img.headers["cache-control"].startswith("private")


def test_non_image_upload_is_rejected(signed_in):
    r = signed_in.post(
        "/api/captures", files=[("file", ("x.jpg", b"<?php echo 1; ?>" * 10000, "image/jpeg"))]
    )
    assert r.status_code == 415


def test_shortcut_text_file_is_read_as_text(signed_in, db):
    r = signed_in.post(
        "/api/captures", files=[("input", ("link.txt", b"https://example.com/event", "text/plain"))]
    )
    assert r.status_code == 202
    assert db.scalar(select(Capture)).url == "https://example.com/event"


def test_assets_are_private_to_their_owner(signed_in, client, db):
    raw = _png_with_gps()
    signed_in.post("/api/captures", files=[("file", ("shot.jpg", raw, "image/jpeg"))])
    aid = db.scalar(select(Capture)).assets[0].id
    # A second account (created directly; the app only offers one owner).
    other = User(username="other", password_hash=passwords.hash_password(PASSWORD), settings={})
    db.add(other)
    db.commit()
    signed_in.post("/api/auth/logout")
    assert (
        signed_in.post("/api/auth/login", json={"username": "other", "password": PASSWORD}).status_code == 200
    )
    assert signed_in.get(f"/api/assets/{aid}").status_code == 404
    assert signed_in.get(f"/api/assets/{uuid.uuid4()}").status_code == 404


# ---- item edits -------------------------------------------------------------------------------


def test_edit_details_and_decide(signed_in, settings):
    api = signed_in
    api.post("/api/captures", json={"text": "성수 LP바 바이닐앤플라스틱 가보기"})
    process_all(settings)
    crate = api.get("/api/crate").json()
    item = (crate["inbox"] + crate["someday"] + crate["timed"])[0]
    iid = item["id"]

    r = api.put(
        f"/api/intentions/{iid}/details",
        json={
            "hours": [{"weekdays": [1, 2, 3, 4, 5, 6], "open": 1080, "close": 120}],
            "closed_weekdays": [0],
        },
    )
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["schedule"]["hours"][0]["close"] == 1560  # 02:00 the next day
    assert d["schedule"]["confirmed"] is True
    assert d["facts"]["hours"]["source"] == "user"

    r = api.patch(f"/api/intentions/{iid}", json={"desire": 3, "notes": "Friday", "confirm": True})
    assert r.json()["desire"] == 3 and r.json()["review_reasons"] == [] and r.json()["state"] == "active"
    assert api.patch(f"/api/intentions/{iid}", json={"state": "visited"}).json()["state"] == "visited"
    assert iid in [x["id"] for x in api.get("/api/history").json()]
    assert api.delete(f"/api/intentions/{iid}").status_code == 204
    assert api.get(f"/api/intentions/{iid}").status_code == 404


def test_bad_edits_are_rejected(signed_in, settings):
    api = signed_in
    api.post("/api/captures", json={"text": CAPTION})
    process_all(settings)
    crate = api.get("/api/crate").json()
    iid = (crate["timed"] + crate["inbox"])[0]["id"]
    r = api.put(f"/api/intentions/{iid}/details", json={"starts_on": "2026-12-10", "ends_on": "2026-12-01"})
    assert r.status_code == 422
    r = api.put(
        f"/api/intentions/{iid}/details", json={"hours": [{"weekdays": [9], "open": 600, "close": 700}]}
    )
    assert r.status_code == 422
    assert api.patch(f"/api/intentions/{iid}", json={"state": "missed"}).status_code == 422


def test_availability_round_trip(signed_in):
    api = signed_in
    assert api.get("/api/settings/availability").json()["is_default"] is True
    r = api.put("/api/settings/availability", json={"blocks": [{"weekday": 5, "start": 600, "end": 1320}]})
    assert r.status_code == 200
    assert r.json() == {"blocks": [{"weekday": 5, "start": 600, "end": 1320}], "is_default": False}
    bad = api.put("/api/settings/availability", json={"blocks": [{"weekday": 5, "start": 900, "end": 600}]})
    assert bad.status_code == 422


def test_ribbon_shapes(signed_in, settings):
    api = signed_in
    api.post("/api/captures", json={"text": CAPTION})
    process_all(settings)
    crate = api.get("/api/crate").json()
    api.patch(f"/api/intentions/{(crate['timed'] + crate['inbox'])[0]['id']}", json={"confirm": True})
    r = api.get("/api/ribbon?days=21").json()
    assert len(r["days"]) == 21
    assert len(r["rows"]) == 1
    for row in r["rows"]:
        assert len(row["cells"]) == 21
        assert set(row["cells"]) <= set("-cos?")
