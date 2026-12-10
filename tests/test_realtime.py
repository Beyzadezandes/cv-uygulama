"""Gerçek zamanlı entegrasyon: istek aralığı, proxy yedeği, yerinde güncelleme, demo temizliği.

Ağ kullanılmaz; tüm istekler httpx.MockTransport ile taklit edilir.
"""
from __future__ import annotations

import httpx
import pytest

from jobmatch.automation.collector import AutoCollector
from jobmatch.core.config import load_settings
from jobmatch.core.models import AutoCollectConfig
from jobmatch.sources.proxy_pool import ProxyPool
from jobmatch.sources.scraper import ScraperService
from jobmatch.demo_data import seed_if_empty
from jobmatch.core.storage import Storage
from jobmatch.core.utils import job_fingerprint


def _env(monkeypatch, sources="remotive", intervals="true", **extra):
    monkeypatch.setenv("SCRAPER_LIVE_ENABLED", "true")
    monkeypatch.setenv("SCRAPER_SOURCES", sources)
    monkeypatch.setenv("SCRAPER_MIN_DELAY_SECONDS", "0")
    monkeypatch.setenv("SCRAPER_MAX_DELAY_SECONDS", "0")
    monkeypatch.setenv("SCRAPER_BACKOFF_BASE_SECONDS", "0")
    monkeypatch.setenv("SCRAPER_SOURCE_INTERVALS", intervals)
    for key, value in extra.items():
        monkeypatch.setenv(key, value)
    return load_settings()


def _service(settings, storage, handler, proxies=()):
    pool = ProxyPool(
        urls=list(proxies), health_url="https://health.test/", cooldown_seconds=60,
        max_consecutive_failures=3, timeout_seconds=1.0, allow_direct=settings.proxy_allow_direct,
    )
    return ScraperService(
        settings=settings, storage=storage, pool=pool,
        transport=httpx.MockTransport(handler), sleep_fn=lambda _: None,
    )


def _remotive(count, desc="FastAPI"):
    return {"jobs": [
        {"id": i, "url": f"https://remotive.com/j/{i}", "title": f"Python Dev {i}",
         "company_name": "Acme", "description": f"<p>{desc}</p>"}
        for i in range(1, count + 1)
    ]}


@pytest.fixture()
def db(tmp_path):
    return Storage(str(tmp_path / "rt.db"))


def test_interval_gating_makes_no_network_call(db, monkeypatch):
    settings = _env(monkeypatch)
    calls = []

    def handler(request):
        calls.append(request.url)
        return httpx.Response(200, json=_remotive(3))

    svc = _service(settings, db, handler)
    jobs, run = svc.scrape(query="python", limit=5)
    assert len(calls) == 1 and run.inserted == 3

    _, run = svc.scrape(query="python", limit=5)
    assert len(calls) == 1, "aralık dolmadan ağa çıkılmamalı"
    assert any("önbellekten" in n for n in run.notes)
    assert run.status == "ok"

    # Servis yeniden kurulsa da kalıcı kayıt sayesinde aralığa uyulur.
    svc2 = _service(settings, db, handler)
    _, run = svc2.scrape(query="python", limit=5)
    assert len(calls) == 1
    assert any("aralığı dolmadı" in n for n in run.notes)


def test_known_jobs_are_updated_in_place(db, monkeypatch):
    settings = _env(monkeypatch, intervals="false")
    state = {"desc": "bir"}
    svc = _service(settings, db, lambda r: httpx.Response(200, json=_remotive(2, state["desc"])))
    svc.scrape(query="x", limit=5)
    before = db.find_job_by_external("remotive", "remotive:1")

    state["desc"] = "iki güncellenmiş açıklama"
    jobs, run = svc.scrape(query="x", limit=5)
    after = db.find_job_by_external("remotive", "remotive:1")

    assert jobs == [] and run.inserted == 0 and run.updated == 2
    assert "güncellenmiş" in after.description and after.description != before.description
    assert after.updated_at
    assert len(svc.last_updated_job_ids) == 2
    assert len(db.list_jobs()) == 2, "kayıt çoğalmamalı"
    assert before.last_seen_at, "yeni ilanın görülme zamanı boş kalmamalı"

    _, run = svc.scrape(query="x", limit=5)
    assert run.updated == 0 and run.duplicates == 2


def test_single_request_serves_several_queries(db, monkeypatch):
    settings = _env(monkeypatch, sources="arbeitnow")
    calls = []

    def handler(request):
        calls.append(request.url)
        return httpx.Response(200, json={"data": [
            {"slug": "a", "title": "Python Backend", "company_name": "N", "url": "https://a/1",
             "tags": ["python"], "job_types": [], "location": "Berlin", "description": "py"},
            {"slug": "b", "title": "Data Analyst", "company_name": "N", "url": "https://a/2",
             "tags": ["sql"], "job_types": [], "location": "Wien", "description": "sql"},
        ]})

    svc = _service(settings, db, handler)
    first, _ = svc.scrape(query="python", limit=5)
    second, _ = svc.scrape(query="sql", limit=5)
    assert len(calls) == 1
    assert [j.title for j in first] == ["Python Backend"]
    assert [j.title for j in second] == ["Data Analyst"]


def test_proxy_fallback_after_direct_failures(db, monkeypatch):
    settings = _env(monkeypatch)
    seen = []

    def handler(request):
        seen.append(1)
        if len(seen) <= 3:
            return httpx.Response(429, text="slow down")
        return httpx.Response(200, json=_remotive(2))

    svc = _service(settings, db, handler, proxies=["http://p1.local:8080"])
    jobs, run = svc.scrape(query="python", limit=5)
    assert len(jobs) == 2
    assert any("proxy üzerinden yeniden" in n for n in run.notes)


def test_proxy_fallback_hints_when_no_proxy_configured(db, monkeypatch):
    settings = _env(monkeypatch)
    svc = _service(settings, db, lambda r: httpx.Response(429, text="slow"))
    jobs, run = svc.scrape(query="python", limit=5)
    assert jobs == []
    assert any("PROXY_URLS" in n for n in run.notes)


def test_auth_error_is_not_retried_through_proxy(db, monkeypatch):
    settings = _env(monkeypatch)
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(401, text="no")

    svc = _service(settings, db, handler, proxies=["http://p1.local:8080"])
    jobs, _ = svc.scrape(query="python", limit=5)
    assert jobs == [] and len(calls) == 1, "401 proxy ile tekrar denenmemeli"


def test_proxy_fallback_can_be_disabled(db, monkeypatch):
    settings = _env(monkeypatch, SCRAPER_PROXY_FALLBACK="false")
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(429, text="slow")

    svc = _service(settings, db, handler, proxies=["http://p1.local:8080"])
    svc.scrape(query="python", limit=5)
    assert all(call for call in calls)
    assert not any("proxy üzerinden yeniden" in n for n in svc.scrape(query="python", limit=5)[1].notes)


def test_demo_data_is_seeded_once(tmp_path):
    store = Storage(str(tmp_path / "seed.db"))
    assert seed_if_empty(store)
    assert store.list_jobs()
    store.delete_demo_jobs()
    seed_if_empty(store)
    assert store.list_jobs() == [], "temizlenen demo ilanlar yeniden gelmemeli"
    seed_if_empty(store, force=True)
    assert store.list_jobs(), "force=True elle yüklemeye izin vermeli"


def test_collector_purges_demo_and_reanalyzes_changed_jobs(db, monkeypatch):
    settings = _env(monkeypatch, intervals="false")
    seed_if_empty(db)
    assert db.list_jobs()
    state = {"desc": "Python FastAPI SQL backend geliştirme"}
    svc = _service(settings, db, lambda r: httpx.Response(200, json=_remotive(2, state["desc"])))
    collector = AutoCollector(storage=db, settings=settings, scraper_factory=lambda: svc)
    collector.update_config(AutoCollectConfig(
        enabled=False, live=True, analyze=True, select=True, limit=10, query="python",
    ))

    run1 = collector.run_once("manual")
    jobs = db.list_jobs(limit=500)
    assert run1.inserted == 2 and len(jobs) == 2 and all(not j.is_demo for j in jobs)
    assert any("demo ilan temizlendi" in n for n in run1.notes)
    first = {j.id: db.latest_analysis(j.id).id for j in jobs}

    state["desc"] = "Java Spring Kafka mikroservis geliştirme"
    run2 = collector.run_once("manual")
    assert run2.inserted == 0 and run2.updated == 2
    assert all(db.latest_analysis(j.id).id != first[j.id] for j in db.list_jobs())

    run3 = collector.run_once("manual")
    assert run3.updated == 0 and run3.analyzed == 0, "değişiklik yoksa yeniden analiz yok"
    assert db.list_scrape_runs()[0].notes is not None


def test_analysis_records_job_fingerprint(db, monkeypatch):
    settings = _env(monkeypatch, intervals="false")
    svc = _service(settings, db, lambda r: httpx.Response(200, json=_remotive(1)))
    jobs, _ = svc.scrape(query="python", limit=3)
    from jobmatch.cv.analyzer import analyze_job
    from jobmatch.demo_data import seed_if_empty as _seed

    _seed(db)
    cv = db.get_base_cv("base")
    analysis = db.insert_analysis(analyze_job(cv, jobs[0]))
    assert analysis.job_hash == job_fingerprint(jobs[0].title, jobs[0].company, jobs[0].location, jobs[0].description)


def test_old_database_is_migrated(tmp_path):
    import sqlite3

    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE job_postings (id TEXT PRIMARY KEY, source TEXT, external_id TEXT, title TEXT,
            company TEXT, location TEXT, employment_type TEXT, apply_url TEXT, description TEXT,
            content_hash TEXT, status TEXT, created_at TEXT, is_demo INTEGER DEFAULT 0);
        INSERT INTO job_postings (id, source, external_id, title, company, location, employment_type,
            apply_url, description, content_hash, status, created_at, is_demo)
            VALUES ('job_x', 's', '', 'Eski ilan', '', '', '', '', '', '', 'new',
                    '2026-01-01T00:00:00+00:00', 0);
        """
    )
    conn.commit()
    conn.close()

    store = Storage(str(path))
    job = store.get_job("job_x")
    assert job is not None and job.last_seen_at == "2026-01-01T00:00:00+00:00"
    cols = {row[1] for row in store._conn.execute("PRAGMA table_info(job_analyses)").fetchall()}
    assert "job_hash" in cols


def test_keyed_api_quota_429_cools_down_without_retry(db, monkeypatch):
    """Jooble gibi anahtarlı kaynak kota dolunca (429) aynı turda ve sonraki turlarda ısrar etmez."""
    settings = _env(monkeypatch, SCRAPER_SOURCES="jooble", JOOBLE_API_KEY="test-key-123")
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(429, json={"message": "Daily request limit exceeded"})

    svc = _service(settings, db, handler, proxies=["http://p1.local:8080"])
    jobs, run = svc.scrape(query="python", limit=5)
    assert jobs == []
    assert len(calls) == 1, "429 aynı istekte veya proxy ile yeniden denenmemeli"
    assert all("test-key-123" not in note for note in run.notes)

    jobs, run = svc.scrape(query="java", limit=5)
    assert len(calls) == 1, "dinlenme süresince başka sorguyla da ağa çıkılmamalı"
    assert any("istek sınırı doldu" in note for note in run.notes)
