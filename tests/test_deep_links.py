"""Başvuru bağlantısı (deep link) testleri."""
from __future__ import annotations

from deep_links import (
    apply_tracking,
    build_search_fallback,
    extract_apply_url,
    extract_recipient_email,
    ilan_baglantisi_hazirla,
    is_direct_apply_url,
    normalize_url,
    prepare_apply_link,
)


def test_normalize_url_strips_utm_and_trailing_slash():
    assert normalize_url("https://www.kariyer.net/ilan/123/?utm_source=x") == "https://www.kariyer.net/ilan/123"


def test_normalize_url_joins_relative():
    assert normalize_url("/ilan/9", base="https://isinolsun.com") == "https://isinolsun.com/ilan/9"


def test_is_direct_apply_url_detects_listing_pages():
    assert not is_direct_apply_url("https://www.kariyer.net/is-ilanlari")
    assert not is_direct_apply_url("https://www.linkedin.com/jobs/search?keywords=x")
    assert is_direct_apply_url("https://www.kariyer.net/ilan/abc-123")


def test_prepare_apply_link_uses_direct_url():
    link = prepare_apply_link(
        "https://www.kariyer.net/ilan/abc-123",
        title="Backend Geliştirici",
        company="Nova",
        source="kariyer.net",
        external_id="abc-123",
    )
    assert link.apply_url == "https://www.kariyer.net/ilan/abc-123"
    assert link.is_direct is True
    assert link.tracking["source"] == "kariyer.net"


def test_prepare_apply_link_falls_back_to_search():
    link = prepare_apply_link(
        "https://www.kariyer.net/is-ilanlari",
        title="Backend Geliştirici",
        company="Nova",
        source="kariyer.net",
    )
    assert "is-ilanlari" in link.apply_url
    assert link.is_direct is False
    assert "Backend" in link.apply_url


def test_prepare_apply_link_extracts_from_description():
    link = prepare_apply_link(
        "",
        source="iskur",
        description="Başvurular için: https://www.example.com/apply adresine yazınız.",
    )
    assert link.apply_url == "https://www.example.com/apply"


def test_extract_recipient_email():
    assert extract_recipient_email("ik@example.com adresine") == "ik@example.com"
    assert extract_recipient_email("adres yok") == ""


def test_apply_tracking_adds_utm():
    url = apply_tracking("https://example.com/ilan", "kariyer.net", "job_1234abcd")
    assert "utm_source=kariyer.net" in url
    assert "utm_medium=automation" in url


def test_build_search_fallback_contains_terms():
    url = build_search_fallback("linkedin", "Data Analyst", "Marmara")
    assert "Data+Analyst" in url


def test_legacy_wrapper_returns_url():
    url = ilan_baglantisi_hazirla("https://www.kariyer.net/ilan/x", "Başlık", "Firma", "kariyer.net")
    assert url.startswith("https://")
