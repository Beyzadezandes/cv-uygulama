"""Hesap uçları: kayıt, giriş, çıkış ve kullanıcının kendi hesap paneli."""
from __future__ import annotations

from html import escape
from typing import Any, Dict
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from jobmatch.api.auth_deps import require_admin_role, require_user
from jobmatch.api.dependencies import get_settings, get_storage
from jobmatch.core import auth, oauth
from jobmatch.core.config import public_url
from jobmatch.core.models import (
    AccountOverview,
    AdminApplyRequest,
    AdminApplyResult,
    AdminModeRequest,
    AdminRequestCreate,
    AppExchangeRequest,
    AuthStatus,
    LoginRequest,
    OkResponse,
    PasswordChangeRequest,
    ProfileUpdate,
    RegisterRequest,
    UserPublic,
)
from jobmatch.core.storage import Storage

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        auth.SESSION_COOKIE,
        token,
        max_age=auth.SESSION_DAYS * 24 * 3600,
        httponly=True,  # JavaScript okuyamaz
        samesite="strict",  # başka sitelerden gelen isteklerde gönderilmez
        # Yerelde http; yayında (PUBLIC_URL https) yalnızca HTTPS üzerinden gönderilir.
        secure=get_settings().session_cookie_secure,
        path="/",
    )


def _error(exc: auth.AuthError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/status", response_model=AuthStatus, summary="Giriş ekranı bilgisi")
def status(storage: Storage = Depends(get_storage)) -> AuthStatus:
    return AuthStatus(
        registration_open=get_settings().allow_registration,
        has_admin=storage.count_admins() > 0,
        setup_required=auth.setup_required(storage),
        oauth_providers=oauth.provider_names(oauth.enabled_providers(get_settings())),
    )


@router.post("/register", response_model=UserPublic, status_code=201, summary="Yeni kullanıcı hesabı")
def register(
    payload: RegisterRequest, request: Request, response: Response, storage: Storage = Depends(get_storage)
) -> UserPublic:
    if not get_settings().allow_registration:
        raise HTTPException(status_code=403, detail="Yeni kayıtlar kapalı. Bir geliştiriciden hesap isteyin.")
    try:
        # Kayıt olan herkes normal kullanıcıdır; geliştirici (admin) rolü yalnızca
        # komut satırından veya mevcut bir admin tarafından verilir.
        user = auth.create_user(
            storage, email=payload.email, password=payload.password, display_name=payload.display_name
        )
    except auth.AuthError as exc:
        raise _error(exc) from exc
    token, _ = auth.start_session(storage, user["id"], request.headers.get("user-agent", ""))
    _set_cookie(response, token)
    return UserPublic(**auth.public_user(user))


@router.post("/login", response_model=UserPublic, summary="Giriş yapar")
def login(
    payload: LoginRequest, request: Request, response: Response, storage: Storage = Depends(get_storage)
) -> UserPublic:
    try:
        user = auth.authenticate(storage, payload.email, payload.password)
    except auth.AuthError as exc:
        raise _error(exc) from exc
    if payload.admin and user.get("role") != auth.ROLE_ADMIN:
        # Oturum açılmaz: yönetici girişi yalnızca geliştirici hesaplarına açıktır.
        raise HTTPException(
            status_code=403,
            detail="Bu hesap henüz yönetici değil. Yönetici olmak için \"Yönetici başvurusu\" yapın veya normal giriş yapın.",
        )
    token, _ = auth.start_session(storage, user["id"], request.headers.get("user-agent", ""))
    _set_cookie(response, token)
    # Yönetici hesabı kendi parolasıyla girdi: yönetici modu da açılır; Yönetim Paneli'nde
    # parola ikinci kez sorulmaz.
    if payload.admin or user.get("role") == auth.ROLE_ADMIN:
        session = auth.resolve_session(storage, token)
        user = auth.enter_admin_mode(storage, session, payload.password) if session else user
    return UserPublic(**auth.public_user(user))


@router.post("/logout", response_model=OkResponse, summary="Çıkış yapar")
def logout(request: Request, response: Response, storage: Storage = Depends(get_storage)) -> OkResponse:
    auth.end_session(storage, request.cookies.get(auth.SESSION_COOKIE))
    response.delete_cookie(auth.SESSION_COOKIE, path="/")
    return OkResponse(message="Çıkış yapıldı.")


@router.get("/me", response_model=UserPublic, summary="Oturumdaki kullanıcı")
def me(user: Dict[str, Any] = Depends(require_user)) -> UserPublic:
    return UserPublic(**auth.public_user(user))


@router.get("/account", response_model=AccountOverview, summary="Kullanıcı paneli özeti")
def account(user: Dict[str, Any] = Depends(require_user), storage: Storage = Depends(get_storage)) -> AccountOverview:
    return AccountOverview(
        user=UserPublic(**auth.public_user(user)),
        active_sessions=storage.count_user_sessions(user["id"]),
        has_base_cv=storage.get_base_cv("base") is not None,
        applications=len(storage.list_applications()),
        generated_cvs=len(storage.list_generated_cvs()),
        linked_providers=sorted({row["provider"] for row in storage.list_identities(user["id"])}),
    )


@router.patch("/me", response_model=UserPublic, summary="Profil bilgisini günceller")
def update_profile(
    payload: ProfileUpdate, user: Dict[str, Any] = Depends(require_user), storage: Storage = Depends(get_storage)
) -> UserPublic:
    updated = storage.update_user(user["id"], display_name=payload.display_name.strip()[:80])
    return UserPublic(**auth.public_user(updated or user))


@router.post("/password", response_model=OkResponse, summary="Parolayı değiştirir")
def change_password(
    payload: PasswordChangeRequest,
    user: Dict[str, Any] = Depends(require_user),
    storage: Storage = Depends(get_storage),
) -> OkResponse:
    try:
        auth.change_password(storage, user, payload.current_password, payload.new_password)
    except auth.AuthError as exc:
        raise _error(exc) from exc
    return OkResponse(message="Parola değiştirildi. Diğer cihazlardaki oturumlar kapatıldı.")


@router.post("/logout-others", response_model=OkResponse, summary="Diğer cihazlardaki oturumları kapatır")
def logout_others(user: Dict[str, Any] = Depends(require_user), storage: Storage = Depends(get_storage)) -> OkResponse:
    count = storage.delete_user_sessions(user["id"], except_id=user.get("session_id", ""))
    return OkResponse(message=f"{count} oturum kapatıldı.")


@router.post("/admin/enter", response_model=UserPublic, summary="Yönetici moduna geçer (parola yeniden sorulur)")
def enter_admin(
    payload: AdminModeRequest,
    user: Dict[str, Any] = Depends(require_admin_role),
    storage: Storage = Depends(get_storage),
) -> UserPublic:
    try:
        updated = auth.enter_admin_mode(storage, user, payload.password)
    except auth.AuthError as exc:
        raise _error(exc) from exc
    return UserPublic(**auth.public_user(updated))


@router.post("/admin/exit", response_model=UserPublic, summary="Yönetici modundan çıkar")
def exit_admin(user: Dict[str, Any] = Depends(require_user), storage: Storage = Depends(get_storage)) -> UserPublic:
    auth.exit_admin_mode(storage, user)
    return UserPublic(**auth.public_user({**user, "admin_until": ""}))


_APPROVED_MESSAGE = "Kurulum kodu doğrulandı: artık uygulamanın sahibi ve yöneticisisiniz."
_PENDING_MESSAGE = (
    "Başvurunuz alındı ve uygulama sahibinin onayına gönderildi. Onaylandığında başvurudaki e-posta ve "
    "parolanızla Yönetici girişinden girebilirsiniz."
)


@router.post("/admin/apply", response_model=AdminApplyResult, summary="Giriş ekranından yönetici başvurusu")
def apply_admin(
    payload: AdminApplyRequest, request: Request, response: Response, storage: Storage = Depends(get_storage)
) -> AdminApplyResult:
    """Hesap bilgisiyle (gerekirse yeni hesap açarak) yönetici olmak için başvurur.

    İlk yönetici kurulum koduyla hemen onaylanır ve doğrudan yönetici modunda oturum
    açılır; sonraki başvurular uygulama sahibinin onayını bekler (oturum açılmaz).
    """
    try:
        if payload.create_account:
            if not (get_settings().allow_registration or auth.setup_required(storage)):
                raise auth.AuthError("Yeni kayıtlar kapalı. Var olan hesabınızla başvurun.", 403)
            user = auth.create_user(
                storage, email=payload.email, password=payload.password, display_name=payload.display_name
            )
        else:
            if storage.get_user_by_email((payload.email or "").strip().lower()) is None:
                raise auth.AuthError(
                    "Bu e-postayla kayıtlı bir hesap yok. \"Yeni hesapla başvur\" sekmesini seçip "
                    "kendi parolanızı belirleyerek başvurun.",
                    404,
                )
            user = auth.authenticate(storage, payload.email, payload.password)
        status_, user = auth.request_admin(storage, user, note=payload.note, setup_code=payload.setup_code)
    except auth.AuthError as exc:
        raise _error(exc) from exc
    if status_ == "approved":
        token, _ = auth.start_session(storage, user["id"], request.headers.get("user-agent", ""))
        _set_cookie(response, token)
        session = auth.resolve_session(storage, token)
        if session:
            user = auth.enter_admin_mode(storage, session, payload.password)
        return AdminApplyResult(status="approved", message=_APPROVED_MESSAGE, user=UserPublic(**auth.public_user(user)))
    return AdminApplyResult(status="pending", message=_PENDING_MESSAGE, user=UserPublic(**auth.public_user(user)))


@router.post("/admin/request", response_model=AdminApplyResult, summary="Hesabım'dan yönetici başvurusu")
def request_admin(
    payload: AdminRequestCreate, user: Dict[str, Any] = Depends(require_user), storage: Storage = Depends(get_storage)
) -> AdminApplyResult:
    try:
        full = auth.confirm_password(storage, user, payload.password)
        status_, updated = auth.request_admin(storage, full, note=payload.note, setup_code=payload.setup_code)
    except auth.AuthError as exc:
        raise _error(exc) from exc
    merged = {**updated, "session_id": user.get("session_id", ""), "admin_until": user.get("admin_until", "")}
    message = _APPROVED_MESSAGE if status_ == "approved" else _PENDING_MESSAGE
    return AdminApplyResult(status=status_, message=message, user=UserPublic(**auth.public_user(merged)))


# --------------------------------------------------------------------------- #
# Google / LinkedIn ile giriş
# --------------------------------------------------------------------------- #
def _redirect_base(request: Request) -> str:
    """Sağlayıcının geri döneceği adresin kökü.

    Sırasıyla OAUTH_REDIRECT_BASE, PUBLIC_URL; yerelde isteğin geldiği adres (Vite
    geliştirme sunucusu ``X-Forwarded-Host`` ile 5173'ü bildirir). Yalnızca izinli
    kaynaklardan biri kabul edilir; sağlayıcı da yalnızca kayıtlı adrese döner.
    """
    settings = get_settings()
    if settings.oauth_redirect_base:
        return settings.oauth_redirect_base
    if public_url():
        return public_url()
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
    candidate = f"{request.url.scheme}://{host.split(',')[0].strip()}"
    if candidate in settings.cors_allow_origins:
        return candidate
    return str(request.base_url).rstrip("/")


def _to_login(message: str) -> HTMLResponse:
    target = "/?giris_hatasi=" + quote(message[:300])
    return _bounce(target)


def _bounce(target: str) -> HTMLResponse:
    """Sağlayıcıdan dönüşte uygulamaya aynı site içinden geçilir.

    Oturum çerezi SameSite=Strict olduğundan, başka siteden başlayan yönlendirme
    zincirinde gönderilmez; kısa bir ara sayfa bu zinciri keser.
    """
    safe = escape(target, quote=True)
    body = (
        "<!doctype html><meta charset='utf-8'>"
        f"<meta http-equiv='refresh' content='0;url={safe}'>"
        "<title>Kariyerizin</title>"
        f"<p style='font-family:system-ui;padding:24px'>Yönlendiriliyorsunuz… <a href='{safe}'>Devam</a></p>"
    )
    response = HTMLResponse(body, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    response.delete_cookie(oauth.STATE_COOKIE, path="/auth/oauth")
    return response


def _to_app(code: str = "", error: str = "") -> Response:
    """Mobil uygulamaya dönüş (kariyerizi://auth?code=… ya da ?error=…)."""
    query = f"code={quote(code)}" if code else f"error={quote(error[:200])}"
    response = RedirectResponse(f"{oauth.APP_REDIRECT}?{query}", status_code=302)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.delete_cookie(oauth.STATE_COOKIE, path="/auth/oauth")
    return response


@router.post("/app/exchange", response_model=UserPublic, summary="Mobil uygulama: Google/LinkedIn girişini tamamlar")
def app_exchange(payload: AppExchangeRequest, request: Request, response: Response, storage: Storage = Depends(get_storage)) -> UserPublic:
    try:
        user_id = oauth.redeem_app_code(payload.code[:200], payload.verifier[:200])
    except oauth.OAuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    user = storage.get_user(user_id)
    if user is None or not user.get("is_active", True):
        raise HTTPException(status_code=403, detail="Hesap kullanılamıyor.")
    token, _ = auth.start_session(storage, user_id, request.headers.get("user-agent", ""))
    _set_cookie(response, token)
    return UserPublic(**auth.public_user(user))


@router.get("/oauth/{provider}/start", summary="Google / LinkedIn ile girişi başlatır", include_in_schema=False)
def oauth_start(provider: str, request: Request, app_challenge: str = "") -> Response:
    # Mobil uygulama: tarayıcıda başlayan giriş, sonunda uygulamaya tek kullanımlık kodla döner.
    if app_challenge and not oauth.valid_app_challenge(app_challenge):
        return _to_app(error="Geçersiz giriş isteği.")
    try:
        url, state = oauth.begin(get_settings(), provider, _redirect_base(request), app_challenge=app_challenge)
    except oauth.OAuthError as exc:
        return _to_app(error=str(exc)) if app_challenge else _to_login(str(exc))
    response = RedirectResponse(url, status_code=302)
    response.set_cookie(
        oauth.STATE_COOKIE,
        state,
        max_age=oauth.STATE_TTL_SECONDS,
        httponly=True,
        # Sağlayıcıdan dönüş başka siteden gelen bir yönlendirme olduğu için Lax.
        samesite="lax",
        secure=get_settings().session_cookie_secure,
        path="/auth/oauth",
    )
    return response


@router.get("/oauth/{provider}/callback", summary="Google / LinkedIn dönüşü", include_in_schema=False)
def oauth_callback(
    provider: str,
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
    storage: Storage = Depends(get_storage),
) -> Response:
    app_challenge = oauth.app_challenge_for(state[:200])
    try:
        user = oauth.complete(
            storage,
            get_settings(),
            provider,
            code=code[:2048],
            state=state[:200],
            cookie_state=request.cookies.get(oauth.STATE_COOKIE, ""),
            error=error[:200],
        )
        if app_challenge:
            return _to_app(code=oauth.issue_app_code(user["id"], app_challenge))
    except oauth.OAuthError as exc:
        return _to_app(error=str(exc)) if app_challenge else _to_login(str(exc))
    token, _ = auth.start_session(storage, user["id"], request.headers.get("user-agent", ""))
    response = _bounce("/")
    _set_cookie(response, token)
    return response
