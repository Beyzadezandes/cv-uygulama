"""E-posta gelen kutusu (IMAP) uçları: hesap ayarı, bağlantı testi, kontrol ve iletiler.

Kutu salt okunur kullanılır; e-posta gönderilmez, silinmez, okunmuş işaretlenmez.
"""
from __future__ import annotations

from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException

from jobmatch.api.dependencies import get_inbox
from jobmatch.automation.inbox import InboxWatcher
from jobmatch.core.models import InboxCheckResult, InboxMessage, InboxSettingsUpdate, InboxStatus

router = APIRouter(prefix="/inbox", tags=["inbox"])


@router.get("", response_model=InboxStatus, summary="IMAP ayarları ve son kontrol durumu")
def inbox_status(watcher: InboxWatcher = Depends(get_inbox)) -> InboxStatus:
    return watcher.status()


@router.put("", response_model=InboxStatus, summary="IMAP hesabını kaydeder (parola şifreli saklanır)")
def update_inbox(payload: InboxSettingsUpdate, watcher: InboxWatcher = Depends(get_inbox)) -> InboxStatus:
    try:
        return watcher.update_settings(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("", response_model=InboxStatus, summary="IMAP hesabını ve kayıtlı parolayı siler")
def forget_inbox(watcher: InboxWatcher = Depends(get_inbox)) -> InboxStatus:
    return watcher.forget()


@router.post("/test", response_model=InboxCheckResult, summary="IMAP bağlantısını dener")
def test_inbox(watcher: InboxWatcher = Depends(get_inbox)) -> InboxCheckResult:
    return watcher.test_connection()


@router.post("/check", response_model=InboxCheckResult, summary="Gelen kutusunu şimdi kontrol eder")
def check_inbox(watcher: InboxWatcher = Depends(get_inbox)) -> InboxCheckResult:
    return watcher.check_now(manual=True)


@router.get("/messages", response_model=List[InboxMessage], summary="Eşleşen başvuru yanıtları ve ilan e-postaları")
def inbox_messages(
    limit: int = 50,
    kind: Optional[Literal["reply", "job_alert"]] = None,
    watcher: InboxWatcher = Depends(get_inbox),
) -> List[InboxMessage]:
    return watcher.messages(limit=max(1, min(limit, 200)), kind=kind or "")
