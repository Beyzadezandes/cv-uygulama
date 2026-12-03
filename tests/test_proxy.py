"""Proxy entegrasyonu testleri: normalizasyon, rotasyon, doğrulama, kalıcılık, API."""
from __future__ import annotations

import httpx
import pytest

from jobmatch.sources.proxy_pool import (
    DIRECT_PROXY,
    ProxyError,
    ProxyPool,
    mask_proxy_credentials,
    normalize_proxy_url,
    proxy_display_name,
)
from jobmatch.core.config import load_settings


def make_pool(**overrides) -> ProxyPool:
    params = {
        "urls": ["http://p1.local:8080", "http://p2.local:8080"],
        "health_url": "https://health.test/",
        "cooldown_seconds": 60,
        "max_consecutive_failures": 2,
        "timeout_seconds": 1.0,
    }
    params.update(overrides)
    return ProxyPool(**params)


# --------------------------------------------------------------------------- #
# URL normalizasyonu
# --------------------------------------------------------------------------- #
def test_normalize_adds_scheme():
    assert normalize_proxy_url("proxy.example.com:8080") == "http://proxy.example.com:8080"


def test_normalize_keeps_scheme_and_credentials():
    assert (
        normalize_proxy_url("socks5://user:pass@proxy.example.com:1080")
        == "socks5://user:pass@proxy.example.com:1080"
    )


def test_normalize_strips_path_and_query():
    assert normalize_proxy_url("http://proxy.example.com:8080/path?x=1") == "http://proxy.example.com:8080"


def test_normalize_rejects_invalid():
    with pytest.raises(ProxyError):
        normalize_proxy_url("")
    with pytest.raises(ProxyError):
        normalize_proxy_url("not a url")
    with pytest.raises(ProxyError):
        normalize_proxy_url("ftp://proxy.example.com:21")


def test_normalize_rejects_bad_port():
    with pytest.raises(ProxyError):
        normalize_proxy_url("http://proxy.example.com:99999")


def test_display_name_hides_credentials():
    assert "user" not in proxy_display_name("http://user:pass@proxy.example.com:8080")
    assert "proxy.example.com:8080" in proxy_display_name("http://user:pass@proxy.example.com:8080")


def test_mask_proxy_credentials_hides_password():
    masked = mask_proxy_credentials("http://cvuygulama:ornek-sifre-1234@p.webshare.io:80")
    assert masked == "http://cvuygulama:***@p.webshare.io:80"
    assert "ornek-sifre-1234" not in masked
    # Kullanıcı adı ve ana bilgisayar korunur (panelde teşhis için gereklidir).
    assert "cvuygulama" in masked
    assert "p.webshare.io:80" in masked


def test_mask_proxy_credentials_keeps_plain_and_direct():
    assert mask_proxy_credentials("http://proxy.example.com:8080") == "http://proxy.example.com:8080"
    assert mask_proxy_credentials(DIRECT_PROXY) == DIRECT_PROXY
    assert mask_proxy_credentials("") == ""


def test_webshare_backbone_url_is_normalized_and_masked():
    """Webshare adresi havuza alınır ve API yanıtında parolası gizlenir."""
    raw = "http://cvuygulama:ornek-sifre-1234@p.webshare.io:80"
    normalized = normalize_proxy_url(raw)
    assert normalized == raw

    pool = make_pool(urls=[raw])
    state = pool.get(normalized).to_state()
    assert state.masked_url == "http://cvuygulama:***@p.webshare.io:80"
    assert "ornek-sifre-1234" not in state.masked_url
    # API durumunda parola hiçbir alanda açık dönmez; havuz anahtarı tam adresi korur.
    assert "ornek-sifre-1234" not in state.url
    assert pool.get(normalized).url == raw


# --------------------------------------------------------------------------- #
# Havuz yönetimi
# --------------------------------------------------------------------------- #
def test_add_and_remove_proxy():
    pool = make_pool()
    entry = pool.add("http://new.local:9000", label="Yeni")
    assert entry.url == "http://new.local:9000"
    assert entry.label == "Yeni"
    assert "http://new.local:9000" in pool.entries

    assert pool.remove("http://new.local:9000") is True
    assert "http://new.local:9000" not in pool.entries
    assert pool.remove("http://new.local:9000") is False


def test_add_rejects_direct():
    pool = make_pool()
    with pytest.raises(ProxyError):
        pool.add("direct")


def test_add_is_idempotent():
    pool = make_pool()
    first = pool.add("http://new.local:9000")
    second = pool.add("http://new.local:9000")
    assert first.url == second.url
    assert len([u for u in pool.entries if u != DIRECT_PROXY]) == 3


def test_env_proxies_are_marked():
    pool = make_pool()
    assert pool.entries["http://p1.local:8080"].origin == "env"
    assert pool.entries[DIRECT_PROXY].origin == "system"


# --------------------------------------------------------------------------- #
# Rotasyon stratejileri
# --------------------------------------------------------------------------- #
def test_round_robin_is_sequential():
    pool = make_pool(rotation_strategy="round_robin")
    picks = [pool.next_proxy() for _ in range(4)]
    assert picks[0] == picks[2]
    assert picks[0] != picks[1]
    assert set(picks) <= {"http://p1.local:8080", "http://p2.local:8080"}


def test_least_failures_prefers_healthier_proxy():
    pool = make_pool(rotation_strategy="least_failures")
    pool.report_failure("http://p1.local:8080", "hata")
    picks = {pool.next_proxy() for _ in range(4)}
    assert picks == {"http://p2.local:8080"}


def test_invalid_strategy_is_rejected():
    pool = make_pool()
    with pytest.raises(ProxyError):
        pool.set_rotation_strategy("random_shuffle")


def test_block_marks_proxy_unhealthy_and_counts():
    pool = make_pool()
    pool.report_block("http://p1.local:8080", 429)
    entry = pool.entries["http://p1.local:8080"]
    assert entry.healthy is False
    assert entry.blocks == 1
    assert pool.blocks == 1


def test_rotate_returns_different_proxy():
    pool = make_pool(rotation_strategy="round_robin")
    first = pool.next_proxy()
    second = pool.rotate(first, 403)
    assert second != first
    assert pool.rotations == 1


# --------------------------------------------------------------------------- #
# Doğrudan bağlantı politikası
# --------------------------------------------------------------------------- #
def test_direct_used_when_allowed():
    pool = make_pool(allow_direct=True)
    pool.report_failure("http://p1.local:8080", "x")
    pool.report_failure("http://p1.local:8080", "x")
    pool.report_failure("http://p2.local:8080", "x")
    pool.report_failure("http://p2.local:8080", "x")
    assert pool.next_proxy() == DIRECT_PROXY


def test_direct_never_used_when_disallowed():
    pool = make_pool(allow_direct=False)
    for url in ("http://p1.local:8080", "http://p2.local:8080"):
        pool.report_failure(url, "x")
        pool.report_failure(url, "x")
    with pytest.raises(ProxyError):
        pool.next_proxy()


def test_direct_not_selected_while_proxies_available():
    pool = make_pool(allow_direct=False)
    picks = {pool.next_proxy() for _ in range(6)}
    assert DIRECT_PROXY not in picks


# --------------------------------------------------------------------------- #
# Sağlık kontrolü
# --------------------------------------------------------------------------- #
def test_health_check_marks_healthy_proxy():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="ok")

    pool = make_pool()
    states = pool.health_check(transport=httpx.MockTransport(handler))
    p1 = next(state for state in states if state.url == "http://p1.local:8080")
    assert p1.healthy is True
    assert p1.success_count == 1
    assert p1.avg_latency_ms is not None


def test_health_check_marks_failing_proxy_unhealthy():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    pool = make_pool(max_consecutive_failures=1)
    states = pool.health_check(transport=httpx.MockTransport(handler))
    p1 = next(state for state in states if state.url == "http://p1.local:8080")
    assert p1.healthy is False
    assert "503" in p1.last_error


def test_validate_single_proxy():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200)

    pool = make_pool()
    state = pool.validate("http://p1.local:8080", transport=httpx.MockTransport(handler))
    assert state.healthy is True
    assert state.url == "http://p1.local:8080"


def test_validate_unknown_proxy_raises():
    pool = make_pool()
    with pytest.raises(ProxyError):
        pool.validate("http://bilinmeyen.local:1")


# --------------------------------------------------------------------------- #
# Kalıcılık
# --------------------------------------------------------------------------- #
def test_state_round_trip():
    pool = make_pool()
    pool.add("http://new.local:9000", label="Kalıcı")
    pool.report_success("http://p1.local:8080", 120)
    pool.report_block("http://p2.local:8080", 429)
    payload = pool.to_dict()

    restored = make_pool()
    restored.load_state(payload)

    assert "http://new.local:9000" in restored.entries
    assert restored.entries["http://new.local:9000"].label == "Kalıcı"
    assert restored.entries["http://p1.local:8080"].success_count == 1
    assert restored.entries["http://p2.local:8080"].blocks == 1
    assert restored.entries["http://p2.local:8080"].healthy is False


def test_load_state_keeps_env_proxy_enabled_flag():
    pool = make_pool()
    pool.toggle("http://p1.local:8080", False)
    payload = pool.to_dict()

    restored = make_pool()
    restored.load_state(payload)
    assert restored.entries["http://p1.local:8080"].enabled is False


def test_stats_aggregate():
    pool = make_pool()
    pool.report_success("http://p1.local:8080", 100)
    pool.report_success("http://p1.local:8080", 200)
    pool.report_failure("http://p2.local:8080", "x")
    stats = pool.stats()

    assert stats.total == 3  # 2 proxy + direct
    assert stats.success_count == 2
    assert stats.failure_count == 1
    assert stats.requests == 3
    assert stats.success_rate == pytest.approx(2 / 3, rel=0.01)
    assert stats.avg_latency_ms is not None


# --------------------------------------------------------------------------- #
# API uçları
# --------------------------------------------------------------------------- #
def test_api_proxy_endpoints(client):
    overview = client.get("/proxy").json()
    assert "stats" in overview
    assert overview["rotation_strategy"] in {"random", "round_robin", "least_failures"}

    added = client.post(
        "/proxy", json={"url": "http://api-test.local:9000", "label": "API", "check": False}
    )
    assert added.status_code == 200
    assert added.json()["url"] == "http://api-test.local:9000"
    assert added.json()["label"] == "API"

    listed = client.get("/proxy").json()
    assert any(p["url"] == "http://api-test.local:9000" for p in listed["proxies"])

    validated = client.post("/proxy/http://api-test.local:9000/validate")
    assert validated.status_code == 200

    removed = client.delete("/proxy/http://api-test.local:9000")
    assert removed.status_code == 200
    assert removed.json()["ok"] is True

    assert client.delete("/proxy/http://api-test.local:9000").status_code == 404


def test_api_proxy_rejects_invalid_url(client):
    response = client.post("/proxy", json={"url": "bozuk adres", "check": False})
    assert response.status_code == 400


def test_api_proxy_operations_work_with_masked_url(client):
    """Panel maskeli adresle çalışır; sunucu ham adresi çözer."""
    raw = "http://cvuygulama:ornek-sifre-1234@p.webshare.io:80"
    masked = "http://cvuygulama:***@p.webshare.io:80"

    added = client.post("/proxy", json={"url": raw, "label": "Webshare", "check": False})
    assert added.status_code == 200
    assert added.json()["masked_url"] == masked
    # Parola API yanıtında görünmez.
    assert "ornek-sifre-1234" not in added.json()["masked_url"]

    toggled = client.post(f"/proxy/{masked}/toggle?enabled=false")
    assert toggled.status_code == 200
    assert toggled.json()["enabled"] is False

    validated = client.post(f"/proxy/{masked}/validate")
    assert validated.status_code == 200

    removed = client.delete(f"/proxy/{masked}")
    assert removed.status_code == 200


def test_scraper_logs_mask_proxy_credentials(storage):
    """Proxy logları parolayı sızdırmaz."""
    from jobmatch.sources.scraper import ScrapeLogEntry, ScraperService

    scraper = ScraperService(storage=storage)
    scraper.log(
        ScrapeLogEntry(
            source="kariyer.net",
            level="error",
            message="bağlantı hatası",
            url="https://www.kariyer.net/is-ilanlari",
            proxy="http://cvuygulama:ornek-sifre-1234@p.webshare.io:80",
        )
    )
    payload = scraper.recent_logs(10)[0]
    assert "ornek-sifre-1234" not in payload["proxy"]
    assert payload["proxy"] == "http://cvuygulama:***@p.webshare.io:80"


def test_api_proxy_settings_patch(client):
    response = client.patch("/proxy/settings", json={"rotation_strategy": "round_robin", "allow_direct": False})
    assert response.status_code == 200
    payload = response.json()
    assert payload["rotation_strategy"] == "round_robin"
    assert payload["allow_direct"] is False

    invalid = client.patch("/proxy/settings", json={"rotation_strategy": "bilinmeyen"})
    assert invalid.status_code == 400


def test_api_proxy_stats_endpoint(client):
    stats = client.get("/proxy/stats").json()
    assert stats["total"] >= 1
    assert "requests" in stats


def test_proxy_added_via_api_survives_restart(storage):
    """Panelden eklenen proxy ve ayarlar yeniden başlatmada korunur."""
    from jobmatch.sources.scraper import ScraperService
    from jobmatch.api.dependencies import get_scraper

    scraper = get_scraper()
    added = scraper.add_proxy("http://kalici.local:7000", label="Kalıcı", validate=False)
    assert added.url == "http://kalici.local:7000"
    scraper.set_rotation_strategy("round_robin")
    scraper.set_allow_direct(False)

    # Yeni servis aynı depoyu okur → havuz geri yüklenir.
    yeniden = ScraperService(storage=storage)
    assert "http://kalici.local:7000" in yeniden.pool.entries
    assert yeniden.pool.entries["http://kalici.local:7000"].label == "Kalıcı"
    assert yeniden.pool.rotation_strategy == "round_robin"
    assert yeniden.pool.allow_direct is False


def test_scraper_uses_pooled_proxy_for_requests(storage):
    """Çekim istekleri havuzdaki proxy üzerinden gider (doğrudan bağlantı kapalıyken bile)."""
    from jobmatch.sources.scraper import ScraperService

    settings = load_settings()
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, html="<html><body></body></html>")

    pool = ProxyPool(
        urls=["http://havuz.local:8080"],
        health_url="https://health.test/",
        cooldown_seconds=60,
        max_consecutive_failures=2,
        timeout_seconds=1.0,
        allow_direct=False,
    )
    service = ScraperService(
        settings=settings,
        storage=storage,
        pool=pool,
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _: None,
    )
    service.fetch("https://example.test/ilan", source="kariyer.net")

    assert seen == ["https://example.test/ilan"]
    assert pool.entries["http://havuz.local:8080"].success_count == 1


def test_scraper_refuses_direct_when_no_proxy_available(storage):
    """Doğrudan bağlantı kapalıyken havuz boşsa istek atılmaz."""
    from jobmatch.sources.scraper import ScraperService

    settings = load_settings()

    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover
        raise AssertionError("Ağa istek atılmamalıydı.")

    pool = ProxyPool(urls=[], allow_direct=False, health_url="https://health.test/")
    service = ScraperService(
        settings=settings,
        storage=storage,
        pool=pool,
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _: None,
    )
    assert service.fetch("https://example.test/ilan", source="kariyer.net") is None
    assert any("Proxy seçilemedi" in entry["message"] for entry in service.recent_logs(10))
