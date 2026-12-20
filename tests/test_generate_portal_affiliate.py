"""Regression: generate/CSV must not publish Digistore portal affiliate CTAs."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from apf_import import (  # noqa: E402
    apply_completeness_sanitization,
    assess_product_completeness,
)


PORTAL = (
    "https://www.digistore24-app.com/app/en/affiliate/account/"
    "marketplace/all/detail/54669"
)
HOP = "https://www.checkout-ds24.com/redir/1/example/apf"


def test_apply_completeness_sanitization_clears_portal_affiliate():
    product = {
        "product_name": "Joseph's Well",
        "affiliate_link": PORTAL,
        "price": "$79.95",
        "key_features": ["hydration"],
        "content_style": "honest_review",
    }
    assessment = assess_product_completeness(product, "honest_review")
    assert "affiliate_link" in assessment["warnings"]
    assert assessment["product_info"]["affiliate_link"] == ""
    # Without apply, the caller's product still holds the portal URL.
    assert product["affiliate_link"] == PORTAL
    apply_completeness_sanitization(product, assessment)
    assert product["affiliate_link"] == ""


def test_apply_completeness_sanitization_keeps_buyer_hop():
    product = {
        "product_name": "CircO2",
        "affiliate_link": HOP,
        "price": "$49",
        "key_features": ["oxygen"],
        "content_style": "honest_review",
    }
    assessment = assess_product_completeness(product, "honest_review")
    apply_completeness_sanitization(product, assessment)
    assert product["affiliate_link"] == HOP
