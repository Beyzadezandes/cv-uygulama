"""Google / LinkedIn ile giriş: state doğrulaması, hesap eşleştirme ve parolasız hesaplar.

Sağlayıcıya gerçek istek atılmaz; kod değişimi ve profil okuma sahte işlevlerle değiştirilir.
Tüm hesap bilgileri yapaydır.
"""
from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from tests.conftest import TEST_PASSWORD

GOOGLE_USER = {
    "sub": "google-sub-1",
    "email": "oauth-kisi@example.test",
    "email_verified": True,
    "name": "Deneme Kişi",
}


@pytest.fixture()
def providers(monkeypatch, storage):
    from jobmatch.core import oauth
    from jobmatch.core.config import get_settings

    for name, value in {
        "GOOGLE_CLIENT_ID": "test-google-id",
        "GOOGLE_CLIENT_SECRET": "test-google-secret",
        "LINKEDIN_CLIENT_ID": "test-linkedin-id",
        "LINKEDIN_CLIENT_SECRET": "test-linkedin-secret",
    }.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    oauth.reset_pending()
    profile = dict(GOOGLE_USER)
    calls = {}

    def fake_exchange(provider, client_id, secret, code, uri, verifier):
        calls.update(provider=provider.id, client_id=client_id, code=code, uri=uri, verifier=verifier)
        return "fake-access-token"

    monkeypatch.setattr(oauth, "exchange_code", fake_exchange)
    monkeypatch.setattr(oauth, "fetch_userinfo", lambda provider, token: dict(profile))
    yield {"profile": profile, "calls": calls}
    get_settings.cache_clear()
    oauth.reset_pending()


def _client() -> TestClient:
    from jobmatch.main import app

    return TestClient(app)


def _start(c: TestClient, provider: str = "google") -> str:
    response = c.get(f"/auth/oauth/{provider}/start", follow_redirects=False)
    assert response.status_code == 302, response.text
    return parse_qs(urlsplit(response.headers["location"]).query)["state"][0]


def _callback(c: TestClient, state: str, provider: str = "google", code: str = "kod-123"):
    return c.get(f"/auth/oauth/{provider}/callback", params={"code": code, "state": state}, follow_redirects=False)


def test_status_lists_only_configured_providers(anon_client, providers):
    data = anon_client.get("/auth/status").json()
    assert [p["id"] for p in data["oauth_providers"]] == ["google", "linkedin"]


def test_providers_hidden_without_credentials(anon_client):
    assert anon_client.get("/auth/status").json()["oauth_providers"] == []
    response = anon_client.get("/auth/oauth/google/start", follow_redirects=False)
    assert response.status_code == 200 and "giris_hatasi" in response.text


def test_google_start_uses_pkce_and_state_cookie(providers):
    c = _client()
    response = c.get("/auth/oauth/google/start", follow_redirects=False)
    location = urlsplit(response.headers["location"])
    query = parse_qs(location.query)
    assert location.netloc == "accounts.google.com"
    assert query["client_id"] == ["test-google-id"]
    assert query["code_challenge_method"] == ["S256"]
    assert query["redirect_uri"][0].endswith("/auth/oauth/google/callback")
    assert "test-google-secret" not in response.headers["location"]
    assert c.cookies.get("jm_oauth") == query["state"][0]


def test_new_user_created_and_signed_in(providers, storage):
    c = _client()
    response = _callback(c, _start(c))
    assert response.status_code == 200 and "url=/" in response.text
    me = c.get("/auth/me").json()
    assert me["email"] == GOOGLE_USER["email"] and me["display_name"] == "Deneme Kişi"
    assert me["has_password"] is False and me["role"] == "user"
    assert providers["calls"]["code"] == "kod-123" and providers["calls"]["verifier"]
    assert c.get("/auth/account").json()["linked_providers"] == ["google"]
    assert (
        _client().post("/auth/login", json={"email": GOOGLE_USER["email"], "password": TEST_PASSWORD}).status_code
        == 401
    )


def test_existing_account_linked_by_verified_email(providers, storage):
    from jobmatch.core import auth

    existing = auth.create_user(storage, email=GOOGLE_USER["email"], password=TEST_PASSWORD)
    c = _client()
    _callback(c, _start(c))
    assert c.get("/auth/me").json()["id"] == existing["id"]
    assert storage.get_identity("google", "google-sub-1")["user_id"] == existing["id"]
    # Sonraki girişte e-posta değişmiş olsa da kimlik (sub) üzerinden aynı hesap açılır.
    providers["profile"]["email"] = "baska@example.test"
    c2 = _client()
    _callback(c2, _start(c2))
    assert c2.get("/auth/me").json()["id"] == existing["id"]


def test_unverified_email_is_rejected(providers, storage):
    from jobmatch.core import auth

    auth.create_user(storage, email=GOOGLE_USER["email"], password=TEST_PASSWORD)
    providers["profile"]["email_verified"] = False
    c = _client()
    response = _callback(c, _start(c))
    assert "giris_hatasi" in response.text
    assert c.get("/auth/me").status_code == 401
    assert storage.get_identity("google", "google-sub-1") is None


def test_state_must_match_cookie_and_is_single_use(providers):
    c = _client()
    state = _start(c)
    attacker = _client()  # çerezi olmayan başka tarayıcı
    assert "giris_hatasi" in _callback(attacker, state).text
    assert attacker.get("/auth/me").status_code == 401

    c2 = _client()
    state2 = _start(c2)
    assert "url=/" in _callback(c2, state2).text
    c2.post("/auth/logout")
    assert "giris_hatasi" in _callback(c2, state2).text  # aynı state ikinci kez kullanılamaz


def test_provider_mismatch_and_cancel(providers):
    c = _client()
    state = _start(c, "google")
    assert "giris_hatasi" in _callback(c, state, provider="linkedin").text
    c2 = _client()
    state2 = _start(c2, "linkedin")
    cancelled = c2.get(
        "/auth/oauth/linkedin/callback", params={"state": state2, "error": "user_cancelled_login"}, follow_redirects=False
    )
    assert "iptal" in parse_qs(urlsplit(cancelled.text.split("url=")[1].split("'")[0]).query)["giris_hatasi"][0]


def test_linkedin_has_no_pkce(providers):
    c = _client()
    response = c.get("/auth/oauth/linkedin/start", follow_redirects=False)
    query = parse_qs(urlsplit(response.headers["location"]).query)
    assert "code_challenge" not in query and query["scope"] == ["openid profile email"]
    _callback(c, query["state"][0], provider="linkedin")
    assert providers["calls"]["provider"] == "linkedin" and providers["calls"]["verifier"] == ""


def test_registration_closed_blocks_new_oauth_accounts(providers, monkeypatch, storage):
    from jobmatch.core.config import get_settings

    monkeypatch.setenv("ALLOW_REGISTRATION", "false")
    get_settings.cache_clear()
    c = _client()
    assert "kay" in _callback(c, _start(c)).text.lower()
    assert storage.get_user_by_email(GOOGLE_USER["email"]) is None


def test_passwordless_account_sets_password_before_admin_actions(providers, storage):
    c = _client()
    _callback(c, _start(c))
    blocked = c.post("/auth/admin/request", json={"password": "", "note": ""})
    assert blocked.status_code == 400 and "parola belirleyin" in blocked.json()["detail"]

    ok = c.post("/auth/password", json={"current_password": "", "new_password": TEST_PASSWORD})
    assert ok.status_code == 200, ok.text
    assert c.get("/auth/me").json()["has_password"] is True
    login = _client().post("/auth/login", json={"email": GOOGLE_USER["email"], "password": TEST_PASSWORD})
    assert login.status_code == 200
    # Artık mevcut parola gerekir.
    again = c.post("/auth/password", json={"current_password": "", "new_password": "baska-parola-987"})
    assert again.status_code == 400


def test_deleting_user_removes_identity(providers, storage):
    c = _client()
    _callback(c, _start(c))
    user = storage.get_user_by_email(GOOGLE_USER["email"])
    storage.delete_user(user["id"])
    assert storage.get_identity("google", "google-sub-1") is None
