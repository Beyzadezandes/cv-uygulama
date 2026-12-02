"""Panel (React) ile backend arasındaki uç sözleşmesi testleri.

Panelin çağırdığı her uç backend'de karşılık bulmalıdır. Bu test, panelin
"mock veriyle çalışıyor" durumuna düşmesine yol açan eksik uçları (404)
servis başlamadan yakalar.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, List, Set, Tuple

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
API_TS = REPO_ROOT / "ui" / "src" / "services" / "api.ts"


def _strip_interpolations(text: str) -> str:
    """`${...}` ifadelerini (iç içe parantez dâhil) çıkarır.

    Sorgu dizesi ekleyen `query(...)` çağrıları tamamen atılır; yol içindeki
    değerler (ör. `${jobId}`) `{x}` olarak korunur.
    """
    out: List[str] = []
    index = 0
    while index < len(text):
        if text[index] == "$" and text[index : index + 2] == "${":
            depth = 1
            start = index + 2
            index += 2
            while index < len(text) and depth:
                if text[index] == "{":
                    depth += 1
                elif text[index] == "}":
                    depth -= 1
                index += 1
            expression = text[start : index - 1]
            out.append("" if "query(" in expression else "{x}")
        else:
            out.append(text[index])
            index += 1
    return "".join(out)


def _normalise(path: str) -> str:
    """Panel yolunu FastAPI yol kalıbına çevirir (`/jobs/12` → `/jobs/{x}`)."""
    path = _strip_interpolations(path)
    path = path.split("?")[0]
    segments = []
    for segment in path.split("/"):
        if segment == "{x}":
            segments.append("{x}")
        elif segment:
            segments.append(segment)
    return "/" + "/".join(segments) if segments else "/"


def _panel_requests() -> List[Tuple[str, str]]:
    """`ui/src/services/api.ts` içindeki tüm istekleri (method, yol) döndürür."""
    source = API_TS.read_text(encoding="utf-8")
    requests: List[Tuple[str, str]] = []
    pattern = re.compile(r"request<[^>]*>\(\s*(`[^`]*`|'[^']*')\s*(?:,\s*\{([^}]*)\})?", re.S)
    for match in pattern.finditer(source):
        literal = match.group(1)[1:-1]
        if not literal.startswith("/"):
            continue
        options = match.group(2) or ""
        method_match = re.search(r"method:\s*'(\w+)'", options)
        method = method_match.group(1).upper() if method_match else "GET"
        requests.append((method, _normalise(literal)))
    return requests


PANEL_REQUESTS = _panel_requests()


def test_panel_requests_are_discovered():
    """Testin kendisi doğru çalışıyor: panel istekleri bulunmalı."""
    assert len(PANEL_REQUESTS) >= 15, f"Panel istekleri okunamadı: {PANEL_REQUESTS}"
    assert ("GET", "/base-cv") in PANEL_REQUESTS
    assert ("POST", "/base-cv/parse") in PANEL_REQUESTS


def _shape(path: str) -> str:
    """Yol parametrelerinin adını yok sayar (`/jobs/{job_id}` → `/jobs/{}`)."""
    return re.sub(r"\{[^}]*\}", "{}", path)


def _registered_paths(client) -> Set[str]:
    """Çalışan uygulamada kayıtlı uçlar (`/yol` ve `METHOD /yol`)."""
    from api.route_index import registered_routes

    labels: Set[str] = set()
    for path, methods in registered_routes(client.app):
        labels.add(_shape(path))
        for method in methods:
            labels.add(f"{method} {_shape(path)}")
    return labels


@pytest.mark.parametrize("method,path", PANEL_REQUESTS, ids=lambda value: str(value))
def test_panel_endpoint_exists(client, method, path):
    """Panelin çağırdığı her uç tanımlı olmalı (yoksa tarayıcı "Not Found" görür)."""
    registered = _registered_paths(client)
    shape = _shape(path)
    assert shape in registered, f"{method} {path} backend'de tanımlı değil"
    assert f"{method} {shape}" in registered, f"{method} {path} yöntemi backend'de tanımlı değil"


def test_panel_endpoints_do_not_return_404(client):
    """Panelin okuma uçları gerçekten 404 vermemeli."""
    read_requests = [
        (method, path)
        for method, path in PANEL_REQUESTS
        if method == "GET" and "{x}" not in path
    ]
    for method, path in read_requests:
        response = client.get(path)
        assert response.status_code != 404, f"GET {path} -> 404"


def test_missing_endpoint_returns_diagnosable_404(client):
    """Bilinmeyen uç, yol/method ve öneri içeren teşhis edilebilir 404 döndürmeli."""
    response = client.get("/base-c")
    assert response.status_code == 404
    payload = response.json()
    assert payload["detail"] == "Not Found"
    assert payload["method"] == "GET"
    assert payload["path"] == "/base-c"
    assert "/base-cv" in payload["suggestions"], "404 yanıtı yakın uç önermeli"
    assert payload["hint"]


def test_unknown_endpoint_always_reports_request_details(client):
    """Bilinmeyen her uç, yöntem ve yolu bildirmeli."""
    response = client.post("/yok-boyle-bir-uc", json={})
    assert response.status_code == 404
    payload = response.json()
    assert payload["method"] == "POST"
    assert payload["path"] == "/yok-boyle-bir-uc"
    assert payload["build_id"]


def test_legacy_api_prefix_aliases_work(client):
    """Eski panel sözleşmesi (`/api/...`) yeni backend'de de çalışmalı."""
    assert client.get("/api/base-cv").status_code == 200
    assert client.post("/api/base-cv/parse", json={"text": "Python geliştirici"}).status_code == 200


def test_diagnostics_reports_routes_and_ui_state(client):
    """Teşhis ucu panel/backend eşleşmesini denetlenebilir biçimde bildirmeli."""
    payload = client.get("/diagnostics").json()
    assert payload["route_count"] >= 20
    assert "/base-cv" in payload["routes"]
    assert "/base-cv/parse" in payload["routes"]
    assert payload["ui"]["built"] is True
    assert "commit" in payload


def test_diagnostics_detects_panel_version_mismatch(client):
    """Panel derleme kimliği farklıysa uyuşmazlık bildirilmeli."""
    response = client.get("/diagnostics", headers={"X-Panel-Build": "deadbee"})
    payload = response.json()
    assert payload["panel_build"] == "deadbee"
    if payload["commit"]:
        assert payload["version_mismatch"] is True
