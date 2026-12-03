"""Otomatik ilan toplama ve CV'ye uygunluğa göre seçim testleri."""
from __future__ import annotations

import json

import httpx

from jobmatch.core.models import (
    AutoCollectConfig,
    JobPosting,
)
from jobmatch.demo_data import DEMO_BASE_CV


def make_job(**overrides) -> JobPosting:
    data = {
        "source": "kariyer.net",
        "external_id": "sel-1",
        "title": "Backend Geliştirici (Python)",
        "company": "Nova",
        "location": "İstanbul",
        "employment_type": "Tam Zamanlı",
        "description": (
            "Python ve FastAPI ile backend servisleri geliştirecek mühendis arıyoruz. "
            "PostgreSQL ve Docker deneyimi beklenir."
        ),
    }
    data.update(overrides)
    return JobPosting(**data)


def make_unrelated_job() -> JobPosting:
    return make_job(
        external_id="sel-2",
        title="IT Destek Uzmanı",
        company="Sağlık Kurumu",
        description=(
            "Kurum içi bilgisayar ve yazıcı desteği verecek IT Destek Uzmanı aranmaktadır. "
            "Windows işletim sistemi, Active Directory yönetimi ve kullanıcı teknik desteği "
            "konusunda deneyim beklenir."
        ),
    )


# --------------------------------------------------------------------------- #
# Yerel seçim
# --------------------------------------------------------------------------- #
def test_local_selection_ranks_by_fit():
    from jobmatch.automation.selection import select_jobs

    jobs = [make_unrelated_job(), make_job()]
    selections, provider, model = select_jobs(
        DEMO_BASE_CV, jobs, {}, provider="local", min_score=60, review_score=40
    )

    assert provider == "local"
    assert len(selections) == 2
    best = selections[0]
    assert best.job_id == jobs[1].id
    assert best.verdict == "selected"
    assert best.rank == 1
    assert best.reasons
    assert "Python" in best.matched_skills


def test_local_selection_rejects_unrelated_job():
    from jobmatch.automation.selection import select_jobs

    jobs = [make_unrelated_job()]
    selections, _, _ = select_jobs(
        DEMO_BASE_CV, jobs, {}, provider="local", min_score=60, review_score=40
    )

    assert selections[0].verdict == "rejected"
    assert selections[0].match_score < 40
    assert "Active Directory" in selections[0].gap_skills


def test_selection_thresholds_produce_review_bucket():
    from jobmatch.automation.selection import select_jobs

    jobs = [make_job()]
    # Eşik puanın üzerine çıkarılır → ilan "review" kovasına düşer.
    selections, _, _ = select_jobs(
        DEMO_BASE_CV, jobs, {}, provider="local", min_score=100, review_score=30
    )
    assert selections[0].match_score < 100
    assert selections[0].verdict == "review"


def test_selection_never_claims_skills_absent_from_base_cv():
    from jobmatch.automation.selection import select_jobs

    jobs = [make_job()]
    selections, _, _ = select_jobs(
        DEMO_BASE_CV, jobs, {}, provider="local", min_score=0, review_score=0
    )
    for selection in selections:
        for skill in selection.matched_skills:
            assert skill in DEMO_BASE_CV.skills or skill in {
                "Linux",
                "Windows",
            }, f"{skill} Ana CV'de yok"


# --------------------------------------------------------------------------- #
# CrowdAI seçimi
# --------------------------------------------------------------------------- #
def _settings(monkeypatch):
    from jobmatch.core.config import load_settings

    monkeypatch.setenv("CROWDAI_API_KEY", "test-key")
    monkeypatch.setenv("CROWDAI_BASE_URL", "https://crowdai.test.local/v1")
    monkeypatch.setenv("CROWDAI_MODEL", "crowdai-test")
    return load_settings()


def test_crowdai_selection_respects_offered_jobs_only(monkeypatch):
    from jobmatch.integrations.crowdai import CrowdAIClient
    from jobmatch.automation.selection import select_jobs

    settings = _settings(monkeypatch)
    jobs = [make_job()]

    def handler(request: httpx.Request) -> httpx.Response:
        payload = {
            "selections": [
                {
                    "job_id": "hayali-ilan",
                    "verdict": "selected",
                    "reason": "Uydurma ilan",
                    "matched_skills": [],
                    "gap_skills": [],
                },
                {
                    "job_id": jobs[0].id,
                    "verdict": "selected",
                    "reason": "Ana CV'deki Python ve FastAPI deneyimi doğrudan örtüşüyor.",
                    "matched_skills": ["Python", "FastAPI"],
                    "gap_skills": ["Kubernetes"],
                },
            ]
        }
        return httpx.Response(
            200,
            json={
                "model": "crowdai-test",
                "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
            },
        )

    client = CrowdAIClient(settings=settings, transport=httpx.MockTransport(handler))
    selections, provider, model = select_jobs(
        DEMO_BASE_CV, jobs, {}, provider="crowdai", min_score=1, review_score=0, client=client
    )

    assert provider == "crowdai"
    assert len(selections) == 1
    assert selections[0].job_id == jobs[0].id
    assert selections[0].verdict == "selected"
    assert "hayali-ilan" not in {item.job_id for item in selections}


def test_crowdai_cannot_promote_low_scoring_job(monkeypatch):
    """Model 'selected' dese bile düşük puanlı ilan 'selected' olamaz."""
    from jobmatch.integrations.crowdai import CrowdAIClient
    from jobmatch.automation.selection import select_jobs

    settings = _settings(monkeypatch)
    jobs = [make_unrelated_job()]

    def handler(request: httpx.Request) -> httpx.Response:
        payload = {
            "selections": [
                {
                    "job_id": jobs[0].id,
                    "verdict": "selected",
                    "reason": "Model eşleşme uydurdu.",
                    "matched_skills": ["Kubernetes", "Active Directory"],
                    "gap_skills": [],
                }
            ]
        }
        return httpx.Response(
            200,
            json={
                "model": "crowdai-test",
                "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
            },
        )

    client = CrowdAIClient(settings=settings, transport=httpx.MockTransport(handler))
    selections, _, _ = select_jobs(
        DEMO_BASE_CV, jobs, {}, provider="crowdai", min_score=60, review_score=40, client=client
    )

    assert selections[0].verdict == "rejected"
    # Modelin uydurduğu yetkinlikler Ana CV'de doğrulanmadığı için eşleşmeye girmez.
    assert "Kubernetes" not in selections[0].matched_skills


def test_crowdai_reason_with_unverifiable_skill_is_flagged(monkeypatch):
    """Model gerekçesi CV dışı yetkinlik uydurursa gerekçe reddedilir."""
    from jobmatch.integrations.crowdai import CrowdAIClient
    from jobmatch.automation.selection import select_jobs

    settings = _settings(monkeypatch)
    jobs = [make_job()]

    def handler(request: httpx.Request) -> httpx.Response:
        payload = {
            "selections": [
                {
                    "job_id": jobs[0].id,
                    "verdict": "review",
                    "reason": "Adayın SAP deneyimi ilanın beklentilerini karşılıyor.",
                    "matched_skills": ["Python"],
                    "gap_skills": [],
                }
            ]
        }
        return httpx.Response(
            200,
            json={
                "model": "crowdai-test",
                "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
            },
        )

    client = CrowdAIClient(settings=settings, transport=httpx.MockTransport(handler))
    selections, _, _ = select_jobs(
        DEMO_BASE_CV, jobs, {}, provider="crowdai", min_score=60, review_score=40, client=client
    )

    reasons = " ".join(selections[0].reasons)
    assert "SAP deneyimi ilanın" not in reasons
    assert "doğrulanamadı" in reasons


def test_crowdai_selection_falls_back_to_local_on_error(monkeypatch):
    from jobmatch.integrations.crowdai import CrowdAIClient
    from jobmatch.automation.selection import select_jobs

    settings = _settings(monkeypatch)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    client = CrowdAIClient(settings=settings, transport=httpx.MockTransport(handler))
    selections, provider, _ = select_jobs(
        DEMO_BASE_CV, [make_job()], {}, provider="auto", min_score=60, review_score=40, client=client
    )
    assert provider == "local"
    assert selections


# --------------------------------------------------------------------------- #
# Otomatik toplayıcı
# --------------------------------------------------------------------------- #
def test_collector_config_round_trip(storage):
    from jobmatch.automation.collector import AutoCollector

    collector = AutoCollector(storage=storage)
    assert collector.config().enabled is False

    collector.update_config(
        AutoCollectConfig(
            enabled=False,
            interval_minutes=15,
            sources=["kariyer.net"],
            query="python",
            limit=10,
            min_score=55,
            review_score=30,
        )
    )
    stored = collector.config()
    assert stored.interval_minutes == 15
    assert stored.sources == ["kariyer.net"]
    assert stored.min_score == 55
    assert stored.query == "python"


def test_collector_uses_env_defaults_when_nothing_stored(storage, monkeypatch):
    """Kayıtlı ayar yokken ortam değişkenleri varsayılan olarak kullanılır."""
    from jobmatch.automation.collector import AutoCollector
    from jobmatch.core.config import load_settings

    monkeypatch.setenv("AUTO_COLLECT_INTERVAL_MINUTES", "45")
    monkeypatch.setenv("AUTO_COLLECT_QUERY", "python")
    monkeypatch.setenv("AUTO_COLLECT_MIN_SCORE", "70")
    monkeypatch.setenv("AUTO_COLLECT_REVIEW_SCORE", "35")
    monkeypatch.setenv("AUTO_COLLECT_LIVE", "false")
    monkeypatch.setenv("AUTO_COLLECT_ENABLED", "false")

    collector = AutoCollector(storage=storage, settings=load_settings())
    config = collector.config()
    assert config.interval_minutes == 45
    assert config.query == "python"
    assert config.min_score == 70
    assert config.review_score == 35
    assert config.live is False
    assert config.enabled is False


def test_collector_live_requires_env_switch(storage, monkeypatch):
    """Panelde canlı çekim açık olsa bile SCRAPER_LIVE_ENABLED=false ise çekilmez."""
    from jobmatch.automation.collector import AutoCollector
    from jobmatch.core.config import load_settings

    monkeypatch.setenv("SCRAPER_LIVE_ENABLED", "false")
    collector = AutoCollector(storage=storage, settings=load_settings())
    collector.update_config(AutoCollectConfig(enabled=False, live=True, limit=5))

    run = collector.run_once(trigger="manual")
    assert run.mode == "seed"
    assert run.fetched == 0
    assert any("SCRAPER_LIVE_ENABLED=false" in message for message in run.errors)


def test_collector_run_records_history_and_selects(storage):
    from jobmatch.automation.collector import AutoCollector

    collector = AutoCollector(storage=storage)
    collector.update_config(
        AutoCollectConfig(enabled=False, live=False, analyze=True, select=True, limit=10)
    )
    run = collector.run_once(trigger="manual")

    assert run.id
    assert run.trigger == "manual"
    assert run.finished_at
    assert run.status in {"ok", "partial", "failed"}

    runs = storage.list_scrape_runs()
    assert runs and runs[0].id == run.id


def test_collector_run_selects_jobs_against_base_cv(storage):
    """Otomatik döngü, toplanan ilanları CV'ye göre seçer ve uymayanları atlar."""
    from jobmatch.automation.collector import AutoCollector

    collector = AutoCollector(storage=storage)
    collector.update_config(
        AutoCollectConfig(
            enabled=False, live=False, analyze=True, select=True, limit=50, min_score=60, review_score=40
        )
    )
    collector.run_once(trigger="manual")

    selections = storage.list_selections(limit=100)
    assert selections, "Seçim kaydı oluşmalı"
    for selection in selections:
        assert selection.verdict in {"selected", "review", "rejected"}

    # Uyumlu olmayan ilanlar 'skipped' olarak işaretlenir.
    unrelated = [job for job in storage.list_jobs() if job.title == "IT Destek Uzmanı"]
    if unrelated:
        assert storage.get_job(unrelated[0].id).status == "skipped"


def test_collector_start_stop_lifecycle(storage):
    from jobmatch.automation.collector import AutoCollector

    collector = AutoCollector(storage=storage)
    collector.update_config(AutoCollectConfig(enabled=True, interval_minutes=60))
    assert collector.running is True
    collector.stop()
    assert collector.running is False

    collector.update_config(AutoCollectConfig(enabled=False))
    assert collector.running is False


def test_collector_status_shape(storage):
    from jobmatch.automation.collector import AutoCollector

    collector = AutoCollector(storage=storage)
    status = collector.status()
    assert status.config is not None
    assert isinstance(status.runs, list)


# --------------------------------------------------------------------------- #
# API uçları
# --------------------------------------------------------------------------- #
def test_api_select_jobs(client):
    response = client.post(
        "/select-jobs", json={"all": True, "limit": 50, "min_score": 60, "review_score": 40}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["selected_count"] + payload["review_count"] + payload["rejected_count"] == len(
        payload["selections"]
    )
    for selection in payload["selections"]:
        assert selection["verdict"] in {"selected", "review", "rejected"}
        assert 0 <= selection["match_score"] <= 100


def test_api_select_jobs_marks_unrelated_as_skipped(client):
    client.post("/select-jobs", json={"all": True, "limit": 50, "min_score": 60, "review_score": 40})
    jobs = client.get("/jobs?limit=100").json()
    unrelated = next((job for job in jobs if job["title"] == "IT Destek Uzmanı"), None)
    if unrelated:
        assert unrelated["status"] == "skipped"


def test_api_selections_endpoints(client):
    client.post("/select-jobs", json={"all": True, "limit": 50})
    selections = client.get("/selections").json()
    assert selections

    job_id = selections[0]["job_id"]
    single = client.get(f"/selections/{job_id}").json()
    assert single["job_id"] == job_id

    assert client.get("/selections/bilinmeyen").status_code == 404


def test_api_jobs_include_selection(client):
    client.post("/select-jobs", json={"all": True, "limit": 50})
    jobs = client.get("/jobs?limit=100").json()
    assert any(job.get("selection") for job in jobs)


def test_api_auto_collect_endpoints(client):
    status = client.get("/auto-collect").json()
    assert status["config"]["enabled"] is False
    assert isinstance(status["runs"], list)

    updated = client.put(
        "/auto-collect",
        json={
            "enabled": False,
            "interval_minutes": 45,
            "sources": ["kariyer.net", "iskur"],
            "limit": 15,
            "live": False,
            "analyze": True,
            "select": True,
            "min_score": 65,
            "review_score": 35,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["config"]["interval_minutes"] == 45
    assert updated.json()["config"]["sources"] == ["kariyer.net", "iskur"]

    run = client.post("/auto-collect/run").json()
    assert run["id"]
    assert run["trigger"] == "manual"

    runs = client.get("/auto-collect/runs").json()
    assert runs and runs[0]["id"] == run["id"]


def test_api_openapi_contains_automation_endpoints(client):
    schema = client.get("/openapi.json").json()
    for endpoint in ("/select-jobs", "/auto-collect", "/auto-collect/run", "/selections"):
        assert endpoint in schema["paths"]


# --------------------------------------------------------------------------- #
# Düzeltme regresyonları: yetim ilan, durum koruması, ilk tur, CV'den sorgu
# --------------------------------------------------------------------------- #
def _live_collector(storage, monkeypatch, payload):
    import httpx

    from jobmatch.automation.collector import AutoCollector
    from jobmatch.core.config import load_settings
    from jobmatch.sources.scraper import ScraperService

    from jobmatch.sources.proxy_pool import ProxyPool

    monkeypatch.setenv("SCRAPER_LIVE_ENABLED", "true")
    monkeypatch.setenv("SCRAPER_SOURCES", "remotive")
    monkeypatch.setenv("SCRAPER_MIN_DELAY_SECONDS", "0")
    monkeypatch.setenv("SCRAPER_MAX_DELAY_SECONDS", "0")
    monkeypatch.setenv("SCRAPER_SOURCE_INTERVALS", "false")
    settings = load_settings()
    service = ScraperService(
        settings=settings,
        storage=storage,
        pool=ProxyPool(
            urls=[], health_url="https://health.test/", cooldown_seconds=60,
            max_consecutive_failures=2, timeout_seconds=1.0,
        ),
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload)),
        sleep_fn=lambda _: None,
    )
    return AutoCollector(storage=storage, settings=settings, scraper_factory=lambda: service)


def test_collector_live_run_analyzes_new_jobs_and_survives_duplicates(storage, monkeypatch):
    payload = {
        "jobs": [
            {"id": i, "url": f"https://remotive.com/j/{i}", "title": f"Python Backend Developer {i}",
             "company_name": "Acme", "description": "<p>Python FastAPI SQL backend</p>"}
            for i in range(1, 4)
        ]
    }
    collector = _live_collector(storage, monkeypatch, payload)
    collector.update_config(
        AutoCollectConfig(enabled=False, live=True, analyze=True, select=True, limit=10, query="python")
    )

    first = collector.run_once(trigger="manual")
    # Yeni 3 ilan + analiz bekleyen demo ilanlar analiz edilir.
    assert first.inserted == 3 and first.analyzed >= 3
    inserted = [job for job in storage.list_jobs(limit=500) if job.source == "remotive"]
    assert len(inserted) == 3
    assert all(storage.latest_analysis(job.id) is not None for job in inserted)

    # Aynı ilanlar yeniden geldiğinde (eskiden yetim kimlik + FK hatası) hata vermez.
    second = collector.run_once(trigger="manual")
    assert second.inserted == 0 and second.duplicates == 3
    assert not any("Seçim hatası" in message for message in second.errors)


def test_selection_never_overrides_progressed_jobs(storage, demo_job):
    storage.set_job_status(demo_job.id, "approved")
    assert storage.set_job_status_if(demo_job.id, "skipped", ["new", "analyzed"]) is False
    assert storage.get_job(demo_job.id).status == "approved"

    storage.set_job_status(demo_job.id, "analyzed")
    assert storage.set_job_status_if(demo_job.id, "skipped", ["new", "analyzed"]) is True
    assert storage.get_job(demo_job.id).status == "skipped"


def test_job_known_matches_external_id_or_hash(storage, demo_job):
    assert storage.job_known(demo_job.source, demo_job.external_id) is True
    assert storage.job_known("baska", "yok", demo_job.content_hash) is True
    assert storage.job_known("baska", "yok", "yok") is False


def test_collector_does_not_derive_queries_from_demo_cv(storage):
    from jobmatch.automation.collector import AutoCollector

    collector = AutoCollector(storage=storage)
    assert storage.get_base_cv("base").is_demo is True
    assert collector._queries(AutoCollectConfig(query="")) == [""]
    assert collector._queries(AutoCollectConfig(query="  go  ")) == ["go"]

    cv = storage.get_base_cv("base")
    cv.is_demo = False
    storage.save_base_cv(cv)
    derived = collector._queries(AutoCollectConfig(query=""))
    assert 1 <= len(derived) <= 3 and all(item for item in derived)
    # Ayarlı sorgu CV'den türetilenlerin yerine geçmez, yanlarına eklenir.
    combined = collector._queries(AutoCollectConfig(query="bilişim, kamu"))
    assert combined == derived + ["bilişim", "kamu"]


def test_collector_first_round_runs_soon_after_start(storage, monkeypatch):
    from jobmatch.automation.collector import AutoCollector

    collector = AutoCollector(storage=storage)
    collector.initial_delay_seconds = 0.05
    ran = []
    monkeypatch.setattr(collector, "run_once", lambda trigger="auto": ran.append(trigger))
    collector.update_config(AutoCollectConfig(enabled=True, interval_minutes=60))
    import time

    deadline = time.time() + 3
    while not ran and time.time() < deadline:
        time.sleep(0.05)
    collector.stop()
    assert ran == ["auto"]
