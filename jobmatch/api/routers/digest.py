"""Günlük ilan özeti e-postası uçları.

Özet yalnızca kullanıcının kendi girdiği adrese gider; işverene gönderim yoktur.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from jobmatch.api.dependencies import get_digest
from jobmatch.automation.digest import DigestScheduler
from jobmatch.core.models import EmailDigestConfig, EmailDigestPreview, EmailDigestSendResult, EmailDigestStatus

router = APIRouter(tags=["email-digest"])


@router.get("/email-digest", response_model=EmailDigestStatus, summary="Günlük ilan özeti ayarları ve durumu")
def digest_status(scheduler: DigestScheduler = Depends(get_digest)) -> EmailDigestStatus:
    return scheduler.status()


@router.put("/email-digest", response_model=EmailDigestStatus, summary="Günlük ilan özeti ayarlarını kaydeder")
def update_digest(config: EmailDigestConfig, scheduler: DigestScheduler = Depends(get_digest)) -> EmailDigestStatus:
    try:
        scheduler.update_config(config)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return scheduler.status()


@router.post("/email-digest/preview", response_model=EmailDigestPreview, summary="Özet e-postasını göndermeden önizler")
def preview_digest(scheduler: DigestScheduler = Depends(get_digest)) -> EmailDigestPreview:
    return scheduler.preview()


@router.post("/email-digest/send-now", response_model=EmailDigestSendResult, summary="Özeti hemen gönderir")
def send_digest_now(scheduler: DigestScheduler = Depends(get_digest)) -> EmailDigestSendResult:
    config = scheduler.config()
    if "@" not in config.recipient:
        raise HTTPException(status_code=400, detail="Önce alıcı e-posta adresini kaydedin.")
    return scheduler.send(config=config)
