"""Kimlik doğrulama bağımlılıkları.

``require_user`` her korunan uçta çalışır: çerezdeki oturumu doğrular ve etkin
kullanıcıyı istek bağlamına yazar (depo kullanıcıya özel verileri buna göre süzer).
Bilerek ``async`` tanımlıdır: bağlam değişkeni istek görevinin kendisinde ayarlanır
ve senkron uç fonksiyonlarının çalıştığı iş parçacığına aktarılır.
"""
from __future__ import annotations

from typing import Any, Dict

from fastapi import Depends, HTTPException, Request

from jobmatch.api.dependencies import get_storage
from jobmatch.core.auth import ROLE_ADMIN, SESSION_COOKIE, admin_mode_active, resolve_session, touch_admin_mode

#: Arayüz bu yanıtı görünce yönetici giriş ekranını açar.
ADMIN_LOGIN_REQUIRED = "Yönetim alanı için yönetici girişi gerekiyor."
from jobmatch.core.context import set_current_user


async def require_user(request: Request) -> Dict[str, Any]:
    user = resolve_session(get_storage(), request.cookies.get(SESSION_COOKIE))
    if user is None:
        raise HTTPException(status_code=401, detail="Oturum açmanız gerekiyor.")
    set_current_user(user["id"])
    request.state.user = user
    return user


async def require_admin_role(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    """Geliştirici rolü (yönetici modu gerekmez): bildirim zili, yönetici girişi."""
    if user.get("role") != ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Bu bölüm yalnızca uygulama geliştiricilerine (admin) açıktır.")
    return user


async def require_admin(user: Dict[str, Any] = Depends(require_admin_role)) -> Dict[str, Any]:
    """Yönetim alanı: geliştirici rolü + yönetici girişi (parolanın yeniden doğrulanması).

    Her işlem yönetici modunun süresini uzatır; işlem yapılmazsa mod kendiliğinden kapanır.
    """
    if not admin_mode_active(user):
        raise HTTPException(status_code=403, detail=ADMIN_LOGIN_REQUIRED)
    touch_admin_mode(get_storage(), user)
    return user


OWNER_ONLY = "Bu işlemi yalnızca uygulama sahibi yapabilir."


async def require_owner(user: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    """Yönetici başvurularını onaylamak ve yönetici yetkisi vermek/almak: yalnızca sahip."""
    if not user.get("is_owner"):
        raise HTTPException(status_code=403, detail=OWNER_ONLY)
    return user
