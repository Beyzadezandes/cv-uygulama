"""Gizli bilgilerin (ör. kullanıcının IMAP parolası) veritabanında şifreli saklanması.

Fernet (AES-128-CBC + HMAC-SHA256) kullanılır. Anahtar sırasıyla:

1. ``APP_SECRET_KEY`` ortam değişkeni (sunucuya yayında bu tanımlanmalı), ya da
2. veritabanının yanındaki ``.secret_key`` dosyası (yoksa ilk kullanımda üretilir).

Anahtar veritabanında tutulmaz: veritabanı dosyası tek başına ele geçse bile
parolalar okunamaz.
"""
from __future__ import annotations

import base64
import hashlib
import os
import threading
from pathlib import Path
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from jobmatch.core.config import get_settings

_lock = threading.Lock()
_cached: Optional[Fernet] = None
_cached_for: str = ""


class SecretError(ValueError):
    """Şifreli değer çözülemedi (anahtar değişmiş ya da veri bozuk)."""


def _key_file() -> Path:
    return Path(get_settings().database_path).parent / ".secret_key"


def _load_key() -> bytes:
    env = os.environ.get("APP_SECRET_KEY", "").strip()
    if env:
        # Her uzunluktaki metin anahtar olabilir: SHA-256 ile 32 bayta indirgenir.
        return base64.urlsafe_b64encode(hashlib.sha256(env.encode("utf-8")).digest())
    path = _key_file()
    if path.exists():
        return path.read_bytes().strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    key = Fernet.generate_key()
    path.write_bytes(key)
    try:
        os.chmod(path, 0o600)
    except OSError:  # pragma: no cover - Windows'ta izinler farklı işler
        pass
    return key


def _fernet() -> Fernet:
    global _cached, _cached_for
    marker = os.environ.get("APP_SECRET_KEY", "") + "|" + str(_key_file())
    with _lock:
        if _cached is None or _cached_for != marker:
            _cached = Fernet(_load_key())
            _cached_for = marker
        return _cached


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError) as exc:
        raise SecretError("Kayıtlı parola çözülemedi; parolayı yeniden girin.") from exc
