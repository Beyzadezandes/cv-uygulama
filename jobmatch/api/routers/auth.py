"""Hesap uçları: kayıt, giriş, çıkış ve kullanıcının kendi hesap paneli."""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from jobmatch.api.auth_deps import require_user
from jobmatch.api.dependencies import get_settings, get_storage
from jobmatch.core import auth
from jobmatch.core.models import (
    AccountOverview,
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
        secure=False,  # uygulama yerelde http üzerinden çalışır
        path="/",
    )


def _error(exc: auth.AuthError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/status", response_model=AuthStatus, summary="Giriş ekranı bilgisi")
def status(storage: Storage = Depends(get_storage)) -> AuthStatus:
    return AuthStatus(
        registration_open=get_settings().allow_registration,
        has_admin=storage.count_admins() > 0,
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
    token, _ = auth.start_session(storage, user["id"], request.headers.get("user-agent", ""))
    _set_cookie(response, token)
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
