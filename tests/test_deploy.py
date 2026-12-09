"""Yayın (Render/Railway) ayarları: genel adres, güvenli çerez, sağlık denetimi, veri klasörü."""
from __future__ import annotations

from fastapi.testclient import TestClient


def test_public_url_from_platform_env(monkeypatch):
    from jobmatch.core import config

    monkeypatch.delenv("PUBLIC_URL", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "kariyerizi.onrender.com")
    settings = config.load_settings()
    assert config.public_url() == "https://kariyerizi.onrender.com"
    assert "kariyerizi.onrender.com" in settings.allowed_hosts
    assert "https://kariyerizi.onrender.com" in settings.cors_allow_origins
    assert settings.session_cookie_secure is True


def test_local_defaults_unchanged(monkeypatch):
    from jobmatch.core import config

    for name in ("PUBLIC_URL", "RENDER_EXTERNAL_HOSTNAME", "RAILWAY_PUBLIC_DOMAIN", "SESSION_COOKIE_SECURE"):
        monkeypatch.delenv(name, raising=False)
    settings = config.load_settings()
    assert config.public_url() == ""
    assert settings.session_cookie_secure is False
    assert settings.data_dir == settings.database_path.parent


def test_healthz_is_public_and_skips_host_check(storage):
    from jobmatch.main import app

    client = TestClient(app)
    response = client.get("/healthz", headers={"Host": "10.0.0.7:8000"})
    assert response.status_code == 200 and response.json() == {"status": "ok"}
    # Diğer uçlar yabancı Host ile reddedilmeye devam eder.
    assert client.get("/auth/status", headers={"Host": "10.0.0.7:8000"}).status_code == 400


def test_llm_settings_accept_openai_compatible_names(monkeypatch):
    from jobmatch.core import config

    monkeypatch.setenv("LLM_BASE_URL", "https://api.openai.example/v1")
    monkeypatch.setenv("LLM_MODEL", "deneme-model")
    monkeypatch.setenv("LLM_API_KEY", "")
    settings = config.load_settings()
    assert settings.crowdai_model == "deneme-model"
    assert settings.crowdai_configured is False  # uzak servis anahtar ister
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1")
    assert config.load_settings().crowdai_configured is True  # yerel Ollama anahtarsız
    monkeypatch.setenv("LLM_BASE_URL", "")
    monkeypatch.setenv("CROWDAI_BASE_URL", "https://api.crowdai.example/v1")
    monkeypatch.setenv("CROWDAI_API_KEY", "x")
    assert config.load_settings().crowdai_configured is False  # şablondaki yer tutucu adres
