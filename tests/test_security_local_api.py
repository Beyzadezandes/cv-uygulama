"""Yerel API koruması: yabancı site (CORS/CSRF) ve DNS rebinding istekleri reddedilir."""
import pytest

EVIL = "https://kotu-site.example"
UI = "http://127.0.0.1:5173"


def test_foreign_origin_cannot_read_personal_data(client):
    response = client.get("/base-cv", headers={"Origin": EVIL})
    assert response.status_code == 403
    assert "full_name" not in response.text
    assert response.headers.get("access-control-allow-origin") is None


@pytest.mark.parametrize(
    "method,path",
    [("put", "/base-cv"), ("post", "/approve-dispatch"), ("post", "/proxy"), ("put", "/email-digest")],
)
def test_foreign_origin_preflight_is_refused(client, method, path):
    response = client.options(
        path,
        headers={"Origin": EVIL, "Access-Control-Request-Method": method.upper(), "Access-Control-Request-Headers": "content-type"},
    )
    assert response.status_code == 403
    assert response.headers.get("access-control-allow-origin") is None


def test_simple_cross_site_post_is_blocked(client, storage):
    before = len(storage.list_jobs())
    # Ön kontrol gerektirmeyen "basit" istek: eskiden doğrudan çalışıyordu.
    response = client.post("/jobs/clear-demo", headers={"Origin": EVIL, "Content-Type": "text/plain"})
    assert response.status_code == 403
    assert len(storage.list_jobs()) == before


def test_cross_site_post_without_origin_is_blocked(client):
    response = client.post("/jobs/clear-demo", headers={"Sec-Fetch-Site": "cross-site"})
    assert response.status_code == 403


def test_null_origin_is_blocked(client):
    # Sandbox iframe / file:// sayfaları "null" origin gönderir.
    assert client.get("/base-cv", headers={"Origin": "null"}).status_code == 403


def test_dns_rebinding_host_is_rejected(client):
    for host in ("kotu-site.example", "kotu-site.example:8000", "192.168.1.5:8000", "127.0.0.1.nip.io"):
        assert client.get("/health", headers={"Host": host}).status_code == 400


@pytest.mark.parametrize(
    "origin", [UI, "http://localhost:5173", "http://127.0.0.1:8000", "http://localhost:4173"]
)
def test_local_ui_still_works(client, origin):
    read = client.get("/base-cv", headers={"Origin": origin, "Host": "127.0.0.1:8000"})
    assert read.status_code == 200
    assert read.headers["access-control-allow-origin"] == origin
    preflight = client.options(
        "/base-cv",
        headers={"Origin": origin, "Host": "127.0.0.1:8000", "Access-Control-Request-Method": "PUT",
                 "Access-Control-Request-Headers": "content-type"},
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == origin


@pytest.mark.parametrize("host", ["127.0.0.1:8000", "localhost:8000", "[::1]:8000", "127.0.0.1"])
def test_local_hosts_and_tools_without_origin_work(client, host):
    # curl / betikler / Swagger: Origin göndermez, yerel Host ile gelir.
    assert client.get("/health", headers={"Host": host}).status_code == 200


def test_same_origin_request_on_other_port_is_allowed(client):
    # API farklı portta çalışırsa kendi sunduğu arayüz (aynı origin) çalışmaya devam eder.
    response = client.get("/health", headers={"Host": "127.0.0.1:9000", "Origin": "http://127.0.0.1:9000"})
    assert response.status_code == 200


def test_wildcard_in_env_is_ignored(monkeypatch):
    from jobmatch.core import config

    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "*, https://ornek.dev ,ftp://x")
    monkeypatch.setenv("ALLOWED_HOSTS", "*,ornek.local")
    settings = config.load_settings()
    assert "*" not in settings.cors_allow_origins
    assert "https://ornek.dev" in settings.cors_allow_origins
    assert "http://127.0.0.1:5173" in settings.cors_allow_origins
    assert not any(o.startswith("ftp") for o in settings.cors_allow_origins)
    assert "*" not in settings.allowed_hosts and "ornek.local" in settings.allowed_hosts


def test_only_fixed_vite_port_is_allowed(monkeypatch):
    """Vite 5173'e sabit (strictPort); 5174+ gibi kayma portlarına izin verilmez."""
    from jobmatch.core import config

    monkeypatch.delenv("CORS_ALLOW_ORIGINS", raising=False)
    settings = config.load_settings()
    assert "http://localhost:5174" not in settings.cors_allow_origins
    assert len(settings.cors_allow_origins) == 6


@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://127.0.0.1:5174", "http://127.0.0.1:5200", "http://evil.example:5174"])
def test_other_local_ports_and_sites_stay_blocked(client, origin):
    response = client.post("/base-cv/parse", json={"text": "Ad Soyad"}, headers={"Origin": origin})
    assert response.status_code == 403
