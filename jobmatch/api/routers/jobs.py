"""İlan akışı uçları: çekim, listeleme, detay."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from jobmatch.api.dependencies import get_scraper, get_storage
from jobmatch.core.expiry import expiry_state
from jobmatch.sources.deep_links import prepare_apply_link
from jobmatch.core.models import (
    JobTranslation,
    AnalysisSummary,
    ApplyLink,
    JobDetail,
    JobPosting,
    JobPickUpdate,
    JobPostingView,
    JobStatusUpdate,
    ScrapeRequest,
    ScrapeResponse,
    SelectionSummary,
)
from jobmatch.core.storage import Storage

router = APIRouter(tags=["jobs"])


def _view(job: JobPosting, storage: Storage, analyses, applications, selections=None, picks=None) -> JobPostingView:
    pick = (picks if picks is not None else storage.job_picks_map()).get(job.id) or {}
    analysis = analyses.get(job.id)
    application = applications.get(job.id)
    selection = (selections or {}).get(job.id)
    link = prepare_apply_link(
        job.apply_url,
        title=job.title,
        company=job.company,
        source=job.source,
        external_id=job.external_id,
        job_id=job.id,
        description=job.description,
    )
    expiry, expiry_note = expiry_state(job.expires_at, job.created_at, job.last_seen_at)
    return JobPostingView(
        **job.model_dump(),
        expiry=expiry,
        expiry_note=expiry_note,
        analysis=(
            AnalysisSummary(
                id=analysis.id,
                match_score=analysis.match_score,
                matched_skills=analysis.matched_skills,
                gap_skills=analysis.gap_skills,
                fit_summary=analysis.fit_summary,
                recommended_action=analysis.recommended_action,
                provider=analysis.provider,
                created_at=analysis.created_at,
            )
            if analysis
            else None
        ),
        application_id=application.id if application else None,
        approval_status=application.approval_status if application else None,
        apply=link,
        pick=pick.get("decision", ""),
        picked_at=pick.get("updated_at", ""),
        selection=(
            SelectionSummary(
                verdict=selection.verdict,
                match_score=selection.match_score,
                rank=selection.rank,
                reasons=selection.reasons,
                provider=selection.provider,
                created_at=selection.created_at,
            )
            if selection
            else None
        ),
    )


def _selections_map(storage: Storage) -> dict:
    """Her ilan için en güncel seçim kararı."""
    result = {}
    for selection in storage.list_selections(limit=1000):
        result.setdefault(selection.job_id, selection)
    return result


@router.post(
    "/scrape",
    response_model=ScrapeResponse,
    summary="Kaynaklardan ilan çeker, tekilleştirir ve analiz eder",
)
def scrape(request: ScrapeRequest, storage: Storage = Depends(get_storage), scraper=Depends(get_scraper)) -> ScrapeResponse:
    """Canlı çekim `SCRAPER_LIVE_ENABLED` ayarına bağlıdır; kapalıyken hiçbir dış istek atılmaz."""
    jobs, run = scraper.scrape(
        sources=request.sources,
        query=request.query,
        location=request.location,
        limit=request.limit,
        live=request.live,
        persist=True,
    )

    analyses: dict = {}
    applications: dict = {}

    if request.analyze_after and jobs:
        from jobmatch.cv.analyzer import analyze_job

        cv = storage.get_base_cv("base")
        if cv is not None:
            for job in jobs:
                try:
                    analysis = analyze_job(cv, job, provider=request.provider)
                    storage.insert_analysis(analysis)
                except Exception:  # analiz hatası çekimi durdurmasın
                    continue
                analyses[job.id] = analysis
                storage.set_job_status_if(job.id, "analyzed", ["new"])

    analyses.update(storage.latest_analyses_map())
    for application in storage.list_applications():
        applications.setdefault(application.job_id, application)
    selections = _selections_map(storage)
    picks = storage.job_picks_map()

    visible_jobs = list(jobs)
    if request.min_score is not None:
        visible_jobs = [
            job
            for job in visible_jobs
            if analyses.get(job.id) and analyses[job.id].match_score >= request.min_score
        ]

    return ScrapeResponse(
        run=run,
        jobs=[_view(job, storage, analyses, applications, selections, picks) for job in visible_jobs],
        analyses=list(analyses.values()),
    )


@router.get("/jobs", response_model=List[JobPostingView], summary="İlan listesi")
def list_jobs(
    source: Optional[List[str]] = Query(default=None, description="Kaynak filtresi"),
    status: Optional[List[str]] = Query(default=None, description="Durum filtresi"),
    min_score: Optional[int] = Query(default=None, ge=0, le=100),
    q: str = Query(default="", description="Serbest metin araması"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    storage: Storage = Depends(get_storage),
) -> List[JobPostingView]:
    jobs = storage.list_jobs(sources=source, statuses=status, min_score=min_score, query=q, limit=limit, offset=offset)
    analyses = storage.latest_analyses_map()
    applications = {app.job_id: app for app in storage.list_applications()}
    selections = _selections_map(storage)
    picks = storage.job_picks_map()
    return [_view(job, storage, analyses, applications, selections, picks) for job in jobs]


@router.get("/jobs/{job_id}", response_model=JobDetail, summary="İlan detayı (analiz ve başvuru dahil)")
def get_job(job_id: str, storage: Storage = Depends(get_storage)) -> JobDetail:
    job = storage.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="İlan bulunamadı.")
    analyses = storage.latest_analyses_map()
    application = storage.application_for_job(job_id)
    applications = {job_id: application} if application else {}
    selections = _selections_map(storage)
    return JobDetail(
        job=_view(job, storage, analyses, applications, selections),
        analysis=storage.latest_analysis(job_id),
        application=application,
    )


@router.patch("/jobs/{job_id}/status", response_model=JobPosting, summary="İlan durumunu günceller")
def update_job_status(
    job_id: str, payload: JobStatusUpdate, storage: Storage = Depends(get_storage)
) -> JobPosting:
    job = storage.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="İlan bulunamadı.")
    job.status = payload.status
    return storage.update_job(job)


@router.put("/jobs/{job_id}/pick", response_model=JobPostingView, summary="İlanı seçer / geçer (kullanıcıya özel)")
def pick_job(job_id: str, payload: JobPickUpdate, storage: Storage = Depends(get_storage)) -> JobPostingView:
    if not storage.set_job_pick(job_id, payload.decision):
        raise HTTPException(status_code=404, detail="İlan bulunamadı.")
    job = storage.get_job(job_id)
    applications = {app.job_id: app for app in storage.list_applications()}
    return _view(job, storage, storage.latest_analyses_map(), applications, _selections_map(storage))


@router.get("/jobs/{job_id}/apply-link", response_model=ApplyLink, summary="Normalize edilmiş başvuru bağlantısı")
def get_apply_link(job_id: str, storage: Storage = Depends(get_storage)) -> ApplyLink:
    job = storage.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="İlan bulunamadı.")
    return prepare_apply_link(
        job.apply_url,
        title=job.title,
        company=job.company,
        source=job.source,
        external_id=job.external_id,
        job_id=job.id,
        description=job.description,
    )


@router.post(
    "/jobs/{job_id}/translate",
    response_model=JobTranslation,
    summary="İlanı Türkçeye çevirir (dil modeliyle; çeviri saklanır)",
)
def translate_job_endpoint(job_id: str, storage: Storage = Depends(get_storage)) -> JobTranslation:
    from jobmatch.cv.translate import translate_job
    from jobmatch.integrations.crowdai import CrowdAIError, CrowdAINotConfigured

    job = storage.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="İlan bulunamadı.")
    if job.description_tr:
        return JobTranslation(title=job.title_tr or job.title, description=job.description_tr, cached=True)
    try:
        title, description = translate_job(job)
    except CrowdAINotConfigured as exc:
        raise HTTPException(status_code=400, detail="Çeviri için dil modeli ayarlı değil (.env › LLM_BASE_URL, LLM_MODEL).") from exc
    except CrowdAIError as exc:
        raise HTTPException(status_code=502, detail=f"Çeviri yapılamadı: {exc}") from exc
    storage.save_job_translation(job.id, title, description)
    return JobTranslation(title=title, description=description, cached=False)

