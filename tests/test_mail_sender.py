"""Uygulama içinden e-posta gönderici ayarı: kullanıcının kendi hesabı ve uygulama göndericisi.

Gerçek sunucuya bağlanılmaz; giriş denemesi sahte bir denetleyiciyle değiştirilir.
Tüm adresler ve parolalar yapaydır.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from tests.conftest import TEST_PASSWORD

USER = "demo.aday@example.com"
APP_SENDER = "kariyerizin.gonderici@gmail.com"
OWN_SENDER = "demo.aday@gmail.com"
FAKE_APP_PASSWORD = "abcd efgh ijkl mnop"
#: Gmail dışındaki sağlayıcılarda parola olduğu gibi kullanılır (boşluklar silinmez).
UNSPACED = FAKE_APP_PASSWORD.replace(" ", "")


@pytest.fixture()
def logins(monkeypatch):
    """Sahte SMTP girişi: yalnızca beklenen parola kabul edilir; denemeler kaydedilir."""
    from jobmatch.automation import mail_sender

    calls = []

    def fake(host, port, username, password):
        calls.append((host, port, username, password))
        if password == FAKE_APP_PASSWORD.replace(" ", ""):
            return True, f"Bağlantı çalışıyor: {host}:{port}"
        return False, "Giriş reddedildi: adres veya uygulama parolası hatalı."

    monkeypatch.setattr(mail_sender, "login_checker", fake)
    return calls


def _register(email: str = USER) -> TestClient:
    from jobmatch.main import app

    c = TestClient(app)
    assert c.post("/auth/register", json={"email": email, "password": TEST_PASSWORD}).status_code == 201
    return c


def test_status_without_any_sender_is_none(client):
    body = client.get("/email-sender").json()
    assert body["active"] == "none"
    assert body["own"]["configured"] is False
    assert body["app_sender_available"] is False


def test_user_connects_gmail_with_only_address_and_password(client, logins, storage):
    user = _register()
    r = user.put("/email-sender", json={"email": OWN_SENDER, "password": FAKE_APP_PASSWORD, "from_name": "Demo Aday"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["active"] == "own" and body["active_address"] == OWN_SENDER
    assert body["own"]["host"] == "smtp.gmail.com" and body["own"]["port"] == 587
    # Gmail'in boşluklu gösterdiği parola boşluksuz denenir.
    assert logins[-1] == ("smtp.gmail.com", 587, OWN_SENDER, "abcdefghijklmnop")
    # Parola hiçbir yanıtta yok, veritabanında da düz metin değil.
    assert "abcdefgh" not in r.text and "abcdefgh" not in user.get("/email-sender").text
    raw = [row for row in storage._select("app_settings", "key LIKE ?", ("smtp_sender%",))]
    assert raw and all("abcdefgh" not in json.dumps(row) for row in raw)


def test_wrong_password_is_not_saved(client, logins):
    user = _register()
    r = user.put("/email-sender", json={"email": OWN_SENDER, "password": "yanlis-parola"})
    assert r.status_code == 400 and "reddedildi" in r.json()["detail"]
    assert user.get("/email-sender").json()["own"]["configured"] is False


def test_unknown_domain_needs_server(client, logins):
    user = _register()
    r = user.put("/email-sender", json={"email": "aday@ornek-sirket.example", "password": FAKE_APP_PASSWORD})
    assert r.status_code == 400 and "SMTP sunucusunu" in r.json()["detail"]
    r = user.put(
        "/email-sender",
        json={"email": "aday@ornek-sirket.example", "password": UNSPACED, "host": "smtp.ornek-sirket.example", "port": 465},
    )
    assert r.status_code == 200, r.text
    assert r.json()["own"]["port"] == 465
    bad = user.put("/email-sender", json={"email": "aday@ornek-sirket.example", "password": FAKE_APP_PASSWORD, "host": "smtp.ornek-sirket.example", "port": 25})
    assert bad.status_code == 400


def test_own_sender_is_private_to_the_user(client, logins):
    owner = _register()
    assert owner.put("/email-sender", json={"email": OWN_SENDER, "password": FAKE_APP_PASSWORD}).status_code == 200
    other = _register("baska.aday@example.com")
    body = other.get("/email-sender").json()
    assert body["own"]["configured"] is False and body["active"] == "none"


def test_owner_sets_app_sender_used_by_everyone(client, logins):
    r = client.put("/admin/email-sender", json={"email": APP_SENDER, "password": FAKE_APP_PASSWORD, "from_name": "Kariyerizin"})
    assert r.status_code == 200, r.text
    assert r.json()["configured"] is True and "password" not in r.json()
    user = _register()
    body = user.get("/email-sender").json()
    assert body["active"] == "app" and body["active_address"] == APP_SENDER
    assert body["app_sender_available"] is True
    # Kendi hesabını bağlayan kullanıcı kendi adresinden gönderir.
    assert user.put("/email-sender", json={"email": OWN_SENDER, "password": FAKE_APP_PASSWORD}).status_code == 200
    assert user.get("/email-sender").json()["active"] == "own"
    # Bağlantıyı kaldırınca yeniden uygulama göndericisine döner.
    assert user.delete("/email-sender").json()["active"] == "app"
    # Yönetim panelindeki deneme düğmesi kayıtlı göndericiyi dener.
    assert client.post("/admin/smtp-test").json()["ok"] is True


def test_regular_user_cannot_touch_app_sender(client, logins):
    user = _register()
    assert user.get("/admin/email-sender").status_code in (401, 403)
    assert user.put("/admin/email-sender", json={"email": APP_SENDER, "password": FAKE_APP_PASSWORD}).status_code in (401, 403)
    assert user.delete("/admin/email-sender").status_code in (401, 403)


def test_saving_again_without_password_keeps_it(client, logins):
    user = _register()
    assert user.put("/email-sender", json={"email": OWN_SENDER, "password": FAKE_APP_PASSWORD}).status_code == 200
    r = user.put("/email-sender", json={"email": OWN_SENDER, "password": "", "from_name": "Yeni Ad"})
    assert r.status_code == 200, r.text
    assert r.json()["own"]["from_name"] == "Yeni Ad"
    # Başka bir adrese geçerken parola yeniden istenir.
    r = user.put("/email-sender", json={"email": "ikinci.adres@gmail.com", "password": ""})
    assert r.status_code == 400


def test_digest_uses_own_sender(client, logins, storage):
    from jobmatch.automation import mail_sender
    from jobmatch.automation.digest import DigestScheduler
    from jobmatch.core.models import EmailDigestConfig, MailSenderUpdate

    mail_sender.save(storage, mail_sender.USER_KEY, MailSenderUpdate(email=OWN_SENDER, password=FAKE_APP_PASSWORD))
    sent = []

    def fake_sender(message, settings):
        sent.append((message, settings))
        return "sent", ""

    scheduler = DigestScheduler(storage=storage, sender=fake_sender)
    config = EmailDigestConfig(enabled=True, recipient=USER, send_when_empty=True)
    result = scheduler.send(config=config)
    assert result.status == "sent", result.message
    message, settings = sent[0]
    assert settings.smtp_host == "smtp.gmail.com" and settings.smtp_user == OWN_SENDER
    assert OWN_SENDER in message["From"]
    assert scheduler.status().smtp_configured is True


def test_application_email_via_app_sender_replies_to_user(storage, logins):
    from jobmatch.automation import mail_sender
    from jobmatch.automation.dispatch import build_email
    from jobmatch.core.models import MailSenderUpdate, TailoredApplication

    mail_sender.save(storage, mail_sender.APP_KEY, MailSenderUpdate(email=APP_SENDER, password=FAKE_APP_PASSWORD))
    settings, source = mail_sender.effective(storage)
    assert source == "app"
    app = TailoredApplication.model_construct(job_id="job_1", cover_letter="Merhaba", tailored_cv_text="")
    message = build_email(app, recipient="ik@example.com", sender=settings.smtp_from, reply_to=USER, attach_cv=False)
    assert message["Reply-To"] == USER and APP_SENDER in message["From"]


def test_check_login_reports_bad_password_when_server_disconnects(monkeypatch):
    """Gmail 535 sonrası bağlantıyı kapatır; kullanıcı 'parola hatalı' mesajını görmeli."""
    import smtplib

    from jobmatch.automation import mail_sender as ms

    class GmailLike:
        def __init__(self, *a, **k):
            self.esmtp_features = {}
            self.closed = False

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self):
            pass

        def ehlo(self):
            self.esmtp_features = {"auth": "LOGIN PLAIN XOAUTH2"}

        def auth_plain(self, challenge=None):
            return ""

        def auth(self, mechanism, authobject):
            if self.closed:
                raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")
            self.closed = True
            raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted")

        def login(self, user, password):
            self.auth("PLAIN", self.auth_plain)

    monkeypatch.setattr(smtplib, "SMTP", GmailLike)
    ok, message = ms.check_login("smtp.gmail.com", 587, "demo.aday@example.com", FAKE_APP_PASSWORD)
    assert not ok
    assert "Giriş reddedildi" in message
