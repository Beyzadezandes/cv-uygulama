"""Arama motoru dosyaları: robots.txt ve sitemap.xml."""

from fastapi.testclient import TestClient


def _client(monkeypatch, tmp_path, public_url=""):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "seo.db"))
    monkeypatch.setenv("PUBLIC_URL", public_url)
    from jobmatch.api import dependencies
    from jobmatch.main import create_app

    for name in dir(dependencies):
        fn = getattr(dependencies, name)
        if hasattr(fn, "cache_clear"):
            fn.cache_clear()
    return TestClient(create_app(), base_url="http://127.0.0.1")


def test_robots_allows_only_landing_page_and_points_to_sitemap(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path, "https://kariyerizin.example")
    res = client.get("/robots.txt")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/plain")
    assert "Allow: /$" in res.text and "Disallow: /" in res.text
    assert "Allow: /favicon.ico" in res.text and "Allow: /logo.png" in res.text
    assert "Sitemap: https://kariyerizin.example/sitemap.xml" in res.text

    sitemap = client.get("/sitemap.xml")
    assert sitemap.status_code == 200
    assert "<loc>https://kariyerizin.example/</loc>" in sitemap.text


def test_sitemap_missing_without_public_url(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path, "")
    assert client.get("/sitemap.xml").status_code == 404
    assert "Sitemap:" not in client.get("/robots.txt").text
