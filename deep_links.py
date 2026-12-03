"""Başvuru bağlantısı (deep link) üretimi.

Her ilan için normalize edilmiş bir `apply_url` ve kaynak/takip meta verisi
üretir. Öncelik sırası:

1. İlanda doğrudan başvuru bağlantısı varsa o kullanılır.
2. Bağlantı bir arama sonucu/listing URL'si ise kaynağın arama URL'sine düşülür.
3. Hiçbir şey bulunamazsa kaynak bazlı arama bağlantısı üretilir.
"""
from __future__ import annotations

from typing import Dict, Optional
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

from models import ApplyLink
from utils import sha256_hex

#: Doğrudan başvuru sayfası olduğu bilinen alan adı / yol önekleri.
DIRECT_HOSTS = {
    "kariyer.net",
    "www.kariyer.net",
    "linkedin.com",
    "www.linkedin.com",
    "isinolsun.com",
    "www.isinolsun.com",
    "kariyerkapisi.gov.tr",
    "esube.iskur.gov.tr",
}

#: Başvuru formu olduğu düşünülen yol kalıpları.
APPLY_PATH_HINTS = (
    "/is-ilanlari/",
    "/jobs/view/",
    "/jobs/",
    "/ilan/",
    "/ilan-detay",
    "/isara/",
    "/is-ilan-detay",
    "/basvuru",
    "/apply",
    "/career",
)

#: Başvuru yapılamayan, yalnızca listeleme/arama sayfaları.
LISTING_MARKERS = ("/is-ilanlari", "/is-ilanlari/", "/jobs/search", "/jobs-guest", "/isara", "/search", "/is-ilanlari?")

SOURCE_SEARCH_FALLBACK = {
    "kariyer.net": "https://www.kariyer.net/is-ilanlari",
    "linkedin": "https://www.linkedin.com/jobs/search",
    "iskur": "https://esube.iskur.gov.tr/Istihdam/AcikIsIlanAra.aspx",
    "kariyer_kapisi": "https://kariyerkapisi.gov.tr/isealim",
    "isin_olsun": "https://isinolsun.com/is-ilanlari",
}

#: Sitenin arama kutusunun kullandığı parametre ("?q=" her sitede çalışmaz).
SOURCE_SEARCH_PARAM = {"kariyer.net": "kw"}

SOURCE_DISPLAY = {
    "kariyer.net": "Kariyer.net",
    "linkedin": "LinkedIn",
    "iskur": "İŞKUR",
    "kariyer_kapisi": "Kariyer Kapısı",
    "isin_olsun": "İşin Olsun",
}

#: İlan metninde geçen "başvuru" adreslerini yakalamak için desenler.
_EMAIL_RE = r"[\w.+-]+@[\w-]+\.[\w.-]+"
_APPLY_URL_RE = r"https?://[^\s\"'<>)]+"


def normalize_url(url: str, base: str = "") -> str:
    """URL'yi sadeleştirir: parçalama, gereksiz son eğik çizgi ve boş parametreler atılır."""
    if not url:
        return ""
    url = url.strip()
    if base:
        url = urljoin(base, url)
    parsed = urlparse(url)
    if not parsed.scheme:
        parsed = parsed._replace(scheme="https")
    query_items = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=False) if not k.startswith("utm_")]
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, parsed.params, urlencode(query_items), ""))


def is_direct_apply_url(url: str) -> bool:
    """Bağlantının doğrudan başvuru sayfasına gittiğini tahmin eder."""
    if not url:
        return False
    parsed = urlparse(url)
    if parsed.netloc.lower() not in DIRECT_HOSTS:
        return True  # bilinmeyen host = doğrudan başvuru varsayımı
    lowered = parsed.path.lower()
    if any(marker in lowered for marker in LISTING_MARKERS):
        return False
    return any(hint in lowered for hint in APPLY_PATH_HINTS) or bool(lowered)


def _tracking_params(source: str, job_id: str = "") -> Dict[str, str]:
    params = {"utm_source": source or "jobmatch", "utm_medium": "automation"}
    if job_id:
        params["utm_campaign"] = f"jobmatch-{job_id[:8]}"
    return params


def apply_tracking(url: str, source: str, job_id: str = "") -> str:
    """URL'ye UTM takip parametrelerini ekler (var olanları korur)."""
    if not url:
        return ""
    parsed = urlparse(url)
    existing = dict(parse_qsl(parsed.query, keep_blank_values=True))
    for key, value in _tracking_params(source, job_id).items():
        existing.setdefault(key, value)
    return urlunparse(parsed._replace(query=urlencode(existing)))


def build_search_fallback(source: str, title: str = "", company: str = "") -> str:
    """Başvuru bağlantısı bulunamadığında kaynağın arama sayfasına yönlendirir."""
    base = SOURCE_SEARCH_FALLBACK.get(source, SOURCE_SEARCH_FALLBACK["kariyer.net"])
    if not title:
        return base
    terms = " ".join(part for part in (title, company) if part).strip()
    parsed = urlparse(base)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query[SOURCE_SEARCH_PARAM.get(source, "q")] = terms
    return urlunparse(parsed._replace(query=urlencode(query)))


def extract_apply_url(description: str = "") -> str:
    """İlan metnindeki doğrudan başvuru adresini bulur."""
    if not description:
        return ""
    import re

    match = re.search(_APPLY_URL_RE, description)
    if match:
        return normalize_url(match.group(0))
    return ""


def extract_recipient_email(description: str = "") -> str:
    """İlan metnindeki başvuru e-posta adresini bulur."""
    if not description:
        return ""
    import re

    match = re.search(_EMAIL_RE, description)
    return match.group(0).lower() if match else ""


def prepare_apply_link(
    url: str,
    *,
    title: str = "",
    company: str = "",
    source: str = "",
    external_id: str = "",
    job_id: str = "",
    description: str = "",
    utm_enabled: bool = False,
) -> ApplyLink:
    """Başvuru derin bağlantısını ve izleme meta verisini üretir."""
    source = (source or "").strip().lower()
    raw = (url or "").strip()
    if not raw:
        raw = extract_apply_url(description)

    canonical = normalize_url(raw)
    direct = is_direct_apply_url(canonical) if canonical else False

    fallback = build_search_fallback(source, title, company)
    if not canonical:
        apply_url = fallback
        instructions = (
            "İlanda doğrudan başvuru bağlantısı bulunamadı. Kaynağın arama sayfasından ilanı bulup başvurunuzu yapın."
        )
    elif direct:
        apply_url = canonical
        instructions = "Bu bağlantı doğrudan başvuru formuna gider."
    else:
        apply_url = fallback
        instructions = (
            "Bulunan bağlantı bir liste sayfası; kaynağın arama bağlantısı kullanılıyor. "
            "İlanı arayıp başvurunuzu tamamlayın."
        )

    if utm_enabled and apply_url:
        apply_url = apply_tracking(apply_url, source or "jobmatch", job_id)

    tracking: Dict[str, str] = {
        "source": source or "unknown",
        "source_display": SOURCE_DISPLAY.get(source, source or "Bilinmiyor"),
        "external_id": external_id,
        "job_id": job_id,
        "is_direct": "true" if direct else "false",
    }
    if utm_enabled:
        tracking.update(_tracking_params(source or "jobmatch", job_id))

    return ApplyLink(
        apply_url=apply_url,
        canonical_url=canonical,
        source=source,
        external_id=external_id,
        is_direct=direct,
        search_fallback_url=fallback,
        tracking=tracking,
        instructions=instructions,
    )


def ilan_baglantisi_hazirla(url: str, baslik: str = "", firma: str = "", source: str = "") -> str:
    """Eski API uyumluluk sarmalayıcısı: başvuru bağlantısı döndürür."""
    link = prepare_apply_link(url, title=baslik, company=firma, source=source)
    return link.apply_url


def link_fingerprint(url: str) -> str:
    """Bağlantının kararlı parmak izi (aynı ilanın tekrar sayılmasını önler)."""
    return sha256_hex(normalize_url(url))[:32]
