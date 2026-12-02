"""Scraper ve proxy havuzu testleri."""
from __future__ import annotations

import httpx

from Scraper import ScraperService
from config import load_settings
from proxy_pool import DIRECT_PROXY, ProxyPool
from storage import Storage


def make_pool(**overrides) -> ProxyPool:
    params = {
        "urls": ["http://p1.local:8080", "http://p2.local:8080"],
        "health_url": "https://health.test/",
        "cooldown_seconds": 60,
        "max_consecutive_failures": 2,
        "timeout_seconds": 1.0,
    }
    params.update(overrides)
    pool = ProxyPool(**params)
    return pool


def test_pool_contains_direct_entry():
    pool = make_pool()
    assert DIRECT_PROXY in pool.entries


def test_pool_rotates_after_consecutive_failures():
    pool = make_pool()
    pool.report_failure("http://p1.local:8080", "timeout")
    assert pool.entries["http://p1.local:8080"].healthy is True
    pool.report_failure("http://p1.local:8080", "timeout")
    assert pool.entries["http://p1.local:8080"].healthy is False


def test_pool_returns_direct_when_all_unhealthy():
    pool = make_pool()
    for url in list(pool.entries):
        pool.report_failure(url, "x")
        pool.report_failure(url, "x")
    assert pool.next_proxy() == DIRECT_PROXY


def test_pool_success_resets_counter():
    pool = make_pool()
    pool.report_failure("http://p1.local:8080", "x")
    pool.report_success("http://p1.local:8080", 120)
    entry = pool.entries["http://p1.local:8080"]
    assert entry.consecutive_failures == 0
    assert entry.avg_latency_ms == 120


def test_pool_toggle_disables_proxy():
    pool = make_pool()
    state = pool.toggle("http://p1.local:8080", False)
    assert state.enabled is False
    assert "http://p1.local:8080" not in pool.available


def test_scraper_retries_and_rotates_on_403(monkeypatch):
    settings = load_settings()
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(403, text="blocked")

    pool = make_pool(urls=[])
    service = ScraperService(settings=settings, pool=pool, transport=httpx.MockTransport(handler), sleep_fn=lambda _: None)
    result = service.fetch("https://example.test/ilan", source="kariyer.net")

    assert result is None
    assert len(calls) == settings.scraper_max_retries
    assert any(entry["level"] == "warning" for entry in service.recent_logs(50))


def test_scraper_marks_proxy_unhealthy_after_repeated_blocks():
    settings = load_settings()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="slow down")

    pool = make_pool(urls=["http://p1.local:8080"], max_consecutive_failures=1)
    service = ScraperService(settings=settings, pool=pool, transport=httpx.MockTransport(handler), sleep_fn=lambda _: None)
    service.fetch("https://example.test/ilan", source="kariyer.net")

    assert pool.entries["http://p1.local:8080"].healthy is False
    assert pool.entries["http://p1.local:8080"].failure_count >= 1


def test_scraper_parses_and_dedups(monkeypatch, tmp_path):
    settings = load_settings()
    html = """
    <html><body>
      <ul>
        <li class="ilan-item">
          <h4 class="ilan-title">Backend Geliştirici</h4>
          <div class="ilan-firma">Nova</div>
          <div class="ilan-yer">İstanbul</div>
          <p class="ilan-aciklama">Python ve FastAPI ile backend geliştirme.</p>
          <a class="ilan-detay-link" href="/ilan/abc-1">İlan</a>
        </li>
      </ul>
    </body></html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, html=html)

    storage = Storage(tmp_path / "scrape.db")
    service = ScraperService(
        settings=settings,
        storage=storage,
        pool=make_pool(urls=[]),
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _: None,
    )
    jobs, run = service.scrape(sources=["kariyer.net"], live=True, limit=5)

    assert len(jobs) == 1
    assert jobs[0].title == "Backend Geliştirici"
    assert jobs[0].company == "Nova"
    assert jobs[0].content_hash
    assert run.inserted == 1

    # Aynı içerik ikinci kez geldiğinde tekilleştirilir.
    _, run2 = service.scrape(sources=["kariyer.net"], live=True, limit=5)
    assert run2.inserted == 0
    assert run2.duplicates == 1
    storage.close()


def test_scraper_does_not_call_network_when_live_disabled(monkeypatch, tmp_path):
    settings = load_settings()
    called = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover
        called["count"] += 1
        return httpx.Response(200, html="<html></html>")

    storage = Storage(tmp_path / "scrape2.db")
    service = ScraperService(
        settings=settings, storage=storage, pool=make_pool(), transport=httpx.MockTransport(handler), sleep_fn=lambda _: None
    )
    jobs, run = service.scrape(sources=["kariyer.net"], live=False, limit=5)

    assert jobs == []
    assert called["count"] == 0
    assert run.mode == "seed"
    storage.close()


def test_linkedin_disabled_by_default(monkeypatch):
    settings = load_settings()
    service = ScraperService(settings=settings, pool=make_pool(), sleep_fn=lambda _: None)
    allowed = service.allowed_sources()
    assert "linkedin" not in allowed
