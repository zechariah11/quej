"""Fetch a shared link's public preview (title/description), without SSRF exposure.

The address check happens at connect time, on the exact IP being dialled, so DNS rebinding
cannot sneak a private address past it. Only ports 80/443, at most 3 redirects (each one
re-checked), 512 KiB of HTML, and a few seconds in total.
"""

from __future__ import annotations

import contextlib
import ipaddress
import socket
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpcore

MAX_BYTES = 512 * 1024
MAX_REDIRECTS = 3
TOTAL_BUDGET_S = 8.0
USER_AGENT = "Mozilla/5.0 (compatible; QuejLinkPreview/0.1)"

# Login-walled or terms-restricted sites: we keep the link as a pointer but never fetch it.
NO_FETCH_SUFFIXES = (
    "instagram.com",
    "cdninstagram.com",
    "x.com",
    "twitter.com",
    "facebook.com",
    "threads.net",
    "threads.com",
    "tiktok.com",
)


class FetchBlocked(Exception):
    pass


def is_public_ip(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def host_is_no_fetch(host: str) -> bool:
    host = host.lower().rstrip(".")
    return any(host == s or host.endswith("." + s) for s in NO_FETCH_SUFFIXES)


def check_url(url: str) -> str:
    """Return the hostname if this URL may be fetched, else raise FetchBlocked."""
    if len(url) > 2000:
        raise FetchBlocked("URL too long")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise FetchBlocked("Only http(s) links")
    if parts.username or parts.password:
        raise FetchBlocked("Links with credentials are not fetched")
    host = (parts.hostname or "").lower()
    if not host or host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise FetchBlocked("Local hosts are not fetched")
    try:
        port = parts.port
    except ValueError as e:
        raise FetchBlocked("Bad port") from e
    if port not in (None, 80, 443):
        raise FetchBlocked("Only standard ports")
    try:
        ipaddress.ip_address(host.strip("[]"))
        if not is_public_ip(host.strip("[]")):
            raise FetchBlocked("Private address")
    except ValueError:
        pass
    if host_is_no_fetch(host):
        raise FetchBlocked("This site is not fetched")
    return host


Resolver = Callable[..., list[tuple[Any, ...]]]


class GuardedBackend(httpcore.NetworkBackend):
    """Resolves the host itself and only ever dials public addresses."""

    def __init__(self, resolver: Resolver = socket.getaddrinfo) -> None:
        self._inner = httpcore.SyncBackend()
        self._resolve = resolver

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.NetworkStream:
        try:
            infos = self._resolve(host, port, type=socket.SOCK_STREAM)
        except OSError as e:
            raise FetchBlocked(f"Could not resolve {host}") from e
        addrs = list(dict.fromkeys(info[4][0] for info in infos))
        if not addrs or not all(is_public_ip(a) for a in addrs):
            raise FetchBlocked(f"{host} points to a non-public address")
        last: Exception | None = None
        for addr in addrs:
            try:
                return self._inner.connect_tcp(
                    addr, port, timeout=timeout, local_address=local_address, socket_options=socket_options
                )
            except httpcore.ConnectError as e:
                last = e
        raise last or FetchBlocked("Could not connect")

    def connect_unix_socket(self, path: str, timeout: float | None = None, socket_options=None):  # type: ignore[no-untyped-def]
        raise FetchBlocked("Unix sockets are not allowed")

    def sleep(self, seconds: float) -> None:
        self._inner.sleep(seconds)


class _MetaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key in {"og:title", "og:description", "og:site_name", "twitter:title", "description"}:
                self.meta.setdefault(key, a.get("content", "")[:600])
        elif tag == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title and len(self.title) < 300:
            self.title += data


@dataclass
class LinkPreview:
    final_url: str
    title: str | None
    description: str | None
    site_name: str | None


def _charset(content_type: str) -> str:
    for part in content_type.split(";"):
        k, _, v = part.strip().partition("=")
        if k.lower() == "charset" and v:
            return v.strip("\"' ")
    return "utf-8"


def fetch_preview(url: str, backend: httpcore.NetworkBackend | None = None) -> LinkPreview | None:
    deadline = time.monotonic() + TOTAL_BUDGET_S
    current = url
    with httpcore.ConnectionPool(
        network_backend=backend or GuardedBackend(), max_connections=2, retries=0
    ) as pool:
        for _ in range(MAX_REDIRECTS + 1):
            check_url(current)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            t = min(5.0, remaining)
            headers = [
                (b"User-Agent", USER_AGENT.encode()),
                (b"Accept", b"text/html,application/xhtml+xml;q=0.9,*/*;q=0.1"),
                (b"Accept-Language", b"ko-KR,ko;q=0.9,en;q=0.7"),
            ]
            ext = {"timeout": {"connect": t, "read": t, "write": t, "pool": t}}
            with pool.stream("GET", current, headers=headers, extensions=ext) as resp:
                hdrs = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in resp.headers}
                if resp.status in (301, 302, 303, 307, 308) and "location" in hdrs:
                    current = urljoin(current, hdrs["location"])
                    continue
                if resp.status != 200 or "html" not in hdrs.get("content-type", ""):
                    return None
                body = bytearray()
                for chunk in resp.iter_stream():
                    body += chunk
                    if len(body) >= MAX_BYTES or time.monotonic() > deadline:
                        break
                text = bytes(body[:MAX_BYTES]).decode(
                    _charset(hdrs.get("content-type", "")), errors="replace"
                )
            p = _MetaParser()
            # Malformed HTML is not our problem: keep whatever was parsed before the error.
            with contextlib.suppress(Exception):
                p.feed(text)
            title = p.meta.get("og:title") or p.meta.get("twitter:title") or p.title.strip() or None
            desc = p.meta.get("og:description") or p.meta.get("description") or None
            return LinkPreview(
                final_url=current,
                title=unescape(title)[:300] if title else None,
                description=unescape(desc)[:600] if desc else None,
                site_name=p.meta.get("og:site_name") or None,
            )
    return None
