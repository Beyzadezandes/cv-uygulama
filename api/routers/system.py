"""Sistem uçları: sağlık durumu, proxy havuzu, kaynak listesi, outbox."""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException

from api.dependencies import get_scraper, get_settings, get_storage
from crowdai_client import get_crowdai_client
from dispatch import dump_outbox, outbox_listing
from job_sources import list_sources
from models import CrowdAIStatus, HealthStatus, OkResponse, ProxyOverview, ProxyState
from storage import Storage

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


@router.get("/proxy", response_model=ProxyOverview, summary="Proxy havuzu durumu ve scraper ayarları")
def proxy_overview(scraper=Depends(get_scraper)) -> ProxyOverview:
    return scraper.proxy_overview()


@router.post("/proxy/health-check", response_model=List[ProxyState], summary="Proxy havuzunu sağlık kontrolünden geçirir")
def proxy_health_check(scraper=Depends(get_scraper)) -> List[ProxyState]:
    return scraper.pool.health_check()


@router.post("/proxy/{proxy_url:path}/toggle", response_model=ProxyState, summary="Proxy'yi etkin/pasif yapar")
def toggle_proxy(proxy_url: str, enabled: bool = True, scraper=Depends(get_scraper)) -> ProxyState:
    state = scraper.pool.toggle(proxy_url, enabled)
    if state is None:
        raise HTTPException(status_code=404, detail="Proxy bulunamadı.")
    return state


@router.get("/sources", summary="Desteklenen ilan kaynakları")
def sources() -> Dict[str, Any]:
    settings = get_settings()
    items = []
    for adapter in list_sources():
        items.append(
            {
                "key": adapter.key,
                "display_name": adapter.display_name,
                "search_url": adapter.search_url,
                "enabled_by_default": adapter.enabled_by_default and adapter.key in settings.scraper_sources,
                "live_allowed": settings.scraper_enable_linkedin or adapter.key != "linkedin",
            }
        )
    return {"sources": items, "live_enabled": settings.scraper_live_enabled}


@router.get("/outbox", summary="Outbox'ta bekleyen e-posta mesajları")
def outbox() -> Dict[str, Any]:
    return {"items": outbox_listing(), "email_mode": get_settings().email_mode}


@router.get("/outbox/{name}", summary="Outbox mesajının içeriği")
def outbox_item(name: str) -> Dict[str, Any]:
    content = dump_outbox(name)
    if content is None:
        raise HTTPException(status_code=404, detail="Mesaj bulunamadı.")
    return {"name": name, "content": content}


@router.post("/seed", response_model=OkResponse, summary="Demo veriyi yükler (tablolar boşsa)")
def seed(storage: Storage = Depends(get_storage)) -> OkResponse:
    from seed_data import seed_if_empty

    summary = seed_if_empty(storage)
    return OkResponse(message=f"Demo veri yüklendi: {summary}")
