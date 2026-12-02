"""React kontrol panelinin derleme durumunu izler ve gerekirse yeniden derler.

`ui/dist` bilinçli olarak Git'e dâhil edilmez; bu yüzden `git pull` sonrası
panelin eski bir derlemede kalması kolaydır. Eski derleme, yeni backend
sözleşmesini çağırmayınca tarayıcıda sadece "Not Found" görünür ve hangi
ucun eksik olduğu anlaşılmaz.

Bu modül:
* derlemenin bayat olup olmadığını belirler (`ui_status`),
* bayat/eksik derlemeyi `npm` ile yeniden üretir (`build_ui`),
* servis başlarken derlemeyi otomatik tetikler (`ensure_ui_built`).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent
UI_DIR = BASE_DIR / "ui"
UI_DIST = UI_DIR / "dist"
UI_SRC = UI_DIR / "src"

#: Derlemeyi atlamak için `1` verilebilir (ör. CI, yalnızca API testleri).
SKIP_BUILD_ENV = "JOB_MATCH_SKIP_UI_BUILD"

#: `npm ci` yerine `npm install` kullanılır (kilit dosyası yoksa).
INSTALL_TIMEOUT = 600
BUILD_TIMEOUT = 600

#: Derlemenin anlık durumu (panel sayfası ve teşhis ucu bunu okur).
BUILD_STATE: Dict[str, Any] = {
    "status": "idle",  # idle | building | ready | failed
    "message": "",
    "started_at": None,
    "finished_at": None,
}
_BUILD_LOCK = threading.Lock()


def _newest_source_mtime() -> float:
    """`ui/src` içindeki en yeni dosyanın değişiklik zamanı."""
    if not UI_SRC.exists():
        return 0.0
    times = []
    for path in UI_SRC.rglob("*"):
        if path.is_file():
            try:
                times.append(path.stat().st_mtime)
            except OSError:  # pragma: no cover - dosya silinmiş olabilir
                continue
    return max(times, default=0.0)


def _dist_mtime() -> float:
    index = UI_DIST / "index.html"
    if not index.exists():
        return 0.0
    try:
        return index.stat().st_mtime
    except OSError:  # pragma: no cover
        return 0.0


def git_commit() -> Optional[str]:
    """Çalışan kodun kısa Git commit kimliği (yoksa `None`)."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):  # pragma: no cover - git yok
        return None
    commit = result.stdout.strip()
    return commit or None


def ui_status() -> Dict[str, Any]:
    """Panel derlemesinin durumu (teşhis ucunda ve loglarda kullanılır)."""
    dist_exists = (UI_DIST / "index.html").exists()
    src_mtime = _newest_source_mtime()
    dist_mtime = _dist_mtime()
    stale = (not dist_exists) or (src_mtime > dist_mtime)
    assets: List[str] = []
    if dist_exists:
        assets = sorted(p.name for p in (UI_DIST / "assets").glob("*.js")) if (UI_DIST / "assets").exists() else []
    return {
        "dist_path": str(UI_DIST),
        "built": dist_exists,
        "stale": stale,
        "node_available": bool(shutil.which("npm")),
        "assets": assets,
        "source_mtime": src_mtime,
        "dist_mtime": dist_mtime,
        "commit": git_commit(),
        "build": dict(BUILD_STATE),
    }


def build_ui(force: bool = False) -> Dict[str, Any]:
    """`ui/dist` derlemesini üretir; hata durumunda bilgi döndürür."""
    if os.environ.get(SKIP_BUILD_ENV) == "1":
        return {"ok": False, "skipped": True, "message": f"{SKIP_BUILD_ENV}=1, derleme atlandı."}
    if not UI_DIR.exists():
        return {"ok": False, "message": "ui/ dizini bulunamadı."}
    npm = shutil.which("npm")
    if not npm:
        return {
            "ok": False,
            "message": "npm bulunamadı. Paneli derlemek için Node.js 18+ kurun: "
            "`cd ui && npm ci && npm run build`.",
        }

    steps: List[Dict[str, Any]] = []
    if not (UI_DIR / "node_modules").exists() or force:
        install = subprocess.run(
            [npm, "ci"],
            cwd=str(UI_DIR),
            capture_output=True,
            text=True,
            timeout=INSTALL_TIMEOUT,
        )
        if install.returncode != 0:
            install = subprocess.run(
                [npm, "install"],
                cwd=str(UI_DIR),
                capture_output=True,
                text=True,
                timeout=INSTALL_TIMEOUT,
            )
        steps.append(
            {
                "step": "install",
                "ok": install.returncode == 0,
                "output": (install.stdout + install.stderr)[-1500:],
            }
        )
        if install.returncode != 0:
            return {"ok": False, "message": "Bağımlılık kurulumu başarısız.", "steps": steps}

    build = subprocess.run(
        [npm, "run", "build"],
        cwd=str(UI_DIR),
        capture_output=True,
        text=True,
        timeout=BUILD_TIMEOUT,
    )
    steps.append(
        {
            "step": "build",
            "ok": build.returncode == 0,
            "output": (build.stdout + build.stderr)[-1500:],
        }
    )
    if build.returncode != 0:
        return {"ok": False, "message": "Arayüz derlemesi başarısız.", "steps": steps}
    return {"ok": True, "message": "Arayüz derlendi.", "steps": steps}


def ensure_ui_built(force: bool = False) -> Dict[str, Any]:
    """Derleme eksikse veya bayatsa yeniden üretir; sorun yoksa dokunmaz."""
    status = ui_status()
    if not status["stale"] and not force:
        return {"ok": True, "message": "Arayüz güncel.", "rebuilt": False}
    result = build_ui(force=force)
    result["rebuilt"] = bool(result.get("ok"))
    return result


def start_ui_build(force: bool = False) -> Dict[str, Any]:
    """Arka planda panel derlemesini başlatır; çağıran işlevi **bekletmez**.

    Sunucu bu sayede anında dinlenmeye başlar; derleme tamamlanana kadar panel
    sayfası "derleniyor" bilgisini gösterip kendini yeniler.
    """
    status = ui_status()
    if not status["stale"] and not force:
        BUILD_STATE.update({"status": "ready", "message": "Arayüz güncel."})
        return {"started": False, "message": "Arayüz güncel."}

    with _BUILD_LOCK:
        if BUILD_STATE.get("status") == "building":
            return {"started": False, "message": "Derleme sürüyor."}
        BUILD_STATE.update(
            {
                "status": "building",
                "message": "Arayüz derleniyor…",
                "started_at": _now(),
                "finished_at": None,
            }
        )

    def _worker() -> None:
        try:
            result = ensure_ui_built(force=force)
            if result.get("ok"):
                BUILD_STATE.update(
                    {
                        "status": "ready",
                        "message": result.get("message", "Arayüz hazır."),
                        "finished_at": _now(),
                    }
                )
                print(f"[ui] {result.get('message')}", flush=True)
            else:
                BUILD_STATE.update(
                    {
                        "status": "failed",
                        "message": result.get("message", "Arayüz derlenemedi."),
                        "finished_at": _now(),
                    }
                )
                print(f"[ui] Uyarı: {result.get('message')}", flush=True)
        except Exception as exc:  # pragma: no cover - derleme servisi durdurmasın
            BUILD_STATE.update(
                {"status": "failed", "message": f"Arayüz derlenemedi: {exc}", "finished_at": _now()}
            )
            print(f"[ui] Uyarı: arayüz derlenemedi ({exc})", flush=True)

    thread = threading.Thread(target=_worker, name="ui-build", daemon=True)
    thread.start()
    return {"started": True, "message": "Derleme arka planda başlatıldı."}


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")
