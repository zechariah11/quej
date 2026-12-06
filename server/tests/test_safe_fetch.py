from __future__ import annotations

import socket

import pytest

from quej.capture import links
from quej.capture.safe_fetch import FetchBlocked, GuardedBackend, check_url, fetch_preview, is_public_ip


@pytest.mark.parametrize(
    "ip",
    ["127.0.0.1", "10.0.0.5", "192.168.1.1", "172.16.0.1", "169.254.169.254", "::1", "fc00::1", "::ffff:127.0.0.1",
     "0.0.0.0", "100.64.0.1", "224.0.0.1"],
)  # fmt: skip
def test_private_and_special_addresses_are_not_public(ip):
    assert not is_public_ip(ip)


def test_public_addresses():
    assert is_public_ip("8.8.8.8")
    assert is_public_ip("2606:4700:4700::1111")


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/x",
        "http://localhost/",
        "http://127.0.0.1/",
        "http://[::1]/",
        "http://example.com:22/",
        "http://user:pass@example.com/",
        "https://www.instagram.com/p/abc/",
        "https://instagram.com/someone",
        "https://x.com/someone/status/1",
    ],
)
def test_check_url_blocks(url):
    with pytest.raises(FetchBlocked):
        check_url(url)


def test_check_url_allows_ordinary_pages():
    assert check_url("https://example.com/event?id=1") == "example.com"


def test_dns_rebinding_to_a_private_address_is_refused_at_connect_time():
    def resolver(host, port, *a, **kw):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.7", port))]

    with pytest.raises(FetchBlocked):
        GuardedBackend(resolver=resolver).connect_tcp("innocent.example", 443, timeout=1)
    with pytest.raises(FetchBlocked):
        fetch_preview("https://innocent.example/", backend=GuardedBackend(resolver=resolver))


def test_link_classification():
    assert links.classify("https://www.instagram.com/p/C1abc/").kind == "instagram_post"
    assert links.classify("https://www.instagram.com/some.gallery/").handle == "some.gallery"
    k = links.classify("https://place.map.kakao.com/12345")
    assert k.kind == "kakao_place" and k.kakao_id == "12345"
