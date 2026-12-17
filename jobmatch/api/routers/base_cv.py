"""Referans Ana CV uçları.

Ana CV "değişmez referans" olarak işaretlidir; burada yalnızca kullanıcının
kendi düzeltmeleri saklanır. Üretilen ilana özel CV'ler bu kaydı temel alır.
"""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from jobmatch.api.dependencies import get_storage
from jobmatch.core.models import BaseCV, BaseCVParseRequest, BaseCVUpdate
from jobmatch.cv.parser import CvFileError, base_cv_to_text, extract_cv_text, parse_cv_text
from jobmatch.core.storage import Storage

#: Bir CV dosyası için üst sınır (bellek ve ayrıştırma süresini korur).
MAX_CV_UPLOAD_BYTES = 10 * 1024 * 1024
#: Ayrıştırılacak CV metni için üst sınır: gerçek CV'ler birkaç on bin karakterdir; çok uzun
#: metin ayrıştırıcıyı uzun süre meşgul eder (hizmet engelleme).
MAX_CV_TEXT_CHARS = 120_000


def _check_text_length(text: str) -> None:
    if len(text) > MAX_CV_TEXT_CHARS:
        raise HTTPException(status_code=413, detail="CV metni çok uzun (en fazla 120.000 karakter).")

router = APIRouter(tags=["base-cv"])


@router.get("/base-cv", response_model=BaseCV, summary="Referans Ana CV")
def get_base_cv(storage: Storage = Depends(get_storage)) -> BaseCV:
    cv = storage.get_base_cv("base")
    if cv is None:
        raise HTTPException(status_code=404, detail="Referans Ana CV tanımlı değil.")
    return cv


@router.put("/base-cv", response_model=BaseCV, summary="Referans Ana CV'yi günceller")
def update_base_cv(payload: BaseCVUpdate, storage: Storage = Depends(get_storage)) -> BaseCV:
    existing = storage.get_base_cv("base")
    if existing is None:
        # İlk kurulum: henüz Ana CV yok, kullanıcının girdiğiyle oluşturulur.
        existing = BaseCV(id="base")
    existing.full_name = payload.full_name or existing.full_name
    existing.contact_info = payload.contact_info or existing.contact_info
    existing.summary = payload.summary
    existing.education = payload.education
    existing.experience = payload.experience
    existing.projects = payload.projects
    existing.skills = payload.skills
    existing.certifications = payload.certifications
    existing.languages = payload.languages
    existing.activities = payload.activities
    if payload.raw_text is not None:
        existing.raw_text = payload.raw_text
    existing.is_reference = True
    # Kullanıcı CV'yi kendi bilgileriyle güncelledi: artık demo veri değildir.
    existing.is_demo = False
    return storage.save_base_cv(existing)


@router.post("/base-cv/parse", response_model=BaseCV, summary="Serbest metin CV'yi yapılandırılmış özgeçmişe çevirir")
def parse_base_cv(payload: BaseCVParseRequest) -> BaseCV:
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Metin boş.")
    _check_text_length(payload.text)
    return parse_cv_text(payload.text)


@router.post(
    "/base-cv/upload",
    response_model=BaseCV,
    summary="PDF / Word CV dosyasını okuyup ayrıştırır (kaydetmez)",
)
async def upload_base_cv(file: UploadFile = File(...)) -> BaseCV:
    """Dosyadan metni çıkarır ve alanlara ayrıştırır.

    Sonuç **kaydedilmez**: kullanıcı panelde kontrol edip `PUT /base-cv` ile
    kaydeder. Böylece hatalı ayrıştırma Referans Ana CV'yi sessizce ezmez.
    """
    raw = await file.read(MAX_CV_UPLOAD_BYTES + 1)
    if len(raw) > MAX_CV_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="CV dosyası en fazla 10 MB olabilir.")
    try:
        text = extract_cv_text(file.filename or "", raw)
    except CvFileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _check_text_length(text)
    parsed = parse_cv_text(text)
    parsed.raw_text = text
    parsed.is_reference = True
    parsed.is_demo = False
    return parsed


@router.get("/base-cv/text", summary="Ana CV'nin ATS uyumlu düz metin hali")
def get_base_cv_text(storage: Storage = Depends(get_storage)) -> dict:
    cv = storage.get_base_cv("base")
    if cv is None:
        raise HTTPException(status_code=404, detail="Referans Ana CV tanımlı değil.")
    return {"text": base_cv_to_text(cv)}


@router.get("/base-cv/skills", response_model=List[str], summary="Ana CV'deki kanonik yetkinlikler")
def get_base_cv_skills(storage: Storage = Depends(get_storage)) -> List[str]:
    from jobmatch.cv.skills import skill_names

    cv = storage.get_base_cv("base")
    if cv is None:
        return []
    return skill_names(base_cv_to_text(cv))


@router.post(
    "/base-cv/demo",
    response_model=BaseCV,
    summary="Sentetik örnek Ana CV yükler (yalnızca Ana CV yoksa)",
)
def load_demo_base_cv(storage: Storage = Depends(get_storage)) -> BaseCV:
    """İlk kurulum rehberindeki "Demo CV kullan" düğmesi.

    Kullanıcının kendi Referans Ana CV'si varsa **asla** üzerine yazılmaz (409).
    Yüklenen kayıt "Demo verisi" olarak işaretlidir; kullanıcı kendi CV'sini
    yükleyip kaydettiğinde demo işareti kalkar.
    """
    from jobmatch.demo_data import DEMO_BASE_CV

    existing = storage.get_base_cv("base")
    if existing is not None and not existing.is_demo:
        raise HTTPException(
            status_code=409,
            detail="Referans Ana CV'niz zaten tanımlı; örnek CV onun yerine yüklenmez.",
        )
    demo = DEMO_BASE_CV.model_copy(deep=True)
    demo.id = "base"
    demo.is_reference = True
    demo.is_demo = True
    return storage.save_base_cv(demo)
