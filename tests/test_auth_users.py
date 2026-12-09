"""Kullanıcı hesapları: giriş zorunluluğu, roller, veri ayrımı ve oturum güvenliği.

Tüm hesaplar ve parolalar yapaydır (example.test alan adı).
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import TEST_ADMIN_EMAIL, TEST_PASSWORD

USER_EMAIL = "kullanici@example.test"
OTHER_EMAIL = "baska@example.test"


def _new_client() -> TestClient:
    from jobmatch.main import app

    return TestClient(app)


def _register(email: str = USER_EMAIL, password: str = TEST_PASSWORD, name: str = "Deneme Kullanıcı") -> TestClient:
    c = _new_client()
    response = c.post("/auth/register", json={"email": email, "password": password, "display_name": name})
    assert response.status_code == 201, response.text
    return c


# --------------------------------------------------------------------------- #
# Giriş zorunluluğu
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/jobs"),
        ("get", "/base-cv"),
        ("get", "/applications"),
        ("get", "/generated-cvs"),
        ("get", "/health"),
        ("get", "/admin/overview"),
        ("post", "/admin/backup"),
        ("put", "/base-cv"),
        ("post", "/jobs/clear-demo"),
    ],
)
def test_api_requires_login(anon_client, method, path):
    response = getattr(anon_client, method)(path, **({"json": {}} if method in {"put", "post"} else {}))
    assert response.status_code == 401


def test_status_endpoint_is_public(anon_client, admin_user):
    data = anon_client.get("/auth/status").json()
    assert data == {"registration_open": True, "has_admin": True, "setup_required": False, "oauth_providers": []}


def test_register_logs_in_as_normal_user(storage):
    c = _register()
    me = c.get("/auth/me").json()
    assert me["email"] == USER_EMAIL and me["role"] == "user"
    # Parola özeti asla dönmez (yalnızca "parolası var mı" bilgisi döner).
    assert "password_hash" not in me and "scrypt" not in str(me).lower() and me["has_password"] is True
    stored = storage.get_user_by_email(USER_EMAIL)
    assert stored["password_hash"].startswith("scrypt$") and TEST_PASSWORD not in stored["password_hash"]


def test_session_cookie_is_httponly_and_strict(storage):
    response = _new_client().post(
        "/auth/register", json={"email": USER_EMAIL, "password": TEST_PASSWORD, "display_name": ""}
    )
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    token = response.cookies.get("jm_session")
    # Veritabanında çerez değerinin kendisi değil, özeti saklanır.
    assert storage.get_session(token) is None


def test_register_validation(storage):
    c = _new_client()
    assert c.post("/auth/register", json={"email": "gecersiz", "password": TEST_PASSWORD}).status_code == 400
    assert c.post("/auth/register", json={"email": USER_EMAIL, "password": "kisa"}).status_code == 400
    _register()
    duplicate = c.post("/auth/register", json={"email": USER_EMAIL.upper(), "password": TEST_PASSWORD})
    assert duplicate.status_code == 409


def test_registration_can_be_closed(storage, monkeypatch):
    from jobmatch.core import config

    monkeypatch.setenv("ALLOW_REGISTRATION", "false")
    config.get_settings.cache_clear()
    try:
        c = _new_client()
        assert c.get("/auth/status").json()["registration_open"] is False
        assert c.post("/auth/register", json={"email": USER_EMAIL, "password": TEST_PASSWORD}).status_code == 403
    finally:
        monkeypatch.undo()
        config.get_settings.cache_clear()


def test_wrong_password_and_lockout(admin_user, anon_client):
    for _ in range(5):
        bad = anon_client.post("/auth/login", json={"email": TEST_ADMIN_EMAIL, "password": "yanlis-parola"})
        assert bad.status_code == 401
    blocked = anon_client.post("/auth/login", json={"email": TEST_ADMIN_EMAIL, "password": TEST_PASSWORD})
    assert blocked.status_code == 429
    unknown = anon_client.post("/auth/login", json={"email": "yok@example.test", "password": TEST_PASSWORD})
    assert unknown.status_code == 401
    assert unknown.json()["detail"] == "E-posta veya parola hatalı."


def test_logout_invalidates_session(storage):
    c = _register()
    token = c.cookies.get("jm_session")
    assert c.post("/auth/logout").status_code == 200
    replay = _new_client()
    replay.cookies.set("jm_session", token)
    assert replay.get("/auth/me").status_code == 401


def test_password_change_closes_other_sessions(storage):
    first = _register()
    second = _new_client()
    assert second.post("/auth/login", json={"email": USER_EMAIL, "password": TEST_PASSWORD}).status_code == 200
    wrong = first.post("/auth/password", json={"current_password": "yanlis-parola", "new_password": "yeni-parola-987"})
    assert wrong.status_code == 400
    ok = first.post("/auth/password", json={"current_password": TEST_PASSWORD, "new_password": "yeni-parola-987"})
    assert ok.status_code == 200
    assert first.get("/auth/me").status_code == 200
    assert second.get("/auth/me").status_code == 401
    old = _new_client().post("/auth/login", json={"email": USER_EMAIL, "password": TEST_PASSWORD})
    assert old.status_code == 401


# --------------------------------------------------------------------------- #
# Roller
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/admin/overview"),
        ("get", "/admin/users"),
        ("post", "/admin/backup"),
        ("get", "/proxy"),
        ("get", "/outbox"),
        ("get", "/logs/scraper"),
        ("post", "/jobs/clear-demo"),
        ("post", "/seed"),
        ("post", "/auto-collect/run"),
    ],
)
def test_normal_user_cannot_reach_developer_endpoints(admin_user, method, path):
    c = _register()
    assert getattr(c, method)(path).status_code == 403


def test_normal_user_can_use_app(admin_user):
    c = _register()
    assert c.get("/jobs").status_code == 200
    assert c.get("/sources").status_code == 200
    assert c.get("/auth/account").json()["has_base_cv"] is False


def test_admin_manages_users(client, admin_user, storage):
    user = _register()
    user_id = user.get("/auth/me").json()["id"]
    listed = {item["email"]: item for item in client.get("/admin/users").json()}
    assert listed[USER_EMAIL]["role"] == "user" and listed[TEST_ADMIN_EMAIL]["role"] == "admin"

    promoted = client.patch(f"/admin/users/{user_id}", json={"role": "admin"})
    assert promoted.status_code == 200 and promoted.json()["role"] == "admin"

    disabled = client.patch(f"/admin/users/{user_id}", json={"is_active": False})
    assert disabled.status_code == 200
    assert user.get("/auth/me").status_code == 401  # oturumu hemen kapandı
    relogin = _new_client().post("/auth/login", json={"email": USER_EMAIL, "password": TEST_PASSWORD})
    assert relogin.status_code == 403

    assert client.patch(f"/admin/users/{admin_user['id']}", json={"role": "user"}).status_code == 400
    assert client.delete(f"/admin/users/{admin_user['id']}").status_code == 400
    assert client.delete(f"/admin/users/{user_id}").status_code == 200
    assert storage.get_user(user_id) is None


# --------------------------------------------------------------------------- #
# Veri ayrımı
# --------------------------------------------------------------------------- #
def test_existing_data_moves_to_first_developer(client, base_cv):
    # Giriş sistemi öncesindeki Ana CV ilk geliştirici hesabına aktarılmıştır.
    assert client.get("/base-cv").status_code == 200


def test_users_cannot_see_each_others_data(client, demo_job):
    generated = client.post("/generated-cvs", json={"job_id": demo_job.id})
    assert generated.status_code == 200, generated.text
    record = generated.json()
    applications = client.get("/applications").json()
    assert applications

    other = _register()
    assert other.get("/base-cv").status_code == 404
    assert other.get("/applications").json() == []
    assert other.get("/generated-cvs").json() == []
    assert other.get(f"/applications/{applications[0]['id']}").status_code == 404
    assert other.get(f"/generated-cvs/{record['id']}/pdf").status_code == 404
    assert other.delete(f"/generated-cvs/{record['id']}").status_code == 404
    # İlanlar ortaktır.
    assert any(job["id"] == demo_job.id for job in other.get("/jobs", params={"limit": 500}).json())
    # Sahibi hâlâ kendi verisini görür.
    assert client.get(f"/generated-cvs/{record['id']}/pdf").status_code == 200


def test_base_cv_and_job_status_are_per_user(client, demo_job):
    other = _register()
    cv = {
        "full_name": "Deneme Kişi",
        "summary": "Yapay özet",
        "skills": ["Python"],
    }
    saved = other.put("/base-cv", json=cv)
    assert saved.status_code == 200, saved.text
    assert other.get("/base-cv").json()["full_name"] == "Deneme Kişi"
    assert client.get("/base-cv").json()["full_name"] != "Deneme Kişi"

    assert other.patch(f"/jobs/{demo_job.id}/status", json={"status": "skipped"}).status_code == 200
    mine = client.get(f"/jobs/{demo_job.id}").json()["job"]["status"]
    theirs = other.get(f"/jobs/{demo_job.id}").json()["job"]["status"]
    assert theirs == "skipped" and mine != "skipped"


def test_manage_cli_creates_developer(storage, monkeypatch, capsys):
    from jobmatch import manage

    monkeypatch.setattr(manage.getpass, "getpass", lambda prompt="": TEST_PASSWORD)
    assert manage.main(["admin-olustur", "--email", "cli@example.test", "--name", "CLI"]) == 0
    user = storage.get_user_by_email("cli@example.test")
    assert user["role"] == "admin"
    # İlk geliştirici: eski veriler bu hesaba aktarılır.
    assert "aktarıldı" in capsys.readouterr().out
    assert manage.main(["rol-ver", "cli@example.test", "user"]) == 1  # son geliştirici korunur
