"""Üretilen CV'lerim: ilana özel CV'lerin PDF üretimi, önizleme, indirme ve yönetimi."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from jobmatch.api.dependencies import get_storage
from jobmatch.core.models import GenerateCvRequest, GeneratedCVView, OkResponse, RegenerateCvRequest
from jobmatch.core.storage import Storage
from jobmatch.cv import generated_cvs as service

router = APIRouter(tags=["generated-cvs"])


def _fail(exc: service.GeneratedCvError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/generated-cvs", response_model=List[GeneratedCVView], summary="Üretilen CV'lerin listesi")
def list_generated(storage: Storage = Depends(get_storage)) -> List[GeneratedCVView]:
    return [service.to_view(storage, record) for record in storage.list_generated_cvs()]


@router.post(
    "/generated-cvs",
    response_model=GeneratedCVView,
    summary="İlana özel CV'yi PDF olarak üretir (aynı ilan + dil için kaydı günceller)",
)
def create_generated(request: GenerateCvRequest, storage: Storage = Depends(get_storage)) -> GeneratedCVView:
    try:
        return service.generate(storage, request.job_id, language=request.language, retailor=request.retailor)
    except service.GeneratedCvError as exc:
        raise _fail(exc) from exc


@router.post(
    "/generated-cvs/{record_id}/regenerate",
    response_model=GeneratedCVView,
    summary="CV'yi yeniden üretir (retailor=true: güncel Ana CV'den yeniden uyarlar)",
)
def regenerate_generated(
    record_id: str, request: RegenerateCvRequest | None = None, storage: Storage = Depends(get_storage)
) -> GeneratedCVView:
    try:
        return service.regenerate(storage, record_id, retailor=(request or RegenerateCvRequest()).retailor)
    except service.GeneratedCvError as exc:
        raise _fail(exc) from exc


@router.get(
    "/generated-cvs/{record_id}/pdf",
    summary="PDF'i önizleme (download=false) veya indirme (download=true) için döndürür",
    response_class=FileResponse,
)
def get_generated_pdf(record_id: str, download: bool = False, storage: Storage = Depends(get_storage)) -> FileResponse:
    try:
        path, record = service.pdf_for_download(storage, record_id)
    except service.GeneratedCvError as exc:
        raise _fail(exc) from exc
    return FileResponse(
        str(path),
        media_type="application/pdf",
        filename=service.download_name(record),
        content_disposition_type="attachment" if download else "inline",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.delete(
    "/generated-cvs/{record_id}",
    response_model=OkResponse,
    summary="Üretilen PDF'i siler (Ana CV ve başvuru korunur)",
)
def delete_generated(record_id: str, storage: Storage = Depends(get_storage)) -> OkResponse:
    try:
        service.delete(storage, record_id)
    except service.GeneratedCvError as exc:
        raise _fail(exc) from exc
    return OkResponse(message="Üretilen CV silindi. Referans Ana CV ve başvuru kaydı korunur.")
