"""Aktarım logları ve scraper çalışma kayıtları uçları."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query

from jobmatch.api.dependencies import get_scraper, get_storage
from jobmatch.api.auth_deps import require_admin

#: Genel sistem ayarları yalnızca geliştiricilere (admin) açıktır.
ADMIN_ONLY = [Depends(require_admin)]
from jobmatch.core.models import DispatchLogView
from jobmatch.core.storage import Storage

router = APIRouter(tags=["logs"])


@router.get("/logs", response_model=List[DispatchLogView], summary="Aktarım logları")
def list_logs(
    application_id: Optional[str] = Query(default=None),
    channel: Optional[str] = Query(default=None, description="email | ats_api | manual_portal"),
    delivery_status: Optional[str] = Query(default=None, description="queued | sent | failed"),
    limit: int = Query(default=100, ge=1, le=500),
    storage: Storage = Depends(get_storage),
) -> List[DispatchLogView]:
    logs = storage.list_dispatch_logs(
        application_id=application_id,
        channel=channel,
        delivery_status=delivery_status,
        limit=limit,
    )
    return storage.dispatch_log_views(logs)


@router.get("/logs/scraper", dependencies=ADMIN_ONLY, summary="Scraper çalışma logları (proxy, hata, süre)")
def scraper_logs(limit: int = Query(default=100, ge=1, le=500), scraper=Depends(get_scraper)):
    return {"logs": scraper.recent_logs(limit)}
