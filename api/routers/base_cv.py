"""Referans Ana CV uçları.

Ana CV "değişmez referans" olarak işaretlidir; burada yalnızca kullanıcının
kendi düzeltmeleri saklanır. Üretilen ilana özel CV'ler bu kaydı temel alır.
"""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException

from api.dependencies import get_storage
from models import BaseCV, BaseCVParseRequest, BaseCVUpdate
from reference_cv import base_cv_to_text, parse_cv_text
from storage import Storage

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
        raise HTTPException(status_code=404, detail="Referans Ana CV tanımlı değil.")
    existing.full_name = payload.full_name or existing.full_name
    existing.contact_info = payload.contact_info or existing.contact_info
    existing.summary = payload.summary
    existing.education = payload.education
    existing.experience = payload.experience
    existing.projects = payload.projects
    existing.skills = payload.skills
    existing.certifications = payload.certifications
    existing.languages = payload.languages
    if payload.raw_text is not None:
        existing.raw_text = payload.raw_text
    existing.is_reference = True
    return storage.save_base_cv(existing)


@router.post("/base-cv/parse", response_model=BaseCV, summary="Serbest metin CV'yi yapılandırılmış özgeçmişe çevirir")
def parse_base_cv(payload: BaseCVParseRequest) -> BaseCV:
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Metin boş.")
    return parse_cv_text(payload.text)


@router.get("/base-cv/text", summary="Ana CV'nin ATS uyumlu düz metin hali")
def get_base_cv_text(storage: Storage = Depends(get_storage)) -> dict:
    cv = storage.get_base_cv("base")
    if cv is None:
        raise HTTPException(status_code=404, detail="Referans Ana CV tanımlı değil.")
    return {"text": base_cv_to_text(cv)}


@router.get("/base-cv/skills", response_model=List[str], summary="Ana CV'deki kanonik yetkinlikler")
def get_base_cv_skills(storage: Storage = Depends(get_storage)) -> List[str]:
    from skills import skill_names

    cv = storage.get_base_cv("base")
    if cv is None:
        return []
    return skill_names(base_cv_to_text(cv))
