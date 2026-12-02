"""Çalışan uygulamada kayıtlı uçların (route) listelenmesi.

FastAPI 0.165'te `include_router` çağrıları iç içe `_IncludedRouter` sarmalayıcıları
üretir; dolayısıyla `app.routes` üzerinden düz bir yol listesi çıkarılamaz.
Bu modül, sarmalayıcıları çözerek "METHOD /yol" biçiminde tam liste verir.
"""
from __future__ import annotations

from typing import Any, Iterable, List, Set, Tuple


def collect_routes(routes: Iterable[Any], prefix: str = "") -> List[Tuple[str, List[str]]]:
    """(yol, metotlar) çiftlerini döndürür; iç içe router'lar çözülür."""
    found: List[Tuple[str, List[str]]] = []
    for route in routes or []:
        path = getattr(route, "path", None)
        if path is not None:
            methods = sorted(m for m in (getattr(route, "methods", None) or []) if m != "HEAD")
            found.append((prefix + path, methods))
            continue
        original = getattr(route, "original_router", None)
        if original is None:
            continue
        context = getattr(route, "include_context", None)
        sub_prefix = prefix + (getattr(context, "prefix", "") or "")
        found.extend(collect_routes(getattr(original, "routes", []) or [], sub_prefix))
    return found


def registered_routes(app: Any) -> List[Tuple[str, List[str]]]:
    """Uygulamadaki tüm uçları (yol + metot listesi) döndürür."""
    return collect_routes(getattr(app, "routes", []) or [])


def route_paths(app: Any) -> List[str]:
    """Yalnızca yolları döndürür."""
    return sorted({path for path, _ in registered_routes(app)})


def route_labels(app: Any) -> Set[str]:
    """`METHOD /yol` biçiminde etiketler döndürür."""
    labels: Set[str] = set()
    for path, methods in registered_routes(app):
        labels.add(path)
        for method in methods:
            labels.add(f"{method} {path}")
    return labels
