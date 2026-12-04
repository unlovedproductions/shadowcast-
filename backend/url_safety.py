"""SSRF guards for outbound HTTP fetches (vendor pages, product images)."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlparse

_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "metadata",
        "metadata.google.internal",
        "metadata.azure.com",
        "kubernetes.default",
        "kubernetes.default.svc",
    }
)
_BLOCKED_EXPLICIT_IPS = frozenset({"168.63.129.16"})
_MAX_REDIRECTS = 5


class UnsafeFetchUrl(Exception):
    """Raised when a URL resolves to a blocked host or private address."""


def _hostname_blocked(host: str) -> bool:
    name = (host or "").lower().strip("[]")
    if not name:
        return True
    if name in _BLOCKED_HOSTNAMES:
        return True
    if name.endswith((".localhost", ".local", ".internal")):
        return True
    if name == "0.0.0.0":
        return True
    return False


def _ip_blocked(raw: str) -> bool:
    text = (raw or "").strip().lower()
    if not text:
        return True
    if text in _BLOCKED_EXPLICIT_IPS:
        return True
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return True
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return _ip_blocked(str(ip.ipv4_mapped))
    # CGNAT (RFC 6598) is not covered by IPv4Address.is_private.
    if isinstance(ip, ipaddress.IPv4Address) and ip in ipaddress.ip_network("100.64.0.0/10"):
        return True
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def assert_safe_fetch_url(url: str) -> str:
    """
    Reject non-http(s), credentials, blocked hostnames, and private DNS answers.

    Returns the normalized URL string on success.
    """
    raw = (url or "").strip()
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise UnsafeFetchUrl(f"unsupported protocol: {parsed.scheme or 'missing'}")
    if parsed.username or parsed.password:
        raise UnsafeFetchUrl("URL credentials not allowed")
    host = (parsed.hostname or "").lower()
    if _hostname_blocked(host):
        raise UnsafeFetchUrl(f"blocked host: {host}")

    try:
        literal_ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        literal_ip = None
    if literal_ip is not None:
        if _ip_blocked(str(literal_ip)):
            raise UnsafeFetchUrl(f"blocked IP: {host}")
        return raw

    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise UnsafeFetchUrl(f"DNS failed for {host}") from exc
    if not infos:
        raise UnsafeFetchUrl(f"DNS failed for {host}")
    for info in infos:
        addr = info[4][0]
        if _ip_blocked(addr):
            raise UnsafeFetchUrl(f"blocked IP {addr} for {host}")
    return raw


def safe_httpx_get(client, url: str, **kwargs):
    """
    GET with redirect following, validating every hop against assert_safe_fetch_url.

    `client` must be an httpx.Client (or compatible) created with follow_redirects=False.
    """
    current = assert_safe_fetch_url(url)
    for _ in range(_MAX_REDIRECTS + 1):
        resp = client.get(current, **kwargs)
        if resp.status_code not in (301, 302, 303, 307, 308):
            return resp
        location = resp.headers.get("location")
        if not location:
            return resp
        current = assert_safe_fetch_url(urljoin(current, location))
    raise UnsafeFetchUrl("too many redirects")
