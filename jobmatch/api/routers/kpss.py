"""KPSS atama bölümü: KPSS profili, KPSS isteyen ilanlar ve uygunluk değerlendirmesi.

* ``GET/PUT /kpss/profile`` — kullanıcının KPSS puanları ve şart bilgileri (hepsi isteğe bağlı).
* ``GET /kpss/jobs``        — kayıtlı ilanlardan yalnızca KPSS puanı isteyenler; her biri
  profil + Ana CV ile değerlendirilir, karşılanmayan şartlar gerekçesiyle döner.
* ``POST /kpss/collect``    — Kariyer Kapısı API'sinden kamu ilanlarını çeker, yalnızca KPSS
  isteyenleri kaydeder. Kaynağın istek aralığına uyulur (aralık dolmadan ağa çıkılmaz).
* ``POST /kpss/check``      — yapıştırılan ilan / kadro metnini (ör. ÖSYM tercih kılavuzu
  nitelikleri) kaydetmeden değerlendirir.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query

from jobmatch.api.dependencies import get_scraper, get_storage
from jobmatch.api.routers.jobs import _selections_map, _view
from jobmatch.core.models import (
    KpssCheckRequest,
    KpssCollectResponse,
    KpssEvaluation,
    KpssJobsResponse,
    KpssJobView,
    KpssProfile,
    KpssProfileView,
    JobPosting,
)
from jobmatch.core.storage import KPSS_JOB_QUERY, Storage
from jobmatch.core.utils import utc_now
from jobmatch.kpss.eligibility import cv_facts, effective_level, evaluate, missing_profile_fields
from jobmatch.kpss.requirements import extract_requirements, requires_kpss
from jobmatch.sources.api_sources import DETAIL_MARKER

router = APIRouter(prefix="/kpss", tags=["kpss"])

#: Kullanıcıya özel KPSS profili (``kpss_profile@<kullanıcı>`` olarak saklanır).
PROFILE_KEY = "kpss_profile"
#: Son KPSS çekim zamanı ve Kariyer Kapısı "KPSS" aramasında listelenen ilanlar (paylaşılan).
COLLECT_KEY = "kpss_collect"
#: KPSS ilanlarının çekildiği API kaynağı (kamu ilanları).
KPSS_SOURCE = "kariyer_kapisi"
#: Kariyer Kapısı'nda yapılan aramalar: "KPSS" araması ve tüm aktif ilanlar
#: (ikincisi yalnızca metninde KPSS geçenler için süzülür).
KPSS_QUERIES = ("KPSS", "")
#: Bir çekimde kaynaktan alınacak en fazla ilan.
COLLECT_LIMIT = 200
#: Bir çekimde ayrıntısı okunacak en fazla ilan (her ilan 2 istek; kaynağa saygı ve yanıt süresi için).
KPSS_DETAIL_BUDGET = 12
_MATCHED_LIMIT = 2000

_VERDICT_ORDER = {"uygun": 0, "kontrol": 1, "uygun_degil": 2}


def load_profile(storage: Storage) -> KpssProfile:
    stored = storage.get_setting(PROFILE_KEY)
    if not stored:
        return KpssProfile()
    try:
        return KpssProfile(**stored)
    except Exception:  # bozuk kayıt profili kullanılamaz yapmasın
        return KpssProfile()


def _profile_view(storage: Storage, profile: KpssProfile) -> KpssProfileView:
    facts = cv_facts(storage.get_base_cv("base"))
    return KpssProfileView(
        profile=profile,
        cv=facts,
        effective_education_level=effective_level(profile, facts),  # type: ignore[arg-type]
        missing=missing_profile_fields(profile, facts),
    )


@router.get("/profile", response_model=KpssProfileView, summary="KPSS puanları ve şart bilgileri")
def get_profile(storage: Storage = Depends(get_storage)) -> KpssProfileView:
    return _profile_view(storage, load_profile(storage))


@router.put("/profile", response_model=KpssProfileView, summary="KPSS bilgilerini kaydeder (tüm alanlar isteğe bağlı)")
def save_profile(payload: KpssProfile, storage: Storage = Depends(get_storage)) -> KpssProfileView:
    payload.updated_at = utc_now()
    storage.set_setting(PROFILE_KEY, payload.model_dump())
    return _profile_view(storage, payload)


def _matched_ids(storage: Storage) -> Set[str]:
    return set(storage.get_setting(COLLECT_KEY).get("matched", []))


@router.get("/jobs", response_model=KpssJobsResponse, summary="KPSS puanı isteyen ilanlar ve uygunluk")
def list_kpss_jobs(
    verdict: Optional[str] = Query(default=None, description="uygun | kontrol | uygun_degil"),
    include_expired: bool = Query(default=False),
    storage: Storage = Depends(get_storage),
) -> KpssJobsResponse:
    profile = load_profile(storage)
    cv = storage.get_base_cv("base")
    facts = cv_facts(cv)
    state = storage.get_setting(COLLECT_KEY)
    matched = set(state.get("matched", []))

    analyses = storage.latest_analyses_map()
    applications = {app.job_id: app for app in storage.list_applications()}
    selections = _selections_map(storage)
    picks = storage.job_picks_map()

    views: List[KpssJobView] = []
    counts: Dict[str, int] = {"uygun": 0, "kontrol": 0, "uygun_degil": 0}
    for job in storage.list_jobs(limit=5000):
        by_search = job.id in matched
        if not (by_search or requires_kpss(f"{job.title}\n{job.description}")):
            continue
        requirements = extract_requirements(job.title, job.description)
        if not requirements.requires_kpss:
            # Metinde geçmiyor ama Kariyer Kapısı "KPSS" aramasında listelendi.
            requirements.requires_kpss = True
            requirements.exam = "kpss"
            requirements.evidence["kaynak"] = "Kariyer Kapısı’nda “KPSS” aramasında listelendi."
        evaluation = evaluate(requirements, profile, cv, deadline=job.expires_at, facts=facts)
        view = _view(job, storage, analyses, applications, selections, picks)
        if view.expiry == "expired" and not include_expired:
            continue
        counts[evaluation.verdict] += 1
        if verdict and evaluation.verdict != verdict:
            continue
        views.append(KpssJobView(job=view, evaluation=evaluation))

    views.sort(
        key=lambda item: (
            _VERDICT_ORDER[item.evaluation.verdict],
            -item.evaluation.score,
            item.job.expires_at or "9999",
        )
    )
    return KpssJobsResponse(
        jobs=views,
        counts=counts,
        has_scores=bool(profile.scores),
        missing=missing_profile_fields(profile, facts),
        last_collect_at=str(state.get("collected_at", "")),
    )


@router.post("/collect", response_model=KpssCollectResponse, summary="Kariyer Kapısı'ndan KPSS ilanlarını çeker")
def collect_kpss_jobs(storage: Storage = Depends(get_storage), scraper=Depends(get_scraper)) -> KpssCollectResponse:
    """Yalnızca KPSS puanı isteyen ilanlar kaydedilir; genel ilan listesi bunlarla dolmaz.

    Kariyer Kapısı'nın liste yanıtında başvuru şartları yoktur. Bu yüzden her çalıştırmada en
    çok `KPSS_DETAIL_BUDGET` ilanın detayı (ilan metni, kadrolar, değerleme aşamaları) okunur;
    önce "KPSS" aramasında listelenenler. Detayı okunup KPSS istemediği görülen ilan hatırlanır
    ve yeniden istenmez. Kaynağın asgari istek aralığı dolmadıysa listeye ağdan çıkılmaz;
    canlı çekim kapalıysa (`SCRAPER_LIVE_ENABLED=false`) hiçbir dış istek atılmaz.
    """
    result = KpssCollectResponse(live=bool(scraper.settings.scraper_live_enabled))
    state = storage.get_setting(COLLECT_KEY)
    matched: List[str] = [job_id for job_id in state.get("matched", []) if isinstance(job_id, str)]
    checked: List[str] = [key for key in state.get("checked", []) if isinstance(key, str)]

    # 1) Liste: "KPSS" araması ve tüm aktif ilanlar (dış kimliğe göre birleştirilir).
    found: Dict[str, Tuple[JobPosting, bool]] = {}
    for query in KPSS_QUERIES:
        jobs, run = scraper.scrape(sources=[KPSS_SOURCE], query=query, limit=COLLECT_LIMIT, persist=False)
        for message in run.errors:
            if message not in result.errors:
                result.errors.append(message)
        for message in run.notes:
            if message not in result.notes:
                result.notes.append(message)
        for job in jobs:
            key = job.external_id or job.content_hash
            previous = found.get(key)
            found[key] = (previous[0] if previous else job, (previous[1] if previous else False) or query == "KPSS")
        if not result.live:
            break  # canlı çekim kapalı: ikinci arama da aynı uyarıyı verir
    result.fetched = len(found)

    # 2) Öncelik: "KPSS" aramasında çıkanlar, sonra metninde KPSS geçenler, sonra diğerleri.
    def priority(item: Tuple[JobPosting, bool]) -> int:
        job, by_search = item
        return 0 if by_search else (1 if requires_kpss(f"{job.title}\n{job.description}") else 2)

    budget = KPSS_DETAIL_BUDGET if result.live else 0
    detail_failures = 0
    remaining = 0
    for job, by_search in sorted(found.values(), key=priority):
        existing = storage.find_job_by_external(job.source, job.external_id) if job.external_id else None
        current = existing.description if existing else job.description
        needs_detail = bool(job.external_id) and DETAIL_MARKER not in current and job.external_id not in checked
        if needs_detail and (budget <= 0 or detail_failures >= 2):
            remaining += 1
        elif needs_detail:
            budget -= 1
            enriched = scraper.fetch_api_detail(job.source, {"external_id": job.external_id, "description": job.description})
            if enriched is None:
                detail_failures += 1
            else:
                result.detailed += 1
                job.description = enriched["description"]
                current = job.description
                if existing is not None:
                    storage.refresh_job_from_source(
                        job.source, job.external_id, {"description": job.description}, update_description=True
                    )
        if not (by_search or requires_kpss(f"{job.title}\n{current}")):
            if DETAIL_MARKER in current and job.external_id and job.external_id not in checked:
                checked.append(job.external_id)  # detayı okundu, KPSS istemiyor
            continue
        stored = _store(storage, job, existing)
        if stored is None:
            continue
        job_id, inserted = stored
        result.kpss_found += 1
        if inserted:
            result.inserted += 1
        else:
            result.already_known += 1
        if by_search and job_id not in matched:
            matched.append(job_id)
    if detail_failures >= 2:
        result.notes.append("Kariyer Kapısı ilan ayrıntıları alınamadı; ilanlar yalnızca liste bilgisiyle değerlendirildi.")
    if result.live and remaining and detail_failures < 2:
        result.notes.append(f"{remaining} ilanın ayrıntısı sonraki yenilemelerde okunacak.")

    result.collected_at = utc_now()
    storage.set_setting(
        COLLECT_KEY,
        {
            "collected_at": result.collected_at,
            "matched": matched[-_MATCHED_LIMIT:],
            "checked": checked[-_MATCHED_LIMIT:],
        },
    )
    return result


def _store(storage: Storage, job: JobPosting, existing: Optional[JobPosting]) -> Optional[tuple]:
    """İlanı kaydeder; zaten kayıtlıysa mevcut kaydın kimliğini döndürür."""
    if existing is not None:
        return existing.id, False
    if job.content_hash and storage.job_exists_by_hash(job.content_hash):
        return None  # aynı ilan başka kimlikle kayıtlı; tekrar eklenmez
    job.query = KPSS_JOB_QUERY
    storage.insert_job(job)
    return job.id, True


@router.post("/check", response_model=KpssEvaluation, summary="Yapıştırılan ilan / kadro metnini değerlendirir")
def check_text(payload: KpssCheckRequest, storage: Storage = Depends(get_storage)) -> KpssEvaluation:
    """Metin kaydedilmez. ÖSYM merkezi atama tercih kılavuzundaki kadro nitelikleri veya
    kurum duyuruları için kullanılır."""
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="İlan metni boş.")
    requirements = extract_requirements(payload.title, text)
    return evaluate(requirements, load_profile(storage), storage.get_base_cv("base"), deadline=payload.deadline)
