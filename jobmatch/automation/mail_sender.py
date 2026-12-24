"""E-posta gönderici hesabı: uygulama içinden ayarlanır, .env gerekmez.

İki katman vardır; gönderimde ilk ayarlı olan kullanılır:

1. **Kullanıcının kendi hesabı** (Hesabım › E-posta gönderimi): e-postalar kendi
   adresinden gider.
2. **Uygulama göndericisi** (Yönetim Paneli; yalnızca uygulama sahibi ayarlar):
   kendi hesabını bağlamayan herkes için kullanılır. Başvuru e-postalarında
   "Yanıtla" adresi kullanıcının kendi e-postası olur.
3. Geriye dönük: `.env` içindeki `EMAIL_MODE=smtp` + `SMTP_*` ayarları.

Hiçbiri yoksa e-postalar gönderilmez, ``data/outbox`` klasörüne kaydedilir.
Parolalar ``secret_box`` ile şifreli saklanır ve hiçbir yanıtta dönmez.
"""
from __future__ import annotations

import re
import smtplib
from dataclasses import replace
from email.utils import formataddr, parseaddr
from typing import Callable, Dict, Optional, Tuple

from jobmatch.core import secret_box
from jobmatch.core.config import Settings, get_settings
from jobmatch.core.models import MailSenderStatus, MailSenderUpdate, MailSenderView
from jobmatch.core.storage import Storage

#: Kullanıcıya özel kayıt (``anahtar@kullanıcı``) ve uygulama geneli kayıt.
USER_KEY = "smtp_sender"
APP_KEY = "smtp_sender_app"

#: Desteklenen bağlantı noktaları: 465 (SSL), 587 / 2525 (STARTTLS).
ALLOWED_PORTS = (465, 587, 2525)

#: E-posta alan adından sunucu bulma: (sunucu, bağlantı noktası).
PROVIDERS: Dict[str, Tuple[str, int]] = {
    "gmail.com": ("smtp.gmail.com", 587),
    "googlemail.com": ("smtp.gmail.com", 587),
    "outlook.com": ("smtp-mail.outlook.com", 587),
    "hotmail.com": ("smtp-mail.outlook.com", 587),
    "live.com": ("smtp-mail.outlook.com", 587),
    "msn.com": ("smtp-mail.outlook.com", 587),
    "yandex.com": ("smtp.yandex.com", 465),
    "yandex.com.tr": ("smtp.yandex.com", 465),
    "yandex.ru": ("smtp.yandex.com", 465),
    "icloud.com": ("smtp.mail.me.com", 587),
    "me.com": ("smtp.mail.me.com", 587),
    "yahoo.com": ("smtp.mail.yahoo.com", 465),
}

_EMAIL_RE = re.compile(r"[^@\s]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,}")
_HOST_RE = re.compile(r"[A-Za-z0-9.-]{3,253}")


class MailSenderError(ValueError):
    """Kullanıcıya gösterilebilir ayar hatası."""


# --------------------------------------------------------------------------- #
# Bağlantı denemesi
# --------------------------------------------------------------------------- #
def check_login(host: str, port: int, username: str, password: str, timeout: float = 20) -> Tuple[bool, str]:
    """SMTP sunucusuna bağlanıp oturum açmayı dener; **e-posta göndermez**.

    Dönen mesaj kullanıcıya gösterilir; parola veya kullanıcı adı içermez.
    """
    try:
        if port == 465:
            server_cm = smtplib.SMTP_SSL(host, port, timeout=timeout)
        else:
            server_cm = smtplib.SMTP(host, port, timeout=timeout)
        with server_cm as server:
            if port != 465:
                server.starttls()
            server.ehlo()
            mechanisms = server.esmtp_features.get("auth", "").upper().split()
            if "PLAIN" in mechanisms:
                # Tek yöntem dene: Gmail reddettikten sonra bağlantıyı kapatıyor; smtplib'in
                # sıradaki yönteme geçmesi asıl "parola hatalı" yanıtını SMTPServerDisconnected
                # ile örtüyor.
                server.user, server.password = username, password
                server.auth("PLAIN", server.auth_plain)
            else:
                server.login(username, password)
    except smtplib.SMTPAuthenticationError:
        return False, (
            "Giriş reddedildi: adres veya uygulama parolası hatalı. Gmail'de normal şifre değil, "
            "16 haneli uygulama parolası gerekir."
        )
    except Exception as exc:  # ağ, TLS, zaman aşımı
        return False, f"E-posta sunucusuna bağlanılamadı ({type(exc).__name__})."
    return True, f"Bağlantı çalışıyor: {host}:{port}"


#: Testlerde değiştirilebilir.
login_checker: Callable[[str, int, str, str], Tuple[bool, str]] = check_login


# --------------------------------------------------------------------------- #
# Yardımcılar
# --------------------------------------------------------------------------- #
def provider_for(email: str) -> Optional[Tuple[str, int]]:
    domain = email.rsplit("@", 1)[-1].strip().lower()
    return PROVIDERS.get(domain)


def _view(stored: Dict) -> MailSenderView:
    email = str(stored.get("email") or "")
    return MailSenderView(
        configured=bool(email and stored.get("password_enc")),
        email=email,
        from_name=str(stored.get("from_name") or ""),
        host=str(stored.get("host") or ""),
        port=int(stored.get("port") or 0),
        has_password=bool(stored.get("password_enc")),
    )


def _to_settings(base: Settings, stored: Dict) -> Optional[Settings]:
    """Kayıtlı göndericiyi SMTP ayarlarına çevirir; kullanılamıyorsa None."""
    if not (stored.get("email") and stored.get("password_enc") and stored.get("host")):
        return None
    try:
        password = secret_box.decrypt(stored["password_enc"])
    except secret_box.SecretError:
        return None
    email = str(stored["email"])
    port = int(stored.get("port") or 587)
    return replace(
        base,
        email_mode="smtp",
        smtp_host=str(stored["host"]),
        smtp_port=port,
        smtp_use_tls=port != 465,
        smtp_user=email,
        smtp_password=password,
        smtp_from=formataddr((str(stored.get("from_name") or ""), email)),
    )


def _env_ready(base: Settings) -> bool:
    return bool(base.email_mode == "smtp" and base.smtp_host)


# --------------------------------------------------------------------------- #
# Etkin gönderici
# --------------------------------------------------------------------------- #
def app_settings(storage: Storage, base: Optional[Settings] = None) -> Tuple[Settings, bool]:
    """Uygulama göndericisi (yönetici) ya da .env; (ayarlar, kullanılabilir_mi)."""
    base = base or get_settings()
    app = _to_settings(base, storage.get_setting(APP_KEY))
    if app is not None:
        return app, True
    return base, _env_ready(base)


def effective(storage: Storage, base: Optional[Settings] = None) -> Tuple[Settings, str]:
    """Etkin kullanıcı için gönderimde kullanılacak ayarlar ve kaynağı.

    Kaynak: ``own`` (kullanıcının kendi hesabı), ``app`` (uygulama göndericisi veya
    .env) ya da ``none`` (gönderilmez; outbox'a yazılır).
    """
    base = base or get_settings()
    own = _to_settings(base, storage.get_setting(USER_KEY))
    if own is not None:
        return own, "own"
    settings, ready = app_settings(storage, base)
    return settings, "app" if ready else "none"


def status(storage: Storage, base: Optional[Settings] = None) -> MailSenderStatus:
    base = base or get_settings()
    settings, source = effective(storage, base)
    _, app_ready = app_settings(storage, base)
    address = (parseaddr(settings.smtp_from or "")[1] or settings.smtp_user) if source != "none" else ""
    return MailSenderStatus(
        own=_view(storage.get_setting(USER_KEY)),
        app_sender_available=app_ready,
        active=source,  # type: ignore[arg-type]
        active_address=address,
    )


def app_view(storage: Storage) -> MailSenderView:
    return _view(storage.get_setting(APP_KEY))


# --------------------------------------------------------------------------- #
# Kaydetme / silme
# --------------------------------------------------------------------------- #
def _resolve(update: MailSenderUpdate, stored: Dict, base: Settings) -> Tuple[str, int, str, str]:
    email = update.email.strip()
    if not _EMAIL_RE.fullmatch(email):
        raise MailSenderError("Geçerli bir e-posta adresi girin.")
    same_account = email.lower() == str(stored.get("email") or "").lower()

    host = update.host.strip().lower()
    port = int(update.port or 0)
    preset = provider_for(email)
    if not host:
        if preset:
            host, preset_port = preset
            port = port or preset_port
        elif same_account and stored.get("host"):
            host, port = str(stored["host"]), port or int(stored.get("port") or 587)
        else:
            raise MailSenderError(
                "Bu adresin e-posta sunucusu otomatik bulunamadı. Gelişmiş ayarlardan SMTP sunucusunu "
                "girin (ör. smtp.alanadiniz.com)."
            )
    port = port or 587
    if not _HOST_RE.fullmatch(host) or "." not in host:
        raise MailSenderError("Geçerli bir SMTP sunucu adresi girin (ör. smtp.gmail.com).")
    if port not in ALLOWED_PORTS:
        raise MailSenderError("Bağlantı noktası 465 (SSL) veya 587 (STARTTLS) olmalı.")
    if base.app_env == "production":
        from jobmatch.automation.inbox import _private_host

        if _private_host(host):
            raise MailSenderError("Yayındaki sunucuda yerel ağ adreslerine bağlantı yapılamaz.")

    password = update.password.strip().replace(" ", "") if "@gmail" in email.lower() else update.password
    if password:
        password_enc = secret_box.encrypt(password)
    elif same_account and stored.get("password_enc"):
        password_enc = str(stored["password_enc"])
        try:
            password = secret_box.decrypt(password_enc)
        except secret_box.SecretError as exc:
            raise MailSenderError("Kayıtlı parola okunamadı; parolayı yeniden girin.") from exc
    else:
        raise MailSenderError("Uygulama parolasını girin.")
    return host, port, password, password_enc


def save(storage: Storage, key: str, update: MailSenderUpdate, base: Optional[Settings] = None) -> MailSenderView:
    """Önce bağlantıyı dener; giriş başarılıysa kaydeder. Hatalı ayar kaydedilmez."""
    base = base or get_settings()
    stored = storage.get_setting(key)
    host, port, password, password_enc = _resolve(update, stored, base)
    email = update.email.strip()
    ok, message = login_checker(host, port, email, password)
    if not ok:
        raise MailSenderError(message)
    record = {
        "email": email,
        "from_name": update.from_name.strip()[:120],
        "host": host,
        "port": port,
        "password_enc": password_enc,
    }
    storage.set_setting(key, record)
    return _view(record)


def forget(storage: Storage, key: str) -> None:
    storage.delete_setting(key)


def test(storage: Storage, key: str, base: Optional[Settings] = None) -> Tuple[bool, str]:
    """Kayıtlı göndericinin girişini yeniden dener (e-posta göndermez)."""
    base = base or get_settings()
    settings = _to_settings(base, storage.get_setting(key))
    if settings is None:
        if key == APP_KEY and _env_ready(base):
            from jobmatch.automation.dispatch import check_smtp

            return check_smtp(base)
        return False, (
            "Kayıtlı bir gönderici hesabı yok: e-postalar gönderilmez, data/outbox klasörüne kaydedilir."
        )
    return login_checker(settings.smtp_host, settings.smtp_port, settings.smtp_user, settings.smtp_password)
