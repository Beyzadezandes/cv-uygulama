"""IMAP gelen kutusu: başvuru yanıtı eşleştirme, ilan e-postası içe alma, güvenlik.

Gerçek sunucuya bağlanılmaz; sahte IMAP bağlantısı kullanılır. Tüm adresler yapaydır.
"""
from __future__ import annotations

import imaplib
from email.message import EmailMessage
from typing import Dict, List

import pytest

from jobmatch.integrations.imap_client import ImapAccount

PASSWORD = "imap-uygulama-parolasi"


def _mail(sender: str, subject: str, text: str = "", html: str = "", msg_id: str = "") -> bytes:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = "aday@example.test"
    msg["Subject"] = subject
    msg["Date"] = "Tue, 08 Dec 2026 10:00:00 +0300"
    msg["Message-ID"] = msg_id or f"<{abs(hash(subject))}@example.test>"
    msg.set_content(text or "metin")
    if html:
        msg.add_alternative(html, subtype="html")
    return bytes(msg)


class FakeImap:
    """imaplib.IMAP4'ün kullanılan kısmını taklit eder ve kutuyu değiştirmediğini doğrular."""

    def __init__(self, mailbox: Dict[int, bytes], password: str = PASSWORD) -> None:
        self.mailbox = mailbox
        self.password = password
        self.readonly = None
        self.peek_only = True
        self.logged_out = False

    def login(self, user: str, password: str):
        if password != self.password:
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")
        return "OK", [b"ok"]

    def select(self, folder: str, readonly: bool = False):
        self.readonly = readonly
        return "OK", [str(len(self.mailbox)).encode()]

    def response(self, code: str):
        return code, [b"42"]

    def uid(self, command: str, *args):
        if command == "SEARCH":
            criteria = " ".join(str(a) for a in args if a is not None)
            uids = sorted(self.mailbox)
            if criteria.startswith("UID "):
                start = int(criteria.split()[1].split(":")[0])
                uids = [u for u in uids if u >= start]
            return "OK", [" ".join(str(u) for u in uids).encode()]
        if command == "FETCH":
            uid, spec = int(args[0]), args[1]
            if "PEEK" not in spec:
                self.peek_only = False
            return "OK", [(f"{uid} (UID {uid} BODY[] {{1}}".encode(), self.mailbox[uid]), b")"]
        raise AssertionError(f"beklenmeyen komut {command}")

    def logout(self):
        self.logged_out = True


@pytest.fixture()
def fake_server():
    return {"conn": None, "mailbox": {}}


@pytest.fixture()
def watcher(client, storage, fake_server):
    from jobmatch.api import dependencies
    from jobmatch.automation.inbox import InboxWatcher

    def connect(account: ImapAccount, timeout: float):
        fake_server["conn"] = FakeImap(fake_server["mailbox"])
        return fake_server["conn"]

    instance = InboxWatcher(storage=storage, connect=connect)
    instance.start = lambda: True  # arka plan döngüsü testte iletileri önden almasın
    dependencies._inbox = instance
    yield instance
    instance.stop()


def _configure(client, **extra):
    payload = {
        "enabled": True,
        "host": "imap.example.test",
        "port": 993,
        "use_ssl": True,
        "username": "aday@example.test",
        "password": PASSWORD,
        "folder": "INBOX",
        "interval_minutes": 15,
        "track_replies": True,
        "import_job_alerts": True,
        **extra,
    }
    return client.put("/inbox", json=payload)


def _application_for(storage, demo_job, company: str, title: str):
    from jobmatch.cv.tailoring import build_tailored_cv

    job = demo_job.model_copy(update={"company": company, "title": title, "apply_url": "https://kariyer.techcorp.example.com/ilan/1"})
    storage.update_job(job)
    application = build_tailored_cv(storage.get_base_cv("base"), storage.get_job(job.id), provider="local")
    storage.insert_application(application)
    return application


def test_password_is_encrypted_and_never_returned(client, storage, watcher):
    response = _configure(client)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["has_password"] is True and "password" not in str(body["settings"])
    stored = storage.get_setting("imap")
    assert PASSWORD not in str(stored) and stored["password_enc"]
    # Parola boş gönderilince kayıtlı parola korunur.
    assert _configure(client, password="", interval_minutes=30).json()["has_password"] is True


def test_invalid_settings_rejected(client, watcher):
    assert _configure(client, port=25).status_code == 400
    assert _configure(client, host="not a host").status_code == 400
    assert client.put("/inbox", json={"enabled": True, "host": "imap.example.test", "username": "a@example.test"}).status_code == 400


def test_reply_matching_and_categories(client, storage, watcher, fake_server, demo_job):
    application = _application_for(storage, demo_job, "TechCorp Teknoloji A.Ş.", "Kıdemli Python Geliştirici")
    fake_server["mailbox"].update(
        {
            1: _mail("İK <ik@techcorp.example.com>", "Mülakat daveti", "Sizinle bir görüşme planlamak istiyoruz."),
            2: _mail("Recruiting <jobs@techcorp.example.com>", "Başvurunuz hk.", "Maalesef başka bir adayla devam ediyoruz."),
            3: _mail("Arkadaş <arkadas@gmail.com>", "Hafta sonu", "Kişisel bir e-posta."),
        }
    )
    assert _configure(client).status_code == 200
    result = client.post("/inbox/check").json()
    assert result["ok"] is True and result["scanned"] == 3 and result["replies"] == 2
    conn = fake_server["conn"]
    assert conn.readonly is True and conn.peek_only is True and conn.logged_out is True

    messages = client.get("/inbox/messages").json()
    categories = {m["subject"]: m["category"] for m in messages}
    assert categories == {"Mülakat daveti": "interview", "Başvurunuz hk.": "rejection"}
    assert all(m["application_id"] == application.id for m in messages)
    # Eşleşmeyen kişisel e-posta saklanmaz.
    assert not any("Hafta sonu" in m["subject"] for m in messages)


def test_job_alert_import_and_dedupe(client, storage, watcher, fake_server):
    html = """
      <p>Size uygun yeni ilanlar</p>
      <a href="https://www.kariyer.net/is-ilani/python-gelistirici-123?utm=x">Python Geliştirici - Örnek A.Ş.</a>
      <a href="https://www.kariyer.net/is-ilani/veri-analisti-456">Veri Analisti - Deneme Ltd.</a>
      <a href="https://www.kariyer.net/ayarlar">Bildirim ayarları</a>
      <a href="https://www.kariyer.net/abonelik-iptal">Abonelikten çık</a>
      <a href="https://tracker.example.net/x">Python Geliştirici başka</a>
    """
    fake_server["mailbox"][10] = _mail("Kariyer.net <ilan@kariyer.net>", "Size uygun 2 yeni iş ilanı", html=html)
    before = len(storage.list_jobs())
    _configure(client)
    result = client.post("/inbox/check").json()
    assert result["job_alerts"] == 1 and result["jobs_added"] == 2
    email_jobs = [j for j in storage.list_jobs() if j.source == "email"]
    assert len(storage.list_jobs()) == before + 2
    assert {j.title for j in email_jobs} == {"Python Geliştirici - Örnek A.Ş.", "Veri Analisti - Deneme Ltd."}

    # Aynı ilanlar başka bir e-postada yeniden gelirse çoğaltılmaz.
    fake_server["mailbox"][11] = _mail("Kariyer.net <ilan@kariyer.net>", "Yeni iş ilanları", html=html, msg_id="<b@x>")
    storage.set_setting("imap_state", {**storage.get_setting("imap_state"), "last_check_at": "2000-01-01T00:00:00+00:00"})
    again = client.post("/inbox/check").json()
    assert again["scanned"] == 1 and again["jobs_added"] == 0


def test_only_new_messages_fetched_and_min_gap(client, storage, watcher, fake_server, demo_job):
    _application_for(storage, demo_job, "TechCorp", "Python Geliştirici")
    fake_server["mailbox"][1] = _mail("ik@techcorp.example.com", "Başvurunuz alındı", "Başvurunuz için teşekkür ederiz.")
    _configure(client)
    assert client.post("/inbox/check").json()["replies"] == 1
    # Asgari aralık dolmadan yeniden bağlanılmaz; önceki sonuç döner.
    fake_server["conn"] = None
    quick = client.post("/inbox/check").json()
    assert "Az önce kontrol edildi" in quick["message"] and fake_server["conn"] is None
    # Süre dolunca yalnızca yeni UID'ler alınır.
    storage.set_setting("imap_state", {**storage.get_setting("imap_state"), "last_check_at": "2000-01-01T00:00:00+00:00"})
    fake_server["mailbox"][2] = _mail("ik@techcorp.example.com", "Mülakat", "Görüşme için uygun saatleriniz?")
    later = client.post("/inbox/check").json()
    assert later["scanned"] == 1 and later["replies"] == 1


def test_wrong_password_reports_error(client, storage, watcher, fake_server):
    _configure(client, password="yanlis-parola")
    result = client.post("/inbox/test").json()
    assert result["ok"] is False and "parola" in result["message"]
    check = client.post("/inbox/check").json()
    assert check["ok"] is False
    assert client.get("/inbox").json()["last_error"]


def test_inbox_is_private_per_user(client, storage, watcher, fake_server, anon_client):
    _configure(client)
    other = anon_client.__class__(anon_client.app)
    other.post("/auth/register", json={"email": "baska@example.test", "password": "test-parola-1234"})
    status = other.get("/inbox").json()
    assert status["has_password"] is False and status["settings"]["host"] == ""
    assert anon_client.__class__(anon_client.app).get("/inbox").status_code == 401


def test_forget_removes_password(client, storage, watcher):
    _configure(client)
    assert client.delete("/inbox").json()["has_password"] is False
    assert storage.get_setting("imap") == {}
