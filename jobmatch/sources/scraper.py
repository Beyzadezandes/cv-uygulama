#!/usr/bin/env python3
"""Proxy destekli ilan toplayıcı.

Kaynak adaptörleri `html_sources.py` / `api_sources.py`, proxy havuzu `proxy_pool.py` içindedir.
Akış:

1. Kaynak seçilir (Kariyer.net, LinkedIn, İŞKUR, Kariyer Kapısı, İşin Olsun).
2. Her istek için havuzdan sağlık kontrolü yapılmış proxy seçilir.
3. İstekler arası rastgele gecikme (jitter) uygulanır.
4. 429/403 yanıtlarında backoff + proxy rotasyonu, diğer hatalarda retry yapılır.
5. Hatalar ve çalışma kayıtları tutulur; içerik `content_hash` ile tekilleştirilir.

Eski fonksiyon adları (`ilanlari_topla`, `ilanlari_cek`, ...) geriye dönük
uyumluluk için korunmuştur.
"""
from __future__ import annotations

import json
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from jobmatch.core.expiry import deadline_from_text, is_expired

from jobmatch.core.config import Settings, get_settings
from jobmatch.sources.api_sources import get_api_source
from jobmatch.sources.html_sources import get_adapter, known_source_keys, parse_html
from jobmatch.core.models import JobPosting, ProxyState, ScrapeRun
from jobmatch.sources.proxy_pool import (
    DIRECT_PROXY,
    ProxyError,
    ProxyPool,
    build_pool,
    mask_proxy_credentials,
)
from jobmatch.core.storage import Storage
from jobmatch.core.utils import new_id, sha256_hex, utc_now

__all__ = [
    "ScraperService",
    "ilanlari_topla",
    "ilanlari_topla_ve_kaydet",
    "ilanlari_cek",
    "ilanlari_cek_ve_kaydet",
    "main",
]

#: Engelleme olarak değerlendirilen HTTP durum kodları.
BLOCKED_STATUS = {403, 429, 401, 999}


@dataclass
class ScrapeLogEntry:
    """Tek bir isteğin / hatanın kaydı."""

    timestamp: str = field(default_factory=utc_now)
    source: str = ""
    level: str = "info"
    message: str = ""
    url: str = ""
    proxy: str = ""
    status_code: Optional[int] = None
    attempt: int = 0
    duration_ms: Optional[float] = None

    def to_dict(self) -> Dict[str, object]:
        return {
            "timestamp": self.timestamp,
            "source": self.source,
            "level": self.level,
            "message": self.message,
            "url": self.url,
            # Proxy kimlik bilgileri loglara yazılmaz (yalnızca maskeli adres).
            "proxy": mask_proxy_credentials(self.proxy),
            "status_code": self.status_code,
            "attempt": self.attempt,
            "duration_ms": self.duration_ms,
        }


class ScraperService:
    """Çok kaynaklı, proxy destekli ilan toplayıcı."""

    #: Proxy havuzu durumunun saklandığı ayar anahtarı.
    PROXY_STATE_KEY = "proxy_pool"
    #: Kaynak başına son çekim zamanlarının saklandığı ayar anahtarı.
    SOURCE_STATE_KEY = "source_fetch_state"
    #: HTML kaynağı bot korumasıyla engellediğinde (403/429) yeniden denemeden önce beklenen süre.
    HTML_BLOCK_COOLDOWN_SECONDS = 6 * 60 * 60
    #: HTML kaynağı hiç yanıt vermediğinde (zaman aşımı) yeniden denemeden önce beklenen süre.
    HTML_DOWN_COOLDOWN_SECONDS = 60 * 60

    def __init__(
        self,
        storage: Optional[Storage] = None,
        settings: Optional[Settings] = None,
        pool: Optional[ProxyPool] = None,
        transport: Optional[httpx.BaseTransport] = None,
        sleep_fn=time.sleep,
    ) -> None:
        self.settings = settings or get_settings()
        self.storage = storage
        self.pool = pool or build_pool(
            list(self.settings.proxy_urls),
            health_url=self.settings.proxy_health_url,
            cooldown_seconds=self.settings.proxy_cooldown_seconds,
            max_consecutive_failures=self.settings.proxy_max_consecutive_failures,
            timeout_seconds=self.settings.scraper_timeout_seconds,
            allow_direct=self.settings.proxy_allow_direct,
            rotation_strategy=self.settings.proxy_rotation_strategy,
        )
        self.transport = transport
        self._sleep = sleep_fn
        self._rng = random.Random()
        self.logs: List[ScrapeLogEntry] = []
        self._max_logs = 500
        self._scrape_lock = threading.RLock()
        self._robots_cache: Dict[str, RobotFileParser] = {}
        #: Son `fetch` çağrısının HTTP durumu (ağ hatasında None); proxy yedeği kararı için.
        self._last_status: Optional[int] = None
        #: (kaynak|sorgu) → (zaman, JSON yanıtı): aralık dolmadan ağ isteği yapılmaz.
        self._api_cache: Dict[str, tuple[float, object]] = {}
        #: Çalışma boyunca biriken hata olmayan bilgi notları (run.notes).
        self._notes: List[str] = []
        #: Son `scrape` çağrısında içeriği güncellenen ilan kimlikleri.
        self.last_updated_job_ids: List[str] = []
        self._restore_proxy_state()

    # ------------------------------------------------------------------ #
    # Proxy havuzu yönetimi
    # ------------------------------------------------------------------ #
    def _restore_proxy_state(self) -> None:
        """Panelden eklenen proxy'leri ve istatistikleri geri yükler."""
        if self.storage is None:
            return
        try:
            state = self.storage.get_setting(self.PROXY_STATE_KEY)
        except Exception:  # pragma: no cover - depolama hatası çekimi durdurmasın
            return
        if state:
            self.pool.load_state(state)

    def persist_proxy_state(self) -> None:
        """Havuz durumunu (proxy listesi + istatistikler) kalıcı hale getirir."""
        if self.storage is None or not self.settings.proxy_persist_stats:
            return
        try:
            self.storage.set_setting(self.PROXY_STATE_KEY, self.pool.to_dict())
        except Exception:  # pragma: no cover
            pass

    def add_proxy(self, url: str, label: str = "", validate: Optional[bool] = None) -> ProxyState:
        """Havuza proxy ekler ve isteğe bağlı olarak doğrular."""
        entry = self.pool.add(url, label=label, origin="manual")
        should_validate = (
            self.settings.proxy_validate_on_add if validate is None else bool(validate)
        )
        if should_validate:
            self.pool.validate(entry.url, transport=self.transport)
        self.persist_proxy_state()
        return self.pool.get(entry.url).to_state()

    def remove_proxy(self, url: str) -> bool:
        """Proxy'yi havuzdan çıkarır (ham veya maskeli adres kabul edilir)."""
        entry = self.pool.resolve(url)
        if entry is None:
            return False
        removed = self.pool.remove(entry.url)
        if removed:
            self.persist_proxy_state()
        return removed

    def toggle_proxy(self, url: str, enabled: bool) -> Optional[ProxyState]:
        """Proxy'yi etkin/pasif yapar (ham veya maskeli adres kabul edilir)."""
        entry = self.pool.resolve(url)
        if entry is None:
            return None
        state = self.pool.toggle(entry.url, enabled)
        self.persist_proxy_state()
        return state

    def set_rotation_strategy(self, strategy: str) -> str:
        value = self.pool.set_rotation_strategy(strategy)
        self.persist_proxy_state()
        return value

    def set_allow_direct(self, allow: bool) -> bool:
        self.pool.set_allow_direct(allow)
        self.persist_proxy_state()
        return self.pool.allow_direct

    # ------------------------------------------------------------------ #
    # Loglama
    # ------------------------------------------------------------------ #
    def log(self, entry: ScrapeLogEntry) -> None:
        self.logs.append(entry)
        if len(self.logs) > self._max_logs:
            del self.logs[: len(self.logs) - self._max_logs]

    def recent_logs(self, limit: int = 100) -> List[Dict[str, object]]:
        return [entry.to_dict() for entry in self.logs[-limit:]][::-1]

    def clear_logs(self) -> None:
        self.logs.clear()

    # ------------------------------------------------------------------ #
    # Kaynak seçimi
    # ------------------------------------------------------------------ #
    def api_key_for(self, source: str) -> str:
        """API tabanlı kaynak için yapılandırılmış anahtarı döndürür."""
        if source == "jooble":
            return self.settings.jooble_api_key
        return ""

    def _source_ready(self, source: str) -> bool:
        api = get_api_source(source)
        return api is None or api.is_configured(self.api_key_for(source))

    def allowed_sources(self, requested: Optional[Sequence[str]] = None) -> List[str]:
        """Canlı çekime izin verilen kaynakları belirler.

        * LinkedIn varsayılan olarak kapalıdır (`SCRAPER_ENABLE_LINKEDIN`).
        * API anahtarı gereken kaynaklar (Jooble) anahtar yoksa dışarıda kalır.
        * Canlı çekim kapalıyken (`SCRAPER_LIVE_ENABLED=false`) hiçbir kaynak
          dışarıya istek atmaz (bu kontrol `scrape` içindedir).
        """
        known = set(known_source_keys())
        configured = [s for s in self.settings.scraper_sources if s in known]
        if not self.settings.scraper_enable_linkedin:
            configured = [s for s in configured if s != "linkedin"]
        configured = [s for s in configured if self._source_ready(s)]
        if requested:
            wanted = [s.strip().lower() for s in requested if s.strip()]
            configured = [s for s in configured if s in wanted]
        return configured

    # ------------------------------------------------------------------ #
    # HTTP
    # ------------------------------------------------------------------ #
    def _client(self, proxy: str) -> httpx.Client:
        proxies = None
        if proxy and proxy != DIRECT_PROXY:
            proxies = proxy if "://" in proxy else f"http://{proxy}"
        # Özel transport verildiğinde (test kuklası) proxy parametresi verilmez;
        # httpx özel transport'u proxy bağlantısının önüne koyar.
        if self.transport is not None:
            proxies = None
        return httpx.Client(
            timeout=self.settings.scraper_timeout_seconds,
            transport=self.transport,
            proxy=proxies,
            follow_redirects=True,
            headers={
                "User-Agent": self.settings.scraper_user_agent,
                "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
                # Bazı siteler Accept başlığı olmayan isteklere 406 döndürür.
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
            },
        )

    def _jitter(self) -> None:
        low = self.settings.scraper_min_delay_seconds
        high = max(low, self.settings.scraper_max_delay_seconds)
        if high <= 0:
            return
        self._sleep(self._rng.uniform(low, high))

    @staticmethod
    def _scrub(text: str, secrets: Sequence[str]) -> str:
        """Hata mesajlarından API anahtarı gibi gizli değerleri temizler."""
        for secret in secrets:
            if secret:
                text = text.replace(secret, "***")
        return text

    @staticmethod
    def _retry_after_seconds(response: httpx.Response) -> float:
        raw = response.headers.get("Retry-After", "") if response.headers else ""
        try:
            return max(0.0, min(float(raw), 30.0))
        except (TypeError, ValueError):
            return 0.0

    def fetch(
        self,
        url: str,
        source: str = "",
        *,
        method: str = "GET",
        params: Optional[Dict[str, object]] = None,
        json_body: Optional[Dict[str, object]] = None,
        data: Optional[Dict[str, str]] = None,
        cookies: Optional[Dict[str, str]] = None,
        headers: Optional[Dict[str, str]] = None,
        direct: bool = False,
        max_attempts: Optional[int] = None,
        display_url: str = "",
        secrets: Sequence[str] = (),
    ) -> Optional[str]:
        """Tek isteği yapar; hata durumunda `None` döner (loglanmış olarak).

        Varsayılan olarak her denemede havuzdan bir proxy seçilir. 403/429 gibi
        engelleme yanıtlarında proxy devre dışı bırakılır ve sıradaki denemede başka
        bir proxy kullanılır. `PROXY_ALLOW_DIRECT=false` ise doğrudan bağlantı hiç
        seçilmez.

        `direct=True` havuzu atlar (halka açık JSON API'ler için); çağıran taraf bunu
        yalnızca `allow_direct` açıkken ister. `display_url` ve `secrets` loglarda
        API anahtarının görünmesini engeller.
        """
        attempts = max_attempts or self.settings.scraper_max_retries
        base_backoff = self.settings.scraper_backoff_base_seconds
        shown_url = display_url or url
        last_proxy = DIRECT_PROXY

        def entry(level: str, message: str, proxy: str = "", status: Optional[int] = None,
                  attempt: int = 0, duration: Optional[float] = None) -> None:
            self.log(
                ScrapeLogEntry(
                    source=source,
                    level=level,
                    message=self._scrub(message, secrets),
                    url=shown_url,
                    proxy=proxy,
                    status_code=status,
                    attempt=attempt,
                    duration_ms=round(duration, 2) if duration is not None else None,
                )
            )

        self._last_status = None
        self._last_cookies: Dict[str, str] = {}
        for attempt in range(1, attempts + 1):
            if direct:
                proxy = DIRECT_PROXY
            else:
                try:
                    proxy = self.pool.next_proxy()
                except ProxyError as exc:
                    entry("error", f"Proxy seçilemedi: {exc}", attempt=attempt)
                    return None
            last_proxy = proxy
            started = time.perf_counter()
            try:
                with self._client(proxy) as client:
                    if cookies:
                        client.cookies.update(cookies)
                    response = client.request(
                        method, url, params=params, json=json_body, data=data, headers=headers
                    )
                    self._last_cookies = dict(client.cookies)
                duration = (time.perf_counter() - started) * 1000
                code = response.status_code
                self._last_status = code

                if code in BLOCKED_STATUS:
                    # Doğrudan (anahtarlı/halka açık API) çağrılarında 401/403 geçici
                    # değildir; tekrar denemek yalnızca zaman kaybettirir.
                    if direct and code in {401, 403}:
                        entry(
                            "error",
                            f"HTTP {code}: erişim reddedildi (API anahtarını/izinleri kontrol edin).",
                            proxy, code, attempt, duration,
                        )
                        return None
                    # Doğrudan API çağrısında 429 (istek sınırı/kota) aynı istekte yeniden
                    # denenmez; çağıran taraf kaynağı bir süre dinlendirir.
                    if direct and code == 429:
                        entry(
                            "warning",
                            "HTTP 429: kaynağın istek sınırı aşıldı; bir süre yeniden denenmeyecek.",
                            proxy, code, attempt, duration,
                        )
                        return None
                    entry(
                        "warning",
                        f"Engelleme yanıtı (HTTP {code})"
                        + ("; proxy değiştiriliyor." if not direct else "; bekleniyor."),
                        proxy, code, attempt, duration,
                    )
                    if not direct:
                        self.pool.report_block(proxy, code)
                    if attempt < attempts:
                        wait = base_backoff * (2 ** (attempt - 1)) + self._rng.uniform(0, 0.5)
                        self._sleep(max(wait, self._retry_after_seconds(response)))
                    continue

                if code >= 400:
                    entry("error", f"HTTP {code}", proxy, code, attempt, duration)
                    if not direct:
                        self.pool.report_failure(proxy, f"HTTP {code}")
                    # 4xx (404 vb.) kalıcı hatadır; yalnızca sunucu hatalarında tekrar dene.
                    if code < 500:
                        return None
                    if attempt < attempts:
                        self._sleep(base_backoff * attempt + self._rng.uniform(0, 0.5))
                    continue

                if not direct:
                    self.pool.report_success(proxy, duration)
                entry("info", "Sayfa başarıyla alındı.", proxy, code, attempt, duration)
                return response.text

            except (httpx.HTTPError, httpx.InvalidURL) as exc:
                duration = (time.perf_counter() - started) * 1000
                entry("error", f"Bağlantı hatası: {exc}", proxy, None, attempt, duration)
                if not direct:
                    self.pool.report_failure(proxy, self._scrub(str(exc), secrets))
                if attempt < attempts:
                    self._sleep(base_backoff * (2 ** (attempt - 1)) + self._rng.uniform(0, 0.5))

        entry("error", "Tüm denemeler başarısız oldu.", last_proxy, None, attempts)
        self.persist_proxy_state()
        return None

    # ------------------------------------------------------------------ #
    # robots.txt
    # ------------------------------------------------------------------ #
    def _robots_allowed(self, url: str, source: str = "") -> bool:
        """Site `robots.txt` dosyası bu adresin çekilmesine izin veriyor mu?

        Dosya alınamazsa (yok/erişilemiyor) çekime izin verilir; yaygın uygulama budur.
        `SCRAPER_RESPECT_ROBOTS=false` ile devre dışı bırakılabilir.
        """
        if not self.settings.scraper_respect_robots:
            return True
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return True
        origin = f"{parsed.scheme}://{parsed.netloc}"
        parser = self._robots_cache.get(origin)
        if parser is None:
            parser = RobotFileParser()
            text = self.fetch(
                f"{origin}/robots.txt", source=source, max_attempts=1, direct=bool(self.pool.allow_direct)
            )
            parser.parse(text.splitlines() if text else [])
            self._robots_cache[origin] = parser
        agent = (self.settings.scraper_user_agent or "KariyerizinBot").split("/")[0].split()[0]
        try:
            return parser.can_fetch(agent, url)
        except Exception:  # pragma: no cover - bozuk robots.txt çekimi durdurmasın
            return True

    # ------------------------------------------------------------------ #
    # Bilgi notları, istek aralığı ve proxy yedeği
    # ------------------------------------------------------------------ #
    def _note(self, message: str, source: str = "") -> None:
        if message not in self._notes:
            self._notes.append(message)
        self.log(ScrapeLogEntry(source=source, level="info", message=message))

    def interval_seconds(self, api) -> float:
        if not self.settings.scraper_enforce_intervals:
            return 0.0
        override = self.settings.source_interval_overrides.get(api.key)
        return float(api.min_interval_seconds if override is None else override)

    @staticmethod
    def _state_key(api, query: str) -> str:
        return f"{api.key}|{query.strip().lower() if api.query_in_request else ''}"

    def source_state(self) -> Dict[str, float]:
        """Kaynak|sorgu → son başarılı çekimin Unix zamanı (kalıcı)."""
        if self.storage is None:
            return {}
        try:
            raw = self.storage.get_setting(self.SOURCE_STATE_KEY)
        except Exception:  # pragma: no cover
            return {}
        return {key: float(value) for key, value in raw.items() if isinstance(value, (int, float))}

    def _remember_fetch(self, key: str) -> None:
        if self.storage is None:
            return
        try:
            state = self.source_state()
            state[key] = time.time()
            # Eski kayıtları sınırlı tut.
            if len(state) > 200:
                for stale in sorted(state, key=state.get)[: len(state) - 200]:
                    state.pop(stale, None)
            self.storage.set_setting(self.SOURCE_STATE_KEY, state)
        except Exception:  # pragma: no cover - kayıt hatası çekimi durdurmasın
            pass

    def _has_real_proxy(self) -> bool:
        return any(url != DIRECT_PROXY for url in self.pool.available)

    # ------------------------------------------------------------------ #
    # Çekim
    # ------------------------------------------------------------------ #
    def collect_source(
        self, source: str, query: str = "", location: str = "", limit: int = 20
    ) -> tuple[List[Dict[str, str]], str]:
        """Tek kaynaktan ham ilan listesi ve (varsa) hata mesajı döndürür."""
        api = get_api_source(source)
        if api is not None:
            return self._collect_api(api, query, location, limit)

        adapter = get_adapter(source)
        if adapter is None:
            message = f"Bilinmeyen kaynak: {source}"
            self.log(ScrapeLogEntry(source=source, level="error", message=message))
            return [], message

        base = self.settings.source_search_urls.get(source) or adapter.search_url
        url = adapter.build_url(query=query, location=location, base_url=base)

        # Siteye saygı: engellendiyse bekleme süresi ve aynı arama için asgari aralık.
        state = self.source_state()
        now = time.time()
        block_key = f"html-block:{source}"
        down_key = f"html-down:{source}"
        # Arama parametresi olmayan kaynakta (tek liste) sorgudan bağımsız tek aralık.
        searchable = bool(adapter.param_name) or adapter.uses_postback
        query_key = f"html:{source}|{query.strip().lower() if searchable else ''}"
        if self.settings.scraper_enforce_intervals:
            blocked_at = state.get(block_key, 0.0)
            if now - blocked_at < self.HTML_BLOCK_COOLDOWN_SECONDS:
                minutes = int((self.HTML_BLOCK_COOLDOWN_SECONDS - (now - blocked_at)) // 60) + 1
                self._note(
                    f"{adapter.display_name}: site otomatik erişimi engelledi (bot koruması); "
                    f"~{minutes} dk beklenecek, kayıtlı ilanlar kullanılıyor.",
                    source,
                )
                return [], ""
            down_at = state.get(down_key, 0.0)
            if now - down_at < self.HTML_DOWN_COOLDOWN_SECONDS:
                minutes = int((self.HTML_DOWN_COOLDOWN_SECONDS - (now - down_at)) // 60) + 1
                self._note(
                    f"{adapter.display_name}: site son denemede yanıt vermedi; ~{minutes} dk sonra yeniden denenecek.",
                    source,
                )
                return [], ""
            interval = adapter.min_interval_seconds
            override = self.settings.source_interval_overrides.get(source)
            if override is not None:
                interval = int(override)
            if now - state.get(query_key, 0.0) < interval:
                minutes = int((interval - (now - state.get(query_key, 0.0))) // 60) + 1
                self._note(
                    f"{adapter.display_name}: istek aralığı dolmadı; ~{minutes} dk sonra yeniden çekilecek "
                    "(kayıtlı ilanlar veritabanında).",
                    source,
                )
                return [], ""

        if not self._robots_allowed(url, source):
            message = f"{adapter.display_name}: robots.txt bu adresin otomatik çekimine izin vermiyor."
            self.log(ScrapeLogEntry(source=source, level="warning", message=message, url=url))
            return [], message

        self._jitter()
        # Engelleme (403/429) yanıtında aynı sayfayı ısrarla yeniden denemeyiz.
        attempts = 1 if self.pool.allow_direct and not self._has_real_proxy() else None
        html = self.fetch(url, source=source, max_attempts=attempts)
        if html and adapter.uses_postback and query:
            # ASP.NET formu: aynı oturum çereziyle, sayfadaki ViewState korunarak arama gönderilir.
            form = adapter.postback_form(html, query)
            self._jitter()
            html = self.fetch(
                url,
                source=source,
                method="POST",
                data=form,
                cookies=dict(self._last_cookies),
                headers={"Referer": url},
                max_attempts=attempts,
            )
        if not html:
            if self._last_status in BLOCKED_STATUS:
                self._remember_fetch(block_key)
                return [], (
                    f"{adapter.display_name}: site otomatik erişimi engelledi (HTTP {self._last_status}); "
                    f"{self.HTML_BLOCK_COOLDOWN_SECONDS // 3600} saat beklenecek."
                )
            if self._last_status:
                return [], f"{adapter.display_name}: sayfa alınamadı (HTTP {self._last_status})."
            # Site yanıt vermiyor: her turda dakikalarca beklememek için bir süre ara verilir.
            self._remember_fetch(down_key)
            return [], (
                f"{adapter.display_name}: sayfa alınamadı (bağlantı/zaman aşımı); "
                f"{self.HTML_DOWN_COOLDOWN_SECONDS // 60} dk sonra yeniden denenecek."
            )
        self._remember_fetch(query_key)

        raw_jobs = parse_html(source, html, base_url=url)
        if raw_jobs:
            self.log(ScrapeLogEntry(source=source, level="info", message=f"{len(raw_jobs)} ilan bulundu.", url=url))
        else:
            self.log(
                ScrapeLogEntry(
                    source=source,
                    level="warning",
                    message=(
                        "0 ilan bulundu. Sorgu sonuçsuz olabilir; sonuç beklendiği halde boşsa sayfa "
                        "yapısı değişmiş veya içerik JavaScript ile yükleniyor olabilir "
                        "(seçiciler jobmatch/sources/html_sources.py içinde güncellenebilir)."
                    ),
                    url=url,
                )
            )
        return raw_jobs, ""

    def _collect_api(self, api, query: str, location: str, limit: int) -> tuple[List[Dict[str, str]], str]:
        key_value = self.api_key_for(api.key)
        if not api.is_configured(key_value):
            message = f"{api.display_name}: API anahtarı tanımlı değil."
            self.log(ScrapeLogEntry(source=api.key, level="warning", message=message))
            return [], message

        request = api.build_request(query, location, limit, key_value)
        shown = request.get("display_url") or request["url"]
        state_key = self._state_key(api, query)
        interval = self.interval_seconds(api)
        now = time.time()

        # 1) Aralık dolmadıysa ağa çıkma: bellekteki yanıttan servis et.
        if interval > 0:
            cached = self._api_cache.get(state_key)
            if cached and now - cached[0] < interval:
                raw_jobs = api.parse(cached[1], query, limit)
                wait = max(1, int((interval - (now - cached[0])) / 60))
                self._note(
                    f"{api.display_name}: önbellekten servis edildi (yeni çekim ~{wait} dk sonra).", api.key
                )
                return raw_jobs, ""
            last = self.source_state().get(state_key)
            if last is not None and now - last < interval:
                wait = max(1, int((interval - (now - last)) / 60))
                self._note(
                    f"{api.display_name}: istek aralığı dolmadı; kaynağa saygı için ~{wait} dk "
                    "sonra yeniden çekilecek (kayıtlı ilanlar veritabanında).",
                    api.key,
                )
                return [], ""

        fetch_args = dict(
            source=api.key,
            method=request.get("method", "GET"),
            params=request.get("params") or None,
            json_body=request.get("json_body"),
            headers={"Accept": "application/json", **(request.get("headers") or {})},
            display_url=request.get("display_url", ""),
            secrets=request.get("secrets", ()),
        )
        # İstek sınırı aşıldıysa (HTTP 429) dinlenme süresi dolana dek ağa çıkılmaz.
        limit_key = f"api-limit:{api.key}"
        cooldown = float(getattr(api, "rate_limit_cooldown_seconds", 3600))
        limited_at = self.source_state().get(limit_key)
        if self.settings.scraper_enforce_intervals and limited_at is not None and now - limited_at < cooldown:
            wait = max(1, int((cooldown - (now - limited_at)) / 60))
            self._note(
                f"{api.display_name}: istek sınırı doldu; ~{wait} dk sonra yeniden denenecek "
                "(kayıtlı ilanlar veritabanında).",
                api.key,
            )
            return [], ""

        # 2) Önce doğrudan (halka açık JSON API'ler genelde proxy gerektirmez).
        text = self.fetch(request["url"], direct=bool(self.pool.allow_direct), **fetch_args)

        # 3) Engellendi / bağlantı kuramadıysa kullanıcının proxy havuzuyla yeniden dene.
        #    401 (geçersiz anahtar) ve 404 proxy ile düzelmez; denenmez.
        if text is None and self.pool.allow_direct and self.settings.scraper_proxy_fallback:
            status = self._last_status
            # 401 (geçersiz anahtar) ve 404 proxy ile düzelmez. Anahtarlı kaynakta 429 kota
            # anahtara bağlıdır; proxy ile de aşılmaz, denenmez.
            no_fallback = {401, 404} | ({429} if api.requires_key else set())
            if status not in no_fallback:
                if self._has_real_proxy():
                    self._note(
                        f"{api.display_name}: doğrudan bağlantı başarısız"
                        f"{f' (HTTP {status})' if status else ''}; proxy üzerinden yeniden deneniyor.",
                        api.key,
                    )
                    text = self.fetch(request["url"], direct=False, **fetch_args)
                    if text is not None:
                        self._note(f"{api.display_name}: proxy yedeği ile alındı.", api.key)
                else:
                    self._note(
                        f"{api.display_name}: engellendi/ulaşılamadı ve proxy havuzu boş; "
                        "PROXY_URLS ile proxy ekleyin.",
                        api.key,
                    )
        if text is None:
            if self._last_status == 429:
                self._remember_fetch(limit_key)
                hours = cooldown / 3600
                span = f"{hours:g} saat" if hours >= 1 else f"{int(cooldown // 60)} dk"
                return [], (
                    f"{api.display_name}: istek sınırı/günlük kota doldu (HTTP 429); "
                    f"{span} boyunca yeniden denenmeyecek."
                )
            return [], f"{api.display_name}: yanıt alınamadı."
        try:
            payload = json.loads(text)
        except ValueError:
            message = f"{api.display_name}: geçersiz JSON yanıtı."
            self.log(ScrapeLogEntry(source=api.key, level="error", message=message, url=shown))
            return [], message

        self._api_cache[state_key] = (time.time(), payload)
        self._remember_fetch(state_key)
        raw_jobs = api.parse(payload, query, limit)
        self.log(
            ScrapeLogEntry(source=api.key, level="info", message=f"{len(raw_jobs)} ilan bulundu.", url=shown)
        )
        return raw_jobs, ""

    def fetch_source(self, source: str, query: str = "", location: str = "") -> List[Dict[str, str]]:
        """Tek kaynaktan ham ilan listesi çeker (geriye dönük uyumlu kısa yol)."""
        raw_jobs, _error = self.collect_source(source, query=query, location=location)
        return raw_jobs

    def fetch_detail(self, source: str, raw_job: Dict[str, str]) -> Dict[str, str]:
        """İlan detay sayfasını çekerek açıklamayı zenginleştirir (hata toleranslı)."""
        url = raw_job.get("apply_url") or ""
        if not url or self.settings.scraper_detail_fetch_limit <= 0:
            return raw_job
        if get_api_source(source) is not None:
            return raw_job  # API yanıtı açıklamayı zaten içerir.
        if not self._robots_allowed(url, source):
            return raw_job
        self._jitter()
        html = self.fetch(url, source=source)
        if not html:
            return raw_job
        from bs4 import BeautifulSoup

        adapter = get_adapter(source)
        soup = BeautifulSoup(html, "html.parser")
        description = ""
        if adapter and adapter.description_selectors:
            for selector in adapter.description_selectors:
                try:
                    node = soup.select_one(selector)
                except Exception:
                    continue
                if node is not None:
                    description = " ".join(node.get_text(" ", strip=True).split())
                    if description:
                        break
        if not description:
            text = " ".join(soup.get_text(" ", strip=True).split())
            description = text[:2000]
        if description and len(description) > len(raw_job.get("description", "")):
            raw_job = dict(raw_job)
            raw_job["description"] = description
            raw_job["content_hash"] = sha256_hex(
                f"{source}|{raw_job.get('apply_url','')}|{raw_job.get('title','')}|"
                f"{raw_job.get('company','')}|{description[:200]}"
            )
        return raw_job

    def fetch_api_detail(self, source: str, raw: Dict[str, str]) -> Optional[Dict[str, str]]:
        """API kaynağının ilan detayını okuyup açıklamaya ekler (Kariyer Kapısı ilan metni, kadrolar).

        Canlı çekim kapalıysa ağa çıkılmaz. Detay alınamazsa ``None`` döner (ham ilan
        değişmez). Her ilan için bir kez çağrılması çağıranın sorumluluğundadır.
        """
        api = get_api_source(source)
        if api is None or api.detail_requests is None or api.detail_text is None:
            return None
        if not self.settings.scraper_live_enabled:
            return None
        requests = api.detail_requests(raw)
        if not requests:
            return None
        allow_direct = bool(self.pool.allow_direct)
        payloads: List[object] = []
        for request in requests:
            self._jitter()
            args = dict(
                source=source,
                method=request.get("method", "GET"),
                params=request.get("params") or None,
                json_body=request.get("json_body"),
                headers={"Accept": "application/json", **(request.get("headers") or {})},
                max_attempts=2,
            )
            text = self.fetch(request["url"], direct=allow_direct, **args)
            if (
                text is None
                and allow_direct
                and self.settings.scraper_proxy_fallback
                and self._has_real_proxy()
                and self._last_status not in {401, 404}
            ):
                text = self.fetch(request["url"], direct=False, **args)
            try:
                payloads.append(json.loads(text) if text else None)
            except ValueError:
                payloads.append(None)
        if all(payload is None for payload in payloads):
            return None
        detail = api.detail_text(payloads)
        if not detail:
            return None
        enriched = dict(raw)
        enriched["description"] = f"{raw.get('description', '')}\n{detail}".strip()
        return enriched

    def scrape(
        self,
        sources: Optional[Sequence[str]] = None,
        query: str = "",
        location: str = "",
        limit: int = 20,
        live: Optional[bool] = None,
        persist: bool = True,
    ) -> tuple[List[JobPosting], ScrapeRun]:
        """İlanları toplar, tekilleştirir ve (varsa) veritabanına yazar.

        Dönen liste yalnızca **yeni** ilanları içerir: veritabanında zaten bulunan
        ilanlar `run.duplicates` olarak sayılır ve listeye girmez. Böylece çağıranlar
        (analiz, seçim) hiçbir zaman veritabanında olmayan bir ilan kimliğiyle
        işlem yapmaz.
        """
        with self._scrape_lock:
            return self._scrape_locked(sources, query, location, limit, live, persist)

    def _scrape_locked(
        self,
        sources: Optional[Sequence[str]],
        query: str,
        location: str,
        limit: int,
        live: Optional[bool],
        persist: bool,
    ) -> tuple[List[JobPosting], ScrapeRun]:
        run = ScrapeRun(
            id=new_id("run_"),
            started_at=utc_now(),
            sources=[],
            query=query,
            location=location,
            requested=limit,
        )
        live_enabled = self.settings.scraper_live_enabled if live is None else bool(live)
        selected = self.allowed_sources(sources)
        run.sources = selected
        run.mode = "live" if live_enabled else "seed"

        # Açıkça istenen ama kullanılamayan kaynakları bildir (ör. anahtarsız Jooble).
        if sources:
            for wanted in (s.strip().lower() for s in sources if s.strip()):
                if wanted not in selected and wanted in set(known_source_keys()):
                    if not self._source_ready(wanted):
                        run.errors.append(f"{wanted}: API anahtarı tanımlı değil; atlandı.")
                    elif wanted == "linkedin" and not self.settings.scraper_enable_linkedin:
                        run.errors.append("linkedin: SCRAPER_ENABLE_LINKEDIN=false; atlandı.")

        collected: List[JobPosting] = []
        seen_hashes: set[str] = set()
        seen_external: set[tuple[str, str]] = set()
        use_db = persist and self.storage is not None
        updated_ids: List[str] = []
        expired_skipped = 0
        self._notes = []
        self.last_updated_job_ids = []

        if live_enabled and selected:
            for index, source in enumerate(selected):
                remaining = limit - len(collected)
                if remaining <= 0:
                    break
                sources_left = len(selected) - index
                share = max(1, -(-remaining // sources_left))  # tavan bölme

                raw_jobs, error = self.collect_source(source, query=query, location=location, limit=share)
                if error:
                    run.errors.append(error)
                adapter = get_adapter(source)
                detail_budget = (
                    self.settings.scraper_detail_fetch_limit
                    if get_api_source(source) is None and (adapter is None or adapter.detail_fetch)
                    else 0
                )
                taken = 0

                for raw in raw_jobs:
                    if taken >= share or len(collected) >= limit:
                        break
                    # Son başvuru tarihi geçmiş ilan hiç alınmaz.
                    if not raw.get("expires_at"):
                        raw = {**raw, "expires_at": deadline_from_text(raw.get("description", ""))}
                    if is_expired(raw.get("expires_at", "")):
                        expired_skipped += 1
                        continue
                    external_id = raw.get("external_id", "")
                    external_key = (source, external_id)
                    list_hash = raw.get("content_hash") or sha256_hex(
                        f"{source}|{raw.get('apply_url','')}|{raw.get('title','')}"
                    )
                    # Ucuz tekilleştirme: ağ çağrısı (detay sayfası) yapmadan önce.
                    if external_id and external_key in seen_external:
                        run.duplicates += 1
                        continue
                    if use_db:
                        # Kayıtlı ilan: kaynaktaki güncel bilgiyle yerinde güncelle.
                        refreshed = self.storage.refresh_job_from_source(
                            source,
                            external_id,
                            raw,
                            update_description=get_api_source(source) is not None,
                        )
                        if refreshed is not None:
                            stored, changed = refreshed
                            if changed:
                                run.updated += 1
                                updated_ids.append(stored.id)
                            else:
                                run.duplicates += 1
                            continue
                        if self.storage.job_known(source, "", list_hash):
                            run.duplicates += 1
                            continue

                    if detail_budget > 0:
                        raw = self.fetch_detail(source, raw)
                        detail_budget -= 1
                    content_hash = raw.get("content_hash") or list_hash
                    if content_hash in seen_hashes or (use_db and self.storage.job_exists_by_hash(content_hash)):
                        run.duplicates += 1
                        continue

                    seen_hashes.add(content_hash)
                    if external_id:
                        seen_external.add(external_key)
                    collected.append(self._to_job_posting(raw, content_hash, query))
                    taken += 1
        elif selected:
            run.errors.append(
                "Canlı çekim kapalı (SCRAPER_LIVE_ENABLED=false). Yalnızca kaynak listesi doğrulandı."
            )
        else:
            run.errors.append("Çekime uygun kaynak bulunamadı.")

        if use_db:
            for job in collected:
                self.storage.insert_job(job)
                run.inserted += 1

        if expired_skipped:
            self._note(f"Süresi geçmiş {expired_skipped} ilan alınmadı.")
        run.fetched = len(collected) + run.duplicates + run.updated
        run.notes = list(self._notes)
        self.last_updated_job_ids = updated_ids
        run.finished_at = utc_now()
        run.status = (
            "ok"
            if not run.errors
            else ("partial" if (run.inserted or collected or run.updated) else "failed")
        )
        self.persist_proxy_state()
        return collected, run

    def _to_job_posting(self, raw: Dict[str, str], content_hash: str, query: str) -> JobPosting:
        from jobmatch.sources.deep_links import prepare_apply_link

        link = prepare_apply_link(
            raw.get("apply_url", ""),
            title=raw.get("title", ""),
            company=raw.get("company", ""),
            source=raw.get("source", ""),
            external_id=raw.get("external_id", ""),
            description=raw.get("description", ""),
            utm_enabled=self.settings.deep_link_utm_enabled,
        )
        return JobPosting(
            source=raw.get("source", "unknown"),
            external_id=raw.get("external_id", ""),
            title=raw.get("title", ""),
            company=raw.get("company", ""),
            location=raw.get("location", ""),
            employment_type=raw.get("employment_type", ""),
            description=raw.get("description", ""),
            apply_url=link.apply_url,
            content_hash=content_hash,
            status="new",
            query=query,
            expires_at=raw.get("expires_at", "") or deadline_from_text(raw.get("description", "")),
        )

    # ------------------------------------------------------------------ #
    # Proxy yönetimi
    # ------------------------------------------------------------------ #
    def proxy_overview(self):
        from jobmatch.core.models import ProxyOverview, ScraperSettings

        return ProxyOverview(
            proxies=self.pool.states(),
            settings=ScraperSettings(
                live_enabled=self.settings.scraper_live_enabled,
                sources=list(self.settings.scraper_sources),
                enable_linkedin=self.settings.scraper_enable_linkedin,
                min_delay_seconds=self.settings.scraper_min_delay_seconds,
                max_delay_seconds=self.settings.scraper_max_delay_seconds,
                max_retries=self.settings.scraper_max_retries,
                timeout_seconds=self.settings.scraper_timeout_seconds,
                backoff_base_seconds=self.settings.scraper_backoff_base_seconds,
                detail_fetch_limit=self.settings.scraper_detail_fetch_limit,
                proxy_urls=[mask_proxy_credentials(url) for url in self.settings.proxy_urls],
                rotation_strategy=self.pool.rotation_strategy,
                allow_direct=self.pool.allow_direct,
                persist_stats=self.settings.proxy_persist_stats,
            ),
            live_allowed_sources=self.allowed_sources(),
            stats=self.pool.stats(),
            rotation_strategy=self.pool.rotation_strategy,
            allow_direct=self.pool.allow_direct,
            health_url=self.settings.proxy_health_url,
        )


# --------------------------------------------------------------------------- #
# Geriye dönük uyum fonksiyonları
# --------------------------------------------------------------------------- #
def _default_storage() -> Optional[Storage]:
    try:
        settings = get_settings()
        return Storage(settings.database_path)
    except Exception:  # pragma: no cover - yalnızca eski kullanım için
        return None


def ilanlari_topla(
    kaynak: str = "kariyer.net",
    anahtar_kelime: str = "",
    limit: int = 20,
    live: Optional[bool] = None,
) -> List[Dict[str, str]]:
    """Eski arayüz: ham ilan sözlükleri döndürür."""
    service = ScraperService(storage=None)
    raw = service.fetch_source(kaynak, query=anahtar_kelime) if (
        live if live is not None else service.settings.scraper_live_enabled
    ) else []
    return raw[:limit]


def ilanlari_cek(
    kaynak: str = "kariyer.net",
    anahtar_kelime: str = "",
    limit: int = 20,
    live: Optional[bool] = None,
) -> List[Dict[str, str]]:
    """`ilanlari_topla` takma adı."""
    return ilanlari_topla(kaynak=kaynak, anahtar_kelime=anahtar_kelime, limit=limit, live=live)


def ilanlari_topla_ve_kaydet(
    kaynak: str = "kariyer.net",
    anahtar_kelime: str = "",
    limit: int = 20,
    live: Optional[bool] = None,
) -> List[Dict[str, str]]:
    """Eski arayüz: ilanları toplar ve veritabanına kaydeder."""
    storage = _default_storage()
    service = ScraperService(storage=storage)
    jobs, _run = service.scrape(
        sources=[kaynak], query=anahtar_kelime, limit=limit, live=live, persist=storage is not None
    )
    return [job.model_dump() for job in jobs]


def ilanlari_cek_ve_kaydet(
    kaynak: str = "kariyer.net",
    anahtar_kelime: str = "",
    limit: int = 20,
    live: Optional[bool] = None,
) -> List[Dict[str, str]]:
    """`ilanlari_topla_ve_kaydet` takma adı."""
    return ilanlari_topla_ve_kaydet(kaynak=kaynak, anahtar_kelime=anahtar_kelime, limit=limit, live=live)


def main() -> int:
    """Komut satırı: `python -m jobmatch.sources.scraper [kaynak] [anahtar kelime] [limit]`."""
    import sys

    source = sys.argv[1] if len(sys.argv) > 1 else "kariyer.net"
    query = sys.argv[2] if len(sys.argv) > 2 else ""
    limit = int(sys.argv[3]) if len(sys.argv) > 3 else 20

    service = ScraperService(storage=_default_storage())
    jobs, run = service.scrape(sources=[source], query=query, limit=limit)
    print(f"Çalışma: {run.id} | durum={run.status} | çekilen={run.fetched} | kaydedilen={run.inserted}")
    for job in jobs:
        print(f"- [{job.source}] {job.title} @ {job.company} -> {job.apply_url}")
    for entry in service.recent_logs(20):
        print(f"  log[{entry['level']}] {entry['source']}: {entry['message']}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
