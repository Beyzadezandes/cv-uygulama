"""Günlük ilan özeti e-postası: zamanlama (İstanbul saati), içerik ve tekrar gönderimi önleme."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from jobmatch.automation.digest import DigestScheduler, due_slot, next_slot, resolve_timezone
from jobmatch.core.models import EmailDigestConfig, JobPosting, JobSelection

IST = resolve_timezone("Europe/Istanbul")


def _utc(hour: int, minute: int = 0, day: int = 3) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)


class Clock:
    def __init__(self, value: datetime) -> None:
        self.value = value

    def __call__(self) -> datetime:
        return self.value


class Outbox:
    def __init__(self) -> None:
        self.messages = []

    def __call__(self, message, settings):
        self.messages.append(message)
        return "sent", ""


def _add_job(storage, job_id: str, verdict: str, score: int, **extra) -> None:
    job = JobPosting(
        id=job_id,
        source="jooble",
        title=extra.get("title", f"İlan {job_id}"),
        company="Örnek A.Ş.",
        location="İstanbul",
        description="Python geliştirici",
        apply_url=f"https://example.com/jobs/{job_id}",
        content_hash=job_id,
        status=extra.get("status", "analyzed"),
    )
    storage.insert_job(job)
    storage.upsert_selection(
        JobSelection(job_id=job_id, verdict=verdict, match_score=score, matched_skills=["Python"])
    )


def _scheduler(storage, clock, outbox, **config) -> DigestScheduler:
    scheduler = DigestScheduler(storage, clock=clock, sender=outbox)
    base = {"enabled": True, "recipient": "ben@example.com", "send_times": ["09:00"]}
    base.update(config)
    # Ayarları zamanlayıcıyı başlatmadan kaydet.
    storage.set_setting("email_digest", EmailDigestConfig(**base).model_dump())
    return scheduler


def test_istanbul_slots():
    config = EmailDigestConfig(enabled=True, recipient="a@b.c", send_times=["18:30", "9:00"])
    assert config.send_times == ["09:00", "18:30"]
    # 05:59 UTC = 08:59 İstanbul → henüz gönderim yok.
    assert due_slot(config, _utc(5, 59).astimezone(IST), "") is None
    # 06:00 UTC = 09:00 İstanbul → 09:00 dilimi.
    assert due_slot(config, _utc(6, 0).astimezone(IST), "") == "2026-12-03 09:00"
    assert due_slot(config, _utc(6, 1).astimezone(IST), "2026-12-03 09:00") is None
    upcoming = next_slot(config, _utc(6, 1).astimezone(IST), "2026-12-03 09:00")
    assert upcoming.strftime("%H:%M") == "18:30"
    assert upcoming.utcoffset().total_seconds() == 3 * 3600


def test_invalid_time_rejected():
    with pytest.raises(ValueError):
        EmailDigestConfig(send_times=["25:00"])


def test_tick_sends_once_at_istanbul_time_and_not_again(storage):
    _add_job(storage, "job_a", "selected", 82)
    _add_job(storage, "job_b", "review", 50)
    _add_job(storage, "job_c", "rejected", 10)
    clock, outbox = Clock(_utc(5, 0)), Outbox()
    scheduler = _scheduler(storage, clock, outbox)

    assert scheduler.tick() is None  # 08:00 İstanbul
    clock.value = _utc(6, 0)  # 09:00 İstanbul
    result = scheduler.tick()
    assert result.status == "sent" and result.count == 1
    message = outbox.messages[0]
    assert message["To"] == "ben@example.com"
    body = message.get_body(preferencelist=("plain",)).get_content()
    assert "İlan job_a" in body and "https://example.com/jobs/job_a" in body
    assert "job_b" not in body and "job_c" not in body  # inceleme/ret dahil değil
    assert "03.12.2026 09:00" in message["Subject"]

    # Aynı dilim ikinci kez gönderilmez.
    clock.value = _utc(6, 5)
    assert scheduler.tick() is None

    # Ertesi gün: aynı ilan tekrar gönderilmez, yeni ilan yoksa e-posta atılmaz.
    clock.value = _utc(6, 0, day=4)
    result = scheduler.tick()
    assert result.status == "skipped"
    assert len(outbox.messages) == 1

    # Yeni uygun ilan gelirse yalnızca o gönderilir.
    _add_job(storage, "job_d", "selected", 90)
    clock.value = _utc(6, 0, day=5)
    result = scheduler.tick()
    assert result.count == 1
    assert "job_d" in outbox.messages[-1].get_body(preferencelist=("plain",)).get_content()


def test_include_review_and_skip_applied_jobs(storage):
    _add_job(storage, "job_a", "selected", 82)
    _add_job(storage, "job_b", "review", 50)
    _add_job(storage, "job_s", "selected", 95, status="submitted")
    scheduler = _scheduler(storage, Clock(_utc(6)), Outbox(), include_review=True)
    ids = [item.job_id for item in scheduler.preview().items]
    assert ids == ["job_a", "job_b"]  # başvurulan ilan özete girmez; "Seçildi" önce


def test_enabling_after_send_time_waits_for_next_slot(storage):
    clock, outbox = Clock(_utc(12)), Outbox()  # 15:00 İstanbul
    scheduler = DigestScheduler(storage, clock=clock, sender=outbox)
    _add_job(storage, "job_a", "selected", 82)
    scheduler.update_config(EmailDigestConfig(enabled=True, recipient="ben@example.com", send_times=["09:00"]))
    try:
        assert scheduler.tick() is None  # bugünün 09:00'u geçmiş: hemen gönderme
        assert scheduler.status().next_send_at.startswith("2026-12-04T09:00:00+03:00")
        clock.value = _utc(6, 0, day=4)
        assert scheduler.tick().status == "sent"
    finally:
        scheduler.stop()


def test_enabling_requires_recipient(storage):
    scheduler = DigestScheduler(storage, clock=Clock(_utc(6)), sender=Outbox())
    with pytest.raises(ValueError):
        scheduler.update_config(EmailDigestConfig(enabled=True, recipient=""))


def test_outbox_mode_does_not_mark_jobs_sent(storage, tmp_path, monkeypatch):
    import jobmatch.automation.digest as digest

    monkeypatch.setattr(digest, "BASE_DIR", tmp_path)
    _add_job(storage, "job_a", "selected", 82)
    scheduler = DigestScheduler(storage, clock=Clock(_utc(6)))  # varsayılan EMAIL_MODE=outbox
    storage.set_setting(
        "email_digest", EmailDigestConfig(enabled=True, recipient="ben@example.com").model_dump()
    )
    result = scheduler.send()
    if scheduler.settings.email_mode == "smtp":
        pytest.skip(".env içinde EMAIL_MODE=smtp; outbox davranışı test edilemez")
    assert result.status == "queued"
    assert (tmp_path / result.outbox_path).exists()
    # Gerçekte gönderilmediği için ilan "gönderildi" sayılmaz.
    assert [item.job_id for item in scheduler.preview().items] == ["job_a"]


def test_api_endpoints(client):
    status = client.get("/email-digest").json()
    assert status["config"]["enabled"] is False
    assert status["timezone_label"].startswith("Europe/Istanbul, UTC+03:00")

    bad = client.put("/email-digest", json={"enabled": True, "recipient": ""})
    assert bad.status_code == 400

    ok = client.put(
        "/email-digest",
        json={"enabled": False, "recipient": "ben@example.com", "send_times": ["08:30", "20:00"]},
    )
    assert ok.status_code == 200
    assert ok.json()["config"]["send_times"] == ["08:30", "20:00"]

    preview = client.post("/email-digest/preview").json()
    assert "subject" in preview and "html" in preview
