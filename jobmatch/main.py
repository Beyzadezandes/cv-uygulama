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

import os
from contextlib import asynccontextmanager
from typing import Any, Dict

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from jobmatch.integrations.crowdai import CrowdAIError, CrowdAINotConfigured
from jobmatch.api.dependencies import get_collector, get_digest, get_inbox, get_settings, get_storage
from jobmatch.api.auth_deps import require_user
from jobmatch.api.security import BodySizeLimitMiddleware, LocalOnlyMiddleware, SecurityHeadersMiddleware
from jobmatch.api.routers import (
    admin,
    analysis,
    approval,
    auth,
    notifications,
    automation,
    base_cv,
    digest,
    generated_cvs,
    inbox,
    jobs,
    kpss,
    logs,
    mail,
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


def _announce_setup_code(storage) -> None:
    """Henüz uygulama sahibi yoksa tek kullanımlık kurulum kodunu terminale yazar.

    Kod yalnızca uygulamanın çalıştığı bilgisayarın terminalinde görünür; ilk yönetici
    giriş ekranındaki "Yönetici başvurusu" formuna bu kodu girerek onaylanır.
    """
    from jobmatch.core import auth

    try:
        if not auth.setup_required(storage):
            return
        code = auth.issue_setup_code(storage)
    except Exception:  # pragma: no cover - kod üretilemese de uygulama açılsın
        return
    line = "=" * 64
    message = [
        "",
        line,
        f"  YÖNETİCİ KURULUM KODU: {code}",
        "  Giriş ekranı > Yönetici girişi > Yönetici başvurusu formuna girin.",
        f"  Bu kodla onaylanan ilk hesap uygulamanın sahibi olur ({auth.SETUP_CODE_HOURS} saat geçerli).",
        line,
        "",
    ]
    text = os.linesep.join(message)
    try:
        print(text, flush=True)
    except UnicodeEncodeError:  # Türkçe karakter basamayan konsollar: kod yine görünsün
        print(text.encode("ascii", "replace").decode("ascii"), flush=True)


def _api_docs_enabled() -> bool:
    import os

    flag = os.environ.get("ENABLE_API_DOCS", "").strip().lower()
    if flag:
        return flag in ("1", "true", "yes", "on")
    return get_settings().app_env != "production"


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        # Veritabanını hazırlar, (varsa) demo veriyi yükler ve otomatik ilan
        # toplayıcıyı etkinse başlatır.
        storage = get_storage()
        _announce_setup_code(storage)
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
        inbox_watcher = get_inbox()
        try:
            # IMAP izleyici yalnızca en az bir kullanıcı kutusunu açtıysa çalışır.
            if inbox_watcher.any_enabled():
                inbox_watcher.start()
        except Exception:  # pragma: no cover
            pass
        try:
            yield
        finally:
            collector.stop()
            digest_scheduler.stop()
            inbox_watcher.stop()

    app = FastAPI(
        title="JobMatch & ATS Otomasyon API",
        description=DESCRIPTION,
        version="2.0.0",
        contact={"name": "JobMatch"},
        license_info={"name": "MIT"},
        lifespan=lifespan,
        # Yayında API belgeleri (Swagger / ReDoc / şema) kapalıdır: saldırı yüzeyini küçültür.
        # Gerekirse ENABLE_API_DOCS=true ile açılır.
        docs_url="/docs" if _api_docs_enabled() else None,
        redoc_url="/redoc" if _api_docs_enabled() else None,
        openapi_url="/openapi.json" if _api_docs_enabled() else None,
        openapi_tags=[
            {"name": "auth", "description": "Hesaplar: kayıt, giriş, çıkış ve kullanıcı paneli"},
            {"name": "admin", "description": "Yönetim paneli (yalnızca geliştiriciler)"},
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

    # Yalnızca yerel arayüz: CORS listesi açık adreslerden oluşur ("*" yok). Oturum çerezi
    # yalnızca aynı kökenden (arayüz) gönderilir; başka kökenlere çerezli erişim verilmez.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_allow_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )
    # Aşırı büyük istek gövdeleri belleğe alınmadan reddedilir (hizmet engelleme koruması).
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.session_cookie_secure)
    # En dışta çalışır: yabancı Host (DNS rebinding) ve yabancı site (CSRF) isteklerini reddeder.
    app.add_middleware(
        LocalOnlyMiddleware,
        allowed_hosts=settings.allowed_hosts,
        allowed_origins=settings.cors_allow_origins,
    )

    # Giriş/kayıt uçları herkese açıktır; diğer tüm uçlar oturum ister ve kullanıcının
    # yalnızca kendi verisini görmesini sağlar. Yönetim uçları ek olarak admin rolü ister.
    app.include_router(auth.router)
    app.include_router(notifications.router)
    signed_in = [Depends(require_user)]
    for module in (jobs, kpss, analysis, tailoring, approval, logs, base_cv, system, automation, digest, generated_cvs, inbox, mail, admin):
        app.include_router(module.router, dependencies=signed_in)

    @app.exception_handler(CrowdAIError)
    async def llm_error(request: Request, exc: CrowdAIError) -> JSONResponse:
        # Dil modeli ayarlı değil (503) ya da yanıtı kullanılamadı (502): kullanıcı ne olduğunu görür.
        status = 503 if isinstance(exc, CrowdAINotConfigured) else 502
        return JSONResponse(status_code=status, content={"detail": str(exc)[:500] or "Dil modeli yanıt vermedi."})

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        # Beklenmeyen hatalar geliştiricilere bildirim olarak düşer; kullanıcıya iç ayrıntı gösterilmez.
        get_storage().add_notification(
            "error",
            "server",
            f"Sunucu hatası: {request.method} {request.url.path}",
            f"{type(exc).__name__}: {exc}",
        )
        return JSONResponse(status_code=500, content={"detail": "Beklenmeyen bir sunucu hatası oluştu."})

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> Dict[str, str]:
        """Barındırma platformunun sağlık denetimi: oturum gerektirmez, veri içermez."""
        return {"status": "ok"}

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
        return Response(status_code=204)  # gövdesiz yanıt (204 gövde taşıyamaz)

    # Marka dosyaları (ui/public → ui/dist): logo ve sekme simgesi. Sabit liste: yol girdisi alınmaz.
    def _brand_file(name: str) -> Any:
        path = UI_DIST / name
        return FileResponse(str(path)) if path.exists() else Response(status_code=404)

    @app.get("/logo.png", include_in_schema=False)
    def brand_logo() -> Any:
        return _brand_file("logo.png")

    @app.get("/favicon.png", include_in_schema=False)
    def brand_favicon() -> Any:
        return _brand_file("favicon.png")

    @app.get("/apple-touch-icon.png", include_in_schema=False)
    def brand_touch_icon() -> Any:
        return _brand_file("apple-touch-icon.png")

    # Arama motorları: yalnızca herkese açık giriş sayfası taranır; API yolları taranmaz.
    def _site_base() -> str:
        from jobmatch.core.config import public_url

        return public_url().rstrip("/")

    @app.get("/robots.txt", include_in_schema=False)
    def robots_txt() -> Any:
        base = _site_base()
        lines = ["User-agent: *", "Allow: /$", "Allow: /assets/"]
        lines += [f"Allow: /{name}" for name in ("favicon.ico", "favicon.png", "logo.png", "apple-touch-icon.png")]
        lines.append("Disallow: /")
        if base:
            lines += ["", f"Sitemap: {base}/sitemap.xml"]
        return Response("\n".join(lines) + "\n", media_type="text/plain; charset=utf-8")

    @app.get("/sitemap.xml", include_in_schema=False)
    def sitemap_xml() -> Any:
        base = _site_base()
        if not base:
            return Response(status_code=404)
        body = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"  <url><loc>{base}/</loc><changefreq>weekly</changefreq><priority>1.0</priority></url>\n"
            "</urlset>\n"
        )
        return Response(body, media_type="application/xml")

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
