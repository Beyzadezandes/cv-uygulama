"""Güvenlik başlıkları ve CV yükleme boyut sınırı."""
from __future__ import annotations

from jobmatch.api.routers import base_cv


def test_security_headers_on_api_and_pages(client):
    response = client.get("/healthz")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    assert response.headers["referrer-policy"] == "same-origin"
    csp = response.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "object-src 'none'" in csp and "frame-ancestors 'self'" in csp


def test_swagger_is_not_broken_by_csp(client):
    assert "content-security-policy" not in client.get("/docs").headers


def test_cv_upload_is_size_limited(client, monkeypatch):
    monkeypatch.setattr(base_cv, "MAX_CV_UPLOAD_BYTES", 1000)
    response = client.post("/base-cv/upload", files={"file": ("cv.txt", b"a" * 2000, "text/plain")})
    assert response.status_code == 413
