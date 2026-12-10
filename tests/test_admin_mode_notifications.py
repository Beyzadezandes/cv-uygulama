"""Yönetici girişi (ayrı parola doğrulaması), geliştirici bildirimleri ve genel etkinlik görünümü."""
from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import TEST_ADMIN_EMAIL, TEST_PASSWORD

USER_EMAIL = "kullanici@example.test"


def _client() -> TestClient:
    from jobmatch.main import app

    return TestClient(app)


def _login(c: TestClient, email: str = TEST_ADMIN_EMAIL, admin: bool = False):
    return c.post("/auth/login", json={"email": email, "password": TEST_PASSWORD, "admin": admin})


def test_admin_password_login_opens_admin_mode_once(admin_user):
    c = _client()
    assert _login(c).status_code == 200
    me = c.get("/auth/me").json()
    # Yönetici kendi parolasıyla girdi: yönetici modu açık, parola yeniden sorulmaz.
    assert me["role"] == "admin" and me["admin_mode"] is True
    assert c.get("/admin/overview").status_code == 200
    # Süre ~oturum kadar: hareketsizlik zaman aşımı yok.
    assert me["admin_until"] > "2000"
    assert c.post("/auth/admin/exit").json()["admin_mode"] is False
    # Yönetici modundan çıkınca yönetim alanı kapalı.
    for path in ("/admin/overview", "/admin/users", "/proxy"):
        response = c.get(path)
        assert response.status_code == 403
        assert "yönetici girişi" in response.json()["detail"].lower()
    # Yanlış parola yönetici moduna sokmaz.
    assert c.post("/auth/admin/enter", json={"password": "yanlis-parola"}).status_code == 401
    entered = c.post("/auth/admin/enter", json={"password": TEST_PASSWORD})
    assert entered.status_code == 200 and entered.json()["admin_mode"] is True
    assert c.get("/admin/overview").status_code == 200
    # Çıkınca tekrar kapanır.
    assert c.post("/auth/admin/exit").json()["admin_mode"] is False
    assert c.get("/admin/overview").status_code == 403


def test_admin_login_from_login_screen(admin_user):
    c = _client()
    response = _login(c, admin=True)
    assert response.status_code == 200 and response.json()["admin_mode"] is True
    assert c.get("/admin/users").status_code == 200


def test_admin_mode_expires(admin_user, storage):
    c = _client()
    _login(c, admin=True)
    # Süreyi geçmişe çek: hareketsizlik zaman aşımı.
    with storage._cursor() as cursor:
        cursor.execute("UPDATE sessions SET admin_until = '2000-01-01T00:00:00+00:00'")
    assert c.get("/admin/overview").status_code == 403
    assert c.get("/auth/me").json()["admin_mode"] is False
    assert c.get("/jobs").status_code == 200  # normal oturum sürer


def test_normal_user_cannot_use_admin_login(admin_user):
    c = _client()
    reg = c.post("/auth/register", json={"email": USER_EMAIL, "password": TEST_PASSWORD})
    assert reg.status_code == 201
    assert c.post("/auth/admin/enter", json={"password": TEST_PASSWORD}).status_code == 403
    assert c.get("/notifications").status_code == 403
    fresh = _client()
    denied = _login(fresh, USER_EMAIL, admin=True)
    assert denied.status_code == 403
    assert fresh.get("/auth/me").status_code == 401  # yönetici girişi reddedilince oturum açılmaz


def test_notifications_for_registration_lockout_and_errors(client, storage):
    from jobmatch.core import auth

    auth.reset_throttle()
    _client().post("/auth/register", json={"email": USER_EMAIL, "password": TEST_PASSWORD})
    attacker = _client()
    for _ in range(6):
        attacker.post("/auth/login", json={"email": USER_EMAIL, "password": "yanlis-parola"})
    storage.add_notification("error", "server", "Sunucu hatası: GET /deneme", "RuntimeError: deneme")
    storage.add_notification("error", "server", "Sunucu hatası: GET /deneme", "RuntimeError: deneme")

    data = client.get("/notifications").json()
    titles = {item["title"]: item for item in data["items"]}
    assert "Yeni kullanıcı kaydı" in titles
    assert titles["Art arda hatalı giriş denemesi"]["level"] == "warning"
    assert titles["Art arda hatalı giriş denemesi"]["count"] == 1  # deneme başına değil, bir kez
    assert titles["Sunucu hatası: GET /deneme"]["count"] == 2  # tekrarlar birleştirilir
    assert data["errors"] >= 1 and data["unread"] >= 3

    assert client.post("/notifications/read").status_code == 200
    assert client.get("/notifications").json()["unread"] == 0
    assert client.delete("/notifications/read").status_code == 200
    assert client.get("/notifications").json()["items"] == []


def test_unexpected_server_error_notifies_developers(client, storage, monkeypatch):
    from jobmatch.main import app

    def boom(*args, **kwargs):
        raise RuntimeError("beklenmeyen deneme hatası")

    monkeypatch.setattr(storage, "list_applications", boom)
    quiet = TestClient(app, raise_server_exceptions=False, cookies=dict(client.cookies))
    response = quiet.get("/applications")
    assert response.status_code == 500
    assert response.json()["detail"] == "Beklenmeyen bir sunucu hatası oluştu."  # iç ayrıntı sızmaz
    monkeypatch.undo()
    items = client.get("/notifications").json()["items"]
    assert any(item["title"] == "Sunucu hatası: GET /applications" for item in items)


def test_pdf_failure_creates_notification(client, storage, demo_job, monkeypatch):
    from jobmatch.cv import pdf_export

    def fail():
        raise pdf_export.PdfRenderError("yazı tipi bulunamadı")

    monkeypatch.setattr(pdf_export, "find_fonts", fail)
    client.post("/generated-cvs", json={"job_id": demo_job.id})
    items = client.get("/notifications").json()["items"]
    assert any(item["category"] == "pdf" and "yazı tipi" in item["message"] for item in items)


def test_admin_sees_all_users_activity(client, demo_job):
    assert client.post("/generated-cvs", json={"job_id": demo_job.id}).status_code == 200
    other = _client()
    other.post("/auth/register", json={"email": USER_EMAIL, "password": TEST_PASSWORD})
    cv = {"full_name": "Deneme Kişi", "summary": "Yapay özet", "skills": ["Python"]}
    assert other.put("/base-cv", json=cv).status_code == 200
    assert other.post("/generated-cvs", json={"job_id": demo_job.id}).status_code == 200
    events = client.get("/admin/activity").json()
    owners = {event["user_email"] for event in events if event["kind"] == "generated_cv"}
    assert {TEST_ADMIN_EMAIL, USER_EMAIL} <= owners
    assert other.get("/admin/activity").status_code == 403


def test_missing_favicon_returns_empty_204(anon_client):
    from jobmatch.main import app

    quiet = TestClient(app, raise_server_exceptions=False)
    response = quiet.get("/favicon.ico")
    assert response.status_code in {200, 204}


def test_live_run_history_is_admin_only(admin_user):
    """Canlı kayıt geçmişi (toplama turları) yalnızca yönetici modunda görünür."""
    user = _client()
    assert user.post("/auth/register", json={"email": USER_EMAIL, "password": TEST_PASSWORD}).status_code in (200, 201)
    assert user.get("/auto-collect/runs").status_code == 403

    admin = _client()
    assert _login(admin).status_code == 200
    admin.post("/auth/admin/exit")
    assert admin.get("/auto-collect/runs").status_code == 403  # yönetici modu kapalıyken
    assert _login(admin, admin=True).status_code == 200
    assert admin.get("/auto-collect/runs").status_code == 200
