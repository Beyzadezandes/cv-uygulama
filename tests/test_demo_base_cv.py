"""İlk kurulum rehberi: "Demo CV kullan" kullanıcının kendi Ana CV'sini asla ezmez."""
from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import TEST_PASSWORD


def _new_user():
    from jobmatch.main import app

    client = TestClient(app)
    assert client.post(
        "/auth/register", json={"email": "rehber-kisi@example.test", "password": TEST_PASSWORD}
    ).status_code == 201
    return client


def test_demo_cv_loads_when_empty_and_never_overwrites(client):
    user = _new_user()
    assert user.get("/base-cv").status_code == 404

    loaded = user.post("/base-cv/demo")
    assert loaded.status_code == 200, loaded.text
    assert loaded.json()["is_demo"] is True and loaded.json()["full_name"]
    # Demo üzerine tekrar demo yüklemek serbest.
    assert user.post("/base-cv/demo").status_code == 200

    own = {"full_name": "Örnek Kişi", "summary": "Kendi özetim", "skills": ["Python"]}
    assert user.put("/base-cv", json=own).status_code == 200
    refused = user.post("/base-cv/demo")
    assert refused.status_code == 409
    after = user.get("/base-cv").json()
    assert after["full_name"] == "Örnek Kişi" and after["is_demo"] is False


def test_demo_cv_requires_login(anon_client):
    assert anon_client.post("/base-cv/demo").status_code == 401
