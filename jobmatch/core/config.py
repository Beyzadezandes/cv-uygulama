"""Ortam değişkenlerinden uygulama ayarlarını yükler."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Tuple

from dotenv import load_dotenv

#: Proje kök klasörü (.env, data/ ve ui/ burada): jobmatch/core/config.py -> iki üst.
BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

#: Scraper arayüzünde ve API sözleşmesinde kullanılan kaynak anahtarları.
ALL_SOURCES: Tuple[str, ...] = (
    # API tabanlı kaynaklar (sayfa yapısından bağımsız, en kararlı yol)
    "jooble",
    "remotive",
    "arbeitnow",
    "remoteok",
    # HTML ayrıştıran kaynaklar (site tasarımı değişince seçiciler güncellenmelidir)
    "kariyer.net",
    "linkedin",
    "iskur",
    "kariyer_kapisi",
    "isin_olsun",
)

#: Ortam değişkeni verilmediğinde canlı çekimde kullanılan kaynaklar.
DEFAULT_SOURCES: Tuple[str, ...] = (
    "jooble",
    "remotive",
    "arbeitnow",
    "remoteok",
    "kariyer.net",
    "iskur",
    "kariyer_kapisi",
    "isin_olsun",
)


#: API'ye erişebilecek ana makine adları (DNS rebinding koruması).
DEFAULT_ALLOWED_HOSTS: Tuple[str, ...] = ("127.0.0.1", "localhost", "::1")

#: API'yi tarayıcıdan kullanabilecek arayüz adresleri. "*" kabul edilmez.
DEFAULT_ALLOWED_ORIGINS: Tuple[str, ...] = (
    "http://127.0.0.1:5173",  # Vite geliştirme arayüzü
    "http://localhost:5173",
    "http://127.0.0.1:8000",  # FastAPI'nin sunduğu derlenmiş arayüz ve /docs
    "http://localhost:8000",
)


def _origins() -> Tuple[str, ...]:
    """Varsayılan yerel adresler + ``CORS_ALLOW_ORIGINS`` ile eklenen tam adresler.

    Eski ``.env`` dosyalarındaki ``*`` değeri güvenli değildir (her siteye izin verir)
    ve yok sayılır.
    """
    extra = [o.strip().rstrip("/") for o in _env("CORS_ALLOW_ORIGINS").split(",")]
    extra = [o for o in extra if o and o != "*" and o.startswith(("http://", "https://"))]
    return tuple(dict.fromkeys([*DEFAULT_ALLOWED_ORIGINS, *extra]))


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    return value.strip() if value is not None else default


def _bool(name: str, default: bool = False) -> bool:
    raw = _env(name)
    if not raw:
        return default
    return raw.lower() in {"1", "true", "yes", "on", "evet"}


def _int(name: str, default: int, minimum: int | None = None, maximum: int | None = None) -> int:
    raw = _env(name)
    try:
        value = int(raw) if raw else default
    except ValueError:
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _float(name: str, default: float, minimum: float | None = None, maximum: float | None = None) -> float:
    raw = _env(name)
    try:
        value = float(raw) if raw else default
    except ValueError:
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _csv(name: str, default: Tuple[str, ...] = ()) -> Tuple[str, ...]:
    raw = _env(name)
    if not raw:
        return default
    return tuple(item.strip() for item in raw.split(",") if item.strip())


def _interval_map(name: str) -> dict:
    """`remotive=360,jooble=10` biçimini {kaynak: saniye} sözlüğüne çevirir (dakika girilir)."""
    result: dict = {}
    for item in _csv(name):
        key, _, value = item.partition("=")
        try:
            minutes = float(value)
        except ValueError:
            continue
        if key.strip() and minutes >= 0:
            result[key.strip().lower()] = minutes * 60
    return result


@dataclass(frozen=True)
class Settings:
    app_env: str
    database_path: Path
    seed_demo_data: bool
    cors_allow_origins: Tuple[str, ...]
    allowed_hosts: Tuple[str, ...]

    # CrowdAI
    crowdai_api_key: str
    crowdai_base_url: str
    crowdai_model: str
    crowdai_timeout_seconds: float
    crowdai_max_retries: int
    crowdai_temperature: float
    crowdai_json_mode: bool

    # Scraper
    scraper_live_enabled: bool
    scraper_sources: Tuple[str, ...]
    scraper_enable_linkedin: bool
    scraper_user_agent: str
    scraper_timeout_seconds: float
    scraper_max_retries: int
    scraper_min_delay_seconds: float
    scraper_max_delay_seconds: float
    scraper_backoff_base_seconds: float
    scraper_detail_fetch_limit: int
    scraper_respect_robots: bool
    scraper_proxy_fallback: bool
    scraper_enforce_intervals: bool
    source_interval_overrides: dict
    jooble_api_key: str
    source_search_urls: dict

    # Proxy
    proxy_urls: Tuple[str, ...]
    proxy_health_url: str
    proxy_cooldown_seconds: int
    proxy_max_consecutive_failures: int
    proxy_allow_direct: bool
    proxy_rotation_strategy: str
    proxy_persist_stats: bool
    proxy_validate_on_add: bool

    # E-posta / ATS
    email_mode: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    smtp_from: str
    smtp_use_tls: bool
    ats_allow_private_endpoints: bool
    ats_timeout_seconds: float

    # Deep link
    deep_link_utm_enabled: bool
    deep_link_utm_source: str
    deep_link_utm_medium: str

    # Otomatik ilan toplama (ilk çalıştırmada varsayılanlar; panelden kalıcı olarak
    # değiştirilebilir ve `app_settings` tablosunda saklanır).
    auto_collect_enabled: bool
    auto_collect_interval_minutes: int
    auto_collect_sources: Tuple[str, ...]
    auto_collect_query: str
    auto_collect_limit: int
    auto_collect_live: bool
    auto_collect_analyze: bool
    auto_collect_select: bool
    auto_collect_provider: str
    auto_collect_min_score: int
    auto_collect_review_score: int
    auto_collect_run_on_start: bool
    auto_purge_demo: bool
    # Kullanıcı hesapları
    allow_registration: bool

    @property
    def crowdai_configured(self) -> bool:
        return bool(self.crowdai_api_key and self.crowdai_base_url)


def load_settings() -> Settings:
    db_raw = _env("DATABASE_PATH", "data/jobmatch.db")
    db_path = Path(db_raw)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    return Settings(
        app_env=_env("APP_ENV", "development"),
        database_path=db_path,
        seed_demo_data=_bool("SEED_DEMO_DATA", True),
        cors_allow_origins=_origins(),
        allowed_hosts=tuple(
            dict.fromkeys([*DEFAULT_ALLOWED_HOSTS, *(h for h in _csv("ALLOWED_HOSTS", ()) if h != "*")])
        ),
        crowdai_api_key=_env("CROWDAI_API_KEY"),
        crowdai_base_url=_env("CROWDAI_BASE_URL", "https://api.crowdai.example/v1"),
        crowdai_model=_env("CROWDAI_MODEL", "crowdai-default"),
        crowdai_timeout_seconds=_float("CROWDAI_TIMEOUT_SECONDS", 45.0, 1.0),
        crowdai_max_retries=_int("CROWDAI_MAX_RETRIES", 2, 0, 5),
        crowdai_temperature=_float("CROWDAI_TEMPERATURE", 0.1, 0.0, 2.0),
        crowdai_json_mode=_bool("CROWDAI_JSON_MODE", True),
        scraper_live_enabled=_bool("SCRAPER_LIVE_ENABLED", False),
        scraper_sources=tuple(s.lower() for s in _csv("SCRAPER_SOURCES", DEFAULT_SOURCES)),
        scraper_enable_linkedin=_bool("SCRAPER_ENABLE_LINKEDIN", False),
        scraper_user_agent=_env("SCRAPER_USER_AGENT", "JobMatchBot/1.0"),
        scraper_timeout_seconds=_float("SCRAPER_TIMEOUT_SECONDS", 20.0, 1.0),
        scraper_max_retries=_int("SCRAPER_MAX_RETRIES", 3, 1, 10),
        scraper_min_delay_seconds=_float("SCRAPER_MIN_DELAY_SECONDS", 0.8, 0.0),
        scraper_max_delay_seconds=_float("SCRAPER_MAX_DELAY_SECONDS", 2.5, 0.0),
        scraper_backoff_base_seconds=_float("SCRAPER_BACKOFF_BASE_SECONDS", 2.0, 0.0),
        scraper_detail_fetch_limit=_int("SCRAPER_DETAIL_FETCH_LIMIT", 5, 0, 50),
        scraper_respect_robots=_bool("SCRAPER_RESPECT_ROBOTS", True),
        scraper_proxy_fallback=_bool("SCRAPER_PROXY_FALLBACK", True),
        scraper_enforce_intervals=_bool("SCRAPER_SOURCE_INTERVALS", True),
        source_interval_overrides=_interval_map("SOURCE_MIN_INTERVAL_MINUTES"),
        jooble_api_key=_env("JOOBLE_API_KEY"),
        source_search_urls={
            "kariyer.net": _env("KARIYERNET_SEARCH_URL", "https://www.kariyer.net/is-ilanlari"),
            "linkedin": _env(
                "LINKEDIN_SEARCH_URL",
                "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search",
            ),
            "iskur": _env("ISKUR_SEARCH_URL", "https://esube.iskur.gov.tr/Istihdam/AcikIsIlanAra.aspx"),
            "kariyer_kapisi": _env("KARIYER_KAPISI_SEARCH_URL", "https://kariyerkapisi.gov.tr/isealim"),
            "isin_olsun": _env("ISIN_OLSUN_SEARCH_URL", "https://isinolsun.com/is-ilanlari"),
        },
        proxy_urls=_csv("PROXY_URLS"),
        proxy_health_url=_env("PROXY_HEALTH_URL", "https://example.com/"),
        proxy_cooldown_seconds=_int("PROXY_COOLDOWN_SECONDS", 120, 1),
        proxy_max_consecutive_failures=_int("PROXY_MAX_CONSECUTIVE_FAILURES", 3, 1),
        proxy_allow_direct=_bool("PROXY_ALLOW_DIRECT", True),
        proxy_rotation_strategy=_env("PROXY_ROTATION_STRATEGY", "random").lower(),
        proxy_persist_stats=_bool("PROXY_PERSIST_STATS", True),
        proxy_validate_on_add=_bool("PROXY_VALIDATE_ON_ADD", True),
        email_mode=_env("EMAIL_MODE", "outbox").lower(),
        smtp_host=_env("SMTP_HOST"),
        smtp_port=_int("SMTP_PORT", 587, 1, 65535),
        smtp_user=_env("SMTP_USER"),
        smtp_password=_env("SMTP_PASSWORD"),
        smtp_from=_env("SMTP_FROM"),
        smtp_use_tls=_bool("SMTP_USE_TLS", True),
        ats_allow_private_endpoints=_bool("ATS_ALLOW_PRIVATE_ENDPOINTS", False),
        ats_timeout_seconds=_float("ATS_TIMEOUT_SECONDS", 15.0, 1.0),
        deep_link_utm_enabled=_bool("DEEP_LINK_UTM_ENABLED", False),
        deep_link_utm_source=_env("DEEP_LINK_UTM_SOURCE", "jobmatch"),
        deep_link_utm_medium=_env("DEEP_LINK_UTM_MEDIUM", "automation"),
        auto_collect_enabled=_bool("AUTO_COLLECT_ENABLED", False),
        auto_collect_interval_minutes=_int("AUTO_COLLECT_INTERVAL_MINUTES", 30, 1, 1440),
        auto_collect_sources=_csv("AUTO_COLLECT_SOURCES", ()),
        auto_collect_query=_env("AUTO_COLLECT_QUERY"),
        auto_collect_limit=_int("AUTO_COLLECT_LIMIT", 20, 1, 200),
        auto_collect_live=_bool("AUTO_COLLECT_LIVE", False),
        auto_collect_analyze=_bool("AUTO_COLLECT_ANALYZE", True),
        auto_collect_select=_bool("AUTO_COLLECT_SELECT", True),
        auto_collect_provider=_env("AUTO_COLLECT_PROVIDER", "auto").lower(),
        auto_collect_min_score=_int("AUTO_COLLECT_MIN_SCORE", 60, 0, 100),
        auto_collect_review_score=_int("AUTO_COLLECT_REVIEW_SCORE", 40, 0, 100),
        auto_collect_run_on_start=_bool("AUTO_COLLECT_RUN_ON_START", True),
        auto_purge_demo=_bool("AUTO_PURGE_DEMO", True),
        allow_registration=_bool("ALLOW_REGISTRATION", True),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
