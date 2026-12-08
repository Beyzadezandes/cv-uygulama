"""JobMatch & ATS Otomasyon API'si.

Uçlar:
* `POST /scrape`            – kaynaklardan ilan çeker, tekilleştirir
* `POST /analyze`           – CrowdAI (yoksa yerel motor) ile eşleştirme analizi
* `POST /tailor`            – Ana CV temelinde ilana özel ATS CV + kapak yazısı
* `POST /approve-dispatch`  – insan onayı ve e-posta/ATS/manual portal aktarımı
* `GET  /logs`              – aktarım logları
* `GET  /docs`              – Swagger UI
* `GET  /openapi.json`      – OpenAPI sözleşmesi

Arayüz: geliştirmede http://127.0.0.1:5173 (Vite); `ui/dist` derlenmişse `/` adresinden.
Çalıştırma: `python -m jobmatch` veya `uvicorn jobmatch.main:app`.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, Dict

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from jobmatch.api.dependencies import get_collector, get_digest, get_settings, get_storage
from jobmatch.api.routers import (
    analysis,
    approval,
    automation,
    base_cv,
    digest,
    generated_cvs,
    jobs,
    logs,
    system,
    tailoring,
)

from jobmatch.core.config import BASE_DIR

UI_DIST = BASE_DIR / "ui" / "dist"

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
        digest_scheduler = get_digest()
        try:
            digest_scheduler.start()
        except Exception:  # pragma: no cover
            pass
        try:
            yield
        finally:
            collector.stop()
            digest_scheduler.stop()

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
            {"name": "generated-cvs", "description": "Üretilen CV'lerim: ilana özel CV PDF'leri"},
            {"name": "approval", "description": "Onay ve ilan bağlantısından başvuru"},
            {"name": "email-digest", "description": "CV'ye uygun ilanların günlük e-posta özeti (kendi adresinize)"},
            {"name": "logs", "description": "Aktarım ve scraper logları"},
            {"name": "base-cv", "description": "Değişmez Referans Ana CV"},
            {"name": "system", "description": "Sağlık durumu, proxy havuzu, kaynaklar"},
        ],
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_allow_origins) or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(jobs.router)
    app.include_router(analysis.router)
    app.include_router(tailoring.router)
    app.include_router(approval.router)
    app.include_router(logs.router)
    app.include_router(base_cv.router)
    app.include_router(system.router)
    app.include_router(automation.router)
    app.include_router(digest.router)
    app.include_router(generated_cvs.router)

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
        def panel() -> Any:
            return FileResponse(str(UI_DIST / "index.html"))

        @app.get("/ui", include_in_schema=False)
        def panel_ui() -> Any:
            return RedirectResponse(url="/")

    else:

        @app.get("/", include_in_schema=False)
        def panel_fallback() -> Any:
            return JSONResponse(
                {
                    "service": "JobMatch AI API",
                    "message": "Arayüz derlenmemiş. Geliştirme arayüzü: http://127.0.0.1:5173 "
                    "(baslat.bat), ya da `cd ui && npm run build` ile ui/dist üretin.",
                    "docs": "/docs",
                }
            )

        @app.get("/ui", include_in_schema=False)
        def panel_ui_fallback() -> Any:
            return RedirectResponse(url="/")

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Any:
        icon = UI_DIST / "favicon.ico"
        if icon.exists():
            return FileResponse(str(icon))
        return JSONResponse(status_code=204, content=None)

    return app


app = create_app()


def main() -> int:
    """`python -m jobmatch` ile yerel sunucu başlatır."""
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "jobmatch.main:app",
        host="127.0.0.1",  # yalnızca bu bilgisayar; yerel ağa açılmaz
        port=8000,
        reload=settings.app_env == "development",
        log_level="info",
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
