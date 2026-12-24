"""Onay ve aktarım uçları (Human-in-the-Loop).

Hiçbir dış gönderim, kullanıcı `approval_confirmed=true` onayı vermeden ve
onaylanan içerik parmak izi güncel içerikle eşleşmeden gerçekleşmez.
"""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from jobmatch.api.dependencies import get_storage
from jobmatch.core.config import get_settings
from jobmatch.automation import mail_sender
from jobmatch.core.context import current_user_id
from jobmatch.automation.dispatch import (
    DispatchError,
    manual_portal_log,
    manual_portal_package,
    send_ats,
    send_email,
    validate_endpoint,
)
from jobmatch.core.models import (
    ApproveDispatchRequest,
    ApproveDispatchResponse,
    DispatchLog,
    TailoredApplication,
)
from jobmatch.core.storage import Storage
from jobmatch.core.utils import utc_now

router = APIRouter(tags=["approval"])


@router.post(
    "/approve-dispatch",
    response_model=ApproveDispatchResponse,
    summary="İçeriği onaylar ve (onaylıysa) e-posta/ATS/manual portal aktarımı yapar",
)
def approve_dispatch(
    request: ApproveDispatchRequest, storage: Storage = Depends(get_storage)
) -> ApproveDispatchResponse:
    application = storage.get_application(request.application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Başvuru bulunamadı.")

    if request.decision == "reject":
        application.approval_status = "rejected"
        application.approved_at = None
        storage.update_application(application)
        return ApproveDispatchResponse(
            application=application, dispatch_log=None, message="Başvuru reddedildi; gönderim yapılmadı."
        )

    # --- Onay doğrulaması -------------------------------------------------
    if not request.approval_confirmed:
        raise HTTPException(
            status_code=400,
            detail='Onay gerekli: "İçeriği Doğruladım ve Onaylıyorum" işareti olmadan gönderim yapılamaz.',
        )
    if not request.content_fingerprint:
        raise HTTPException(status_code=400, detail="Onay için içerik parmak izi (content_fingerprint) gerekli.")
    if request.content_fingerprint != application.content_fingerprint:
        raise HTTPException(
            status_code=409,
            detail="İçerik onaylandıktan sonra değişmiş. Yeniden inceleyip onaylayın.",
        )

    job = storage.get_job(application.job_id)

    # Gönderim parametreleri onaylanmadan ÖNCE doğrulanır; eksik parametre
    # nedeniyle yarım kalmış bir onay durumu bırakılmaz.
    if request.dispatch:
        if request.channel == "email":
            recipient = _resolve_recipient(request, job)
            if not recipient or "@" not in recipient:
                raise HTTPException(
                    status_code=400,
                    detail="E-posta aktarımı için geçerli bir alıcı adresi gerekli (ilanda adres bulunamadı).",
                )
        elif request.channel == "ats_api":
            settings = get_settings()
            try:
                validate_endpoint(request.recipient_or_endpoint.strip(), settings.ats_allow_private_endpoints)
            except DispatchError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

    application.approval_status = "approved"
    application.approved_at = utc_now()
    storage.update_application(application)

    if not request.dispatch:
        return ApproveDispatchResponse(
            application=application, dispatch_log=None, message="İçerik onaylandı; gönderim yapılmadı."
        )

    log = _dispatch(application, request, storage, job)
    storage.insert_dispatch_log(log)
    if job is not None:
        if log.delivery_status == "sent":
            storage.set_job_status(job.id, "submitted")
        elif log.delivery_status == "queued":
            # Outbox/manuel portal: henüz gönderilmedi; onaylandı olarak işaretle,
            # zaten "submitted" olan ilanı geriye düşürme.
            storage.set_job_status_if(job.id, "approved", ["new", "analyzed", "tailored", "skipped"])

    return ApproveDispatchResponse(
        application=application,
        dispatch_log=log,
        message=f"Aktarım kanalı: {log.channel} | durum: {log.delivery_status}",
    )


def _resolve_recipient(request: ApproveDispatchRequest, job) -> str:
    """E-posta alıcısını belirler: istekten ya da ilan metninden."""
    recipient = request.recipient_or_endpoint.strip()
    if recipient:
        return recipient
    from jobmatch.sources.deep_links import extract_recipient_email

    return extract_recipient_email(job.description if job else "")


def _dispatch(application: TailoredApplication, request: ApproveDispatchRequest, storage: Storage, job) -> DispatchLog:
    channel = request.channel
    if channel == "email":
        recipient = _resolve_recipient(request, job)
        settings, source = mail_sender.effective(storage)
        reply_to = ""
        if source == "app":
            user = storage.get_user(current_user_id()) if current_user_id() else None
            reply_to = str((user or {}).get("email") or "")
        return send_email(
            application,
            recipient=recipient,
            subject=request.subject,
            body=request.body,
            attach_cv=request.attach_cv,
            settings=settings,
            reply_to=reply_to,
        )

    if channel == "ats_api":
        endpoint = request.recipient_or_endpoint.strip()
        settings = get_settings()
        try:
            validate_endpoint(endpoint, settings.ats_allow_private_endpoints)
        except DispatchError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return send_ats(
            application,
            endpoint=endpoint,
            job_title=job.title if job else "",
            job_company=job.company if job else "",
        )

    # manual_portal
    apply_url = request.recipient_or_endpoint.strip() or (job.apply_url if job else "")
    return manual_portal_log(application, apply_url=apply_url, source=job.source if job else "")


@router.get(
    "/applications/{application_id}/dispatch-package",
    summary="Manuel portal başvuru paketi (kopyalanabilir metinler ve dosyalar)",
)
def dispatch_package(application_id: str, storage: Storage = Depends(get_storage)) -> Dict[str, Any]:
    application = storage.get_application(application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Başvuru bulunamadı.")
    job = storage.get_job(application.job_id)
    from jobmatch.sources.deep_links import prepare_apply_link

    link = prepare_apply_link(
        job.apply_url if job else "",
        title=job.title if job else "",
        company=job.company if job else "",
        source=job.source if job else "",
        external_id=job.external_id if job else "",
        job_id=job.id if job else "",
        description=job.description if job else "",
    )
    return manual_portal_package(
        application, apply_url=link.apply_url, source=job.source if job else "", instructions=link.instructions
    )
