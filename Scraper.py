#!/usr/bin/env python3
"""Proxy destekli ilan toplayıcı.

Kaynak adaptörleri `job_sources.py`, proxy havuzu `proxy_pool.py` içindedir.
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

import random
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

import httpx

from config import Settings, get_settings
from job_sources import SOURCES, get_adapter, parse_html
from models import JobPosting, ProxyState, ScrapeRun
from proxy_pool import (
    DIRECT_PROXY,
    ProxyError,
    ProxyPool,
    build_pool,
    mask_proxy_credentials,
)
from storage import Storage
from utils import new_id, sha256_hex, utc_now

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
    def allowed_sources(self, requested: Optional[Sequence[str]] = None) -> List[str]:
        """Canlı çekime izin verilen kaynakları belirler.

        LinkedIn varsayılan olarak kapalıdır (`SCRAPER_ENABLE_LINKEDIN`).
        Canlı çekim kapalıyken (`SCRAPER_LIVE_ENABLED=false`) hiçbir kaynak
        dışarıya istek atmaz.
        """
        configured = [s for s in self.settings.scraper_sources if s in SOURCES]
        if not self.settings.scraper_enable_linkedin:
            configured = [s for s in configured if s != "linkedin"]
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
        # httxt özel transport'u proxy bağlantısının önüne koyar.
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
            },
        )

    def _jitter(self) -> None:
        low = self.settings.scraper_min_delay_seconds
        high = max(low, self.settings.scraper_max_delay_seconds)
        if high <= 0:
            return
        self._sleep(self._rng.uniform(low, high))

    def fetch(self, url: str, source: str = "") -> Optional[str]:
        """Tek sayfayı indirir; hata durumunda `None` döner (loglanmış olarak).

        Her denemede havuzdan bir proxy seçilir. 403/429 gibi engelleme yanıtlarında
        proxy devre dışı bırakılır ve sıradaki denemede başka bir proxy kullanılır.
        `PROXY_ALLOW_DIRECT=false` ise doğrudan bağlantı hiç seçilmez.
        """
        attempts = self.settings.scraper_max_retries
        base_backoff = self.settings.scraper_backoff_base_seconds
        last_proxy = DIRECT_PROXY

        for attempt in range(1, attempts + 1):
            try:
                proxy = self.pool.next_proxy()
            except ProxyError as exc:
                self.log(
                    ScrapeLogEntry(
                        source=source,
                        level="error",
                        message=f"Proxy seçilemedi: {exc}",
                        url=url,
                        attempt=attempt,
                    )
                )
                return None
            last_proxy = proxy
            started = time.perf_counter()
            try:
                with self._client(proxy) as client:
                    response = client.get(url)
                duration = (time.perf_counter() - started) * 1000

                if response.status_code in BLOCKED_STATUS:
                    self.log(
                        ScrapeLogEntry(
                            source=source,
                            level="warning",
                            message=f"Engelleme yanıtı (HTTP {response.status_code}); proxy değiştiriliyor.",
                            url=url,
                            proxy=proxy,
                            status_code=response.status_code,
                            attempt=attempt,
                            duration_ms=round(duration, 2),
                        )
                    )
                    self.pool.report_block(proxy, response.status_code)
                    if attempt < attempts:
                        self._sleep(base_backoff * (2 ** (attempt - 1)) + self._rng.uniform(0, 0.5))
                    continue

                if response.status_code >= 400:
                    self.log(
                        ScrapeLogEntry(
                            source=source,
                            level="error",
                            message=f"HTTP {response.status_code}",
                            url=url,
                            proxy=proxy,
                            status_code=response.status_code,
                            attempt=attempt,
                            duration_ms=round(duration, 2),
                        )
                    )
                    self.pool.report_failure(proxy, f"HTTP {response.status_code}")
                    if attempt < attempts:
                        self._sleep(base_backoff * (attempt - 1) + self._rng.uniform(0, 0.5))
                    continue

                self.pool.report_success(proxy, duration)
                self.log(
                    ScrapeLogEntry(
                        source=source,
                        level="info",
                        message="Sayfa başarıyla alındı.",
                        url=url,
                        proxy=proxy,
                        status_code=response.status_code,
                        attempt=attempt,
                        duration_ms=round(duration, 2),
                    )
                )
                return response.text

            except httpx.HTTPError as exc:
                duration = (time.perf_counter() - started) * 1000
                self.log(
                    ScrapeLogEntry(
                        source=source,
                        level="error",
                        message=f"Bağlantı hatası: {exc}",
                        url=url,
                        proxy=proxy,
                        attempt=attempt,
                        duration_ms=round(duration, 2),
                    )
                )
                self.pool.report_failure(proxy, str(exc))
                if attempt < attempts:
                    self._sleep(base_backoff * (2 ** (attempt - 1)) + self._rng.uniform(0, 0.5))

        self.log(
            ScrapeLogEntry(
                source=source,
                level="error",
                message="Tüm denemeler başarısız oldu.",
                url=url,
                proxy=last_proxy,
                attempt=attempts,
            )
        )
        self.persist_proxy_state()
        return None

    # ------------------------------------------------------------------ #
    # Çekim
    # ------------------------------------------------------------------ #
    def fetch_source(self, source: str, query: str = "", location: str = "") -> List[Dict[str, str]]:
        """Tek kaynaktan ham ilan listesi çeker."""
        adapter = get_adapter(source)
        if adapter is None:
            self.log(ScrapeLogEntry(source=source, level="error", message="Bilinmeyen kaynak."))
            return []

        url = adapter.build_url(query=query, location=location)
        self._jitter()
        html = self.fetch(url, source=source)
        if not html:
            return []

        raw_jobs = parse_html(source, html, base_url=url)
        self.log(
            ScrapeLogEntry(
                source=source,
                level="info",
                message=f"{len(raw_jobs)} ilan bulundu.",
                url=url,
            )
        )
        return raw_jobs

    def fetch_detail(self, source: str, raw_job: Dict[str, str]) -> Dict[str, str]:
        """İlan detay sayfasını çekerek açıklamayı zenginleştirir (hata toleranslı)."""
        url = raw_job.get("apply_url") or ""
        if not url:
            return raw_job
        detail_limit = self.settings.scraper_detail_fetch_limit
        if detail_limit <= 0:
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
                node = soup.select_one(selector)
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

    def scrape(
        self,
        sources: Optional[Sequence[str]] = None,
        query: str = "",
        location: str = "",
        limit: int = 20,
        live: Optional[bool] = None,
        persist: bool = True,
    ) -> tuple[List[JobPosting], ScrapeRun]:
        """İlanları toplar, tekilleştirir ve (varsa) veritabanına yazar."""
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

        collected: List[JobPosting] = []
        seen_hashes: set[str] = set()

        if live_enabled and selected:
            for source in selected:
                raw_jobs = self.fetch_source(source, query=query, location=location)
                for raw in raw_jobs[: max(limit, 0) or len(raw_jobs)]:
                    raw = self.fetch_detail(source, raw)
                    content_hash = raw.get("content_hash") or sha256_hex(
                        f"{source}|{raw.get('apply_url','')}|{raw.get('title','')}"
                    )
                    if content_hash in seen_hashes:
                        run.duplicates += 1
                        continue
                    seen_hashes.add(content_hash)
                    job = self._to_job_posting(raw, content_hash, query)
                    collected.append(job)
                    if len(collected) >= limit:
                        break
                if len(collected) >= limit:
                    break
        elif selected:
            run.errors.append(
                "Canlı çekim kapalı (SCRAPER_LIVE_ENABLED=false). Yalnızca kaynak listesi doğrulandı."
            )
        else:
            run.errors.append("Çekime uygun kaynak bulunamadı.")

        run.fetched = len(collected)

        if persist and self.storage is not None:
            for job in collected:
                if self.storage.job_exists_by_hash(job.content_hash):
                    run.duplicates += 1
                    continue
                self.storage.insert_job(job)
                run.inserted += 1

        run.finished_at = utc_now()
        run.status = "ok" if not run.errors else ("partial" if run.inserted else "failed")
        self.persist_proxy_state()
        return collected, run

    def _to_job_posting(self, raw: Dict[str, str], content_hash: str, query: str) -> JobPosting:
        from deep_links import prepare_apply_link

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
        )

    # ------------------------------------------------------------------ #
    # Proxy yönetimi
    # ------------------------------------------------------------------ #
    def proxy_overview(self):
        from models import ProxyOverview, ScraperSettings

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
    """Komut satırı: `python Scraper.py [kaynak] [anahtar kelime]`."""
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
