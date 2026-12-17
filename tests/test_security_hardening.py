"""Yayın öncesi güvenlik sertleştirmesi: istek boyutu, SSRF, kullanıcı yalıtımı (IDOR), SMTP denetimi,
veritabanı bütünlüğü ve ilk CV'nin kalıcı kaydı."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import TEST_PASSWORD

ATTACKER = "saldirgan@example.test"


def _register(email: str) -> TestClient:
    from jobmatch.main import app

    c = TestClient(app)
    assert c.post("/auth/register", json={"email": email, "password": TEST_PASSWORD}).status_code == 201
    return c


# --------------------------------------------------------------------------- #
# İstek gövdesi ve CV metni sınırları (hizmet engelleme)
# --------------------------------------------------------------------------- #
def test_oversized_json_body_is_rejected_before_parsing(client):
    huge = '{"text": "' + "A" * (3 * 1024 * 1024) + '"}'
    r = client.post("/base-cv/parse", content=huge, headers={"content-type": "application/json"})
    assert r.status_code == 413
    assert "çok büyük" in r.json()["detail"]


def test_oversized_upload_is_rejected(client):
    r = client.post("/base-cv/upload", files={"file": ("cv.txt", b"A" * (13 * 1024 * 1024), "text/plain")})
    assert r.status_code == 413


def test_overlong_cv_text_is_rejected(client):
    r = client.post("/base-cv/parse", json={"text": "Deneyim satırı\n" * 20_000})
    assert r.status_code == 413
    assert "120.000" in r.json()["detail"]


def test_normal_requests_still_work(client):
    r = client.post("/base-cv/parse", json={"text": "Demo Aday\nDeneyim\nYazılım Geliştirici | 2020 - 2023"})
    assert r.status_code == 200


# --------------------------------------------------------------------------- #
# SSRF: proxy havuzuna iç ağ / meta veri adresi eklenemez
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254:80",
        "169.254.169.254:80",
        "http://[fe80::1]:8080",
        "http://0.0.0.0:3128",
        "http://metadata.google.internal:80",
    ],
)
def test_internal_addresses_cannot_be_proxies(url):
    from jobmatch.sources.proxy_pool import ProxyError, normalize_proxy_url

    with pytest.raises(ProxyError):
        normalize_proxy_url(url)


def test_regular_and_local_proxies_are_allowed():
    from jobmatch.sources.proxy_pool import normalize_proxy_url

    assert normalize_proxy_url("http://127.0.0.1:8888") == "http://127.0.0.1:8888"
    assert normalize_proxy_url("proxy.example.com:8080") == "http://proxy.example.com:8080"


# --------------------------------------------------------------------------- #
# Kullanıcı yalıtımı (IDOR) ve yetki
# --------------------------------------------------------------------------- #
def test_users_cannot_read_or_delete_each_others_data(client, storage, demo_job):
    created = client.post("/generated-cvs", json={"job_id": demo_job.id, "language": "tr"})
    assert created.status_code in (200, 201), created.text
    cv_id = created.json()["id"]
    owner_cv = client.get("/base-cv").json()

    attacker = _register(ATTACKER)
    assert attacker.get(f"/generated-cvs/{cv_id}/pdf").status_code == 404
    assert attacker.delete(f"/generated-cvs/{cv_id}").status_code == 404
    assert all(item["id"] != cv_id for item in attacker.get("/generated-cvs").json())
    theirs = attacker.get("/base-cv")
    assert theirs.status_code == 404 or theirs.json().get("full_name") != owner_cv.get("full_name")
    # Sahibinin PDF'i hâlâ yerinde.
    assert client.get(f"/generated-cvs/{cv_id}/pdf").status_code == 200


def test_registration_cannot_grant_admin(storage, anon_client):
    r = anon_client.post(
        "/auth/register",
        json={"email": ATTACKER, "password": TEST_PASSWORD, "role": "admin", "is_owner": True},
    )
    assert r.status_code == 201
    user = storage.get_user_by_email(ATTACKER)
    assert user["role"] == "user" and not user["is_owner"]


def test_regular_user_cannot_use_admin_endpoints(client):
    attacker = _register(ATTACKER)
    for method, url in [("get", "/admin/overview"), ("post", "/admin/backup"), ("post", "/admin/smtp-test"), ("get", "/admin/users")]:
        assert getattr(attacker, method)(url).status_code in (401, 403), url
    assert attacker.post("/auth/admin/enter", json={"password": TEST_PASSWORD}).status_code in (401, 403)


# --------------------------------------------------------------------------- #
# E-posta (SMTP) bağlantı denetimi
# --------------------------------------------------------------------------- #
def test_smtp_check_reports_outbox_mode(client):
    r = client.post("/admin/smtp-test")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False and "outbox" in body["message"]


def test_smtp_check_requires_credentials(monkeypatch):
    from jobmatch.automation.dispatch import check_smtp
    from jobmatch.core.config import get_settings

    settings = get_settings().model_copy(update={"email_mode": "smtp", "smtp_host": "smtp.example.test", "smtp_user": "", "smtp_password": ""}) if hasattr(get_settings(), "model_copy") else None
    if settings is None:
        import dataclasses

        settings = dataclasses.replace(get_settings(), email_mode="smtp", smtp_host="smtp.example.test", smtp_user="", smtp_password="")
    ok, message = check_smtp(settings)
    assert ok is False and "SMTP_USER" in message


# --------------------------------------------------------------------------- #
# Veritabanı: indeksler, tetikleyiciler, bütünlük
# --------------------------------------------------------------------------- #
def test_schema_has_indexes_and_integrity(storage):
    conn = storage._conn
    names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('index','trigger')")}
    for expected in ("idx_job_postings_created", "idx_sessions_expires", "idx_notifications_unread", "trg_users_delete_children"):
        assert expected in names
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] >= 5000


def test_deleting_user_leaves_no_orphans(client, storage):
    attacker = _register(ATTACKER)
    user = storage.get_user_by_email(ATTACKER)
    jobs = attacker.get("/jobs").json()
    if jobs:
        attacker.put(f"/jobs/{jobs[0]['id']}/pick", json={"decision": "picked"})
    with storage._cursor() as cursor:
        cursor.execute("DELETE FROM users WHERE id = ?", (user["id"],))
    for table in ("job_picks", "job_user_status", "user_identities", "inbox_messages", "sessions"):
        left = storage._conn.execute(f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (user["id"],)).fetchone()[0]
        assert left == 0, table


# --------------------------------------------------------------------------- #
# İlk CV kalıcı kayıt: yüklenen CV kaydedildikten sonra yeniden oturumda da durur
# --------------------------------------------------------------------------- #
def test_saved_cv_survives_new_session(storage):
    c = _register("yeni.aday@example.test")
    assert c.get("/base-cv").status_code == 404
    parsed = c.post(
        "/base-cv/upload",
        files={"file": ("cv.txt", "Yeni Aday\nDeneyim\nYazılım Geliştirici | 2021 - 2024\nYetkinlikler\nPython".encode(), "text/plain")},
    ).json()
    saved = c.put("/base-cv", json={**parsed, "is_reference": True})
    assert saved.status_code == 200

    from jobmatch.main import app

    fresh = TestClient(app)
    assert fresh.post("/auth/login", json={"email": "yeni.aday@example.test", "password": TEST_PASSWORD}).status_code == 200
    again = fresh.get("/base-cv")
    assert again.status_code == 200
    assert again.json()["raw_text"] == parsed["raw_text"]
