"""İlana özel CV ve kapak yazısı üretimi uçları."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException

from jobmatch.api.dependencies import get_storage
from jobmatch.cv.tailoring import build_tailored_cv, content_fingerprint
from jobmatch.core.models import ApplicationUpdate, ApplicationView, TailorRequest, TailoredApplication
from jobmatch.core.storage import Storage

router = APIRouter(tags=["tailoring"])


@router.post(
    "/tailor",
    response_model=TailoredApplication,
    summary="Ana CV temelinde ilana özel ATS CV ve kapak yazısı üretir",
)
def tailor(request: TailorRequest, storage: Storage = Depends(get_storage)) -> TailoredApplication:
    cv = storage.get_base_cv("base")
    if cv is None:
        raise HTTPException(status_code=400, detail="Referans Ana CV tanımlı değil.")
    job = storage.get_job(request.job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="İlan bulunamadı.")

    existing = storage.application_for_job(request.job_id)
    if existing and existing.approval_status == "approved" and not request.regenerate:
        raise HTTPException(
            status_code=409,
            detail="Bu ilan için onaylanmış bir başvuru zaten var. Yeniden üretmek için regenerate=true gönderin.",
        )

    analysis = storage.latest_analysis(request.job_id)
    application = build_tailored_cv(cv, job, analysis=analysis, provider=request.provider)

    if existing:
        application.id = existing.id
        application.created_at = existing.created_at
        storage.update_application(application)
    else:
        storage.insert_application(application)
    storage.set_job_status_if(job.id, "tailored", ["new", "analyzed", "skipped", "tailored"])
    return application


@router.get("/applications", response_model=List[ApplicationView], summary="Başvuru listesi")
def list_applications(
    approval_status: Optional[str] = None, storage: Storage = Depends(get_storage)
) -> List[ApplicationView]:
    applications = storage.list_applications(approval_status=approval_status)
    return storage.application_views(applications)


@router.get(
    "/applications/{application_id}",
    response_model=ApplicationView,
    summary="Başvuru detayı (grounding kayıtları dahil)",
)
def get_application(application_id: str, storage: Storage = Depends(get_storage)) -> ApplicationView:
    application = storage.get_application(application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Başvuru bulunamadı.")
    views = storage.application_views([application])
    return views[0]


@router.patch(
    "/applications/{application_id}",
    response_model=TailoredApplication,
    summary="Panelde düzenlenen CV metnini ve kapak yazısını kaydeder",
)
def update_application(
    application_id: str, payload: ApplicationUpdate, storage: Storage = Depends(get_storage)
) -> TailoredApplication:
    application = storage.get_application(application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Başvuru bulunamadı.")

    if payload.tailored_cv_text is not None:
        application.tailored_cv_text = payload.tailored_cv_text
    if payload.cover_letter is not None:
        application.cover_letter = payload.cover_letter
    application.content_fingerprint = content_fingerprint(
        application.tailored_cv_text, application.cover_letter
    )
    # İçerik değiştiğinde onay sıfırlanır: onay yeni içerik için tekrar alınmalıdır.
    application.approval_status = "pending"
    application.approved_at = None
    return storage.update_application(application)
