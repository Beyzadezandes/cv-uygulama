"""Pytest ortak kurulumu: izole veritabanı ve ayarlar."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_TMP = Path(tempfile.mkdtemp(prefix="jobmatch-tests-"))

os.environ.setdefault("DATABASE_PATH", str(_TMP / "test.db"))
os.environ.setdefault("SEED_DEMO_DATA", "true")
os.environ.setdefault("SCRAPER_LIVE_ENABLED", "false")
os.environ.setdefault("SCRAPER_SOURCE_INTERVALS", "false")
os.environ.setdefault("CROWDAI_API_KEY", "")
os.environ.setdefault("CROWDAI_BASE_URL", "https://crowdai.test.local/v1")
os.environ.setdefault("EMAIL_MODE", "outbox")
os.environ.setdefault("CORS_ALLOW_ORIGINS", "*")
os.environ.setdefault("DEEP_LINK_UTM_ENABLED", "false")
# Kullanıcının .env dosyası testleri etkilemesin (load_dotenv mevcut değerleri ezmez).
os.environ.setdefault("AUTO_COLLECT_ENABLED", "false")
os.environ.setdefault("JOOBLE_API_KEY", "")
os.environ.setdefault("SOURCE_MIN_INTERVAL_MINUTES", "")


@pytest.fixture(scope="session")
def tmp_root() -> Path:
    return _TMP


@pytest.fixture()
def storage():
    from jobmatch.api.dependencies import reset_dependencies

    reset_dependencies()

    from jobmatch.api.dependencies import get_storage
    from jobmatch.core.config import get_settings

    settings = get_settings()
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(settings.database_path) + suffix)
        if candidate.exists():
            candidate.unlink()

    store = get_storage()
    yield store
    reset_dependencies()


@pytest.fixture()
def client(storage):
    from fastapi.testclient import TestClient

    from jobmatch.main import app

    return TestClient(app)


@pytest.fixture()
def base_cv(storage):
    cv = storage.get_base_cv("base")
    assert cv is not None
    return cv


@pytest.fixture()
def demo_job(storage):
    jobs = storage.list_jobs()
    assert jobs, "Demo ilanları yüklenmeli"
    return jobs[0]
