"""Google ve LinkedIn ile giriş (OAuth 2.0 / OpenID Connect, yetkilendirme kodu akışı).

Akış:

1. ``/auth/oauth/{sağlayıcı}/start`` rastgele bir ``state`` üretir, bunu sunucuda
   (10 dk geçerli) ve tarayıcıda kısa ömürlü bir çerezde tutar, kullanıcıyı
   sağlayıcının onay sayfasına yönlendirir.
2. Sağlayıcı ``/auth/oauth/{sağlayıcı}/callback?code=…&state=…`` adresine döner.
   ``state`` hem sunucudaki kayıtla hem tarayıcı çereziyle eşleşmelidir (başkasının
   başlattığı bir girişin size yutturulmasını önler).
3. Kod, sunucudan sunucuya istemci sırrıyla erişim anahtarına çevrilir; anahtarla
   yalnızca ``userinfo`` (ad, e-posta, e-posta doğrulandı mı, fotoğraf) okunur.
   Erişim anahtarı hiçbir yere kaydedilmez.

Hesap eşleştirme: sağlayıcı kimliği (``sub``) daha önce bir hesaba bağlandıysa o
hesap açılır. Bağlı değilse, sağlayıcının **doğruladığı** e-posta adresiyle kayıtlı
hesap varsa ona bağlanır; yoksa (kayıtlar açıksa) parolasız yeni bir hesap açılır.
Bu yolla açılan hesaplar yönetici moduna giremez; önce Hesabım'dan parola
belirlemeleri gerekir (yönetici alanı parolanın yeniden sorulmasına dayanır).
"""
from __future__ import annotations

import base64
import hashlib
import re
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Tuple
from urllib.parse import urlencode

import httpx

from jobmatch.core import auth
from jobmatch.core.config import Settings
from jobmatch.core.storage import Storage
from jobmatch.core.utils import new_id, utc_now

STATE_COOKIE = "jm_oauth"
STATE_TTL_SECONDS = 10 * 60
_MAX_PENDING = 500
_HTTP_TIMEOUT = 15.0


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    authorize_url: str
    token_url: str
    userinfo_url: str
    scope: str
    #: PKCE (S256) desteği: Google web istemcilerinde var; LinkedIn'de yalnızca
    #: yerel uygulamalara açık olduğundan kullanılmaz.
    pkce: bool


PROVIDERS: Dict[str, Provider] = {
    "google": Provider(
        id="google",
        name="Google",
        authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
        token_url="https://oauth2.googleapis.com/token",
        userinfo_url="https://openidconnect.googleapis.com/v1/userinfo",
        scope="openid email profile",
        pkce=True,
    ),
    "linkedin": Provider(
        id="linkedin",
        name="LinkedIn",
        authorize_url="https://www.linkedin.com/oauth/v2/authorization",
        token_url="https://www.linkedin.com/oauth/v2/accessToken",
        userinfo_url="https://api.linkedin.com/v2/userinfo",
        scope="openid profile email",
        pkce=False,
    ),
}


class OAuthError(Exception):
    """Kullanıcıya gösterilebilecek (kişisel veri içermeyen) giriş hatası."""


def credentials(settings: Settings, provider_id: str) -> Tuple[str, str]:
    return (
        getattr(settings, f"{provider_id}_client_id", "") or "",
        getattr(settings, f"{provider_id}_client_secret", "") or "",
    )


def enabled_providers(settings: Settings) -> List[str]:
    """İstemci kimliği ve sırrı girilmiş sağlayıcılar (giriş ekranında düğmesi çıkar)."""
    return [pid for pid in PROVIDERS if all(credentials(settings, pid))]


def get_provider(settings: Settings, provider_id: str) -> Provider:
    provider = PROVIDERS.get(provider_id)
    if provider is None:
        raise OAuthError("Bilinmeyen giriş sağlayıcısı.")
    if provider_id not in enabled_providers(settings):
        raise OAuthError(f"{provider.name} ile giriş bu sunucuda henüz yapılandırılmadı.")
    return provider


def redirect_uri(base: str, provider_id: str) -> str:
    return f"{base.rstrip('/')}/auth/oauth/{provider_id}/callback"


# --------------------------------------------------------------------------- #
# Bekleyen girişler (state) — tek süreçte bellekte tutulur
# --------------------------------------------------------------------------- #
@dataclass
class _Pending:
    provider: str
    redirect_uri: str
    verifier: str
    created: float
    #: Mobil uygulamadan başlatıldıysa uygulamanın PKCE benzeri meydan okuması (S256).
    app_challenge: str = ""


_pending: Dict[str, _Pending] = {}
_lock = threading.Lock()


def _purge(now: float) -> None:
    for key in [k for k, v in _pending.items() if now - v.created > STATE_TTL_SECONDS]:
        _pending.pop(key, None)


def reset_pending() -> None:
    with _lock:
        _pending.clear()
        _app_codes.clear()


def begin(settings: Settings, provider_id: str, base: str, app_challenge: str = "") -> Tuple[str, str]:
    """Sağlayıcının onay sayfası adresini ve tarayıcıya yazılacak ``state`` değerini döndürür."""
    provider = get_provider(settings, provider_id)
    client_id, _ = credentials(settings, provider_id)
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48) if provider.pkce else ""
    uri = redirect_uri(base, provider_id)
    now = time.time()
    with _lock:
        _purge(now)
        if len(_pending) >= _MAX_PENDING:
            raise OAuthError("Çok fazla bekleyen giriş var; birkaç dakika sonra tekrar deneyin.")
        _pending[state] = _Pending(provider_id, uri, verifier, now, app_challenge)
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": uri,
        "scope": provider.scope,
        "state": state,
    }
    if provider.pkce:
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        params.update(code_challenge=challenge, code_challenge_method="S256")
    if provider_id == "google":
        params["prompt"] = "select_account"
    return f"{provider.authorize_url}?{urlencode(params)}", state


def app_challenge_for(state: str) -> str:
    """Giriş mobil uygulamadan başladıysa meydan okumasını döndürür (bekleyen kaydı silmez)."""
    with _lock:
        pending = _pending.get(state or "")
    return pending.app_challenge if pending else ""


# --------------------------------------------------------------------------- #
# Mobil uygulamaya dönüş: tek kullanımlık, kısa ömürlü kod + doğrulayıcı
# --------------------------------------------------------------------------- #
#: Mobil uygulamaya dönülen adres (Android/iOS'ta uygulama bu şemayı karşılar).
APP_REDIRECT = "kariyerizi://auth"
APP_CODE_TTL_SECONDS = 120
_APP_CHALLENGE_RE = re.compile(r"[A-Za-z0-9_-]{43}")


@dataclass
class _AppCode:
    user_id: str
    challenge: str
    created: float


_app_codes: Dict[str, _AppCode] = {}


def valid_app_challenge(value: str) -> bool:
    return bool(_APP_CHALLENGE_RE.fullmatch(value or ""))


def issue_app_code(user_id: str, challenge: str) -> str:
    """Tarayıcıdan uygulamaya taşınacak kodu üretir. Kod tek başına işe yaramaz: uygulamanın
    yalnızca kendisinde duran doğrulayıcıyı da göndermesi gerekir (başka bir uygulama bağlantıyı
    yakalasa bile oturum açamaz)."""
    code = secrets.token_urlsafe(32)
    now = time.time()
    with _lock:
        for key in [k for k, v in _app_codes.items() if now - v.created > APP_CODE_TTL_SECONDS]:
            _app_codes.pop(key, None)
        if len(_app_codes) >= _MAX_PENDING:
            raise OAuthError("Çok fazla bekleyen giriş var; birkaç dakika sonra tekrar deneyin.")
        _app_codes[code] = _AppCode(user_id, challenge, now)
    return code


def redeem_app_code(code: str, verifier: str) -> str:
    """Kodu doğrulayıcıyla birlikte bir kez kullanır ve kullanıcı kimliğini döndürür."""
    with _lock:
        entry = _app_codes.pop(code or "", None)
    if entry is None or time.time() - entry.created > APP_CODE_TTL_SECONDS:
        raise OAuthError("Giriş kodunun süresi doldu. Lütfen tekrar deneyin.")
    expected = base64.urlsafe_b64encode(hashlib.sha256((verifier or "").encode()).digest()).rstrip(b"=").decode()
    if not secrets.compare_digest(expected, entry.challenge):
        raise OAuthError("Giriş doğrulanamadı. Lütfen tekrar deneyin.")
    return entry.user_id


def _take_pending(provider_id: str, state: str, cookie_state: str) -> _Pending:
    if not state or not cookie_state or not secrets.compare_digest(state, cookie_state):
        raise OAuthError("Giriş oturumu doğrulanamadı. Lütfen giriş ekranından tekrar deneyin.")
    with _lock:
        _purge(time.time())
        pending = _pending.pop(state, None)
    if pending is None or pending.provider != provider_id:
        raise OAuthError("Giriş isteğinin süresi doldu. Lütfen tekrar deneyin.")
    return pending


# --------------------------------------------------------------------------- #
# Sağlayıcıyla konuşma (testlerde değiştirilebilir)
# --------------------------------------------------------------------------- #
def _exchange_code(provider: Provider, client_id: str, secret: str, code: str, uri: str, verifier: str) -> str:
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": uri,
        "client_id": client_id,
        "client_secret": secret,
    }
    if verifier:
        data["code_verifier"] = verifier
    try:
        with httpx.Client(timeout=_HTTP_TIMEOUT) as client:
            response = client.post(provider.token_url, data=data, headers={"Accept": "application/json"})
    except httpx.HTTPError as exc:
        raise OAuthError(f"{provider.name} sunucusuna ulaşılamadı. Biraz sonra tekrar deneyin.") from exc
    if response.status_code != 200:
        raise OAuthError(f"{provider.name} girişi onaylamadı (kod geçersiz veya istemci ayarları hatalı).")
    token = (response.json() or {}).get("access_token")
    if not token:
        raise OAuthError(f"{provider.name} erişim anahtarı vermedi.")
    return str(token)


def _fetch_userinfo(provider: Provider, access_token: str) -> Dict[str, Any]:
    try:
        with httpx.Client(timeout=_HTTP_TIMEOUT) as client:
            response = client.get(provider.userinfo_url, headers={"Authorization": f"Bearer {access_token}"})
    except httpx.HTTPError as exc:
        raise OAuthError(f"{provider.name} profil bilgisi alınamadı.") from exc
    if response.status_code != 200:
        raise OAuthError(f"{provider.name} profil bilgisi alınamadı.")
    return response.json() or {}


Exchange = Callable[[Provider, str, str, str, str, str], str]
Userinfo = Callable[[Provider, str], Dict[str, Any]]
exchange_code: Exchange = _exchange_code
fetch_userinfo: Userinfo = _fetch_userinfo


def _verified(info: Dict[str, Any]) -> bool:
    value = info.get("email_verified")
    return value is True or str(value).lower() == "true"


# --------------------------------------------------------------------------- #
# Dönüş: kodu doğrula, hesabı bul / aç
# --------------------------------------------------------------------------- #
def complete(
    storage: Storage,
    settings: Settings,
    provider_id: str,
    *,
    code: str,
    state: str,
    cookie_state: str,
    error: str = "",
) -> Dict[str, Any]:
    """Sağlayıcıdan dönüşü işler ve giriş yapılacak kullanıcıyı döndürür."""
    provider = get_provider(settings, provider_id)
    pending = _take_pending(provider_id, state, cookie_state)
    if error:
        raise OAuthError(f"{provider.name} ile giriş iptal edildi.")
    if not code:
        raise OAuthError(f"{provider.name} giriş kodu göndermedi.")
    client_id, secret = credentials(settings, provider_id)
    token = exchange_code(provider, client_id, secret, code, pending.redirect_uri, pending.verifier)
    info = fetch_userinfo(provider, token)
    subject = str(info.get("sub") or "").strip()
    if not subject:
        raise OAuthError(f"{provider.name} hesap kimliği vermedi.")
    return _resolve_user(storage, settings, provider, subject, info)


def _resolve_user(
    storage: Storage, settings: Settings, provider: Provider, subject: str, info: Dict[str, Any]
) -> Dict[str, Any]:
    identity = storage.get_identity(provider.id, subject)
    user = storage.get_user(identity["user_id"]) if identity else None
    if user is None:
        email = str(info.get("email") or "").strip()
        if not email or not _verified(info):
            raise OAuthError(
                f"{provider.name} hesabınızın e-posta adresi doğrulanmamış veya paylaşılmadı; "
                "bu yüzden hesabınızla eşleştirilemedi."
            )
        try:
            email = auth.normalize_email(email)
        except auth.AuthError as exc:
            raise OAuthError(str(exc)) from exc
        user = storage.get_user_by_email(email)
        if user is None:
            if not settings.allow_registration:
                raise OAuthError("Yeni kayıtlar kapalı. Bir yöneticiden hesap isteyin.")
            user = _create_external_user(storage, email, _display_name(info), provider)
        storage.link_identity(provider.id, subject, user["id"], email, utc_now())
    if not user.get("is_active"):
        raise OAuthError("Bu hesap devre dışı bırakılmış. Bir yöneticiyle iletişime geçin.")
    updates: Dict[str, Any] = {"last_login_at": utc_now()}
    if not user.get("display_name") and _display_name(info):
        updates["display_name"] = _display_name(info)
    return storage.update_user(user["id"], **updates) or user


def _display_name(info: Dict[str, Any]) -> str:
    name = str(info.get("name") or "").strip()
    if not name:
        name = " ".join(str(info.get(k) or "").strip() for k in ("given_name", "family_name")).strip()
    return name[:80]


def _create_external_user(storage: Storage, email: str, display_name: str, provider: Provider) -> Dict[str, Any]:
    user = storage.create_user(
        {
            "id": new_id("usr_"),
            "email": email,
            "display_name": display_name,
            # Parolasız hesap: parola ile giriş yapılamaz (boş özet hiçbir parolayla eşleşmez).
            "password_hash": "",
            "role": auth.ROLE_USER,
            "is_active": 1,
            "created_at": utc_now(),
        }
    )
    storage.add_notification(
        "info",
        "users",
        "Yeni kullanıcı kaydı",
        f"{email}{f' ({display_name})' if display_name else ''} hesabı {provider.name} ile oluşturuldu.",
    )
    return user


def provider_names(ids: List[str]) -> List[Dict[str, str]]:
    return [{"id": pid, "name": PROVIDERS[pid].name} for pid in ids if pid in PROVIDERS]
