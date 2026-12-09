"""Geliştirici bildirimleri: hatalar, güvenlik olayları, yeni kayıtlar.

Bildirim zili uygulamanın her ekranında çalışsın diye bu uçlar yönetici modu değil,
yalnızca geliştirici (admin) rolü ister.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from jobmatch.api.auth_deps import require_admin_role
from jobmatch.api.dependencies import get_storage
from jobmatch.core.models import Notification, NotificationSummary, OkResponse
from jobmatch.core.storage import Storage

router = APIRouter(prefix="/notifications", tags=["admin"], dependencies=[Depends(require_admin_role)])


@router.get("", response_model=NotificationSummary, summary="Geliştirici bildirimleri")
def list_notifications(
    limit: int = Query(default=30, ge=1, le=200),
    unread_only: bool = False,
    storage: Storage = Depends(get_storage),
) -> NotificationSummary:
    counts = storage.unread_notification_counts()
    return NotificationSummary(
        unread=sum(counts.values()),
        errors=counts.get("error", 0),
        warnings=counts.get("warning", 0),
        items=[Notification(**row) for row in storage.list_notifications(limit, unread_only)],
    )


@router.post("/read", response_model=OkResponse, summary="Bildirimleri okundu işaretler")
def mark_read(notification_id: Optional[str] = None, storage: Storage = Depends(get_storage)) -> OkResponse:
    count = storage.mark_notifications_read(notification_id)
    if notification_id and count == 0:
        raise HTTPException(status_code=404, detail="Okunmamış bildirim bulunamadı.")
    return OkResponse(message=f"{count} bildirim okundu.")


@router.delete("/read", response_model=OkResponse, summary="Okunmuş bildirimleri temizler")
def clear_read(storage: Storage = Depends(get_storage)) -> OkResponse:
    return OkResponse(message=f"{storage.clear_read_notifications()} bildirim silindi.")
