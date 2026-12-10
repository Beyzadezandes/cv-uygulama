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
#: Yönetici modu, hesap parolasıyla bir kez açılınca oturum boyunca sürer (çıkış ya da
#: "Yönetici modundan çık" ile kapanır); arada parola yeniden sorulmaz.
ADMIN_MODE_MINUTES = SESSION_DAYS * 24 * 60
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


def admin_mode_active(user: Dict[str, Any]) -> bool:
    return user.get("role") == ROLE_ADMIN and (user.get("admin_until") or "") > utc_now()


def public_user(user: Dict[str, Any]) -> Dict[str, Any]:
    """Yanıtlarda dönen kullanıcı bilgisi (parola özeti asla dahil edilmez)."""
    active = admin_mode_active(user)
    return {
        "admin_mode": active,
        "admin_until": (user.get("admin_until") or "") if active else "",
        "id": user["id"],
        "email": user["email"],
        "display_name": user.get("display_name") or "",
        "role": user.get("role") or ROLE_USER,
        "is_owner": bool(user.get("is_owner")),
        "admin_request": user.get("admin_request") or "",
        "admin_request_at": user.get("admin_request_at") or "",
        "admin_request_note": user.get("admin_request_note") or "",
        "is_active": bool(user.get("is_active", 1)),
        # Google / LinkedIn ile açılan hesapların parolası olmayabilir.
        "has_password": bool(user.get("password_hash")) if "password_hash" in user else True,
        "created_at": user.get("created_at") or "",
        "last_login_at": user.get("last_login_at") or "",
    }


# --------------------------------------------------------------------------- #
# Hatalı giriş sınırlaması
# --------------------------------------------------------------------------- #
class LoginThrottle:
    def __init__(self) -> None:
        self._failures: Dict[str, List[float]] = {}
        self._notified: Dict[str, float] = {}
        self._lock = threading.Lock()
        self.storage: Optional[Storage] = None

    def on_lockout(self, key: str) -> None:
        """Engellenen hesabı geliştiricilere bir kez bildirir (deneme başına değil)."""
        now = time.monotonic()
        if self.storage is None or now - self._notified.get(key, -LOCKOUT_SECONDS) < LOCKOUT_SECONDS:
            return
        self._notified[key] = now
        self.storage.add_notification(
            "warning",
            "security",
            "Art arda hatalı giriş denemesi",
            f"{key or '(boş e-posta)'} için {MAX_FAILED_ATTEMPTS} hatalı parola denendi; giriş 15 dakika engellendi.",
        )

    def _recent(self, key: str, now: float) -> List[float]:
        return [ts for ts in self._failures.get(key, []) if now - ts < LOCKOUT_SECONDS]

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            recent = self._recent(key, now)
            self._failures[key] = recent
            if len(recent) >= MAX_FAILED_ATTEMPTS:
                self.on_lockout(key)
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
    first_admin = role == ROLE_ADMIN and storage.count_owners() == 0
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
        _make_owner(storage, user["id"])
        user = storage.get_user(user["id"]) or user
    storage.add_notification(
        "info",
        "users",
        "Yeni geliştirici hesabı" if role == ROLE_ADMIN else "Yeni kullanıcı kaydı",
        f"{email}{f' ({display_name})' if display_name else ''} hesabı oluşturuldu.",
    )
    return user


def authenticate(storage: Storage, email: str, password: str) -> Dict[str, Any]:
    key = (email or "").strip().lower()
    _throttle.storage = storage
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
    user["admin_until"] = session.get("admin_until") or ""
    return user


def end_session(storage: Storage, token: Optional[str]) -> None:
    if token:
        storage.delete_session(session_digest(token))


def _admin_deadline() -> str:
    deadline = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(minutes=ADMIN_MODE_MINUTES)
    return deadline.isoformat()


NO_PASSWORD_MESSAGE = (
    "Bu hesap Google/LinkedIn ile açıldı ve henüz parolası yok. "
    "Yönetici işlemleri için önce Hesabım > Parola bölümünden bir parola belirleyin."
)


def _require_password_set(full: Optional[Dict[str, Any]]) -> None:
    if full is not None and not full.get("password_hash"):
        raise AuthError(NO_PASSWORD_MESSAGE, 400)


def enter_admin_mode(storage: Storage, user: Dict[str, Any], password: str) -> Dict[str, Any]:
    """Yönetim alanına giriş: geliştirici rolü + parolanın yeniden doğrulanması gerekir.

    Parola, yönetici hesabının kendi parolasıdır. Parolayla girişte yönetici modu kendiliğinden
    açılır ve oturum boyunca sürer; yalnızca parolasız (Google/LinkedIn) oturumlarda ya da
    yönetici modundan çıkıldıktan sonra bir kez sorulur.
    """
    if user.get("role") != ROLE_ADMIN:
        raise AuthError("Bu hesap geliştirici (admin) değil; yönetim alanına giremez.", 403)
    key = (user.get("email") or "").lower()
    _throttle.storage = storage
    _throttle.check(key)
    full = storage.get_user(user["id"])
    _require_password_set(full)
    if full is None or not verify_password(password or "", full["password_hash"]):
        _throttle.fail(key)
        raise AuthError("Parola hatalı.", 401)
    _throttle.reset(key)
    until = _admin_deadline()
    storage.set_session_admin_until(user["session_id"], until)
    return {**user, "admin_until": until}


def touch_admin_mode(storage: Storage, user: Dict[str, Any]) -> None:
    """Yönetici modundaki her işlem süreyi uzatır (hareketsizlik zaman aşımı)."""
    storage.set_session_admin_until(user["session_id"], _admin_deadline())


def exit_admin_mode(storage: Storage, user: Dict[str, Any]) -> None:
    storage.set_session_admin_until(user.get("session_id", ""), "")


def change_password(storage: Storage, user: Dict[str, Any], current: str, new: str) -> None:
    full = storage.get_user(user["id"])
    if full is None:
        raise AuthError("Hesap bulunamadı.", 404)
    # Parolasız (Google/LinkedIn ile açılmış) hesap ilk parolasını mevcut parola olmadan belirler.
    if full["password_hash"] and not verify_password(current or "", full["password_hash"]):
        raise AuthError("Mevcut parola hatalı.", 400)
    validate_password(new)
    if current == new:
        raise AuthError("Yeni parola mevcut paroladan farklı olmalı.")
    storage.update_user(user["id"], password_hash=hash_password(new))
    # Diğer cihazlardaki oturumlar kapatılır; bu oturum açık kalır.
    storage.delete_user_sessions(user["id"], except_id=user.get("session_id", ""))


# --------------------------------------------------------------------------- #
# Uygulama sahibi, kurulum kodu ve yönetici başvuruları
# --------------------------------------------------------------------------- #
#: Kurulum kodunun özeti bu ayar anahtarında tutulur (kodun kendisi saklanmaz).
SETUP_CODE_KEY = "admin_setup_code"
SETUP_CODE_HOURS = 24
#: Karıştırılabilecek karakterler (0/O, 1/I/L) koda alınmaz.
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
ADMIN_REQUEST_PENDING = "pending"
ADMIN_REQUEST_REJECTED = "rejected"
MAX_REQUEST_NOTE = 300


def _make_owner(storage: Storage, user_id: str) -> None:
    """İlk yönetici uygulamanın sahibi olur ve giriş sistemi öncesi verileri devralır."""
    storage.update_user(user_id, role=ROLE_ADMIN, is_owner=1, is_active=1, admin_request="", admin_request_note="")
    storage.claim_unowned_data(user_id)
    storage.delete_setting(SETUP_CODE_KEY)


def _code_digest(code: str) -> str:
    cleaned = re.sub(r"[^A-Z0-9]", "", (code or "").upper())
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()


def setup_required(storage: Storage) -> bool:
    """Henüz uygulama sahibi yoksa ilk yönetici kurulum koduyla belirlenir."""
    return storage.count_owners() == 0


def issue_setup_code(storage: Storage) -> str:
    """Yeni bir tek kullanımlık kurulum kodu üretir; öncekini geçersiz kılar.

    Kod yalnızca uygulamanın çalıştığı bilgisayarın terminalinde gösterilir;
    veritabanında yalnızca özeti tutulur.
    """
    raw = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(12))
    code = "-".join(raw[i : i + 4] for i in range(0, 12, 4))
    expires = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(hours=SETUP_CODE_HOURS)
    storage.set_setting(SETUP_CODE_KEY, {"digest": _code_digest(code), "expires_at": expires.isoformat()})
    return code


def _check_setup_code(storage: Storage, code: str) -> bool:
    stored = storage.get_setting(SETUP_CODE_KEY)
    digest, expires = stored.get("digest") or "", stored.get("expires_at") or ""
    if not digest or not code or expires <= utc_now():
        return False
    return hmac.compare_digest(digest, _code_digest(code))


def request_admin(
    storage: Storage, user: Dict[str, Any], *, note: str = "", setup_code: str = ""
) -> Tuple[str, Dict[str, Any]]:
    """Yönetici olma başvurusu.

    * Henüz sahip yoksa: geçerli kurulum koduyla başvuran hemen yönetici ve sahip olur.
    * Sahip varsa: başvuru onay bekler; onayı yalnızca uygulama sahibi verir.

    Dönüş: (``"approved"`` | ``"pending"``, güncel kullanıcı).
    """
    if user.get("role") == ROLE_ADMIN:
        raise AuthError("Bu hesap zaten yönetici. Giriş ekranındaki Yönetici girişi'ni kullanın.", 400)
    note = (note or "").strip()[:MAX_REQUEST_NOTE]
    if setup_required(storage):
        if not (setup_code or "").strip():
            raise AuthError(
                "Henüz uygulama sahibi yok. İlk yönetici için, uygulamanın çalıştığı bilgisayarın "
                "terminalinde gösterilen kurulum kodunu girin.",
                400,
            )
        _throttle.storage = storage
        _throttle.check("kurulum-kodu")
        if not _check_setup_code(storage, setup_code):
            _throttle.fail("kurulum-kodu")
            raise AuthError("Kurulum kodu hatalı veya süresi dolmuş. Terminaldeki güncel kodu girin.", 400)
        _throttle.reset("kurulum-kodu")
        _make_owner(storage, user["id"])
        storage.add_notification(
            "info", "users", "Uygulama sahibi belirlendi", f"{user['email']} kurulum koduyla ilk yönetici oldu."
        )
        return "approved", storage.get_user(user["id"]) or user
    if user.get("admin_request") == ADMIN_REQUEST_PENDING:
        return "pending", user
    updated = storage.update_user(
        user["id"], admin_request=ADMIN_REQUEST_PENDING, admin_request_at=utc_now(), admin_request_note=note
    ) or user
    storage.add_notification(
        "warning",
        "admin_request",
        "Yönetici başvurusu onay bekliyor",
        f"{user['email']} yönetici olmak istiyor.{f' Not: {note}' if note else ''} "
        "Onay için Yönetim Paneli › Yönetici başvuruları.",
    )
    return "pending", updated


def decide_admin_request(storage: Storage, owner: Dict[str, Any], user_id: str, approve: bool) -> Dict[str, Any]:
    if not owner.get("is_owner"):
        raise AuthError("Yönetici başvurularını yalnızca uygulama sahibi onaylayabilir.", 403)
    target = storage.get_user(user_id)
    if target is None:
        raise AuthError("Kullanıcı bulunamadı.", 404)
    if target.get("admin_request") != ADMIN_REQUEST_PENDING:
        raise AuthError("Bu kullanıcının onay bekleyen bir başvurusu yok.", 400)
    if approve:
        updated = storage.update_user(user_id, role=ROLE_ADMIN, admin_request="", admin_request_note="")
    else:
        updated = storage.update_user(user_id, admin_request=ADMIN_REQUEST_REJECTED)
    return updated or target


def confirm_password(storage: Storage, user: Dict[str, Any], password: str) -> Dict[str, Any]:
    """Oturumdaki kullanıcının parolasını (hatalı deneme sınırıyla) yeniden doğrular."""
    key = (user.get("email") or "").lower()
    _throttle.storage = storage
    _throttle.check(key)
    full = storage.get_user(user["id"])
    _require_password_set(full)
    if full is None or not verify_password(password or "", full["password_hash"]):
        _throttle.fail(key)
        raise AuthError("Parola hatalı.", 401)
    _throttle.reset(key)
    return full
