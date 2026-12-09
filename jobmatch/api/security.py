"""Yerel API koruması: yalnızca bu bilgisayardaki arayüz ve araçlar API'yi kullanabilir.

Sunucu 127.0.0.1'i dinlese de tarayıcıda açık başka bir web sitesi yerel API'ye
istek gönderebilir. Bu katman üç saldırıyı engeller:

* **Yabancı site (CORS / CSRF):** ``Origin`` başlığı izinli listede değilse istek
  reddedilir — okuma da, değiştirme de. ``Origin`` göndermeyen ama tarayıcının
  "cross-site" olarak işaretlediği değiştirici istekler de reddedilir.
* **DNS rebinding:** ``Host`` başlığı yalnızca 127.0.0.1 / localhost / ::1 (ve
  ``ALLOWED_HOSTS``) olabilir; kendi alan adını bilgisayarınıza yönlendiren bir
  site böylece API'ye ulaşamaz.
* Tarayıcı dışı yerel araçlar (curl, betikler, testler) ``Origin`` göndermediği
  için etkilenmez.
"""
from __future__ import annotations

import json
from typing import Iterable
from urllib.parse import urlsplit

_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

#: Barındırma platformunun sağlık denetimi (iç ağ adresiyle gelir); veri döndürmez.
HEALTH_PATH = "/healthz"


def _host_name(value: str) -> str:
    """``Host`` başlığından port olmadan ana makine adını çıkarır (IPv6 dahil)."""
    value = value.strip().lower()
    if value.startswith("["):  # [::1]:8000
        return value[1 : value.find("]")] if "]" in value else value
    if value.count(":") == 1:
        return value.split(":", 1)[0]
    return value


def _origin_of(url: str) -> str:
    parts = urlsplit(url.strip())
    if not parts.scheme or not parts.netloc:
        return ""
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}"


class LocalOnlyMiddleware:
    """Host ve Origin denetimi yapan saf ASGI ara katmanı."""

    def __init__(self, app, allowed_hosts: Iterable[str], allowed_origins: Iterable[str]) -> None:
        self.app = app
        self.allowed_hosts = {h.strip().lower().strip("[]") for h in allowed_hosts if h.strip()}
        self.allowed_origins = {_origin_of(o) for o in allowed_origins if _origin_of(o)}

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        if scope.get("path") == HEALTH_PATH and scope.get("method", "GET") in ("GET", "HEAD"):
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        host_header = headers.get("host", "")
        if _host_name(host_header) not in self.allowed_hosts:
            await self._reject(send, 400, "Geçersiz Host başlığı. API yalnızca bu bilgisayardan (127.0.0.1) kullanılabilir.")
            return

        origin = headers.get("origin")
        if origin is not None:
            own_origin = f"{scope.get('scheme', 'http')}://{host_header.lower()}"
            normalized = _origin_of(origin) if origin != "null" else ""
            if normalized not in self.allowed_origins and normalized != own_origin:
                await self._reject(send, 403, "Bu siteden gelen isteklere izin verilmiyor.")
                return
        elif scope.get("method", "GET").upper() in _UNSAFE_METHODS and headers.get("sec-fetch-site") == "cross-site":
            await self._reject(send, 403, "Başka bir siteden gelen değiştirici isteklere izin verilmiyor.")
            return

        await self.app(scope, receive, send)

    @staticmethod
    async def _reject(send, status: int, message: str) -> None:
        body = json.dumps({"detail": message}, ensure_ascii=False).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json; charset=utf-8"),
                    (b"content-length", str(len(body)).encode()),
                    (b"cache-control", b"no-store"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


#: Arayüzün ihtiyacı kadar izin: betikler yalnızca kendi kökenden; satır içi stil (React
#: style özellikleri) serbest; PDF önizlemesi kendi kökenden çerçevelenebilir.
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self' data:",
        "connect-src 'self'",
        "frame-src 'self' blob:",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'self'",
    ]
)
#: Swagger/ReDoc kendi betiklerini CDN'den yükler; bu sayfalara CSP uygulanmaz.
_CSP_EXEMPT = ("/docs", "/redoc", "/openapi.json")


class SecurityHeadersMiddleware:
    """Her yanıta güvenlik başlıkları ekler (tıklama hırsızlığı, MIME tahmini, sızan Referer)."""

    def __init__(self, app, hsts: bool = False) -> None:
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        exempt = path.startswith(_CSP_EXEMPT)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}

                def add(name: str, value: str) -> None:
                    if name.encode() not in present:
                        headers.append((name.encode(), value.encode()))

                add("x-content-type-options", "nosniff")
                add("x-frame-options", "SAMEORIGIN")
                add("referrer-policy", "same-origin")
                add("permissions-policy", "camera=(), microphone=(), geolocation=(), payment=()")
                if not exempt:
                    add("content-security-policy", CONTENT_SECURITY_POLICY)
                if self.hsts:
                    add("strict-transport-security", "max-age=31536000; includeSubDomains")
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)
