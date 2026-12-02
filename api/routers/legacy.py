"""Eski uçların uyumlanmış hâlleri.

`aktar_api.py` içindeki önceki sözleşme korunur:
`GET /`, `POST /api/cv-dosya-yukle`, `POST /api/ilanlari-senkronize-et`,
`POST /api/ilan-ozel-cv`.
"""
from __future__ import annotations

import io
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from api.dependencies import get_scraper, get_storage
from cv_analyzer import analyze_job
from matcher_cv import build_tailored_cv
from models import BaseCV, BaseCVParseRequest, BaseCVUpdate, ScrapeRun
from reference_cv import base_cv_to_text, parse_cv_text
from storage import Storage

router = APIRouter(prefix="/api", tags=["legacy"])


class IlanOzelCvRequest(BaseModel):
    job_id: Optional[str] = Field(default=None, description="Veritabanındaki ilan kimliği")
    baslik: str = Field(default="")
    firma: str = Field(default="")
    aciklama: str = Field(default="")
    kaynak: str = Field(default="manuel")
    basvuru_linki: str = Field(default="")
    provider: str = Field(default="auto")


class SenkronizeRequest(BaseModel):
    kaynak: str = Field(default="kariyer.net")
    anahtar_kelime: str = Field(default="")
    limit: int = Field(default=20, ge=1, le=200)
    live: Optional[bool] = None


@router.get("/info", summary="Servis bilgisi")
def api_info() -> Dict[str, Any]:
    return {
        "service": "JobMatch AI API",
        "version": "2.0.0",
        "description": "İlan akışı, CrowdAI analizi, ilana özel ATS CV üretimi ve onaylı aktarım API'si.",
        "docs": "/docs",
        "openapi": "/openapi.json",
        "ui": "/ui",
    }


@router.post("/cv-dosya-yukle", response_model=BaseCV, summary="CV dosyası yükler ve Referans Ana CV olarak kaydeder")
async def cv_dosya_yukle(
    file: UploadFile = File(...), storage: Storage = Depends(get_storage)
) -> BaseCV:
    """pdf / docx / txt / md / csv / json dosyaları desteklenir."""
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Dosya boş.")

    filename = (file.filename or "").lower()
    text = ""
    if filename.endswith(".pdf"):
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"PDF okunamadı: {exc}") from exc
    elif filename.endswith(".docx"):
        try:
            import docx

            document = docx.Document(io.BytesIO(raw))
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"DOCX okunamadı: {exc}") from exc
    elif filename.endswith(".json"):
        try:
            payload = json.loads(raw.decode("utf-8", errors="replace"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"JSON okunamadı: {exc}") from exc
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        text = raw.decode("utf-8", errors="replace")

    if not text.strip():
        raise HTTPException(status_code=400, detail="Dosyadan metin çıkarılamadı.")

    parsed = parse_cv_text(text)
    existing = storage.get_base_cv("base")
    if existing is not None:
        parsed.id = existing.id
        parsed.is_reference = True
    parsed.raw_text = text
    saved = storage.save_base_cv(parsed)
    return saved


@router.post("/ilanlari-senkronize-et", summary="Kaynaktan ilanları çeker ve kaydeder")
def ilanlari_senkronize_et(
    payload: SenkronizeRequest, storage: Storage = Depends(get_storage), scraper=Depends(get_scraper)
) -> Dict[str, Any]:
    jobs, run = scraper.scrape(
        sources=[payload.kaynak],
        query=payload.anahtar_kelime,
        limit=payload.limit,
        live=payload.live,
        persist=True,
    )
    return {
        "mesaj": f"{run.inserted} ilan kaydedildi.",
        "calisma": run.model_dump(),
        "ilanlar": [job.model_dump() for job in jobs],
        "ilan_sayisi": len(jobs),
    }


@router.post("/ilan-ozel-cv", summary="İlana özel ATS CV metni üretir")
def ilan_ozel_cv(payload: IlanOzelCvRequest, storage: Storage = Depends(get_storage)) -> Dict[str, Any]:
    from models import JobPosting

    cv = storage.get_base_cv("base")
    if cv is None:
        raise HTTPException(status_code=400, detail="Referans Ana CV tanımlı değil.")

    if payload.job_id:
        job = storage.get_job(payload.job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="İlan bulunamadı.")
    else:
        job = JobPosting(
            id="manual",
            source=payload.kaynak,
            title=payload.baslik,
            company=payload.firma,
            description=payload.aciklama,
            apply_url=payload.basvuru_linki,
        )

    analysis = storage.latest_analysis(job.id) if payload.job_id else None
    if analysis is None:
        analysis = analyze_job(cv, job, provider=payload.provider)

    application = build_tailored_cv(cv, job, analysis=analysis, provider=payload.provider)
    return {
        "mesaj": "İlana özel CV üretildi.",
        "analiz": analysis.model_dump(),
        "basvuru_id": application.id,
        "cv_metni": application.tailored_cv_text,
        "kapak_yazisi": application.cover_letter,
        "grounding_audit": [note.model_dump() for note in application.grounding_audit],
        "bütünlük": application.integrity.model_dump(),
    }


@router.get("/base-cv/metni", summary="Ana CV düz metin")
def base_cv_metni(storage: Storage = Depends(get_storage)) -> Dict[str, str]:
    cv = storage.get_base_cv("base")
    if cv is None:
        raise HTTPException(status_code=404, detail="Referans Ana CV tanımlı değil.")
    return {"metin": base_cv_to_text(cv)}


# --------------------------------------------------------------------------- #
# Yeni sözleşmenin "/api" önekli karşılıkları
#
# Panel iki isim şeklini de deneyebilsin: `/base-cv` ve `/api/base-cv`.
# Böylece eski panel ile yeni backend (veya tersi) birlikte çalışabilir;
# eksik uç "404 Not Found" yerine anlaşılır bir mesajla belirtilir.
# --------------------------------------------------------------------------- #
@router.get("/base-cv", response_model=BaseCV, summary="Referans Ana CV (eski yol)")
def api_base_cv(storage: Storage = Depends(get_storage)) -> BaseCV:
    cv = storage.get_base_cv("base")
    if cv is None:
        raise HTTPException(status_code=404, detail="Referans Ana CV tanımlı değil.")
    return cv


@router.put("/base-cv", response_model=BaseCV, summary="Referans Ana CV güncelleme (eski yol)")
def api_update_base_cv(
    payload: BaseCVUpdate, storage: Storage = Depends(get_storage)
) -> BaseCV:
    from api.routers.base_cv import update_base_cv

    return update_base_cv(payload, storage)


@router.post("/base-cv/parse", response_model=BaseCV, summary="Serbest metni CV'ye çevirir (eski yol)")
def api_parse_base_cv(payload: BaseCVParseRequest) -> BaseCV:
    from api.routers.base_cv import parse_base_cv

    return parse_base_cv(payload)
