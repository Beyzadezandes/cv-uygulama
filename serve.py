#!/usr/bin/env python3
"""Uygulamayı IPv4 **ve** IPv6 üzerinden dinleyen dual-stack başlatıcı.

Sorun: sandbox ortamında `localhost` hem `127.0.0.1` hem `::1` adresine çözülür.
Yalnızca IPv4'e bağlanan bir sunucuya IPv6 öncelikli bir istemci (ör. e2b'nin
`localhost:<port>` üzerinden tünel açan proxy'si) bağlanmayı dener ve "bağlantı
reddedildi" hatası alır — tarayıcıya 404/502 görünür.

Bu başlatıcı iki ayrı soket açar:
* `0.0.0.0:PORT`  → IPv4 (dışarıdan erişim),
* `[::]:PORT`     → IPv6 (`IPV6_V6ONLY=1` ile IPv4 ile çakışmadan).

Kullanım:
    .venv/bin/python serve.py [port]
"""
from __future__ import annotations

import socket
import sys

import uvicorn


def _make_socket(host: str, port: int, v6_only: bool) -> socket.socket:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if family == socket.AF_INET6:
        # IPv4 eşlemesini kapat: aynı portu IPv4 tarafı da kullanabilsin.
        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1 if v6_only else 0)
    sock.bind((host, port))
    sock.listen(2048)
    sock.set_inheritable(True)
    return sock


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000

    sockets = []
    try:
        sockets.append(_make_socket("0.0.0.0", port, v6_only=False))
    except OSError as exc:  # pragma: no cover - IPv4 bağlanamazsa IPv6'ya düş
        print(f"IPv4 dinleyici kurulamadı ({exc}); yalnızca IPv6 kullanılacak.")

    try:
        sockets.append(_make_socket("::", port, v6_only=True))
    except OSError as exc:  # pragma: no cover - IPv6 yoksa IPv4 yeter
        print(f"IPv6 dinleyici kurulamadı ({exc}); yalnızca IPv4 kullanılacak.")

    if not sockets:  # pragma: no cover
        print("Hiçbir dinleyici açılamadı.")
        return 1

    print(
        f"JobMatch API & Panel {port} portunda dinleniyor "
        f"(IPv4: 0.0.0.0:{port}, IPv6: [::]:{port})"
    )
    config = uvicorn.Config(
        "aktar_api:app",
        log_level="info",
        access_log=True,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
    uvicorn.Server(config).run(sockets=sockets)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
