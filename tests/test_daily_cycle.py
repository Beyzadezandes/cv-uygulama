"""Günlük ilan düzeni: gece temizliği ve "incelenmeden yeni çekim yok" kuralı."""
from datetime import datetime, timezone

from jobmatch.automation.collector import AutoCollector
from jobmatch.core.context import user_scope
from jobmatch.core.models import JobPosting
from jobmatch.core.storage import Storage


def _job(storage, title, created_at):
    return storage.insert_job(
        JobPosting(source="remotive", external_id=f"remotive:{title}", title=title, created_at=created_at,
                   content_hash=title)
    )


def test_purge_keeps_picked_and_recent_passed_removes_unseen(tmp_path):
    storage = Storage(tmp_path / "t.db")
    old = "2026-12-08T10:00:00+00:00"
    kept = _job(storage, "secilen", old)
    passed = _job(storage, "gecilen", old)
    passed_long_ago = _job(storage, "eski-gecilen", "2026-10-01T10:00:00+00:00")
    unseen = _job(storage, "bakilmayan", old)
    today = _job(storage, "bugun", "2026-12-09T08:00:00+00:00")
    with user_scope("u1"):
        storage.set_job_pick(kept.id, "picked")
        storage.set_job_pick(passed.id, "passed")
        storage.set_job_pick(passed_long_ago.id, "passed")

    removed = storage.purge_unkept_jobs("2026-12-08T21:00:00+00:00")
    assert removed == 2
    assert storage.get_job(kept.id) is not None
    assert storage.get_job(today.id) is not None
    # Yakında geçilen ilan tutulur: silinse kaynaktan "yeni" diye geri gelirdi.
    assert storage.get_job(passed.id) is not None
    assert storage.get_job(unseen.id) is None and storage.get_job(passed_long_ago.id) is None


def test_undecided_count_drops_as_user_reviews(tmp_path):
    storage = Storage(tmp_path / "t.db")
    since = "2026-12-08T21:00:00+00:00"
    a = _job(storage, "a", "2026-12-09T08:00:00+00:00")
    b = _job(storage, "b", "2026-12-09T08:05:00+00:00")
    assert storage.undecided_jobs_since(since) == 2
    with user_scope("u1"):
        storage.set_job_pick(a.id, "passed")
        storage.set_job_pick(b.id, "picked")
    assert storage.undecided_jobs_since(since) == 0


def test_istanbul_day_start():
    # İstanbul 10 Aralık 01:30 → gün başı 9 Aralık 21:00 UTC
    now = datetime(2026, 12, 9, 22, 30, tzinfo=timezone.utc)
    assert AutoCollector._day_start_utc(now) == "2026-12-09T21:00:00+00:00"


def test_translate_endpoint_caches_translation(client, storage, demo_job, monkeypatch):
    calls = []

    def fake_translate(job, client=None):
        calls.append(job.id)
        return "Çevrilmiş başlık", "Çevrilmiş metin"

    monkeypatch.setattr("jobmatch.cv.translate.translate_job", fake_translate)
    first = client.post(f"/jobs/{demo_job.id}/translate")
    assert first.status_code == 200, first.text
    assert first.json() == {"title": "Çevrilmiş başlık", "description": "Çevrilmiş metin", "cached": False}
    second = client.post(f"/jobs/{demo_job.id}/translate")
    assert second.json()["cached"] is True
    assert calls == [demo_job.id]
    assert storage.get_job(demo_job.id).description_tr == "Çevrilmiş metin"


def test_fetch_now_starts_in_background_with_cooldown(client, monkeypatch):
    from jobmatch.api.routers import automation
    from jobmatch.automation.collector import AutoCollector

    started = []
    monkeypatch.setattr(AutoCollector, "run_once", lambda self, trigger="auto": started.append(trigger))
    automation._last_manual_fetch["at"] = 0.0
    first = client.post("/jobs/fetch-now")
    assert first.status_code == 200, first.text
    assert "başladı" in first.json()["message"]
    second = client.post("/jobs/fetch-now")
    assert second.status_code == 429
    automation._last_manual_fetch["at"] = 0.0


def test_ownerless_scope_skipped_when_accounts_exist(tmp_path):
    from jobmatch.core.models import BaseCV

    storage = Storage(tmp_path / "t.db")
    storage.save_base_cv(BaseCV(id="base", full_name="Demo Aday"))
    assert storage.user_scopes() == [""]
    storage.create_user({
        "id": "usr_demo", "email": "demo.aday@example.com", "display_name": "Demo Aday",
        "password_hash": "x", "role": "user", "is_active": 1, "created_at": "2026-12-10T00:00:00+00:00",
    })
    scopes = storage.user_scopes()
    assert scopes == ["usr_demo"]


def test_decided_jobs_are_not_reselected_every_run(tmp_path):
    """Analizi ve seçimi yapılmış kayıtlı ilan her turda yeniden seçime gönderilmez."""
    from jobmatch.core.models import JobAnalysis, JobSelection
    from jobmatch.core.utils import job_fingerprint

    storage = Storage(tmp_path / "t.db")
    done = _job(storage, "karar-verilmis", "2026-12-09T08:00:00+00:00")
    fresh = _job(storage, "analizsiz", "2026-12-09T08:05:00+00:00")
    storage.insert_analysis(JobAnalysis(
        job_id=done.id, match_score=70, recommended_action="tailor_and_review",
        job_hash=job_fingerprint(done.title, done.company, done.location, done.description),
    ))
    storage.upsert_selection(JobSelection(job_id=done.id, verdict="review", match_score=70))

    pending = AutoCollector(storage=storage)._pending_jobs([], [])
    assert [job.id for job in pending] == [fresh.id]
