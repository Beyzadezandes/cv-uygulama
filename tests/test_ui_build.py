"""Panel derlemesi ve servis edilen arayüz testleri.

Kullanıcı "uygulama çalışmıyor" dediğinde en sık sebep: taze klonlamada
`ui/dist` yoktur ve sunucu panel yerine boş/bozuk sayfa servis eder.
Bu testler, panelin derlenene kadar **sunucunun çalışmaya devam ettiğini**
ve derleme bitince **gerçek panelin** sunulduğunu doğrular.
"""
from __future__ import annotations

import re

import pytest


def test_assets_mount_always_registered(client):
    """`/assets` bağlantısı, `ui/dist` olmasa da kurulu olmalı."""
    from api.route_index import registered_routes

    mounts = [path for path, _ in registered_routes(client.app)]
    assert any(path.startswith("/assets") for path in mounts), mounts


def test_panel_route_never_crashes(client):
    """`/` her durumda anlamlı bir yanıt vermeli (500 olmamalı)."""
    response = client.get("/")
    assert response.status_code in (200, 503), response.text[:200]
    assert "text/html" in response.headers.get("content-type", "")


def test_built_panel_references_assets(client):
    """Derleme tamamlandıysa panel sayfası asset'lere referans vermeli."""
    response = client.get("/")
    if response.status_code != 200:
        pytest.skip("Arayüz bu ortamda derlenmemiş (build bekleniyor).")
    assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', response.text)
    assert assets, "Panel sayfası asset referansı içermiyor"
    for asset in assets:
        assert client.get(asset).status_code == 200, asset


def test_panel_html_is_not_cached(client):
    """Tarayıcı bayat panel göstermesin."""
    response = client.get("/")
    if response.status_code != 200:
        pytest.skip("Arayüz bu ortamda derlenmemiş.")
    cache = response.headers.get("cache-control", "")
    assert "no-store" in cache or "no-cache" in cache


def test_diagnostics_reports_build_state(client):
    """Teşhis ucu derleme durumunu bildirmeli."""
    payload = client.get("/diagnostics").json()
    assert "build" in payload["ui"]
    assert payload["ui"]["build"]["status"] in {"idle", "building", "ready", "failed"}
    assert "dist_path" in payload["ui"]


def test_build_required_page_explains_recovery(client, monkeypatch, tmp_path):
    """Derleme yapılamadığında kullanıcıya düzeltme komutları gösterilmeli.

    Gerçek `ui/dist` dosyasına dokunmadan, geçici bir dizin gösterilerek
    "derlenmemiş" durumu taklit edilir.
    """
    import aktar_api

    empty_dist = tmp_path / "dist"
    empty_dist.mkdir()
    monkeypatch.setattr(aktar_api, "UI_DIST", empty_dist)

    response = client.get("/")
    assert response.status_code in (200, 503)
    body = response.text
    # Şablon yedek paneli ya da derleme yönergesi sunulmalı.
    assert (
        "Şablon yedek paneli" in body
        or "npm run build" in body
        or "Arayüz derleniyor" in body
    ), body[:300]


def test_ui_build_module_reports_stale_state():
    """`ui_build.ui_status` taze/bayat durumu doğru bildirmeli."""
    from ui_build import ui_status

    status = ui_status()
    assert set(status) >= {"dist_path", "built", "stale", "node_available", "assets", "build"}
    assert isinstance(status["stale"], bool)
    assert isinstance(status["built"], bool)
