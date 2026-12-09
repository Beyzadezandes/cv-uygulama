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
os.environ.setdefault("LLM_API_KEY", "")
os.environ.setdefault("LLM_BASE_URL", "")
os.environ.setdefault("LLM_MODEL", "")
for _name in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET", "OAUTH_REDIRECT_BASE"):
    os.environ.setdefault(_name, "")
os.environ.setdefault("CROWDAI_BASE_URL", "https://crowdai.test.local/v1")
os.environ.setdefault("EMAIL_MODE", "outbox")
os.environ.setdefault("CORS_ALLOW_ORIGINS", "")
# TestClient istekleri "testserver" ana makine adıyla gelir.
os.environ.setdefault("ALLOWED_HOSTS", "testserver")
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


#: Testlerde kullanılan yapay hesap bilgileri (gerçek kişi/parola değildir).
TEST_ADMIN_EMAIL = "gelistirici@example.test"
TEST_PASSWORD = "test-parola-1234"


@pytest.fixture()
def anon_client(storage):
    """Oturum açmamış istemci."""
    from fastapi.testclient import TestClient

    from jobmatch.core import auth
    from jobmatch.main import app

    auth.reset_throttle()
    return TestClient(app)


@pytest.fixture()
def admin_user(storage):
    """İlk geliştirici hesabı: demo/eski veriler bu hesaba aktarılır."""
    from jobmatch.core import auth

    return auth.create_user(
        storage, email=TEST_ADMIN_EMAIL, password=TEST_PASSWORD, display_name="Test Geliştirici", role="admin"
    )


@pytest.fixture()
def client(storage, admin_user, anon_client):
    """Geliştirici olarak oturum açmış istemci.

    Testlerin depoya doğrudan yaptığı çağrılar da aynı kullanıcının verisini görsün
    diye etkin kullanıcı bağlamı test boyunca bu hesaba ayarlanır.
    """
    from jobmatch.core.context import reset_current_user, set_current_user

    # Yönetici girişiyle: yönetim uçlarını kullanan mevcut testler de çalışsın.
    response = anon_client.post(
        "/auth/login", json={"email": TEST_ADMIN_EMAIL, "password": TEST_PASSWORD, "admin": True}
    )
    assert response.status_code == 200, response.text
    token = set_current_user(admin_user["id"])
    yield anon_client
    reset_current_user(token)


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
