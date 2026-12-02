#!/usr/bin/env python3
"""JobMatch & ATS Otomasyon API'si.

Uçlar:
* `POST /scrape`            – kaynaklardan ilan çeker, tekilleştirir
* `POST /analyze`           – CrowdAI (yoksa yerel motor) ile eşleştirme analizi
* `POST /tailor`            – Ana CV temelinde ilana özel ATS CV + kapak yazısı
* `POST /approve-dispatch`  – insan onayı ve e-posta/ATS/manual portal aktarımı
* `GET  /logs`              – aktarım logları
* `GET  /docs`              – Swagger UI
* `GET  /openapi.json`      – OpenAPI sözleşmesi

Arayüz: `/` (kontrol paneli), `/ui` alternatifi.
"""
from __future__ import annotations

import difflib
import os
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Deque, Dict, List

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.dependencies import get_collector, get_settings, get_storage
from api.route_index import registered_routes, route_labels, route_paths
from api.routers import (
    analysis,
    approval,
    automation,
    base_cv,
    jobs,
    legacy,
    logs,
    system,
    tailoring,
)
from ui_build import ensure_ui_built, git_commit, ui_status
from utils import utc_now

BASE_DIR = Path(__file__).resolve().parent
UI_DIST = BASE_DIR / "ui" / "dist"
TEMPLATE_HTML = BASE_DIR / "templates" / "index.html"

#: Panelin hangi sürümde olduğunu gösteren kimlik (build/derleme etiketi).
BUILD_ID = os.environ.get("JOB_MATCH_BUILD_ID") or utc_now()

DESCRIPTION = """
**JobMatch & ATS Otomasyon** – Kariyer.net, LinkedIn, İŞKUR, Kariyer Kapısı ve İşin Olsun
kaynaklarından ilan toplayan; CrowdAI ile eşleştirme analizi yapan; **değişmez Referans Ana CV**
temelinde ilana özel ATS uyumlu özgeçmiş ve kapak yazısı üreten; dış gönderimi yalnızca
kullanıcı onayı sonrası gerçekleştiren uçtan uca otomasyon API'si.

### Temel kurallar
1. Ana CV değişmezdir; üretilen içerik yalnızca Ana CV'de gerçekten var olan deneyim,
   proje ve becerilere dayanır.
2. Ana CV'de bulunmayan ilan gereksinimleri `gap_skills` olarak raporlanır, uydurulmaz.
3. Her vurgu `grounding_audit` kaydıyla Ana CV bölümüne bağlanır.
4. Onay kutusu işaretlenmeden e-posta/ATS gönderimi yapılmaz.
"""


def create_app() -> FastAPI:
    settings = get_settings()

    #: Son gelen isteklerin kaydı (panel bağlantı teşhisi için).
    request_log: Deque[Dict[str, Any]] = deque(maxlen=50)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        # Veritabanını hazırlar, (varsa) demo veriyi yükler ve otomatik ilan
        # toplayıcıyı etkinse başlatır.
        get_storage()
        collector = get_collector()
        try:
            collector.start()
        except Exception:  # pragma: no cover - zamanlayıcı hatası uygulamayı durdurmasın
            pass
        # Panel derlemesi bayatsa (ya da hiç yoksa) yeniden üretilir. Böylece
        # eski `ui/dist` ile yeni API sözleşmesi karışmaz; tarayıcıda "Not Found"
        # yerine panel gerçek backend verisiyle çalışır.
        try:
            build_result = ensure_ui_built()
            if build_result.get("rebuilt"):
                print(f"[ui] {build_result.get('message')}", flush=True)
            elif not build_result.get("ok"):
                print(f"[ui] Uyarı: {build_result.get('message')}", flush=True)
        except Exception as exc:  # pragma: no cover - derleme servisi durdurmasın
            print(f"[ui] Uyarı: arayüz derlenemedi ({exc})", flush=True)
        try:
            yield
        finally:
            collector.stop()

    app = FastAPI(
        title="JobMatch & ATS Otomasyon API",
        description=DESCRIPTION,
        version="2.0.0",
        contact={"name": "JobMatch"},
        license_info={"name": "MIT"},
        lifespan=lifespan,
        openapi_tags=[
            {"name": "jobs", "description": "İlan akışı: çekim, listeleme, detay"},
            {"name": "automation", "description": "Otomatik ilan toplama ve CV'ye uygunluğa göre seçim"},
            {"name": "analysis", "description": "CrowdAI eşleştirme analizi"},
            {"name": "tailoring", "description": "İlana özel ATS CV ve kapak yazısı"},
            {"name": "approval", "description": "Onay ve aktarım (e-posta / ATS / manuel portal)"},
            {"name": "logs", "description": "Aktarım ve scraper logları"},
            {"name": "base-cv", "description": "Değişmez Referans Ana CV"},
            {"name": "system", "description": "Sağlık durumu, proxy havuzu, kaynaklar"},
            {"name": "legacy", "description": "Önceki sürüm uçlarıyla uyum"},
        ],
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_allow_origins) or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def _record_requests(request: Request, call_next):
        """Gelen istekleri kısa bir halka tamponunda tutar (teşhis amacı)."""
        response = await call_next(request)
        request_log.append(
            {
                "at": utc_now(),
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "host": request.headers.get("host", ""),
                "origin": request.headers.get("origin", ""),
                "forwarded_host": request.headers.get("x-forwarded-host", ""),
                "user_agent": request.headers.get("user-agent", "")[:120],
            }
        )
        return response

    app.include_router(jobs.router)
    app.include_router(analysis.router)
    app.include_router(tailoring.router)
    app.include_router(approval.router)
    app.include_router(logs.router)
    app.include_router(base_cv.router)
    app.include_router(system.router)
    app.include_router(automation.router)
    app.include_router(legacy.router)

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(request: Request, exc: StarletteHTTPException):
        """404'leri teşhis edilebilir hale getirir.

        Tarayıcıda düz "Not Found" görmek yerine, istenen yol/method ve
        yakın uçlar döner; panel bu bilgiyi kullanıcıya gösterir.
        """
        if exc.status_code != 404:
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail, "path": request.url.path},
            )

        registered = route_paths(request.app)
        path = request.url.path
        suggestions = difflib.get_close_matches(path, registered, n=5, cutoff=0.55)
        alternatives = [p for p in registered if p.startswith(path) or path.startswith(p)][:6]

        return JSONResponse(
            status_code=404,
            content={
                "detail": "Not Found",
                "method": request.method,
                "path": path,
                "hint": (
                    "Bu uç bu backend sürümünde yok. Panelin derlenmiş sürümü "
                    "backend ile uyuşmuyor olabilir; `cd ui && npm ci && npm run build` "
                    "komutuyla paneli yeniden derleyip sunucuyu yeniden başlatın."
                ),
                "suggestions": suggestions,
                "alternatives": alternatives,
                "build_id": BUILD_ID,
            },
        )

    @app.get("/api", include_in_schema=False)
    def api_root() -> Dict[str, Any]:
        return {
            "service": "JobMatch AI API",
            "version": "2.0.0",
            "docs": "/docs",
            "openapi": "/openapi.json",
            "ui": "/ui",
        }

    # --- Arayüz -------------------------------------------------------- #
    if UI_DIST.exists():
        assets = UI_DIST / "assets"
        if assets.exists():
            app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

        @app.get("/", include_in_schema=False)
        @app.head("/", include_in_schema=False)
        def panel() -> Any:
            # Panel belgesi asla önbelleklenmez: tarayıcı bayat bir sürümü
            # göstermesin (eski JS, yeni API sözleşmesini çağırmasın).
            return FileResponse(
                str(UI_DIST / "index.html"),
                headers={
                    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                    "Pragma": "no-cache",
                    "Expires": "0",
                    "X-JobMatch-Build": BUILD_ID,
                },
            )

        @app.get("/ui", include_in_schema=False)
        def panel_ui() -> Any:
            return RedirectResponse(url="/")

    else:

        @app.get("/", include_in_schema=False)
        def panel_fallback() -> Any:
            if TEMPLATE_HTML.exists():
                return FileResponse(
                    str(TEMPLATE_HTML),
                    headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
                )
            return JSONResponse(
                {
                    "service": "JobMatch AI API",
                    "message": "Arayüz derlenmemiş; şablon dosyası kullanılıyor.",
                    "docs": "/docs",
                }
            )

        @app.get("/ui", include_in_schema=False)
        def panel_ui_fallback() -> Any:
            return RedirectResponse(url="/")

    @app.get("/diagnostics", include_in_schema=False, summary="Panel bağlantı teşhisi")
    def diagnostics(request: Request) -> Dict[str, Any]:
        """Panelin hangi origin'de açıldığını ve isteklerin ulaşıp ulaşmadığını gösterir."""
        host = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
        routes = route_paths(app)
        panel_build = request.headers.get("x-panel-build", "")
        return {
            "build_id": BUILD_ID,
            "commit": git_commit(),
            "panel_build": panel_build,
            "version_mismatch": bool(panel_build) and bool(git_commit()) and panel_build != git_commit(),
            "origin": str(request.base_url).rstrip("/"),
            "host": host,
            "api_base": "",
            "request_count": len(request_log),
            "recent_requests": list(reversed(request_log))[:15],
            "routes": routes,
            "route_count": len(routes),
            "route_labels": sorted(route_labels(app)),
            "ui": ui_status(),
            "server_time": utc_now(),
        }

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Any:
        icon = UI_DIST / "favicon.ico"
        if icon.exists():
            return FileResponse(str(icon))
        return JSONResponse(status_code=204, content=None)

    return app



app = create_app()


def main() -> int:
    """`python aktar_api.py` ile yerel sunucu başlatır."""
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "aktar_api:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.app_env == "development",
        log_level="info",
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
