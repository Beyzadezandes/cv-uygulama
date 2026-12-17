"""Proxy havuzu: sağlık kontrolü, rotasyon, hata sayacı, bekleme süresi ve kalıcı durum.

Havuz her zaman "doğrudan bağlantı" (`direct`) seçeneğini de içerir; ancak
`allow_direct=False` iken doğrudan bağlantı **kullanılmaz** — trafik yalnızca
proxy üzerinden akar (IP sızıntısını önler).

Özellikler:
* URL normalizasyonu: `host:port`, `http://…`, `socks5://user:pass@host:port`.
* Rotasyon stratejileri: `random`, `round_robin`, `least_failures`.
* Sağlık kontrolü ve tek proxy doğrulama.
* Başarı/istatistik kalıcılığı (JSON dökümü ile).
* Engelleme (403/429) sayacı ve zorunlu rotasyon.
"""
from __future__ import annotations

import random
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse, urlunparse

import httpx

from jobmatch.core.models import ProxyState, ProxyStats
from jobmatch.core.utils import utc_now

DIRECT_PROXY = "direct"

#: Desteklenen rotasyon stratejileri.
ROTATION_STRATEGIES = ("random", "round_robin", "least_failures")

#: Proxy adresinde izin verilen şemalar.
SUPPORTED_SCHEMES = ("http", "https", "socks5", "socks5h")

_HOST_PORT_RE = re.compile(r"^(?:(?P<auth>[^@/\s]+)@)?(?P<host>\[[0-9a-fA-F:]+\]|[^:/\s]+):(?P<port>\d{1,5})$")


class ProxyError(ValueError):
    """Geçersiz proxy adresi veya havuz işlemi hatası."""


def normalize_proxy_url(url: str) -> str:
    """Proxy adresini kanonik biçime getirir.

    `host:port` → `http://host:port`; şema zaten varsa korunur; kullanıcı adı/parola
    korunur. SOCKS adresleri `httpx-socks` eklentisi olmadan çalışmaz; bu durum
    doğrulamada anlaşılır bir hata mesajıyla bildirilir.
    """
    raw = (url or "").strip()
    if not raw:
        raise ProxyError("Proxy adresi boş.")
    if raw.lower() in {DIRECT_PROXY, "none", "yok"}:
        return DIRECT_PROXY

    if "://" not in raw:
        match = _HOST_PORT_RE.match(raw)
        if not match:
            raise ProxyError(
                f"Geçersiz proxy adresi: {url!r}. Beklenen biçimler: host:port, http://host:port, socks5://kullanici:sifre@host:port"
            )
        host = match.group("host")
        port = int(match.group("port"))
        if not (1 <= port <= 65535):
            raise ProxyError(f"Geçersiz proxy portu: {port}")
        _reject_internal_host(host)
        auth = match.group("auth")
        authority = f"{auth}@{host}:{port}" if auth else f"{host}:{port}"
        return f"http://{authority}"

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "http").lower()
    if scheme not in SUPPORTED_SCHEMES:
        raise ProxyError(
            f"Desteklenmeyen proxy şeması: {scheme}. İzin verilenler: {', '.join(SUPPORTED_SCHEMES)}"
        )
    if not parsed.hostname:
        raise ProxyError(f"Geçersiz proxy adresi: {url!r} (host eksik).")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ProxyError(f"Geçersiz proxy portu: {url!r}") from exc
    if port is not None and not (1 <= port <= 65535):
        raise ProxyError(f"Geçersiz proxy portu: {port}")

    _reject_internal_host(parsed.hostname)
    netloc = parsed.hostname
    if ":" in netloc and not netloc.startswith("["):
        netloc = f"[{netloc}]"
    if port:
        netloc = f"{netloc}:{port}"
    if parsed.username:
        credentials = parsed.username
        if parsed.password:
            credentials = f"{credentials}:{parsed.password}"
        netloc = f"{credentials}@{netloc}"
    return urlunparse((scheme, netloc, "", "", "", ""))



#: Proxy olarak kabul edilmeyen adresler: bulut meta veri servisi (169.254.169.254 vb.),
#: bağlantı-yerel, belirsiz ve çok noktaya yayın adresleri. Bunlar proxy olamaz; yalnızca
#: sunucunun iç ağını yoklamak (SSRF) için kullanılabilir. 127.0.0.1 gibi yerel proxy'ler serbesttir.
_BLOCKED_PROXY_HOSTS = {"metadata.google.internal", "metadata", "instance-data", "instance-data.ec2.internal"}


def _reject_internal_host(host: str) -> None:
    import ipaddress

    name = host.strip("[]").lower().rstrip(".")
    if name in _BLOCKED_PROXY_HOSTS:
        raise ProxyError(f"Bu adres proxy olarak kullanılamaz: {host}")
    try:
        ip = ipaddress.ip_address(name)
    except ValueError:
        return
    if ip.is_link_local or ip.is_unspecified or ip.is_multicast or ip.is_reserved:
        raise ProxyError(f"Bu adres proxy olarak kullanılamaz: {host}")


def proxy_display_name(url: str) -> str:
    """Kullanıcı adı/parolayı gizleyen görünen ad."""
    if url == DIRECT_PROXY:
        return "Doğrudan bağlantı"
    parsed = urlparse(url)
    host = parsed.hostname or url
    if parsed.port:
        host = f"{host}:{parsed.port}"
    return host


def mask_proxy_credentials(url: str) -> str:
    """Proxy adresindeki parolayı gizler; kullanıcı adı korunur.

    `http://kullanici:parola@host:port` → `http://kullanici:***@host:port`.
    Panelde ve API yanıtlarında gösterilirken sır (parola) ekranda görünmez.
    """
    raw = (url or "").strip()
    if not raw or raw == DIRECT_PROXY:
        return raw
    try:
        parsed = urlparse(raw)
    except ValueError:
        return raw
    if not parsed.username:
        return raw
    netloc = parsed.hostname or ""
    if ":" in netloc and not netloc.startswith("["):
        netloc = f"[{netloc}]"
    if parsed.port:
        netloc = f"{netloc}:{parsed.port}"
    credentials = parsed.username
    if parsed.password:
        credentials = f"{credentials}:***"
    return urlunparse((parsed.scheme, f"{credentials}@{netloc}", parsed.path, "", "", ""))


def mask_secret_in_text(text: str, secret: str) -> str:
    """Metindeki gizli adresi maskeli biçimle değiştirir (hata mesajları için)."""
    if not text or not secret:
        return text or ""
    return text.replace(secret, mask_proxy_credentials(secret))


@dataclass
class ProxyEntry:
    url: str
    label: str = ""
    origin: str = "manual"  # env | manual
    enabled: bool = True
    healthy: bool = True
    success_count: int = 0
    failure_count: int = 0
    consecutive_failures: int = 0
    blocks: int = 0
    avg_latency_ms: Optional[float] = None
    cooldown_until: float = 0.0
    last_checked_at: Optional[str] = None
    last_error: str = ""
    added_at: str = ""

    @property
    def is_direct(self) -> bool:
        return self.url == DIRECT_PROXY

    @property
    def success_rate(self) -> float:
        total = self.success_count + self.failure_count
        return round(self.success_count / total, 4) if total else 0.0

    @property
    def in_cooldown(self) -> bool:
        return self.cooldown_until > time.time()

    def to_state(self) -> ProxyState:
        # API yanıtı: parola hiçbir alanda açık dönmez. Panel işlemleri maskeli adresle
        # yapılır ve sunucu bunu ProxyPool.resolve ile gerçek kayda çözer.
        masked = mask_proxy_credentials(self.url)
        return ProxyState(
            url=masked,
            masked_url=masked,
            enabled=self.enabled,
            healthy=self.healthy,
            success_count=self.success_count,
            failure_count=self.failure_count,
            consecutive_failures=self.consecutive_failures,
            avg_latency_ms=self.avg_latency_ms,
            cooldown_until=self.cooldown_until,
            last_checked_at=self.last_checked_at,
            last_error=mask_secret_in_text(self.last_error, self.url),
            label=self.label or proxy_display_name(self.url),
            origin=self.origin,
            added_at=self.added_at,
            is_direct=self.is_direct,
            success_rate=self.success_rate,
            in_cooldown=self.in_cooldown,
        )

    def to_dict(self) -> Dict[str, Any]:
        """Kalıcı kayıt için düz sözlük."""
        return {
            "url": self.url,
            "label": self.label,
            "origin": self.origin,
            "enabled": self.enabled,
            "healthy": self.healthy,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
            "consecutive_failures": self.consecutive_failures,
            "blocks": self.blocks,
            "avg_latency_ms": self.avg_latency_ms,
            "cooldown_until": self.cooldown_until,
            "last_checked_at": self.last_checked_at,
            "last_error": mask_secret_in_text(self.last_error, self.url),
            "added_at": self.added_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProxyEntry":
        return cls(
            url=str(data.get("url") or ""),
            label=str(data.get("label") or ""),
            origin=str(data.get("origin") or "manual"),
            enabled=bool(data.get("enabled", True)),
            healthy=bool(data.get("healthy", True)),
            success_count=int(data.get("success_count") or 0),
            failure_count=int(data.get("failure_count") or 0),
            consecutive_failures=int(data.get("consecutive_failures") or 0),
            blocks=int(data.get("blocks") or 0),
            avg_latency_ms=data.get("avg_latency_ms"),
            cooldown_until=float(data.get("cooldown_until") or 0.0),
            last_checked_at=data.get("last_checked_at"),
            last_error=str(data.get("last_error") or ""),
            added_at=str(data.get("added_at") or ""),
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
    allow_direct: bool = True
    rotation_strategy: str = "random"
    entries: Dict[str, ProxyEntry] = field(default_factory=dict)
    _cursor: int = 0
    _rng: random.Random = field(default_factory=random.Random)
    rotations: int = 0
    blocks: int = 0

    def __post_init__(self) -> None:
        if self.rotation_strategy not in ROTATION_STRATEGIES:
            self.rotation_strategy = "random"
        for url in self.urls:
            try:
                normalized = normalize_proxy_url(url)
            except ProxyError:
                continue
            if normalized not in self.entries:
                self.entries[normalized] = ProxyEntry(url=normalized, origin="env", added_at=utc_now())
        if self.include_direct and DIRECT_PROXY not in self.entries:
            self.entries[DIRECT_PROXY] = ProxyEntry(
                url=DIRECT_PROXY, label="Doğrudan bağlantı", origin="system", added_at=utc_now()
            )

    # ------------------------------------------------------------------ #
    # Sorgular
    # ------------------------------------------------------------------ #
    @property
    def available(self) -> List[str]:
        """Kullanılabilir proxy adresleri (engelli, pasif veya bekleme süresi dolmamış olanlar hariç).

        Doğrudan bağlantı (`direct`) gerçek bir proxy değildir; yedek olarak her zaman
        kullanılabilir kabul edilir (izin verildiğinde).
        """
        now = time.time()
        result = [
            url
            for url, entry in self.entries.items()
            if url != DIRECT_PROXY and entry.enabled and entry.healthy and entry.cooldown_until <= now
        ]
        if self.allow_direct and DIRECT_PROXY in self.entries:
            result.append(DIRECT_PROXY)
        return result

    @property
    def usable_proxies(self) -> List[str]:
        """Doğrudan bağlantı hariç kullanılabilir proxy'ler."""
        return [url for url in self.available if url != DIRECT_PROXY]

    def states(self) -> List[ProxyState]:
        return [entry.to_state() for entry in self.entries.values()]

    def get(self, url: str) -> Optional[ProxyEntry]:
        return self.entries.get(url)

    def resolve(self, token: str) -> Optional[ProxyEntry]:
        """Proxy'yi ham veya maskeli adresle bulur.

        Panel ve API istemcileri kimlik bilgisini görmemek için maskeli adresi
        (`http://kullanici:***@host:port`) kullanabilir; sunucu bunu gerçek
        havuz kaydına çözer.
        """
        raw = (token or "").strip()
        if not raw:
            return None
        entry = self.entries.get(raw)
        if entry is not None:
            return entry
        try:
            normalized = normalize_proxy_url(raw)
        except ProxyError:
            normalized = raw
        entry = self.entries.get(normalized)
        if entry is not None:
            return entry
        # Maskeli adresle eşleşme.
        for candidate in self.entries.values():
            if mask_proxy_credentials(candidate.url) == raw:
                return candidate
            if candidate.url == raw:
                return candidate
        return None

    def stats(self) -> ProxyStats:
        entries = list(self.entries.values())
        success = sum(entry.success_count for entry in entries)
        failure = sum(entry.failure_count for entry in entries)
        requests = success + failure
        latencies = [entry.avg_latency_ms for entry in entries if entry.avg_latency_ms is not None]
        return ProxyStats(
            total=len(entries),
            enabled=sum(1 for entry in entries if entry.enabled),
            healthy=sum(1 for entry in entries if entry.healthy),
            in_cooldown=sum(1 for entry in entries if entry.in_cooldown),
            success_count=success,
            failure_count=failure,
            requests=requests,
            success_rate=round(success / requests, 4) if requests else 0.0,
            avg_latency_ms=round(sum(latencies) / len(latencies), 2) if latencies else None,
            rotations=self.rotations,
            blocks=self.blocks,
        )

    # ------------------------------------------------------------------ #
    # Havuz yönetimi
    # ------------------------------------------------------------------ #
    def add(self, url: str, label: str = "", origin: str = "manual") -> ProxyEntry:
        """Havuza proxy ekler (normalleştirilmiş adresle)."""
        normalized = normalize_proxy_url(url)
        if normalized == DIRECT_PROXY:
            raise ProxyError("Doğrudan bağlantı havuza eklenemez.")
        existing = self.entries.get(normalized)
        if existing is not None:
            if label:
                existing.label = label
            return existing
        entry = ProxyEntry(url=normalized, label=label, origin=origin, added_at=utc_now())
        self.entries[normalized] = entry
        return entry

    def remove(self, url: str) -> bool:
        """Proxy'yi havuzdan çıkarır."""
        normalized = normalize_proxy_url(url)
        entry = self.entries.pop(normalized, None)
        return entry is not None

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

    def set_rotation_strategy(self, strategy: str) -> str:
        if strategy not in ROTATION_STRATEGIES:
            raise ProxyError(
                f"Bilinmeyen rotasyon stratejisi: {strategy}. İzin verilenler: {', '.join(ROTATION_STRATEGIES)}"
            )
        self.rotation_strategy = strategy
        self._cursor = 0
        return strategy

    def set_allow_direct(self, allow: bool) -> None:
        self.allow_direct = bool(allow)

    # ------------------------------------------------------------------ #
    # Seçim
    # ------------------------------------------------------------------ #
    def next_proxy(self) -> str:
        """Kullanılabilir bir proxy seçer.

        Davranış:
        * Kullanılabilir gerçek proxy varsa **her zaman onlardan biri** seçilir;
          doğrudan bağlantı yalnızca gerçek proxy yoksa yedek olarak kullanılır.
        * `allow_direct=False` iken hiçbir proxy kullanılabilir değilse doğrudan
          bağlantı **seçilmez**; çağıran taraf hata ele alır (IP sızıntısı olmaz).
        """
        proxies = [url for url in self.available if url != DIRECT_PROXY]
        if proxies:
            candidates = proxies
        elif self.allow_direct and DIRECT_PROXY in self.available:
            return DIRECT_PROXY
        else:
            raise ProxyError("Kullanılabilir proxy yok ve doğrudan bağlantı kapalı.")

        if self.rotation_strategy == "round_robin":
            url = candidates[self._cursor % len(candidates)]
            self._cursor = (self._cursor + 1) % len(candidates)
            return url

        if self.rotation_strategy == "least_failures":
            def score(candidate: str) -> tuple:
                entry = self.entries[candidate]
                total = entry.success_count + entry.failure_count
                return (entry.failure_count, entry.consecutive_failures, -entry.success_count, total)

            return sorted(candidates, key=score)[0]

        return self._rng.choice(candidates)

    def proxy_for(self, url: str) -> Optional[str]:
        """`url` için proxy'yi sözlük biçiminde döndürür (None = doğrudan)."""
        proxy = self.next_proxy()
        if proxy == DIRECT_PROXY:
            return None
        return proxy

    # ------------------------------------------------------------------ #
    # Raporlama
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
        # Doğrudan bağlantı bir yedek yoldur; devre dışı bırakılmaz.
        if entry.is_direct:
            return
        if entry.consecutive_failures >= self.max_consecutive_failures:
            entry.healthy = False
            entry.cooldown_until = time.time() + self.cooldown_seconds

    def report_block(self, proxy: str, status_code: int) -> None:
        """Engelleme (403/429) sayacını artırır ve proxy'yi devre dışı bırakır."""
        entry = self.entries.get(proxy)
        self.blocks += 1
        if entry is not None:
            entry.blocks += 1
            entry.failure_count += 1
            entry.last_checked_at = utc_now()
            entry.last_error = f"engelleme: HTTP {status_code}"
            if entry.is_direct:
                return
            entry.consecutive_failures += 1
            entry.healthy = False
            entry.cooldown_until = time.time() + self.cooldown_seconds

    def rotate(self, proxy: str, status_code: int = 429) -> str:
        """Engelleme sonrası farklı bir proxy seçer."""
        self.rotations += 1
        self.report_block(proxy, status_code)
        return self.next_proxy()

    # ------------------------------------------------------------------ #
    # Sağlık kontrolü
    # ------------------------------------------------------------------ #
    def _check_one(self, url: str, transport: Optional[httpx.BaseTransport] = None) -> ProxyState:
        entry = self.entries[url]
        if url == DIRECT_PROXY:
            entry.healthy = True
            entry.last_checked_at = utc_now()
            entry.last_error = ""
            return entry.to_state()

        if url.startswith("socks5"):
            try:
                import httpx_socks  # noqa: F401
            except ImportError:
                message = "SOCKS proxy desteği için 'pip install httpx-socks' gerekir."
                self.report_failure(url, message)
                entry.healthy = False
                return entry.to_state()

        try:
            # Özel transport verildiğinde (test/örnek kukla) proxy parametresi
            # verilmez; httpx özel transport'u proxy bağlantısının önüne koyar.
            proxy_arg = None if transport is not None else url
            with httpx.Client(
                timeout=self.timeout_seconds, transport=transport, proxy=proxy_arg, follow_redirects=True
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
        return entry.to_state()

    def health_check(self, transport: Optional[httpx.BaseTransport] = None) -> List[ProxyState]:
        """Tüm proxy'leri `health_url` üzerinde sınar; sonuçları günceller."""
        return [self._check_one(url, transport) for url in list(self.entries)]

    def validate(self, url: str, transport: Optional[httpx.BaseTransport] = None) -> ProxyState:
        """Tek bir proxy'yi doğrular."""
        normalized = normalize_proxy_url(url)
        if normalized not in self.entries:
            raise ProxyError(f"Proxy havuzda bulunamadı: {url}")
        return self._check_one(normalized, transport)

    # ------------------------------------------------------------------ #
    # Kalıcılık
    # ------------------------------------------------------------------ #
    def to_dict(self) -> Dict[str, Any]:
        return {
            "rotation_strategy": self.rotation_strategy,
            "allow_direct": self.allow_direct,
            "rotations": self.rotations,
            "blocks": self.blocks,
            "entries": [entry.to_dict() for entry in self.entries.values()],
        }

    def load_state(self, data: Optional[Dict[str, Any]]) -> None:
        """Kalıcı durumu yükler; ortam listesindeki proxy'ler korunur."""
        if not data:
            return
        strategy = data.get("rotation_strategy")
        if strategy in ROTATION_STRATEGIES:
            self.rotation_strategy = strategy
        self.allow_direct = bool(data.get("allow_direct", self.allow_direct))
        self.rotations = int(data.get("rotations") or 0)
        self.blocks = int(data.get("blocks") or 0)
        for raw in data.get("entries") or []:
            entry = ProxyEntry.from_dict(raw)
            if not entry.url or entry.url == DIRECT_PROXY:
                continue
            current = self.entries.get(entry.url)
            if current is None:
                # Ortam listesinde olmayan proxy'ler kalıcı kayıttan geri yüklenir.
                self.entries[entry.url] = entry
            else:
                # Ortam proxy'si: etkinlik, sağlık ve istatistikler kalıcı kayıttan gelir
                # (panelde yapılan değişiklikler yeniden başlatmada korunur).
                current.enabled = entry.enabled
                current.healthy = entry.healthy
                current.success_count = entry.success_count
                current.failure_count = entry.failure_count
                current.consecutive_failures = entry.consecutive_failures
                current.blocks = entry.blocks
                current.avg_latency_ms = entry.avg_latency_ms
                current.cooldown_until = entry.cooldown_until
                current.last_checked_at = entry.last_checked_at
                current.last_error = entry.last_error
                if entry.label:
                    current.label = entry.label
                current.added_at = current.added_at or entry.added_at


def build_pool(
    proxy_urls: List[str],
    *,
    health_url: str = "https://example.com/",
    cooldown_seconds: int = 120,
    max_consecutive_failures: int = 3,
    timeout_seconds: float = 10.0,
    allow_direct: bool = True,
    rotation_strategy: str = "random",
) -> ProxyPool:
    return ProxyPool(
        urls=list(proxy_urls),
        health_url=health_url,
        cooldown_seconds=cooldown_seconds,
        max_consecutive_failures=max_consecutive_failures,
        timeout_seconds=timeout_seconds,
        allow_direct=allow_direct,
        rotation_strategy=rotation_strategy,
    )
