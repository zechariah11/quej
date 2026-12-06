from __future__ import annotations

import pytest

from quej.security import passwords, tokens
from quej.security.ratelimit import Limit, RateLimiter


def test_password_rules():
    assert passwords.password_problem("short") is not None
    assert passwords.password_problem("aaaaaaaaaaaaaaaa") is not None  # too repetitive
    assert passwords.password_problem("x" * 2000) is not None
    assert passwords.password_problem("correct horse battery") is None


def test_hash_and_verify():
    h = passwords.hash_password("correct horse battery")
    assert h.startswith("$argon2id$")
    assert passwords.verify_password(h, "correct horse battery")
    assert not passwords.verify_password(h, "correct horse batterY")
    assert not passwords.verify_password(None, "correct horse battery")
    assert not passwords.verify_password("not-a-hash", "anything at all")
    assert not passwords.verify_password(h, "x" * 5000)


def test_tokens_are_random_and_stored_as_digests():
    a, b = tokens.new_api_token(), tokens.new_api_token()
    assert a != b and a.startswith("qj_") and len(a) > 40
    assert tokens.digest(a) != a and len(tokens.digest(a)) == 64
    assert tokens.same(a, a) and not tokens.same(a, b)


def test_setup_code_is_unambiguous():
    code = tokens.new_setup_code()
    assert len(code) == 11 and code[5] == "-"
    assert not set(code) & set("01IO")


@pytest.mark.parametrize("n", [3])
def test_rate_limiter_window(n):
    rl = RateLimiter()
    lim = Limit(n, 60)
    assert [rl.hit("k", lim, now=t) for t in (0, 1, 2)] == [None, None, None]
    retry = rl.hit("k", lim, now=3)
    assert retry is not None and 56 <= retry <= 58
    assert rl.hit("k", lim, now=61) is None  # the first event has left the window
    assert rl.hit("other", lim, now=3) is None


def test_client_ip_uses_the_proxy_added_entry():
    from types import SimpleNamespace

    from quej.config import Settings
    from quej.security.auth import client_ip

    def req(xff: str | None):
        headers = {"x-forwarded-for": xff} if xff else {}
        return SimpleNamespace(headers=headers, client=SimpleNamespace(host="10.0.0.2"))

    direct = Settings(trust_proxy_headers=False)
    proxied = Settings(trust_proxy_headers=True)
    # Without a trusted proxy the header is ignored entirely.
    assert client_ip(req("203.0.113.9"), direct) == "10.0.0.2"
    # A client-forged entry on the left can't pick the rate-limit bucket.
    assert client_ip(req("1.2.3.4, 203.0.113.9"), proxied) == "203.0.113.9"
    assert client_ip(req(None), proxied) == "10.0.0.2"
