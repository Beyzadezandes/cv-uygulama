"""Yönetim paneli uçları: özet, gizli değerlerin korunması, yedek ve sıkıştırma."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

LOCAL_UI = {"Origin": "http://localhost:5173"}


def test_overview_reports_counts_and_folders(client, storage):
    response = client.get("/admin/overview")
    assert response.status_code == 200
    data = response.json()
    assert data["version"]
    assert data["table_counts"]["job_postings"] == len(storage.list_jobs(limit=10_000))
    assert data["demo_jobs"] >= 1
    assert {f["key"] for f in data["folders"]} == {"generated_cvs", "outbox", "backups"}
    assert any(check["key"] == "local_only" and check["level"] == "ok" for check in data["checks"])
    assert "127.0.0.1" in data["allowed_hosts"]
    assert "*" not in data["allowed_origins"]


def test_overview_never_returns_secret_values(client, monkeypatch):
    from jobmatch.core import config

    secret = "sk-test-SENTINEL-123456"
    monkeypatch.setenv("CROWDAI_API_KEY", secret)
    monkeypatch.setenv("SMTP_PASSWORD", secret)
    config.get_settings.cache_clear()
    try:
        response = client.get("/admin/overview")
        assert response.status_code == 200
        assert secret not in response.text
        values = {s["key"]: s for s in response.json()["settings"]}
        assert values["CROWDAI_API_KEY"] == {
            "group": "Yapay zekâ",
            "key": "CROWDAI_API_KEY",
            "value": "ayarlı",
            "secret": True,
        }
        assert values["SMTP_PASSWORD"]["value"] == "ayarlı"
    finally:
        monkeypatch.undo()
        config.get_settings.cache_clear()


def test_backup_creates_consistent_copy(client, storage):
    response = client.post("/admin/backup", headers=LOCAL_UI)
    assert response.status_code == 200
    backup = response.json()["backup"]
    path = storage.db_path.parent / "backups" / backup["name"]
    assert path.is_file()
    with closing(sqlite3.connect(str(path))) as conn:
        copied = conn.execute("SELECT COUNT(*) FROM job_postings").fetchone()[0]
    assert copied == storage.table_counts()["job_postings"]
    listed = client.get("/admin/overview").json()["backups"]
    assert backup["name"] in {item["name"] for item in listed}
    path.unlink()


def test_vacuum_keeps_data(client, storage):
    before = storage.table_counts()
    response = client.post("/admin/vacuum", headers=LOCAL_UI)
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert storage.table_counts() == before


def test_admin_actions_blocked_for_foreign_sites(client, storage):
    before = storage.table_counts()
    evil = {"Origin": "https://evil.example"}
    assert client.get("/admin/overview", headers=evil).status_code == 403
    assert client.post("/admin/backup", headers=evil).status_code == 403
    assert client.post("/admin/vacuum", headers=evil).status_code == 403
    assert storage.table_counts() == before
    assert not list(Path(storage.db_path.parent / "backups").glob("jobmatch-*.db"))
