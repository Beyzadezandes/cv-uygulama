"""API tabanlı ilan kaynakları.

HTML ayrıştırmanın aksine bu kaynaklar sayfa yapısına bağlı değildir: yayıncının
sunduğu JSON uç noktasını çağırır, yanıtı `RawJob` sözlüklerine çevirir. Site
tasarımı değişince kırılmazlar, bot engeline takılmazlar ve proxy gerektirmezler.

Kaynaklar
---------
* ``remotive``  – uzaktan çalışma ilanları (anahtarsız).
* ``arbeitnow`` – Avrupa/uzaktan ilanları (anahtarsız).
* ``remoteok``  – uzaktan teknoloji ilanları (anahtarsız; kullanım koşulu gereği
  ilan bağlantısı RemoteOK sayfasına gider).
* ``jooble``    – Türkiye dâhil ülke bazlı ilan toplayıcı (ücretsiz API anahtarı
  gerekir: ``JOOBLE_API_KEY``). Türkiye'deki ilanlar için en kullanışlı kaynaktır.

Her kaynak iki şey bilir: isteğin nasıl kurulacağı (`build_request`) ve yanıtın
nasıl ayrıştırılacağı (`parse`). Ağ çağrısı `Scraper.ScraperService` içinde yapılır;
böylece yeniden deneme, loglama ve gecikme mantığı tek yerde kalır.

Yeni kaynak eklemek için `API_SOURCES` sözlüğüne bir `ApiSource` eklemek yeterlidir.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from bs4 import BeautifulSoup

from jobmatch.core.utils import ascii_fold, sha256_hex, tr_lower

#: Bir ilanın normalize edilmiş ham hali (html_sources.RawJob ile aynı biçim).
RawJob = Dict[str, str]

#: Açıklama alanı için üst sınır (analiz motoru için fazlasıyla yeterli).
MAX_DESCRIPTION_CHARS = 6000


# --------------------------------------------------------------------------- #
# Yardımcılar
# --------------------------------------------------------------------------- #
def html_to_text(value: Any) -> str:
    """HTML parçasını düz metne çevirir ve boşlukları sadeleştirir."""
    raw = str(value or "")
    if not raw.strip():
        return ""
    if "<" in raw and ">" in raw:
        raw = BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)
    return " ".join(raw.split())[:MAX_DESCRIPTION_CHARS]


def _text(value: Any) -> str:
    return " ".join(str(value or "").split())


def _employment_type(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""
    return _text(value).replace("_", " ").replace("-", " ").title()


def _tokens(text: str) -> List[str]:
    folded = ascii_fold(tr_lower(text))
    return [token for token in re.split(r"[^a-z0-9+#.]+", folded) if len(token) >= 2]


def matches_query(raw: RawJob, tags: str, query: str) -> bool:
    """Sunucu tarafında arama desteklemeyen kaynaklar için yerel süzgeç.

    Başlık/şirket/etiketlerde sorgu kelimelerinden en az biri geçmeli veya tüm
    kelimeler açıklamada bulunmalıdır. Boş sorgu her ilanı kabul eder.
    """
    tokens = _tokens(query)
    if not tokens:
        return True
    head = set(_tokens(f"{raw.get('title', '')} {raw.get('company', '')} {tags}"))
    if any(token in head for token in tokens):
        return True
    body = ascii_fold(tr_lower(raw.get("description", "")))
    return all(token in body for token in tokens)


def _finalize(source: str, native_id: str, job: Dict[str, str]) -> RawJob:
    """Ortak alanları doldurur: kararlı dış kimlik ve içerik özeti."""
    external_id = f"{source}:{native_id}" if native_id else ""
    if not external_id:
        external_id = f"{source}:{sha256_hex(job.get('apply_url', '') + job.get('title', ''))[:16]}"
    # Özet açıklamayı içermez: aynı ilan sonradan güncellense de aynı kalır, böylece
    # tekilleştirme kararlı çalışır.
    content_hash = sha256_hex(
        f"{source}|{external_id}|{job.get('title', '')}|{job.get('company', '')}"
    )
    return {
        "source": source,
        "external_id": external_id,
        "title": job.get("title", ""),
        "company": job.get("company", ""),
        "location": job.get("location", ""),
        "employment_type": job.get("employment_type", ""),
        "description": job.get("description", ""),
        "apply_url": job.get("apply_url", ""),
        "content_hash": content_hash,
        "expires_at": job.get("expires_at", ""),
    }


# --------------------------------------------------------------------------- #
# Kaynak tanımı
# --------------------------------------------------------------------------- #
@dataclass
class ApiSource:
    """JSON API kaynağı."""

    key: str
    display_name: str
    search_url: str
    site_url: str
    build_request: Callable[[str, str, int, str], Dict[str, Any]]
    parse: Callable[[Any, str, int], List[RawJob]]
    requires_key: bool = False
    #: Aynı isteğin tekrarı arasında beklenecek asgari süre (saniye). Kaynağa saygı ve
    #: engellenmeme içindir; ortam değişkeni `SOURCE_MIN_INTERVAL_MINUTES` ile değiştirilir.
    min_interval_seconds: float = 900
    #: Arama terimi isteğin içinde mi gidiyor? Hayırsa (genel akış) tek yanıt tüm
    #: sorgular için yerelde süzülür ve önbelleğe alınır.
    query_in_request: bool = True
    #: Kullanım koşulları gereği gösterilmesi gereken kaynak notu.
    attribution: str = ""
    enabled_by_default: bool = True
    #: Kaynak "istek sınırı aşıldı" (HTTP 429) dediğinde yeniden denemeden önce beklenen süre.
    #: Günlük kotası olan kaynaklarda (Jooble) uzun tutulur; kota dolunca boşuna istek atılmaz.
    rate_limit_cooldown_seconds: float = 3600
    #: İlan detayı (isteğe bağlı): ham ilandan detay istekleri ve yanıtlardan açıklama metni.
    #: Liste yanıtı başvuru şartlarını içermeyen kaynaklar (Kariyer Kapısı) için kullanılır.
    detail_requests: Optional[Callable[[RawJob], List[Dict[str, Any]]]] = None
    detail_text: Optional[Callable[[List[Any]], str]] = None
    kind: str = field(default="api", init=False)

    def is_configured(self, api_key: str = "") -> bool:
        return (not self.requires_key) or bool(api_key)


# --------------------------------------------------------------------------- #
# Remotive
# --------------------------------------------------------------------------- #
def _remotive_request(query: str, location: str, limit: int, api_key: str) -> Dict[str, Any]:
    params: Dict[str, Any] = {"limit": max(1, min(int(limit), 100))}
    if query:
        params["search"] = query
    return {"method": "GET", "url": "https://remotive.com/api/remote-jobs", "params": params}


def _remotive_parse(payload: Any, query: str, limit: int) -> List[RawJob]:
    items = payload.get("jobs", []) if isinstance(payload, dict) else []
    jobs: List[RawJob] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = _text(item.get("title"))
        if not title:
            continue
        jobs.append(
            _finalize(
                "remotive",
                _text(item.get("id")),
                {
                    "title": title,
                    "company": _text(item.get("company_name")),
                    "location": _text(item.get("candidate_required_location")) or "Uzaktan",
                    "employment_type": _employment_type(item.get("job_type")),
                    "description": html_to_text(item.get("description")),
                    "apply_url": _text(item.get("url")),
                },
            )
        )
    return jobs[: max(limit, 0) or len(jobs)]


# --------------------------------------------------------------------------- #
# Arbeitnow
# --------------------------------------------------------------------------- #
def _arbeitnow_request(query: str, location: str, limit: int, api_key: str) -> Dict[str, Any]:
    return {"method": "GET", "url": "https://www.arbeitnow.com/api/job-board-api", "params": {}}


def _arbeitnow_parse(payload: Any, query: str, limit: int) -> List[RawJob]:
    items = payload.get("data", []) if isinstance(payload, dict) else []
    jobs: List[RawJob] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = _text(item.get("title"))
        if not title:
            continue
        tags = " ".join(str(tag) for tag in (item.get("tags") or []))
        location = _text(item.get("location"))
        if item.get("remote") and "uzaktan" not in location.lower():
            location = f"{location} (Uzaktan)".strip()
        raw = _finalize(
            "arbeitnow",
            _text(item.get("slug")),
            {
                "title": title,
                "company": _text(item.get("company_name")),
                "location": location,
                "employment_type": _employment_type(item.get("job_types")),
                "description": html_to_text(item.get("description")),
                "apply_url": _text(item.get("url")),
            },
        )
        if matches_query(raw, tags, query):
            jobs.append(raw)
    return jobs[: max(limit, 0) or len(jobs)]


# --------------------------------------------------------------------------- #
# RemoteOK
# --------------------------------------------------------------------------- #
def _remoteok_request(query: str, location: str, limit: int, api_key: str) -> Dict[str, Any]:
    return {"method": "GET", "url": "https://remoteok.com/api", "params": {}}


def _remoteok_parse(payload: Any, query: str, limit: int) -> List[RawJob]:
    items = payload if isinstance(payload, list) else []
    jobs: List[RawJob] = []
    for item in items:
        # İlk eleman yasal uyarı nesnesidir ("legal"); ilan değildir.
        if not isinstance(item, dict) or "legal" in item or not item.get("position"):
            continue
        tags = " ".join(str(tag) for tag in (item.get("tags") or []))
        raw = _finalize(
            "remoteok",
            _text(item.get("id") or item.get("slug")),
            {
                "title": _text(item.get("position")),
                "company": _text(item.get("company")),
                "location": _text(item.get("location")) or "Uzaktan",
                "employment_type": "",
                "description": html_to_text(item.get("description")),
                # Kullanım koşulu: kaynağa (RemoteOK ilan sayfasına) bağlantı verilmelidir.
                "apply_url": _text(item.get("url") or item.get("apply_url")),
            },
        )
        if matches_query(raw, tags, query):
            jobs.append(raw)
    return jobs[: max(limit, 0) or len(jobs)]


# --------------------------------------------------------------------------- #
# Jooble (Türkiye dâhil)
# --------------------------------------------------------------------------- #
def _jooble_request(query: str, location: str, limit: int, api_key: str) -> Dict[str, Any]:
    body: Dict[str, Any] = {"keywords": query or "", "page": 1}
    if location:
        body["location"] = location
    return {
        "method": "POST",
        "url": f"https://jooble.org/api/{api_key}",
        "json_body": body,
        # Günlüklerde ve hata mesajlarında API anahtarı görünmemeli.
        "display_url": "https://jooble.org/api/***",
        "secrets": [api_key],
    }


def _jooble_parse(payload: Any, query: str, limit: int) -> List[RawJob]:
    items = payload.get("jobs", []) if isinstance(payload, dict) else []
    jobs: List[RawJob] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = _text(item.get("title"))
        link = _text(item.get("link"))
        if not title or not link:
            continue
        jobs.append(
            _finalize(
                "jooble",
                _text(item.get("id")),
                {
                    "title": title,
                    "company": _text(item.get("company")),
                    "location": _text(item.get("location")),
                    "employment_type": _employment_type(item.get("type")),
                    "description": html_to_text(item.get("snippet")),
                    "apply_url": link,
                },
            )
        )
    return jobs[: max(limit, 0) or len(jobs)]


# --------------------------------------------------------------------------- #
# Kariyer Kapısı (kamu ilanları, T.C. Cumhurbaşkanlığı İK Ofisi)
# --------------------------------------------------------------------------- #
KARIYER_KAPISI_API = "https://api.kariyerkapisi.gov.tr/api/ilan/SearchIlanPublic"
KARIYER_KAPISI_DETAIL = "https://kariyerkapisi.gov.tr/IlanDetay?i="


def _kariyer_kapisi_request(query: str, location: str, limit: int, api_key: str) -> Dict[str, Any]:
    # "/isealim" sayfasının kendisinin kullandığı, girişsiz erişilen arama ucu.
    return {
        "method": "POST",
        "url": KARIYER_KAPISI_API,
        "json_body": {"krM_ID": 0, "searchText": query or "", "il": "0", "ilanTuru": "0"},
        "headers": {"Referer": "https://kariyerkapisi.gov.tr/isealim", "Origin": "https://kariyerkapisi.gov.tr"},
    }


def _kariyer_kapisi_date(value: Any) -> str:
    """"2026-12-06T23:59:00" → "06.12.2026"."""
    text = _text(value)
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return f"{text[8:10]}.{text[5:7]}.{text[0:4]}"
    return text


def _kariyer_kapisi_parse(payload: Any, query: str, limit: int, today: Optional[str] = None) -> List[RawJob]:
    from datetime import date

    items = payload if isinstance(payload, list) else []
    today = today or date.today().isoformat()
    jobs: List[RawJob] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        guid, title = _text(item.get("guid")), _text(item.get("ilanBaslik"))
        if not guid or not title:
            continue
        end = _text(item.get("bitTarih"))
        if end and end[:10] < today:  # süresi dolmuş ilan (sayfa da bunları gizler)
            continue
        if _text(item.get("sonDurumu")) and _text(item.get("sonDurumu")).lower() != "aktif":
            continue
        # İlan tipi 1: başvuru Kariyer Kapısı'nda; 2: duyuru, başvuru kurumun kendi bağlantısında.
        link = _text(item.get("basvuruLinki")) if _text(item.get("ilanTipi")) == "2" else ""
        link = link or KARIYER_KAPISI_DETAIL + guid
        description = " · ".join(
            part
            for part in (
                _text(item.get("birimAdi")),
                _text(item.get("ilanTuru")),
                f"Başvuru: {_kariyer_kapisi_date(item.get('basTarih'))} – {_kariyer_kapisi_date(end)}" if end else "",
            )
            if part
        )
        jobs.append(
            _finalize(
                "kariyer_kapisi",
                guid,
                {
                    "title": title,
                    "company": _text(item.get("kurumAdi")),
                    "location": "",
                    "employment_type": _text(item.get("ilanTuru")) or "Kamu",
                    "description": description,
                    "apply_url": link,
                    "expires_at": end[:10] if end else "",
                },
            )
        )
    return jobs[: max(limit, 0) or len(jobs)]


KARIYER_KAPISI_PREVIEW = "https://api.kariyerkapisi.gov.tr/api/ilan/GetIlanPreviewPublic"
KARIYER_KAPISI_SUB_POSTINGS = "https://api.kariyerkapisi.gov.tr/api/altilan/GetAltIlanInfoByIlanIdPublic"
#: Zenginleştirilmiş açıklamada detay bölümünün başlığı (detayın okunduğunu gösterir).
DETAIL_MARKER = "İlan ayrıntısı (Kariyer Kapısı):"
MAX_DETAIL_CHARS = 12000

_BBCODE_ITEM = re.compile(r"\[\*\]", re.IGNORECASE)
_BBCODE_TAG = re.compile(r"\[/?(?:b|i|u|s|left|right|center|justify|quote|code|list|url|email|img|color|size|font|table|tr|td|th|hr|br)(?:=[^\]]*)?\]", re.IGNORECASE)


def bbcode_to_text(value: Any) -> str:
    """Kariyer Kapısı ilan metni (BBCode + HTML) → satırları korunan düz metin."""
    raw = str(value or "")
    if not raw.strip():
        return ""
    raw = _BBCODE_ITEM.sub("\n• ", raw)
    raw = re.sub(r"\[br\s*/?\]", "\n", raw, flags=re.IGNORECASE)
    raw = _BBCODE_TAG.sub(" ", raw)
    if "<" in raw and ">" in raw:
        raw = re.sub(r"<\s*(?:br|/p|/li|/div|/tr|/h\d)\s*/?>", "\n", raw, flags=re.IGNORECASE)
        raw = BeautifulSoup(raw, "html.parser").get_text(" ")
    lines = [" ".join(line.split()) for line in raw.replace("\r", "\n").split("\n")]
    return "\n".join(line for line in lines if line)


def _kariyer_kapisi_guid(raw: RawJob) -> str:
    external = str(raw.get("external_id") or "")
    return external.split(":", 1)[1] if external.startswith("kariyer_kapisi:") else ""


def _kariyer_kapisi_detail_requests(raw: RawJob) -> List[Dict[str, Any]]:
    """Kariyer Kapısı ilan detay sayfasının (IlanDetay?i=…) kendisinin çağırdığı iki uç."""
    guid = _kariyer_kapisi_guid(raw)
    if not guid:
        return []
    headers = {"Referer": f"{KARIYER_KAPISI_DETAIL}{guid}", "Origin": "https://kariyerkapisi.gov.tr"}
    body = {"ilanGuid": guid}
    return [
        {"method": "POST", "url": KARIYER_KAPISI_PREVIEW, "json_body": body, "headers": headers},
        {"method": "POST", "url": KARIYER_KAPISI_SUB_POSTINGS, "json_body": body, "headers": headers},
    ]


def _kariyer_kapisi_detail_text(payloads: List[Any]) -> str:
    """İlan metni + alt ilanlar (kadro, kontenjan, değerleme aşamaları) → tek açıklama metni."""
    preview = payloads[0] if payloads and isinstance(payloads[0], dict) else {}
    subs = payloads[1] if len(payloads) > 1 and isinstance(payloads[1], list) else []
    parts: List[str] = []
    main_text = bbcode_to_text(preview.get("ilanMetni"))
    if main_text:
        parts.append(main_text)
    for item in subs:
        if not isinstance(item, dict):
            continue
        head = _text(item.get("ilanBaslik"))
        unvan = _text(item.get("unvan"))
        title = " — ".join(part for part in (head, f"Unvan: {unvan}" if unvan else "") if part)
        if title:
            parts.append(f"Kadro: {title}")
        body = bbcode_to_text(item.get("ilanMetni"))
        if body:
            parts.append(body)
        quotas = [
            f"{_text(q.get('il'))} ({_text(q.get('kontenjan'))})"
            for q in item.get("kontenjanList") or []
            if isinstance(q, dict) and _text(q.get("il"))
        ]
        if quotas:
            parts.append("Kontenjan: " + ", ".join(quotas))
        stages = [
            f"{_text(stage.get('asamaAdi'))} (%{_text(stage.get('agirlik'))})"
            for stage in item.get("degerlemeAsamaList") or []
            if isinstance(stage, dict) and _text(stage.get("asamaAdi"))
        ]
        if stages:
            parts.append("Değerleme puanı: " + " + ".join(stages))
    if not parts:
        return ""
    return (DETAIL_MARKER + "\n" + "\n".join(parts))[:MAX_DETAIL_CHARS]


API_SOURCES: Dict[str, ApiSource] = {
    "kariyer_kapisi": ApiSource(
        key="kariyer_kapisi",
        display_name="Kariyer Kapısı (kamu)",
        search_url=KARIYER_KAPISI_API,
        site_url="https://kariyerkapisi.gov.tr/isealim",
        build_request=_kariyer_kapisi_request,
        parse=_kariyer_kapisi_parse,
        # Kamu ilanları günde birkaç kez değişir; sorgu başına 1 saatte bir yeter.
        min_interval_seconds=3600,
        attribution="Kamu ilanları Kariyer Kapısı (T.C. Cumhurbaşkanlığı İK Ofisi) kaynaklıdır.",
        detail_requests=_kariyer_kapisi_detail_requests,
        detail_text=_kariyer_kapisi_detail_text,
    ),
    "jooble": ApiSource(
        key="jooble",
        display_name="Jooble (Türkiye dâhil)",
        search_url="https://jooble.org/api/",
        site_url="https://tr.jooble.org",
        build_request=_jooble_request,
        parse=_jooble_parse,
        requires_key=True,
        # Ücretsiz anahtarın günlük istek kotası var: otomatik toplama birkaç arama terimiyle
        # sık çalıştığından sorgu başına saatte en fazla bir istek atılır.
        min_interval_seconds=3600,
        # Kota dolduğunda (HTTP 429) 3 saat beklenir.
        rate_limit_cooldown_seconds=3 * 3600,
        attribution="İlanlar Jooble üzerinden listelenir.",
    ),
    "remotive": ApiSource(
        key="remotive",
        display_name="Remotive (uzaktan)",
        search_url="https://remotive.com/api/remote-jobs",
        site_url="https://remotive.com",
        build_request=_remotive_request,
        parse=_remotive_parse,
        # Remotive istek sıklığının düşük tutulmasını ister (belgelerde günde birkaç istek
        # önerildiğini hatırlıyorum, doğrulayamadım): güvenli tarafta kalmak için 6 saat.
        min_interval_seconds=6 * 3600,
        attribution="İlanlar Remotive kaynaklıdır.",
    ),
    "arbeitnow": ApiSource(
        key="arbeitnow",
        display_name="Arbeitnow (Avrupa/uzaktan)",
        search_url="https://www.arbeitnow.com/api/job-board-api",
        site_url="https://www.arbeitnow.com",
        build_request=_arbeitnow_request,
        parse=_arbeitnow_parse,
        min_interval_seconds=900,
        query_in_request=False,
        attribution="İlanlar Arbeitnow kaynaklıdır.",
    ),
    "remoteok": ApiSource(
        key="remoteok",
        display_name="RemoteOK (uzaktan)",
        search_url="https://remoteok.com/api",
        site_url="https://remoteok.com",
        build_request=_remoteok_request,
        parse=_remoteok_parse,
        min_interval_seconds=1800,
        query_in_request=False,
        attribution="İlanlar RemoteOK kaynaklıdır; başvuru bağlantısı RemoteOK sayfasına gider.",
    ),
}


def get_api_source(key: str) -> Optional[ApiSource]:
    return API_SOURCES.get((key or "").strip().lower())


def list_api_sources() -> List[ApiSource]:
    return list(API_SOURCES.values())
