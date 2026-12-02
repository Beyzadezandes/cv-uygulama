"""Proxy havuzu: sağlık kontrolü, rotasyon, hata sayacı ve bekleme süresi.

Havuz her zaman "doğrudan bağlantı" seçeneğini de içerir; havuz boş veya
devre dışıysa trafik proxy'siz akar. 403/429 gibi engelleme yanıtlarında
proxy otomatik olarak değiştirilir.
"""
from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import httpx

from models import ProxyState
from utils import utc_now

DIRECT_PROXY = "direct"


@dataclass
class ProxyEntry:
    url: str
    enabled: bool = True
    healthy: bool = True
    success_count: int = 0
    failure_count: int = 0
    consecutive_failures: int = 0
    avg_latency_ms: Optional[float] = None
    cooldown_until: float = 0.0
    last_checked_at: Optional[str] = None
    last_error: str = ""

    def to_state(self) -> ProxyState:
        return ProxyState(
            url=self.url,
            enabled=self.enabled,
            healthy=self.healthy,
            success_count=self.success_count,
            failure_count=self.failure_count,
            consecutive_failures=self.consecutive_failures,
            avg_latency_ms=self.avg_latency_ms,
            cooldown_until=self.cooldown_until,
            last_checked_at=self.last_checked_at,
            last_error=self.last_error,
        )


@dataclass
class ProxyPool:
    """Sağlık kontrolü yapılan, döndürmeli proxy listesi."""

    urls: List[str] = field(default_factory=list)
    health_url: str = "https://example.com/"
    cooldown_seconds: int = 120
    max_consecutive_failures: int = 3
    timeout_seconds: float = 10.0
    include_direct: bool = True
    entries: Dict[str, ProxyEntry] = field(default_factory=dict)
    _cursor: int = 0
    _rng: random.Random = field(default_factory=random.Random)

    def __post_init__(self) -> None:
        for url in self.urls:
            self.entries[url] = ProxyEntry(url=url)
        if self.include_direct:
            self.entries[DIRECT_PROXY] = ProxyEntry(url=DIRECT_PROXY)

    # ------------------------------------------------------------------ #
    @property
    def available(self) -> List[str]:
        now = time.time()
        return [
            url
            for url, entry in self.entries.items()
            if entry.enabled and entry.healthy and entry.cooldown_until <= now
        ]

    def states(self) -> List[ProxyState]:
        return [entry.to_state() for entry in self.entries.values()]

    def next_proxy(self) -> str:
        """Bir sonraki kullanılabilir proxy'yi döndürür; yoksa doğrudan bağlantı."""
        candidates = self.available
        if not candidates:
            return DIRECT_PROXY
        # Rastgele seçim, ardından kısa süreliğine aynı proxy'yi tekrar kullanma.
        url = self._rng.choice(candidates)
        self._cursor = (self._cursor + 1) % max(len(candidates), 1)
        return url

    def proxy_for(self, url: str) -> Optional[str]:
        """`url` için proxy'yi sözlük biçiminde döndürür (None = doğrudan)."""
        proxy = self.next_proxy()
        if proxy == DIRECT_PROXY:
            return None
        return proxy

    # ------------------------------------------------------------------ #
    def report_success(self, proxy: str, latency_ms: Optional[float] = None) -> None:
        entry = self.entries.get(proxy)
        if entry is None:
            return
        entry.success_count += 1
        entry.consecutive_failures = 0
        entry.healthy = True
        entry.last_checked_at = utc_now()
        entry.last_error = ""
        if latency_ms is not None:
            if entry.avg_latency_ms is None:
                entry.avg_latency_ms = float(latency_ms)
            else:
                entry.avg_latency_ms = round((entry.avg_latency_ms * 3 + latency_ms) / 4, 2)

    def report_failure(self, proxy: str, error: str) -> None:
        entry = self.entries.get(proxy)
        if entry is None:
            return
        entry.failure_count += 1
        entry.consecutive_failures += 1
        entry.last_checked_at = utc_now()
        entry.last_error = error[:200]
        if entry.consecutive_failures >= self.max_consecutive_failures:
            entry.healthy = False
            entry.cooldown_until = time.time() + self.cooldown_seconds

    def rotate(self, proxy: str) -> str:
        """Engelleme sonrası farklı bir proxy seçer."""
        self.report_failure(proxy, "engelleme (403/429) sonrası rotasyon")
        return self.next_proxy()

    # ------------------------------------------------------------------ #
    def health_check(self, transport: Optional[httpx.BaseTransport] = None) -> List[ProxyState]:
        """Her proxy'yi `health_url` üzerinde sınar; sonuçları günceller."""
        for url, entry in list(self.entries.items()):
            if url == DIRECT_PROXY:
                entry.healthy = True
                entry.last_checked_at = utc_now()
                continue
            proxies = url if "://" in url else f"http://{url}"
            try:
                with httpx.Client(
                    timeout=self.timeout_seconds, transport=transport, proxy=proxies, follow_redirects=True
                ) as client:
                    started = time.perf_counter()
                    response = client.get(self.health_url)
                    latency = (time.perf_counter() - started) * 1000
                if response.status_code < 400:
                    self.report_success(url, latency)
                else:
                    self.report_failure(url, f"sağlık kontrolü HTTP {response.status_code}")
            except Exception as exc:  # ağ hatası, zaman aşımı, geçersiz proxy biçimi
                self.report_failure(url, f"sağlık kontrolü hatası: {exc}")
        return self.states()

    def toggle(self, url: str, enabled: bool) -> Optional[ProxyState]:
        entry = self.entries.get(url)
        if entry is None:
            return None
        entry.enabled = enabled
        if enabled:
            entry.healthy = True
            entry.consecutive_failures = 0
            entry.cooldown_until = 0.0
        return entry.to_state()


def build_pool(
    proxy_urls: List[str],
    *,
    health_url: str = "https://example.com/",
    cooldown_seconds: int = 120,
    max_consecutive_failures: int = 3,
    timeout_seconds: float = 10.0,
) -> ProxyPool:
    return ProxyPool(
        urls=list(proxy_urls),
        health_url=health_url,
        cooldown_seconds=cooldown_seconds,
        max_consecutive_failures=max_consecutive_failures,
        timeout_seconds=timeout_seconds,
    )
