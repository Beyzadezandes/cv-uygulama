"""Yönetim paneli uçları: sistem özeti, güvenlik denetimleri ve bakım işlemleri.

Bu uçlar da diğerleri gibi yalnızca yerel erişime açıktır (``LocalOnlyMiddleware``).
Gizli ayarlar (API anahtarları, SMTP parolası) hiçbir yanıtta yer almaz; yalnızca
"ayarlı / ayarlı değil" bilgisi döner.
"""
from __future__ import annotations

import os
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

from fastapi import APIRouter, Depends, HTTPException

from jobmatch.api.auth_deps import OWNER_ONLY, require_admin, require_owner
from jobmatch.api.dependencies import get_settings, get_storage
from jobmatch.automation import mail_sender
from jobmatch.core import auth
from jobmatch.core.config import BASE_DIR
from jobmatch.core.context import user_scope
from jobmatch.core.models import (
    UserActivityEvent,
    AdminUserUpdate,
    AdminUserView,
    OkResponse,
    AdminBackup,
    AdminCheck,
    AdminFolder,
    AdminMaintenanceResult,
    AdminOverview,
    AdminSetting,
    MailSenderUpdate,
    MailSenderView,
)
from jobmatch.core.storage import Storage

# Tüm uçlar yalnızca geliştirici (admin) rolüne açıktır.
router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])

APP_VERSION = "2.0.0"
_STARTED = time.time()
BACKUP_DIR_NAME = "backups"
#: Panelde listelenen en fazla yedek sayısı (eski yedekler silinmez, yalnızca gizlenir).
BACKUP_LIST_LIMIT = 20


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).replace(microsecond=0).isoformat()


def _data_dir(storage: Storage) -> Path:
    if str(storage.db_path) == ":memory:":
        return BASE_DIR / "data"
    return storage.db_path.parent


def _file_size(path: Path) -> int:
    try:
        return path.stat().st_size if path.is_file() else 0
    except OSError:
        return 0


def _folder(key: str, label: str, path: Path) -> AdminFolder:
    files = 0
    size = 0
    if path.is_dir():
        for entry in path.iterdir():
            if entry.is_file():
                files += 1
                size += _file_size(entry)
    return AdminFolder(key=key, label=label, path=str(path), files=files, size_bytes=size)


def _backups(storage: Storage) -> List[AdminBackup]:
    directory = _data_dir(storage) / BACKUP_DIR_NAME
    if not directory.is_dir():
        return []
    items = sorted(
        (p for p in directory.glob("jobmatch-*.db") if p.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return [
        AdminBackup(name=p.name, size_bytes=_file_size(p), created_at=_iso(p.stat().st_mtime))
        for p in items[:BACKUP_LIST_LIMIT]
    ]


def _db_sizes(storage: Storage) -> Tuple[int, int]:
    if str(storage.db_path) == ":memory:":
        return 0, 0
    return _file_size(storage.db_path), _file_size(Path(str(storage.db_path) + "-wal"))


def _checks(settings) -> List[AdminCheck]:
    checks: List[AdminCheck] = [
        AdminCheck(
            key="local_only",
            label="Yalnızca yerel erişim",
            level="ok",
            detail="Başka siteler ve sahte alan adları API'ye erişemez (Host ve Origin denetimi açık).",
        )
    ]
    raw_cors = os.getenv("CORS_ALLOW_ORIGINS", "")
    if "*" in raw_cors:
        checks.append(
            AdminCheck(
                key="cors_wildcard",
                label="CORS_ALLOW_ORIGINS=*",
                level="info",
                detail=".env dosyasındaki '*' değeri güvenli olmadığı için yok sayılıyor; satırı boşaltabilirsiniz.",
            )
        )
    if settings.email_mode == "smtp":
        checks.append(
            AdminCheck(
                key="email_mode",
                label="E-posta: gerçek gönderim (SMTP)",
                level="info" if settings.smtp_use_tls else "warning",
                detail=(
                    "Gönderimler yine de insan onayından sonra yapılır."
                    if settings.smtp_use_tls
                    else "SMTP_USE_TLS kapalı: e-postalar şifresiz iletilebilir."
                ),
            )
        )
    else:
        checks.append(
            AdminCheck(
                key="email_mode",
                label="E-posta: outbox",
                level="ok",
                detail="Hiçbir e-posta dışarı gönderilmez; data/outbox klasörüne yazılır.",
            )
        )
    checks.append(
        AdminCheck(
            key="robots",
            label="robots.txt kurallarına uyum",
            level="ok" if settings.scraper_respect_robots else "warning",
            detail=(
                "Yasaklı sayfalar çekilmez."
                if settings.scraper_respect_robots
                else "SCRAPER_RESPECT_ROBOTS kapalı: robots.txt yasaklarını yok saymak proje kurallarına aykırıdır."
            ),
        )
    )
    if "onedrive" in str(BASE_DIR).lower():
        checks.append(
            AdminCheck(
                key="cloud_sync",
                label="Proje OneDrive klasöründe",
                level="warning",
                detail=".env, veritabanı ve CV PDF'leri buluta eşitleniyor. Kişisel veriler için eşitlenmeyen bir klasör önerilir.",
            )
        )
    checks.append(
        AdminCheck(
            key="env_file",
            label=".env dosyası",
            level="ok" if (BASE_DIR / ".env").is_file() else "info",
            detail=(
                "Bulundu; git'e eklenmez (.gitignore)."
                if (BASE_DIR / ".env").is_file()
                else "Bulunamadı; varsayılan ayarlar kullanılıyor (.env.example'dan kopyalayabilirsiniz)."
            ),
        )
    )
    return checks


def _settings(settings) -> List[AdminSetting]:
    def flag(value: bool) -> str:
        return "açık" if value else "kapalı"

    def secret(value: str) -> str:
        return "ayarlı" if value else "ayarlı değil"

    return [
        AdminSetting(group="Yapay zekâ", key="CROWDAI_API_KEY", value=secret(settings.crowdai_api_key), secret=True),
        AdminSetting(group="Yapay zekâ", key="CROWDAI_MODEL", value=settings.crowdai_model or "—"),
        AdminSetting(group="Yapay zekâ", key="CROWDAI_BASE_URL", value=settings.crowdai_base_url or "—"),
        AdminSetting(group="İlan çekimi", key="SCRAPER_LIVE_ENABLED", value=flag(settings.scraper_live_enabled)),
        AdminSetting(group="İlan çekimi", key="SCRAPER_SOURCES", value=", ".join(settings.scraper_sources) or "—"),
        AdminSetting(group="İlan çekimi", key="SCRAPER_RESPECT_ROBOTS", value=flag(settings.scraper_respect_robots)),
        AdminSetting(group="İlan çekimi", key="JOOBLE_API_KEY", value=secret(settings.jooble_api_key), secret=True),
        AdminSetting(group="Proxy", key="PROXY_URLS", value=f"{len(settings.proxy_urls)} adres"),
        AdminSetting(group="Proxy", key="PROXY_ROTATION_STRATEGY", value=settings.proxy_rotation_strategy),
        AdminSetting(group="Proxy", key="PROXY_ALLOW_DIRECT", value=flag(settings.proxy_allow_direct)),
        AdminSetting(group="Otomasyon", key="AUTO_COLLECT_ENABLED", value=flag(settings.auto_collect_enabled)),
        AdminSetting(
            group="Otomasyon",
            key="AUTO_COLLECT_INTERVAL_MINUTES",
            value=str(settings.auto_collect_interval_minutes),
        ),
        AdminSetting(group="E-posta", key="EMAIL_MODE", value=settings.email_mode),
        AdminSetting(group="E-posta", key="SMTP_HOST", value=settings.smtp_host or "—"),
        AdminSetting(group="E-posta", key="SMTP_USE_TLS", value=flag(settings.smtp_use_tls)),
        AdminSetting(group="E-posta", key="SMTP_PASSWORD", value=secret(settings.smtp_password), secret=True),
        AdminSetting(group="Veri", key="SEED_DEMO_DATA", value=flag(settings.seed_demo_data)),
        AdminSetting(group="Veri", key="AUTO_PURGE_DEMO", value=flag(settings.auto_purge_demo)),
    ]


@router.get("/overview", response_model=AdminOverview, summary="Yönetim paneli: sistem özeti")
def overview(storage: Storage = Depends(get_storage)) -> AdminOverview:
    settings = get_settings()
    data_dir = _data_dir(storage)
    db_size, wal_size = _db_sizes(storage)
    return AdminOverview(
        version=APP_VERSION,
        app_env=settings.app_env,
        python_version=platform.python_version(),
        platform=f"{platform.system()} {platform.release()}",
        started_at=_iso(_STARTED),
        uptime_seconds=int(time.time() - _STARTED),
        database_path=str(storage.db_path),
        database_size_bytes=db_size,
        wal_size_bytes=wal_size,
        table_counts=storage.table_counts(),
        demo_jobs=storage.demo_job_count(),
        folders=[
            _folder("generated_cvs", "Üretilen CV PDF'leri", data_dir / "generated_cvs"),
            _folder("outbox", "Outbox (gönderilmeyen e-postalar)", data_dir / "outbox"),
            _folder("backups", "Veritabanı yedekleri", data_dir / BACKUP_DIR_NAME),
        ],
        backups=_backups(storage),
        checks=_checks(settings),
        settings=_settings(settings),
        allowed_hosts=list(settings.allowed_hosts),
        allowed_origins=list(settings.cors_allow_origins),
    )


@router.post("/backup", response_model=AdminMaintenanceResult, summary="Veritabanının yedeğini alır")
def backup(storage: Storage = Depends(get_storage)) -> AdminMaintenanceResult:
    if str(storage.db_path) == ":memory:":
        raise HTTPException(status_code=400, detail="Bellek içi veritabanı yedeklenemez.")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    directory = _data_dir(storage) / BACKUP_DIR_NAME
    target = directory / f"jobmatch-{stamp}.db"
    suffix = 1
    while target.exists():
        target = directory / f"jobmatch-{stamp}-{suffix}.db"
        suffix += 1
    try:
        storage.backup_to(target)
    except Exception as exc:  # pragma: no cover - disk/izin hataları
        raise HTTPException(status_code=500, detail=f"Yedek alınamadı: {exc}") from exc
    item = AdminBackup(name=target.name, size_bytes=_file_size(target), created_at=_iso(target.stat().st_mtime))
    return AdminMaintenanceResult(message=f"Yedek alındı: {target.name}", backup=item)


@router.post("/smtp-test", response_model=AdminMaintenanceResult, summary="Uygulama göndericisini dener (e-posta göndermez)")
def smtp_test(storage: Storage = Depends(get_storage)) -> AdminMaintenanceResult:
    ok, message = mail_sender.test(storage, mail_sender.APP_KEY)
    return AdminMaintenanceResult(ok=ok, message=message)


@router.get("/email-sender", response_model=MailSenderView, summary="Uygulama geneli e-posta göndericisi")
def app_sender(storage: Storage = Depends(get_storage)) -> MailSenderView:
    view = mail_sender.app_view(storage)
    if not view.configured:
        # Eski kurulum: .env içindeki SMTP ayarları hâlâ geçerli.
        settings = get_settings()
        if settings.email_mode == "smtp" and settings.smtp_host:
            return MailSenderView(
                configured=True,
                email=settings.smtp_user,
                host=settings.smtp_host,
                port=settings.smtp_port,
                has_password=bool(settings.smtp_password),
                from_name=".env",
            )
    return view


@router.put(
    "/email-sender",
    response_model=MailSenderView,
    summary="Uygulama göndericisini kaydeder (önce giriş denenir)",
    dependencies=[Depends(require_owner)],
)
def save_app_sender(payload: MailSenderUpdate, storage: Storage = Depends(get_storage)) -> MailSenderView:
    try:
        return mail_sender.save(storage, mail_sender.APP_KEY, payload)
    except mail_sender.MailSenderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete(
    "/email-sender",
    response_model=MailSenderView,
    summary="Uygulama göndericisini kaldırır",
    dependencies=[Depends(require_owner)],
)
def forget_app_sender(storage: Storage = Depends(get_storage)) -> MailSenderView:
    mail_sender.forget(storage, mail_sender.APP_KEY)
    return mail_sender.app_view(storage)


@router.post("/vacuum", response_model=AdminMaintenanceResult, summary="Veritabanını sıkıştırır (VACUUM)")
def vacuum(storage: Storage = Depends(get_storage)) -> AdminMaintenanceResult:
    before = sum(_db_sizes(storage))
    try:
        storage.vacuum()
    except Exception as exc:  # pragma: no cover - kilitli veritabanı vb.
        raise HTTPException(status_code=500, detail=f"Sıkıştırma yapılamadı: {exc}") from exc
    after = sum(_db_sizes(storage))
    return AdminMaintenanceResult(
        message="Veritabanı sıkıştırıldı.", size_before_bytes=before, size_after_bytes=after
    )


# --------------------------------------------------------------------------- #
# Kullanıcı yönetimi
# --------------------------------------------------------------------------- #
def _user_view(storage: Storage, user: Dict[str, Any]) -> AdminUserView:
    with user_scope(user["id"]):
        has_cv = storage.get_base_cv("base") is not None
        applications = len(storage.list_applications())
    return AdminUserView(
        **auth.public_user(user),
        active_sessions=storage.count_user_sessions(user["id"]),
        has_base_cv=has_cv,
        applications=applications,
    )


def _target(storage: Storage, user_id: str) -> Dict[str, Any]:
    user = storage.get_user(user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")
    return user


def _guard_admin_target(me: Dict[str, Any], target: Dict[str, Any]) -> None:
    """Yöneticiler üzerinde (rol, durum, silme) yalnızca sahip işlem yapabilir; sahibe kimse dokunamaz."""
    if target.get("is_owner"):
        raise HTTPException(status_code=400, detail="Uygulama sahibinin hesabı değiştirilemez veya silinemez.")
    if target["role"] == auth.ROLE_ADMIN and not me.get("is_owner"):
        raise HTTPException(status_code=403, detail=OWNER_ONLY)


def _guard_last_admin(storage: Storage, target: Dict[str, Any]) -> None:
    if target["role"] == auth.ROLE_ADMIN and target["is_active"] and storage.count_admins() <= 1:
        raise HTTPException(status_code=400, detail="Son etkin geliştirici hesabı değiştirilemez veya silinemez.")


@router.get("/users", response_model=List[AdminUserView], summary="Kullanıcı listesi")
def list_users(storage: Storage = Depends(get_storage)) -> List[AdminUserView]:
    return [_user_view(storage, user) for user in storage.list_users()]


@router.patch("/users/{user_id}", response_model=AdminUserView, summary="Kullanıcının rolünü veya durumunu değiştirir")
def update_user(
    user_id: str,
    payload: AdminUserUpdate,
    me: Dict[str, Any] = Depends(require_admin),
    storage: Storage = Depends(get_storage),
) -> AdminUserView:
    target = _target(storage, user_id)
    if target["id"] == me["id"]:
        raise HTTPException(status_code=400, detail="Kendi rolünüzü veya durumunuzu buradan değiştiremezsiniz.")
    _guard_admin_target(me, target)
    if payload.role == auth.ROLE_ADMIN and target["role"] != auth.ROLE_ADMIN and not me.get("is_owner"):
        raise HTTPException(status_code=403, detail="Yönetici yetkisini yalnızca uygulama sahibi verebilir.")
    demote = payload.role == auth.ROLE_USER and target["role"] == auth.ROLE_ADMIN
    deactivate = payload.is_active is False and target["is_active"]
    if demote or deactivate:
        _guard_last_admin(storage, target)
    fields: Dict[str, Any] = {}
    if payload.role is not None:
        fields["role"] = payload.role
        if payload.role == auth.ROLE_ADMIN:
            fields["admin_request"] = ""
    if payload.is_active is not None:
        fields["is_active"] = 1 if payload.is_active else 0
    updated = storage.update_user(user_id, **fields) or target
    if deactivate or demote:
        # Yetkisi azalan kullanıcının açık oturumları hemen kapanır.
        storage.delete_user_sessions(user_id)
    return _user_view(storage, updated)


@router.delete("/users/{user_id}", response_model=OkResponse, summary="Kullanıcıyı ve kişisel verilerini siler")
def delete_user(
    user_id: str, me: Dict[str, Any] = Depends(require_admin), storage: Storage = Depends(get_storage)
) -> OkResponse:
    target = _target(storage, user_id)
    if target["id"] == me["id"]:
        raise HTTPException(status_code=400, detail="Kendi hesabınızı buradan silemezsiniz.")
    _guard_admin_target(me, target)
    _guard_last_admin(storage, target)
    from jobmatch.cv import generated_cvs as gcv

    with user_scope(user_id):
        for record in storage.list_generated_cvs():
            try:
                gcv.delete(storage, record.id)
            except Exception:  # pragma: no cover - dosya zaten silinmiş olabilir
                pass
    storage.delete_user(user_id)
    return OkResponse(message=f"{target['email']} hesabı ve kişisel verileri silindi.")


@router.get("/activity", response_model=List[UserActivityEvent], summary="Tüm kullanıcıların son etkinlikleri")
def activity(limit: int = 30, storage: Storage = Depends(get_storage)) -> List[UserActivityEvent]:
    return [UserActivityEvent(**row) for row in storage.global_activity(max(1, min(limit, 200)))]


# --------------------------------------------------------------------------- #
# Yönetici başvuruları (onay yalnızca uygulama sahibinde)
# --------------------------------------------------------------------------- #
@router.get("/admin-requests", response_model=List[AdminUserView], summary="Onay bekleyen yönetici başvuruları")
def admin_requests(storage: Storage = Depends(get_storage)) -> List[AdminUserView]:
    return [_user_view(storage, user) for user in storage.list_admin_requests()]


def _decide(storage: Storage, owner: Dict[str, Any], user_id: str, approve: bool) -> AdminUserView:
    try:
        updated = auth.decide_admin_request(storage, owner, user_id, approve)
    except auth.AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _user_view(storage, updated)


@router.post("/admin-requests/{user_id}/approve", response_model=AdminUserView, summary="Yönetici başvurusunu onaylar")
def approve_admin_request(
    user_id: str, owner: Dict[str, Any] = Depends(require_owner), storage: Storage = Depends(get_storage)
) -> AdminUserView:
    return _decide(storage, owner, user_id, True)


@router.post("/admin-requests/{user_id}/reject", response_model=AdminUserView, summary="Yönetici başvurusunu reddeder")
def reject_admin_request(
    user_id: str, owner: Dict[str, Any] = Depends(require_owner), storage: Storage = Depends(get_storage)
) -> AdminUserView:
    return _decide(storage, owner, user_id, False)
