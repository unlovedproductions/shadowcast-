"""SSRF guards for outbound vendor/product fetches."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from url_safety import (  # noqa: E402
    UnsafeFetchUrl,
    assert_safe_fetch_url,
    safe_httpx_get,
)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/latest/meta-data/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/secret",
        "http://localhost/admin",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://192.168.1.10/internal",
        "http://10.0.0.5/api",
        "http://172.16.0.8/status",
        "http://100.64.0.1/cgnat",
        "http://user:pass@example.com/",
        "file:///etc/passwd",
    ],
)
def test_assert_safe_fetch_url_blocks_private_and_metadata(url):
    with pytest.raises(UnsafeFetchUrl):
        assert_safe_fetch_url(url)


def test_assert_safe_fetch_url_allows_public_https(monkeypatch):
    monkeypatch.setattr(
        "url_safety.socket.getaddrinfo",
        lambda *_args, **_kwargs: [(None, None, None, None, ("93.184.216.34", 0))],
    )
    assert assert_safe_fetch_url("https://example.com/product") == "https://example.com/product"


def test_safe_httpx_get_blocks_redirect_to_metadata(monkeypatch):
    monkeypatch.setattr(
        "url_safety.socket.getaddrinfo",
        lambda *_args, **_kwargs: [(None, None, None, None, ("93.184.216.34", 0))],
    )
    client = MagicMock()
    redirect = MagicMock()
    redirect.status_code = 302
    redirect.headers = {"location": "http://169.254.169.254/latest/meta-data/"}
    client.get.return_value = redirect

    with pytest.raises(UnsafeFetchUrl, match="blocked"):
        safe_httpx_get(client, "https://example.com/start")


def test_fetch_page_html_soft_fails_on_metadata(monkeypatch):
    import apf_import

    monkeypatch.delenv("SHADOWCAST_FETCH_VENDOR_IMAGES", raising=False)
    assert apf_import._fetch_page_html("http://169.254.169.254/latest/meta-data/") == ""


def test_resolve_product_image_soft_fails_on_loopback(tmp_path, monkeypatch):
    import product_media

    monkeypatch.setattr(product_media, "ASSETS_CACHE", tmp_path)
    assert product_media.resolve_product_image("http://127.0.0.1/secret.png") is None
