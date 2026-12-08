"""Kullanıcı hesapları: parola özetleme, kayıt, giriş ve oturumlar.

* Parolalar standart kitaplıktaki ``hashlib.scrypt`` ile, kullanıcıya özel tuzla
  özetlenir; düz parola hiçbir yerde saklanmaz ya da günlüğe yazılmaz.
* Oturum anahtarı tarayıcıya HttpOnly çerez olarak verilir; veritabanında yalnızca
  SHA-256 özeti tutulur (veritabanı sızsa bile oturumlar ele geçirilemez).
* Art arda hatalı girişler geçici olarak engellenir.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from jobmatch.core.storage import Storage
from jobmatch.core.utils import new_id, utc_now

ROLE_ADMIN = "admin"
ROLE_USER = "user"
ROLES = (ROLE_ADMIN, ROLE_USER)

SESSION_COOKIE = "jm_session"
SESSION_DAYS = 7
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 256

#: Hatalı giriş sınırı: bu süre içinde bu kadar hatalı denemeden sonra geçici engel.
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 15 * 60

_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 1
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


# --------------------------------------------------------------------------- #
# Parola özetleme
# --------------------------------------------------------------------------- #
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32)
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_hex, digest_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(digest_hex) // 2,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


#: Kullanıcı bulunamadığında da aynı sürede yanıt vermek için sabit özet
#: (e-postanın kayıtlı olup olmadığı yanıt süresinden anlaşılmasın).
_DUMMY_HASH = hash_password(secrets.token_hex(16))


def session_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AuthError(f"Parola en az {MIN_PASSWORD_LENGTH} karakter olmalı.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise AuthError("Parola çok uzun.")
    if password.strip() != password or not password.strip():
        raise AuthError("Parola boşlukla başlayamaz veya bitemez.")


def normalize_email(email: str) -> str:
    email = (email or "").strip()
    if len(email) > 254 or not _EMAIL_RE.match(email):
        raise AuthError("Geçerli bir e-posta adresi girin.")
    return email


def public_user(user: Dict[str, Any]) -> Dict[str, Any]:
    """Yanıtlarda dönen kullanıcı bilgisi (parola özeti asla dahil edilmez)."""
    return {
        "id": user["id"],
        "email": user["email"],
        "display_name": user.get("display_name") or "",
        "role": user.get("role") or ROLE_USER,
        "is_active": bool(user.get("is_active", 1)),
        "created_at": user.get("created_at") or "",
        "last_login_at": user.get("last_login_at") or "",
    }


# --------------------------------------------------------------------------- #
# Hatalı giriş sınırlaması
# --------------------------------------------------------------------------- #
class LoginThrottle:
    def __init__(self) -> None:
        self._failures: Dict[str, List[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> List[float]:
        return [ts for ts in self._failures.get(key, []) if now - ts < LOCKOUT_SECONDS]

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            recent = self._recent(key, now)
            self._failures[key] = recent
            if len(recent) >= MAX_FAILED_ATTEMPTS:
                wait = int(LOCKOUT_SECONDS - (now - recent[0])) // 60 + 1
                raise AuthError(f"Çok fazla hatalı deneme. {wait} dakika sonra tekrar deneyin.", 429)

    def fail(self, key: str) -> None:
        with self._lock:
            self._failures.setdefault(key, []).append(time.monotonic())

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


_throttle = LoginThrottle()


def reset_throttle() -> None:
    """Testler için."""
    global _throttle
    _throttle = LoginThrottle()


# --------------------------------------------------------------------------- #
# Hesap işlemleri
# --------------------------------------------------------------------------- #
def create_user(
    storage: Storage, *, email: str, password: str, display_name: str = "", role: str = ROLE_USER
) -> Dict[str, Any]:
    email = normalize_email(email)
    validate_password(password)
    if role not in ROLES:
        raise AuthError("Geçersiz rol.")
    display_name = (display_name or "").strip()[:80]
    if storage.get_user_by_email(email):
        raise AuthError("Bu e-posta adresiyle kayıtlı bir hesap zaten var.", 409)
    first_admin = role == ROLE_ADMIN and storage.count_admins(active_only=False) == 0
    user = storage.create_user(
        {
            "id": new_id("usr_"),
            "email": email,
            "display_name": display_name,
            "password_hash": hash_password(password),
            "role": role,
            "is_active": 1,
            "created_at": utc_now(),
        }
    )
    if first_admin:
        # Giriş sistemi öncesindeki (tek kullanıcılı) veriler ilk geliştiriciye aktarılır.
        storage.claim_unowned_data(user["id"])
    return user


def authenticate(storage: Storage, email: str, password: str) -> Dict[str, Any]:
    key = (email or "").strip().lower()
    _throttle.check(key)
    user = storage.get_user_by_email(key) if key else None
    if user is None:
        verify_password(password or "", _DUMMY_HASH)
        _throttle.fail(key)
        raise AuthError("E-posta veya parola hatalı.", 401)
    if not verify_password(password or "", user["password_hash"]):
        _throttle.fail(key)
        raise AuthError("E-posta veya parola hatalı.", 401)
    if not user.get("is_active"):
        raise AuthError("Bu hesap devre dışı bırakılmış. Bir geliştiriciyle iletişime geçin.", 403)
    _throttle.reset(key)
    return storage.update_user(user["id"], last_login_at=utc_now()) or user


def start_session(storage: Storage, user_id: str, user_agent: str = "") -> Tuple[str, datetime]:
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=SESSION_DAYS)
    storage.purge_expired_sessions()
    storage.create_session(session_digest(token), user_id, expires.isoformat(), user_agent)
    return token, expires


def resolve_session(storage: Storage, token: Optional[str]) -> Optional[Dict[str, Any]]:
    """Çerezdeki anahtardan etkin kullanıcıyı bulur; süresi dolmuşsa ``None``."""
    if not token or len(token) > 200:
        return None
    session = storage.get_session(session_digest(token))
    if session is None:
        return None
    if session["expires_at"] <= utc_now():
        storage.delete_session(session["id"])
        return None
    user = storage.get_user(session["user_id"])
    if user is None or not user.get("is_active"):
        return None
    user = dict(user)
    user["session_id"] = session["id"]
    return user


def end_session(storage: Storage, token: Optional[str]) -> None:
    if token:
        storage.delete_session(session_digest(token))


def change_password(storage: Storage, user: Dict[str, Any], current: str, new: str) -> None:
    full = storage.get_user(user["id"])
    if full is None or not verify_password(current or "", full["password_hash"]):
        raise AuthError("Mevcut parola hatalı.", 400)
    validate_password(new)
    if current == new:
        raise AuthError("Yeni parola mevcut paroladan farklı olmalı.")
    storage.update_user(user["id"], password_hash=hash_password(new))
    # Diğer cihazlardaki oturumlar kapatılır; bu oturum açık kalır.
    storage.delete_user_sessions(user["id"], except_id=user.get("session_id", ""))
