"""CrowdAI analiz uçları."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException

from jobmatch.api.dependencies import get_storage
from jobmatch.cv.analyzer import analyze_job
from jobmatch.core.models import AnalyzeRequest, AnalyzeResponse, JobAnalysis
from jobmatch.core.storage import Storage

router = APIRouter(tags=["analysis"])


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    summary="İlanları Ana CV'ye göre analiz eder (CrowdAI, yoksa yerel motor)",
)
def analyze(request: AnalyzeRequest, storage: Storage = Depends(get_storage)) -> AnalyzeResponse:
    cv = storage.get_base_cv("base")
    if cv is None:
        raise HTTPException(status_code=400, detail="Referans Ana CV tanımlı değil.")

    if request.job_ids:
        jobs = [storage.get_job(job_id) for job_id in request.job_ids]
        jobs = [job for job in jobs if job is not None]
        skipped = [job_id for job_id in request.job_ids if storage.get_job(job_id) is None]
    elif request.all:
        # Durumdan bağımsız olarak tüm ilanlar yeniden analiz edilir
        # (ör. Referans Ana CV güncellendikten sonra).
        jobs = storage.list_jobs(limit=request.limit)
        skipped = []
    elif request.all_new:
        jobs = storage.list_jobs(statuses=["new"], limit=request.limit)
        skipped = []
    else:
        jobs = storage.list_jobs(limit=request.limit)
        skipped = []

    analyses: List[JobAnalysis] = []
    for job in jobs:
        try:
            analysis = analyze_job(cv, job, provider=request.provider)
        except Exception as exc:
            skipped.append(job.id)
            analysis = JobAnalysis(
                job_id=job.id,
                match_score=0,
                fit_summary=f"Analiz edilemedi: {exc}",
                recommended_action="skip",
                provider="error",
                integrity_notes=[str(exc)],
            )
            storage.insert_analysis(analysis)
            continue
        storage.insert_analysis(analysis)
        storage.set_job_status_if(job.id, "analyzed", ["new"])
        analyses.append(analysis)

    return AnalyzeResponse(analyses=analyses, skipped=skipped)


@router.get("/analyses", response_model=List[JobAnalysis], summary="Kayıtlı analizler")
def list_analyses(
    job_id: str | None = None, storage: Storage = Depends(get_storage)
) -> List[JobAnalysis]:
    if job_id:
        analysis = storage.latest_analysis(job_id)
        return [analysis] if analysis else []
    return storage.list_analyses()
