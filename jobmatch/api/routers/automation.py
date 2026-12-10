"""Otomatik ilan toplama ve CV'ye uygunluğa göre seçim uçları."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException

from jobmatch.api.dependencies import get_collector, get_storage
from jobmatch.api.auth_deps import require_admin

#: Genel sistem ayarları yalnızca geliştiricilere (admin) açıktır.
ADMIN_ONLY = [Depends(require_admin)]
from jobmatch.integrations.crowdai import CrowdAINotConfigured
from jobmatch.core.models import (
    OkResponse,
    AutoCollectConfig,
    AutoCollectStatus,
    JobSelection,
    ScrapeRunView,
    SelectionRequest,
    SelectionResponse,
)
from jobmatch.core.storage import Storage

router = APIRouter(tags=["automation"])


# --------------------------------------------------------------------------- #
# Yapay zekâ destekli ilan seçimi
# --------------------------------------------------------------------------- #
@router.post(
    "/select-jobs",
    response_model=SelectionResponse,
    summary="Toplanan ilanları Referans Ana CV'ye uygunluğa göre seçer (selected/review/rejected)",
)
def select_jobs(payload: SelectionRequest, storage: Storage = Depends(get_storage)) -> SelectionResponse:
    cv = storage.get_base_cv("base")
    if cv is None:
        raise HTTPException(status_code=400, detail="Referans Ana CV tanımlı değil.")

    if payload.job_ids:
        jobs = [storage.get_job(job_id) for job_id in payload.job_ids]
        jobs = [job for job in jobs if job is not None]
        skipped = len(payload.job_ids) - len(jobs)
    else:
        jobs = storage.list_jobs(limit=payload.limit)
        skipped = 0

    if payload.only_unspecified:
        already = {selection.job_id for selection in storage.list_selections(limit=1000)}
        jobs = [job for job in jobs if job.id not in already]

    if not jobs:
        return SelectionResponse(selections=[], provider="local")

    from jobmatch.cv.analyzer import analyze_job
    from jobmatch.automation.selection import select_jobs as run_selection

    analyses: Dict[str, Any] = {}
    for job in jobs:
        analysis = storage.latest_analysis(job.id)
        if analysis is None:
            try:
                analysis = analyze_job(cv, job, provider=payload.provider)
                storage.insert_analysis(analysis)
            except Exception:
                continue
            storage.set_job_status_if(job.id, "analyzed", ["new"])
        analyses[job.id] = analysis

    try:
        selections, provider, model = run_selection(
            cv,
            jobs,
            analyses,
            provider=payload.provider,
            min_score=payload.min_score,
            review_score=payload.review_score,
        )
    except CrowdAINotConfigured as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    for selection in selections:
        storage.upsert_selection(selection)
        if payload.apply:
            if selection.verdict == "rejected":
                # Kullanıcının ilerlettiği (tailored/approved/submitted) ilana dokunulmaz.
                storage.set_job_status_if(selection.job_id, "skipped", ["new", "analyzed"])
            else:
                # Uygun veya incelemeye alınan ilanlar "skipped" durumundan çıkar.
                storage.set_job_status_if(selection.job_id, "analyzed", ["skipped"])

    views = storage.selection_views(selections)
    return SelectionResponse(
        selections=views,
        selected_count=sum(1 for item in views if item.verdict == "selected"),
        review_count=sum(1 for item in views if item.verdict == "review"),
        rejected_count=sum(1 for item in views if item.verdict == "rejected"),
        provider=provider,
        model=model,
    )


@router.get(
    "/selections",
    response_model=List[JobSelection],
    summary="CV'ye uygunluğa göre yapılan ilan seçimleri",
)
def list_selections(
    verdict: Optional[str] = None, limit: int = 100, storage: Storage = Depends(get_storage)
) -> List[JobSelection]:
    verdicts = [verdict] if verdict else None
    selections = storage.list_selections(verdicts=verdicts, limit=limit)
    return storage.selection_views(selections)


@router.get("/selections/{job_id}", response_model=JobSelection, summary="Bir ilan için seçim kararı")
def get_selection(job_id: str, storage: Storage = Depends(get_storage)) -> JobSelection:
    selection = storage.latest_selection(job_id)
    if selection is None:
        raise HTTPException(status_code=404, detail="Bu ilan için seçim kaydı yok.")
    return storage.selection_views([selection])[0]


# --------------------------------------------------------------------------- #
# Otomatik ilan toplama
# --------------------------------------------------------------------------- #
@router.get(
    "/auto-collect",
    response_model=AutoCollectStatus,
    summary="Otomatik ilan toplama durumu ve ayarları",
)
def auto_collect_status(collector=Depends(get_collector)) -> AutoCollectStatus:
    return collector.status()


@router.put(
    "/auto-collect", dependencies=ADMIN_ONLY,
    response_model=AutoCollectStatus,
    summary="Otomatik ilan toplama ayarlarını günceller (zamanlayıcıyı başlatır/durdurur)",
)
def update_auto_collect(
    config: AutoCollectConfig, collector=Depends(get_collector)
) -> AutoCollectStatus:
    collector.update_config(config)
    return collector.status()


@router.post(
    "/auto-collect/run", dependencies=ADMIN_ONLY,
    response_model=ScrapeRunView,
    summary="Otomatik toplama döngüsünü hemen çalıştırır",
)
def run_auto_collect(collector=Depends(get_collector)) -> ScrapeRunView:
    return collector.run_once(trigger="manual")


@router.get(
    "/auto-collect/runs",
    response_model=List[ScrapeRunView],
    summary="Otomatik toplama çalışma geçmişi (canlı kayıt geçmişi; yalnızca yönetici)",
    dependencies=ADMIN_ONLY,
)
def list_auto_collect_runs(limit: int = 50, collector=Depends(get_collector)) -> List[ScrapeRunView]:
    return collector.storage.list_scrape_runs(limit=limit)


#: "Yeni ilan çek" düğmesi için asgari bekleme (kaynaklara saygı; aynı anda tek çekim zaten kilitli).
MANUAL_FETCH_COOLDOWN_SECONDS = 120
_last_manual_fetch = {"at": 0.0}


@router.post(
    "/jobs/fetch-now",
    response_model=OkResponse,
    summary="Yeni ilan çekimini hemen başlatır (İlan seç › Yeni ilan çek); günlük bekleme kuralını atlar",
)
def fetch_jobs_now(collector=Depends(get_collector)) -> OkResponse:
    """Çekim arka planda çalışır (analiz dil modeliyle dakikalar sürebilir); istek hemen döner.
    Yeni ilanlar geldikçe liste kendiliğinden yenilenir."""
    import threading
    import time

    if collector.busy:
        return OkResponse(message="Zaten bir ilan çekimi sürüyor; yeni ilanlar birkaç dakika içinde listeye düşecek.")
    now = time.time()
    wait = MANUAL_FETCH_COOLDOWN_SECONDS - (now - _last_manual_fetch["at"])
    if wait > 0:
        raise HTTPException(
            status_code=429, detail=f"Az önce ilan çekildi; {int(wait) + 1} sn sonra yeniden deneyin."
        )
    _last_manual_fetch["at"] = now

    def _run() -> None:
        try:
            run = collector.run_once(trigger="manual")
        except Exception as exc:  # pragma: no cover - arka plan işi
            collector.storage.add_notification("error", "collector", "Elle ilan çekimi başarısız", str(exc))
            return
        if run.inserted:
            collector.storage.add_notification(
                "info", "collector", "Yeni ilanlar geldi", f"{run.inserted} yeni ilan eklendi."
            )

    threading.Thread(target=_run, name="fetch-now", daemon=True).start()
    return OkResponse(
        message="İlan çekimi başladı. Kaynaklar taranıyor ve ilanlar CV'nize göre puanlanıyor; "
        "yeni ilanlar birkaç dakika içinde listeye düşecek."
    )
