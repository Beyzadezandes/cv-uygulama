"""Scraper ve proxy havuzu testleri."""
from __future__ import annotations

import httpx

from jobmatch.sources.scraper import ScraperService
from jobmatch.core.config import load_settings
from jobmatch.sources.proxy_pool import DIRECT_PROXY, ProxyPool
from jobmatch.core.storage import Storage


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


# --------------------------------------------------------------------------- #
# API kaynakları, tekilleştirme, robots.txt ve gizli anahtar koruması
# --------------------------------------------------------------------------- #
import json



def _service(storage, monkeypatch, handler, sources="remotive", **env):
    monkeypatch.setenv("SCRAPER_LIVE_ENABLED", "true")
    monkeypatch.setenv("SCRAPER_SOURCES", sources)
    monkeypatch.setenv("SCRAPER_MIN_DELAY_SECONDS", "0")
    monkeypatch.setenv("SCRAPER_MAX_DELAY_SECONDS", "0")
    monkeypatch.setenv("SCRAPER_BACKOFF_BASE_SECONDS", "0")
    monkeypatch.setenv("SCRAPER_SOURCE_INTERVALS", "false")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return ScraperService(
        settings=load_settings(),
        storage=storage,
        pool=make_pool(urls=[]),
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _: None,
    )


def _remotive_payload(count=5):
    return {
        "jobs": [
            {"id": i, "url": f"https://remotive.com/j/{i}", "title": f"Python Dev {i}",
             "company_name": "Acme", "description": "<p>FastAPI</p>"}
            for i in range(1, count + 1)
        ]
    }


def test_api_source_inserts_then_dedups_and_returns_only_new(tmp_path, monkeypatch):
    storage = Storage(tmp_path / "api.db")
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return httpx.Response(200, json=_remotive_payload(5))

    service = _service(storage, monkeypatch, handler)
    jobs, run = service.scrape(query="python", limit=3)
    assert len(jobs) == 3 and run.inserted == 3
    assert all("robots.txt" not in url for url in requested)  # API için robots.txt gerekmez

    jobs2, run2 = service.scrape(query="python", limit=5)
    assert run2.inserted == 2 and run2.duplicates == 3
    # Dönen her ilan veritabanında vardır (yetim kimlik yok).
    assert all(storage.get_job(job.id) is not None for job in jobs2)
    storage.close()


def test_scrape_splits_limit_between_sources(tmp_path, monkeypatch):
    storage = Storage(tmp_path / "split.db")

    def handler(request: httpx.Request) -> httpx.Response:
        if "remotive" in str(request.url):
            return httpx.Response(200, json=_remotive_payload(10))
        data = [
            {"slug": f"a{i}", "title": f"Dev {i}", "company_name": "C", "url": f"https://a/{i}",
             "tags": [], "job_types": [], "location": "X", "description": "d"}
            for i in range(10)
        ]
        return httpx.Response(200, json={"data": data})

    service = _service(storage, monkeypatch, handler, sources="remotive,arbeitnow")
    jobs, _ = service.scrape(limit=4)
    counts: dict[str, int] = {}
    for job in jobs:
        counts[job.source] = counts.get(job.source, 0) + 1
    assert counts == {"remotive": 2, "arbeitnow": 2}
    storage.close()


def test_jooble_without_key_is_skipped_and_reported(tmp_path, monkeypatch):
    storage = Storage(tmp_path / "jb.db")
    service = _service(storage, monkeypatch, lambda r: httpx.Response(200, json={"jobs": []}), sources="jooble")
    jobs, run = service.scrape(sources=["jooble"], limit=5)
    assert jobs == []
    assert any("API anahtarı" in message for message in run.errors)
    storage.close()


def test_jooble_key_never_appears_in_logs(tmp_path, monkeypatch):
    storage = Storage(tmp_path / "jb2.db")
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        body = {"jobs": [{"title": "Yazılım Geliştirici", "link": "https://tr.jooble.org/d/1",
                          "company": "A", "location": "İstanbul", "snippet": "python", "id": 1}]}
        return httpx.Response(200, json=body)

    service = _service(storage, monkeypatch, handler, sources="jooble", JOOBLE_API_KEY="SUPERSECRET")
    jobs, _ = service.scrape(sources=["jooble"], query="python", limit=5)
    assert len(jobs) == 1
    assert seen[0].method == "POST" and "SUPERSECRET" in str(seen[0].url)
    assert "SUPERSECRET" not in json.dumps(service.recent_logs(100), ensure_ascii=False)
    storage.close()


def test_invalid_api_key_fails_fast_without_retries(tmp_path, monkeypatch):
    storage = Storage(tmp_path / "jb3.db")
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(401, text="yetkisiz")

    service = _service(storage, monkeypatch, handler, sources="jooble", JOOBLE_API_KEY="bad")
    jobs, run = service.scrape(sources=["jooble"], limit=5)
    assert jobs == [] and len(calls) == 1 and run.status == "failed"
    storage.close()


def test_not_found_is_not_retried(tmp_path, monkeypatch):
    storage = Storage(tmp_path / "nf.db")
    calls: list[int] = []
    service = _service(
        storage, monkeypatch, lambda r: (calls.append(1), httpx.Response(404, text="yok"))[1]
    )
    service.scrape(limit=3)
    assert len(calls) == 1
    storage.close()


HTML_LISTING = """
<ul><li class="ilan-item"><h4 class="ilan-title">Backend Geliştirici</h4>
<div class="ilan-firma">Nova</div><div class="ilan-yer">İstanbul</div>
<p class="ilan-aciklama">Python ve FastAPI</p><a class="ilan-detay-link" href="/ilan/abc-1">İlan</a></li></ul>
"""


def test_robots_txt_disallow_blocks_html_sources(tmp_path, monkeypatch):
    storage = Storage(tmp_path / "robots.db")

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url).endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nDisallow: /is-ilanlari")
        return httpx.Response(200, html=HTML_LISTING)

    service = _service(storage, monkeypatch, handler, sources="kariyer.net")
    jobs, run = service.scrape(sources=["kariyer.net"], limit=5)
    assert jobs == []
    assert any("robots.txt" in message for message in run.errors)
    storage.close()

    storage = Storage(tmp_path / "robots2.db")
    service = _service(storage, monkeypatch, handler, sources="kariyer.net", SCRAPER_RESPECT_ROBOTS="false")
    jobs, _ = service.scrape(sources=["kariyer.net"], limit=5)
    assert len(jobs) == 1
    storage.close()


def test_html_fallback_parser_finds_job_links_when_selectors_break():
    from jobmatch.sources.html_sources import parse_html

    html = (
        '<div><a href="/is-ilani/python-gelistirici-123">Python Geliştirici - Acme</a>'
        '<a href="/is-ilanlari">Tüm ilanlar</a><a href="#">x</a></div>'
    )
    jobs = parse_html("kariyer.net", html, "https://www.kariyer.net/is-ilanlari")
    assert [job["title"] for job in jobs] == ["Python Geliştirici - Acme"]
    assert jobs[0]["apply_url"] == "https://www.kariyer.net/is-ilani/python-gelistirici-123"
