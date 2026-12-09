"""Kullanıcının ilanları tek tek seçmesi / geçmesi (kişiye özel karar)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import TEST_PASSWORD


def _pick(client, job_id: str, decision: str):
    return client.put(f"/jobs/{job_id}/pick", json={"decision": decision})


def test_pick_pass_and_undo(client, demo_job):
    response = _pick(client, demo_job.id, "picked")
    assert response.status_code == 200, response.text
    assert response.json()["pick"] == "picked" and response.json()["picked_at"]
    listed = {job["id"]: job for job in client.get("/jobs").json()}
    assert listed[demo_job.id]["pick"] == "picked"

    assert _pick(client, demo_job.id, "passed").json()["pick"] == "passed"
    assert _pick(client, demo_job.id, "").json()["pick"] == ""
    assert {job["id"]: job for job in client.get("/jobs").json()}[demo_job.id]["pick"] == ""


def test_pick_validation(client, demo_job):
    assert _pick(client, "yok-boyle-ilan", "picked").status_code == 404
    assert _pick(client, demo_job.id, "belki").status_code == 422


def test_picks_are_per_user(client, demo_job):
    from jobmatch.main import app

    _pick(client, demo_job.id, "picked")
    other = TestClient(app)
    assert other.post(
        "/auth/register", json={"email": "secici@example.test", "password": TEST_PASSWORD}
    ).status_code == 201
    theirs = {job["id"]: job for job in other.get("/jobs").json()}
    assert theirs[demo_job.id]["pick"] == ""
    assert _pick(other, demo_job.id, "passed").status_code == 200
    mine = {job["id"]: job for job in client.get("/jobs").json()}
    assert mine[demo_job.id]["pick"] == "picked"
