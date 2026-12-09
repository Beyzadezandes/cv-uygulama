"""Mobil uygulama: Google / LinkedIn girişi tarayıcıda yapılır, uygulamaya tek kullanımlık kodla döner.

Kod tek başına oturum açtırmaz; uygulamanın kendisinde duran doğrulayıcı da gerekir. Sağlayıcıya
gerçek istek atılmaz (test_oauth.py'deki sahte sağlayıcılar kullanılır). Hesaplar yapaydır.
"""
from __future__ import annotations

import base64
import hashlib
import secrets
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from tests.test_oauth import GOOGLE_USER, providers  # noqa: F401  (fixture)


def _pair():
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def _browser() -> TestClient:
    from jobmatch.main import app

    return TestClient(app)


def _app_login(browser: TestClient, challenge: str) -> dict:
    start = browser.get("/auth/oauth/google/start", params={"app_challenge": challenge}, follow_redirects=False)
    assert start.status_code == 302
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    back = browser.get(
        "/auth/oauth/google/callback", params={"code": "kod-1", "state": state}, follow_redirects=False
    )
    assert back.status_code == 302
    location = back.headers["location"]
    assert location.startswith("kariyerizi://auth?")
    return parse_qs(urlsplit(location).query)


def test_app_receives_code_and_exchanges_with_verifier(providers):  # noqa: F811
    verifier, challenge = _pair()
    browser = _browser()
    query = _app_login(browser, challenge)
    # Tarayıcıda oturum açılmaz: oturum yalnızca uygulamaya verilir.
    assert browser.get("/auth/me").status_code == 401

    app = _browser()
    response = app.post("/auth/app/exchange", json={"code": query["code"][0], "verifier": verifier})
    assert response.status_code == 200, response.text
    assert response.json()["email"] == GOOGLE_USER["email"]
    assert app.get("/auth/me").status_code == 200


def test_code_is_useless_without_the_verifier_and_single_use(providers):  # noqa: F811
    verifier, challenge = _pair()
    code = _app_login(_browser(), challenge)["code"][0]
    thief = _browser()
    wrong, _ = _pair()
    assert thief.post("/auth/app/exchange", json={"code": code, "verifier": wrong}).status_code == 400
    # Yanlış denemeden sonra kod yanmıştır; doğru doğrulayıcıyla bile ikinci kez kullanılamaz.
    assert _browser().post("/auth/app/exchange", json={"code": code, "verifier": verifier}).status_code == 400


def test_bad_challenge_and_provider_error_return_to_app(providers):  # noqa: F811
    browser = _browser()
    bad = browser.get("/auth/oauth/google/start", params={"app_challenge": "kisa"}, follow_redirects=False)
    assert bad.headers["location"].startswith("kariyerizi://auth?error=")

    _, challenge = _pair()
    start = browser.get("/auth/oauth/google/start", params={"app_challenge": challenge}, follow_redirects=False)
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    cancelled = browser.get(
        "/auth/oauth/google/callback", params={"error": "access_denied", "state": state}, follow_redirects=False
    )
    assert cancelled.headers["location"].startswith("kariyerizi://auth?error=")


def test_web_login_flow_is_unchanged(providers):  # noqa: F811
    browser = _browser()
    start = browser.get("/auth/oauth/google/start", follow_redirects=False)
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    back = browser.get("/auth/oauth/google/callback", params={"code": "k", "state": state}, follow_redirects=False)
    assert back.status_code == 200 and "url=/" in back.text
    assert browser.get("/auth/me").status_code == 200
