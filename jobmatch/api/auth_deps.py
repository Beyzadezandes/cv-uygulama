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
from jobmatch.core.auth import ROLE_ADMIN, SESSION_COOKIE, resolve_session
from jobmatch.core.context import set_current_user


async def require_user(request: Request) -> Dict[str, Any]:
    user = resolve_session(get_storage(), request.cookies.get(SESSION_COOKIE))
    if user is None:
        raise HTTPException(status_code=401, detail="Oturum açmanız gerekiyor.")
    set_current_user(user["id"])
    request.state.user = user
    return user


async def require_admin(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    if user.get("role") != ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Bu bölüm yalnızca uygulama geliştiricilerine (admin) açıktır.")
    return user
