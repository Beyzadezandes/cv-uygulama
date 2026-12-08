"""Sistem uçları: sağlık durumu, proxy havuzu, kaynak listesi, outbox."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException

from jobmatch.api.dependencies import get_scraper, get_settings, get_storage
from jobmatch.api.auth_deps import require_admin

#: Genel sistem ayarları yalnızca geliştiricilere (admin) açıktır.
ADMIN_ONLY = [Depends(require_admin)]
from jobmatch.integrations.crowdai import get_crowdai_client
from jobmatch.automation.dispatch import dump_outbox, outbox_listing
from jobmatch.sources.api_sources import API_SOURCES
from jobmatch.sources.html_sources import list_sources
from jobmatch.core.models import (
    CrowdAIStatus,
    HealthStatus,
    OkResponse,
    ProxyEntryRequest,
    ProxyOverview,
    ProxySettingsUpdate,
    ProxyState,
    ProxyStats,
)
from jobmatch.sources.proxy_pool import ProxyError
from jobmatch.core.storage import Storage

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthStatus, summary="Servis sağlık durumu")
def health(storage: Storage = Depends(get_storage)) -> HealthStatus:
    settings = get_settings()
    client = get_crowdai_client()
    return HealthStatus(
        status="ok",
        crowdai=CrowdAIStatus(
            configured=client.configured,
            base_url=settings.crowdai_base_url,
            model=settings.crowdai_model,
            fallback="local",
        ),
        database="ok",
        live_scraping=settings.scraper_live_enabled,
        email_mode=settings.email_mode,
    )


@router.get("/proxy", dependencies=ADMIN_ONLY, response_model=ProxyOverview, summary="Proxy havuzu durumu ve scraper ayarları")
def proxy_overview(scraper=Depends(get_scraper)) -> ProxyOverview:
    return scraper.proxy_overview()


@router.get("/proxy/stats", dependencies=ADMIN_ONLY, response_model=ProxyStats, summary="Proxy havuzu toplu istatistikleri")
def proxy_stats(scraper=Depends(get_scraper)) -> ProxyStats:
    return scraper.pool.stats()


@router.post("/proxy", dependencies=ADMIN_ONLY, response_model=ProxyState, summary="Havuza proxy ekler (isteğe bağlı doğrulamayla)")
def add_proxy(payload: ProxyEntryRequest, scraper=Depends(get_scraper)) -> ProxyState:
    try:
        return scraper.add_proxy(payload.url, label=payload.label, validate=payload.check)
    except ProxyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/proxy/{proxy_url:path}", dependencies=ADMIN_ONLY, response_model=OkResponse, summary="Proxy'yi havuzdan çıkarır")
def remove_proxy(proxy_url: str, scraper=Depends(get_scraper)) -> OkResponse:
    try:
        removed = scraper.remove_proxy(proxy_url)
    except ProxyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not removed:
        raise HTTPException(status_code=404, detail="Proxy bulunamadı.")
    return OkResponse(message="Proxy havuzdan çıkarıldı.")


@router.post("/proxy/health-check", dependencies=ADMIN_ONLY, response_model=List[ProxyState], summary="Proxy havuzunu sağlık kontrolünden geçirir")
def proxy_health_check(scraper=Depends(get_scraper)) -> List[ProxyState]:
    states = scraper.pool.health_check()
    scraper.persist_proxy_state()
    return states


@router.post(
    "/proxy/{proxy_url:path}/validate", dependencies=ADMIN_ONLY,
    response_model=ProxyState,
    summary="Tek bir proxy'yi sağlık kontrolünden geçirir",
)
def validate_proxy(proxy_url: str, scraper=Depends(get_scraper)) -> ProxyState:
    entry = scraper.pool.resolve(proxy_url)
    if entry is None:
        raise HTTPException(status_code=404, detail="Proxy bulunamadı.")
    try:
        state = scraper.pool.validate(entry.url)
    except ProxyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    scraper.persist_proxy_state()
    return state


@router.post("/proxy/{proxy_url:path}/toggle", dependencies=ADMIN_ONLY, response_model=ProxyState, summary="Proxy'yi etkin/pasif yapar")
def toggle_proxy(proxy_url: str, enabled: bool = True, scraper=Depends(get_scraper)) -> ProxyState:
    state = scraper.toggle_proxy(proxy_url, enabled)
    if state is None:
        raise HTTPException(status_code=404, detail="Proxy bulunamadı.")
    return state


@router.patch("/proxy/settings", dependencies=ADMIN_ONLY, response_model=ProxyOverview, summary="Rotasyon stratejisi ve doğrudan bağlantı ayarı")
def update_proxy_settings(
    payload: ProxySettingsUpdate, scraper=Depends(get_scraper)
) -> ProxyOverview:
    if payload.rotation_strategy:
        try:
            scraper.set_rotation_strategy(payload.rotation_strategy)
        except ProxyError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if payload.allow_direct is not None:
        scraper.set_allow_direct(payload.allow_direct)
    return scraper.proxy_overview()


@router.get("/sources", summary="Desteklenen ilan kaynakları")
def sources(storage: Storage = Depends(get_storage)) -> Dict[str, Any]:
    settings = get_settings()
    scraper = get_scraper()
    try:
        stats = storage.source_job_stats()
        fetch_state = scraper.source_state()
    except Exception:  # pragma: no cover - ek bilgi; liste yine de dönmeli
        stats, fetch_state = {}, {}
    items = []
    for adapter in list_sources():
        needs_key = bool(getattr(adapter, "requires_key", False))
        key_ok = (not needs_key) or (adapter.key == "jooble" and bool(settings.jooble_api_key))
        api_source = API_SOURCES.get(adapter.key)
        fetched = [ts for state_key, ts in fetch_state.items() if state_key.split("|", 1)[0] == adapter.key]
        last_fetch = max(fetched) if fetched else 0.0
        items.append(
            {
                "key": adapter.key,
                "display_name": adapter.display_name,
                "search_url": adapter.search_url,
                "enabled_by_default": adapter.enabled_by_default and adapter.key in settings.scraper_sources,
                "live_allowed": (settings.scraper_enable_linkedin or adapter.key != "linkedin") and key_ok,
                # Ek bilgi (arayüz yoksayabilir): kaynağın türü ve eksik yapılandırma.
                "kind": getattr(adapter, "kind", "html"),
                "requires_key": needs_key,
                "configured": key_ok,
                "attribution": getattr(adapter, "attribution", ""),
                # Gerçek zamanlı durum: kaç ilan var, en son ne zaman çekildi.
                "job_count": stats.get(adapter.key, {}).get("count", 0),
                "last_seen_at": stats.get(adapter.key, {}).get("last_seen_at", ""),
                "last_fetch_at": (
                    datetime.fromtimestamp(last_fetch, tz=timezone.utc).replace(microsecond=0).isoformat()
                    if last_fetch
                    else ""
                ),
                "min_interval_seconds": int(scraper.interval_seconds(api_source)) if api_source else 0,
            }
        )
    return {"sources": items, "live_enabled": settings.scraper_live_enabled}


@router.get("/outbox", dependencies=ADMIN_ONLY, summary="Outbox'ta bekleyen e-posta mesajları")
def outbox() -> Dict[str, Any]:
    return {"items": outbox_listing(), "email_mode": get_settings().email_mode}


@router.get("/outbox/{name}", dependencies=ADMIN_ONLY, summary="Outbox mesajının içeriği")
def outbox_item(name: str) -> Dict[str, Any]:
    content = dump_outbox(name)
    if content is None:
        raise HTTPException(status_code=404, detail="Mesaj bulunamadı.")
    return {"name": name, "content": content}


@router.post("/jobs/clear-demo", dependencies=ADMIN_ONLY, response_model=OkResponse, summary="Demo ilanları siler (gerçek ilanlar korunur)")
def clear_demo_jobs(storage: Storage = Depends(get_storage)) -> OkResponse:
    count = storage.delete_demo_jobs()
    return OkResponse(message=f"{count} demo ilan silindi.")


@router.post("/seed", dependencies=ADMIN_ONLY, response_model=OkResponse, summary="Demo veriyi yükler (tablolar boşsa)")
def seed(storage: Storage = Depends(get_storage)) -> OkResponse:
    from jobmatch.demo_data import seed_if_empty

    summary = seed_if_empty(storage, force=True)
    return OkResponse(message=f"Demo veri yüklendi: {summary}")
