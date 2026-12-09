"""Dil modeliyle yazma: model ayarlı değilse ya da yanıtı kullanılamazsa kullanıcı açık bir ileti görür
(500 "beklenmeyen hata" değil); yerel model (Ollama) için zaman aşımı yeterince uzundur."""
from __future__ import annotations

from jobmatch.core.config import load_settings
from jobmatch.integrations import crowdai


def test_model_not_configured_returns_503_with_message(client, demo_job, monkeypatch):
    monkeypatch.setattr(crowdai.CrowdAIClient, "configured", property(lambda self: False))
    response = client.post("/tailor", json={"job_id": demo_job.id, "provider": "crowdai"})
    assert response.status_code == 503
    assert "Dil modeli" in response.json()["detail"]


def test_unusable_model_answer_returns_502(client, demo_job, monkeypatch):
    def broken(self, *args, **kwargs):
        raise crowdai.CrowdAIError("Dil modeli yanıtı JSON değil.")

    monkeypatch.setattr(crowdai.CrowdAIClient, "configured", property(lambda self: True))
    monkeypatch.setattr(crowdai.CrowdAIClient, "chat_json", broken)
    response = client.post("/tailor", json={"job_id": demo_job.id, "provider": "crowdai"})
    assert response.status_code == 502
    assert "JSON" in response.json()["detail"]


def test_auto_falls_back_to_template_when_model_fails(client, demo_job, monkeypatch):
    def broken(self, *args, **kwargs):
        raise crowdai.CrowdAIError("zaman aşımı")

    monkeypatch.setattr(crowdai.CrowdAIClient, "configured", property(lambda self: True))
    monkeypatch.setattr(crowdai.CrowdAIClient, "chat_json", broken)
    response = client.post("/tailor", json={"job_id": demo_job.id, "provider": "auto"})
    assert response.status_code == 200
    assert response.json()["provider"] == "local"


def test_local_model_gets_long_timeout(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("CROWDAI_TIMEOUT_SECONDS", "45")
    monkeypatch.delenv("LLM_TIMEOUT_SECONDS", raising=False)
    assert load_settings().crowdai_timeout_seconds >= 180
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "300")
    assert load_settings().crowdai_timeout_seconds == 300
