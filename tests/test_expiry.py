from datetime import datetime, timezone

from jobmatch.core.expiry import deadline_from_text, expiry_state, is_expired, normalize_date


def test_deadline_from_turkish_and_english_text():
    assert deadline_from_text("Son başvuru tarihi: 15.12.2026 olarak belirlenmiştir.") == "2026-12-15"
    assert deadline_from_text("SON BAŞVURU 03/01/2027") == "2027-01-03"
    assert deadline_from_text("Application deadline: 2026-11-30") == "2026-11-30"
    assert deadline_from_text("Başvuru: 01.12.2026 – 20.12.2026") == "2026-12-20"
    assert deadline_from_text("Python geliştirici aranıyor") == ""
    assert deadline_from_text("Son başvuru: 31.02.2026") == ""  # geçersiz tarih


def test_expiry_states():
    now = datetime(2026, 12, 9, 12, tzinfo=timezone.utc)
    assert expiry_state("2026-12-01", now=now)[0] == "expired"
    assert expiry_state("2026-12-31", now=now)[0] == "active"
    assert expiry_state("", "2026-09-01T00:00:00+00:00", "2026-12-08T00:00:00+00:00", now=now)[0] == "stale"
    assert expiry_state("", "2026-12-01T00:00:00+00:00", "2026-11-20T00:00:00+00:00", now=now)[0] == "stale"
    assert expiry_state("", "2026-12-01T00:00:00+00:00", "2026-12-08T00:00:00+00:00", now=now)[0] == "active"


def test_is_expired_and_normalize():
    assert normalize_date("2026-12-06T23:59:00") == "2026-12-06"
    assert is_expired("2026-01-01", today="2026-12-09")
    assert not is_expired("", today="2026-12-09")
