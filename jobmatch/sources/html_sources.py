"""İlan kaynak adaptörleri.

Her adaptör aynı arayüzü uygular: bir arama sayfası HTML'ini alır, ham ilan
listesi döndürür. Ayrıntı sayfası çekimi isteğe bağlıdır; kaynak site HTML'i
el vermiyorsa başvuru bağlantısı liste sayfasından alınır.

Yeni kaynak eklemek için `SOURCES` sözlüğüne bir giriş eklemek yeterlidir.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional
from urllib.parse import urljoin, urlparse, parse_qs, urlencode

from bs4 import BeautifulSoup

from jobmatch.core.utils import sha256_hex, snippet_around

#: Bir ilanın normalize edilmiş ham hali.
RawJob = Dict[str, str]


@dataclass
class SourceAdapter:
    """Kaynak adaptörü tanımı."""

    key: str
    display_name: str
    search_url: str
    enabled_by_default: bool = True
    requires_playwright: bool = False
    list_item_selectors: List[str] = field(default_factory=list)
    link_selectors: List[str] = field(default_factory=list)
    title_selectors: List[str] = field(default_factory=list)
    company_selectors: List[str] = field(default_factory=list)
    location_selectors: List[str] = field(default_factory=list)
    description_selectors: List[str] = field(default_factory=list)
    param_name: str = "q"
    #: Konum parametresi; boşsa konum adrese eklenmez (sitenin desteklemediği durumlar).
    location_param: str = "location"
    #: Bu seçicilerden birini içeren kartlar atlanır (ör. aramayla ilgisiz "Sponsorlu İlan").
    skip_selectors: List[str] = field(default_factory=list)
    #: Çalışma modeli / tam-yarı zamanlı bilgisi.
    employment_selectors: List[str] = field(default_factory=list)
    #: Liste seçicileri hiçbir şey bulamazsa kullanılan genel yedek: ilan
    #: bağlantılarında geçen yol parçaları (ör. "/is-ilani/").
    fallback_link_patterns: List[str] = field(default_factory=list)
    #: Liste kartı yeterli bilgi veriyorsa ilan detay sayfaları çekilmez (siteye yük/engellenme).
    detail_fetch: bool = True
    #: Aynı arama için asgari aralık (sn). Dolmadan siteye çıkılmaz; kayıtlı ilanlar kullanılır.
    min_interval_seconds: int = 30 * 60
    #: ASP.NET WebForms araması: sayfa GET ile alınır, form alanları (ViewState) korunarak
    #: `postback_query_field` = sorgu ve `__EVENTTARGET` = `postback_target` ile POST edilir.
    postback_target: str = ""
    postback_query_field: str = ""
    #: Özel ayrıştırıcı (seçici tabanlı `parse` yerine).
    parser: Optional[Callable[[str, str], List[RawJob]]] = None
    kind: str = "html"
    requires_key: bool = False
    site_url: str = ""
    attribution: str = ""

    def is_configured(self, api_key: str = "") -> bool:
        return True

    @property
    def uses_postback(self) -> bool:
        return bool(self.postback_target and self.postback_query_field)

    def postback_form(self, html: str, query: str) -> Dict[str, str]:
        """Arama sayfasındaki formun mevcut alanlarını (ViewState dâhil) sorguyla doldurur."""
        soup = BeautifulSoup(html or "", "html.parser")
        form = soup.find("form") or soup
        data: Dict[str, str] = {}
        for field_node in form.find_all("input"):
            name = field_node.get("name")
            kind = (field_node.get("type") or "text").lower()
            if not name or kind in {"submit", "button", "image", "file", "reset"}:
                continue
            if kind in {"checkbox", "radio"} and not field_node.has_attr("checked"):
                continue
            data[name] = field_node.get("value") or ""
        for select in form.find_all("select"):
            name = select.get("name")
            if not name:
                continue
            chosen = select.find("option", selected=True) or select.find("option")
            data[name] = (chosen.get("value") if chosen else "") or ""
        data[self.postback_query_field] = query
        data["__EVENTTARGET"] = self.postback_target
        data["__EVENTARGUMENT"] = ""
        return data

    def build_url(self, query: str = "", location: str = "", base_url: str = "") -> str:
        """Arama terimini kaynağın beklediği parametre biçimine çevirir.

        `base_url` verilirse (ör. `.env` içindeki `*_SEARCH_URL`) varsayılan adres yerine
        o kullanılır.
        """
        root = base_url or self.search_url
        if not query or self.uses_postback or not self.param_name:
            return root
        separator = "&" if "?" in root else "?"
        params = {self.param_name: query}
        if location and self.location_param:
            params[self.location_param] = location
        return f"{root}{separator}{urlencode(params)}"

    # ------------------------------------------------------------------ #
    def _first_text(self, node, selectors: List[str]) -> str:
        for selector in selectors:
            if not selector:
                continue
            try:
                found = node.select_one(selector)
            except Exception:
                continue
            if found is not None:
                text = " ".join(found.get_text(" ", strip=True).split())
                if text:
                    return text
        return ""

    def _first_link(self, node, selectors: List[str], base_url: str) -> str:
        for selector in selectors:
            if not selector:
                continue
            try:
                found = node.select_one(selector)
            except Exception:
                continue
            if found is None:
                continue
            href = found.get("href") or ""
            if href:
                return urljoin(base_url, href.strip())
        return ""

    # ------------------------------------------------------------------ #
    def parse(self, html: str, base_url: str = "") -> List[RawJob]:
        """Arama sayfası HTML'inden ham ilan listesi çıkarır."""
        soup = BeautifulSoup(html or "", "html.parser")
        jobs: List[RawJob] = []
        seen: set[str] = set()

        nodes = self._candidate_nodes(soup)
        if not nodes:
            return self._fallback_parse(soup, base_url)

        for node in nodes:
            if any(self._safe_select(node, selector) for selector in self.skip_selectors):
                continue
            link = self._first_link(node, self.link_selectors, base_url)
            if not link and node.name == "a" and node.get("href"):
                link = urljoin(base_url, str(node.get("href")).strip())  # kartın kendisi bağlantı
            title = self._first_text(node, self.title_selectors)
            if not link and not title:
                continue
            key = link or f"{title}|{self._first_text(node, self.company_selectors)}"
            if key in seen:
                continue
            seen.add(key)

            company = self._first_text(node, self.company_selectors)
            location = self._first_text(node, self.location_selectors)
            description = self._first_text(node, self.description_selectors)
            jobs.append(
                {
                    "source": self.key,
                    "external_id": self.external_id_from(link, title, company),
                    "title": title or self._title_from_link(link),
                    "company": company,
                    "location": location,
                    "employment_type": self._first_text(node, self.employment_selectors),
                    "description": description,
                    "apply_url": link,
                    "content_hash": sha256_hex(
                        f"{self.key}|{link}|{title}|{company}|{description[:200]}"
                    ),
                }
            )
        return jobs

    def _fallback_parse(self, soup: BeautifulSoup, base_url: str) -> List[RawJob]:
        """Liste seçicileri tutmadığında bağlantı kalıbına göre ilan başlıkları çıkarır.

        Site tasarımı değiştiğinde bile ilan bağlantılarını yakalar; şirket/konum
        bilgisi bulunamayabilir (boş bırakılır, uydurulmaz).
        """
        patterns = [p.lower() for p in self.fallback_link_patterns]
        if not patterns:
            return []
        jobs: List[RawJob] = []
        seen: set[str] = set()
        for anchor in soup.find_all("a", href=True):
            href = str(anchor.get("href") or "").strip()
            if not href or href.startswith(("#", "javascript:", "mailto:")):
                continue
            absolute = urljoin(base_url, href)
            path = urlparse(absolute).path.lower()
            if not any(pattern in path for pattern in patterns):
                continue
            # Yalnızca arama/kategori sayfası değil, tekil ilan sayfası olmalı.
            if path.rstrip("/").split("/")[-1] in {p.strip("/").split("/")[-1] for p in patterns}:
                continue
            title = " ".join(anchor.get_text(" ", strip=True).split())
            if len(title) < 4 or absolute in seen:
                continue
            seen.add(absolute)
            jobs.append(
                {
                    "source": self.key,
                    "external_id": self.external_id_from(absolute, title, ""),
                    "title": title[:160],
                    "company": "",
                    "location": "",
                    "employment_type": "",
                    "description": "",
                    "apply_url": absolute,
                    "content_hash": sha256_hex(f"{self.key}|{absolute}|{title}"),
                }
            )
        return jobs

    @staticmethod
    def _safe_select(node, selector: str):
        try:
            return node.select_one(selector)
        except Exception:
            return None

    def _candidate_nodes(self, soup: BeautifulSoup) -> List:
        for selector in self.list_item_selectors:
            try:
                nodes = soup.select(selector)
            except Exception:
                continue
            if nodes:
                return nodes
        return []

    @staticmethod
    def external_id_from(link: str, title: str, company: str) -> str:
        """Bağlantıdan kararlı bir dış kimlik üretir."""
        if link:
            parsed = urlparse(link)
            query = parse_qs(parsed.query)
            for key in ("id", "ilanId", "jobId", "jobid", "slug"):
                if key in query and query[key]:
                    return f"{parsed.netloc}:{query[key][0]}"
            path = parsed.path.strip("/")
            if path:
                return f"{parsed.netloc}:{path}"
            return parsed.netloc
        return sha256_hex(f"{title}|{company}")[:24]

    @staticmethod
    def _title_from_link(link: str) -> str:
        if not link:
            return ""
        slug = urlparse(link).path.rstrip("/").split("/")[-1]
        slug = re.sub(r"[-_]+", " ", slug).strip()
        return slug[:120]


def _jsonld_jobs(soup: BeautifulSoup, source: str, base_url: str) -> List[RawJob]:
    """schema.org JobPosting JSON-LD bloklarını okur (varsa en güvenilir veri)."""
    jobs: List[RawJob] = []
    for script in soup.select('script[type="application/ld+json"]'):
        raw = script.string or script.get_text() or ""
        if not raw.strip():
            continue
        try:
            payload = json.loads(raw)
        except (ValueError, TypeError):
            continue
        candidates: List[dict] = []
        if isinstance(payload, list):
            candidates = [item for item in payload if isinstance(item, dict)]
        elif isinstance(payload, dict):
            graph = payload.get("@graph")
            if isinstance(graph, list):
                candidates = [item for item in graph if isinstance(item, dict)]
            else:
                candidates = [payload]
        for item in candidates:
            if item.get("@type") not in ("JobPosting", "jobPosting"):
                continue
            title = str(item.get("title") or "")
            company = ""
            hiring = item.get("hiringOrganization") or {}
            if isinstance(hiring, dict):
                company = str(hiring.get("name") or "")
            location = ""
            loc = item.get("jobLocation") or {}
            if isinstance(loc, dict):
                address = loc.get("address") or {}
                if isinstance(address, dict):
                    location = str(address.get("addressLocality") or address.get("addressCountry") or "")
            description = re.sub(r"<[^>]+>", " ", str(item.get("description") or ""))
            description = " ".join(description.split())
            url = str(item.get("url") or item.get("sameAs") or "")
            if url:
                url = urljoin(base_url, url)
            employment_type = ""
            raw_type = item.get("employmentType")
            if isinstance(raw_type, list) and raw_type:
                employment_type = str(raw_type[0])
            elif raw_type:
                employment_type = str(raw_type)
            jobs.append(
                {
                    "source": source,
                    "external_id": SourceAdapter.external_id_from(url, title, company),
                    "title": title,
                    "company": company,
                    "location": location,
                    "employment_type": employment_type.replace("_", " ").title(),
                    "description": description,
                    "apply_url": url,
                    "content_hash": sha256_hex(f"{source}|{url}|{title}|{company}"),
                }
            )
    return jobs


_ISKUR_DETAIL_URL = "https://esube.iskur.gov.tr/Istihdam/AcikIsIlanDetay.aspx"


def _parse_iskur(html: str, base_url: str = "") -> List[RawJob]:
    """İŞKUR "Açık İş İlanları" sonuç tablosu.

    Her satırda `PopupJobDetails('<ilan no>','<işyeri türü>',…)` bağlantısı, çalışma
    şekli ve çalışma yeri bulunur. İşyeri adı yalnızca üye girişiyle görünür; boş
    bırakılır (uydurulmaz).
    """
    soup = BeautifulSoup(html or "", "html.parser")
    jobs: List[RawJob] = []
    seen: set[str] = set()
    for anchor in soup.select("a[id*='ctlGridAcikIslerListeDetail'][onclick*='PopupJobDetails']"):
        match = re.search(r"PopupJobDetails\('(?P<id>\d+)'\s*,\s*'(?P<kind>[^']*)'", anchor.get("onclick") or "")
        if not match or match.group("id") in seen:
            continue
        ilan_no, kind = match.group("id"), match.group("kind")
        seen.add(ilan_no)
        row = anchor.find_parent("tr")
        title = " ".join(anchor.get_text(" ", strip=True).split())

        def cell(suffix: str) -> str:
            node = row.select_one(f"span[id$='{suffix}']") if row else None
            return " ".join(node.get_text(" ", strip=True).split()) if node else ""

        location = cell("ctlCalismaYeriDL")
        place = re.search(r"Çalışma Yeri:\s*([^)]+)\)", location)
        if place:
            location = place.group(1).strip()
        employment = " / ".join(p for p in (cell("ctlCalismaPeriyotDL"), cell("ctlCalismaSekliDL")) if p)
        deadline = cell("ctlSonBasvuruTarihi")
        description = " · ".join(
            p for p in (
                f"İşyeri türü: {kind}" if kind else "",
                f"Son başvuru: {deadline}" if deadline else "",
                f"İŞKUR ilan no: {ilan_no}",
            ) if p
        )
        link = f"{_ISKUR_DETAIL_URL}?{urlencode({'uiID': ilan_no, 'isyeriTuru': kind})}"
        jobs.append(
            {
                "source": "iskur",
                "external_id": f"iskur:{ilan_no}",
                "title": title,
                "company": "",
                "location": location,
                "employment_type": employment,
                "description": description,
                "apply_url": link,
                "content_hash": sha256_hex(f"iskur|{ilan_no}|{title}|{location}|{deadline}"),
            }
        )
    return jobs


SOURCES: Dict[str, SourceAdapter] = {
    "kariyer.net": SourceAdapter(
        key="kariyer.net",
        display_name="Kariyer.net",
        search_url="https://www.kariyer.net/is-ilanlari",
        # Site arama kutusu "?kw=" kullanır; "?q=" yok sayılıp genel liste döner.
        param_name="kw",
        location_param="",
        list_item_selectors=["a[data-test='ad-card-item']", "a.k-ad-card", "li.ilan-item"],
        link_selectors=["a[href*='/is-ilani/']"],
        title_selectors=["[data-test='ad-card-title']", ".k-ad-card-title", ".ilan-title"],
        company_selectors=["[data-test='subtitle']", ".subtitle", ".ilan-firma"],
        location_selectors=["[data-test='location']", ".location", ".il-yeri"],
        employment_selectors=["[data-test='work-model']", ".work-model"],
        description_selectors=[],
        skip_selectors=["[data-test='ad-card-sponsored-item-title']", ".sponsored-title"],
        # Detay sayfası toplu çekimi bot korumasını (403 "Access denied") tetikliyor.
        detail_fetch=False,
        min_interval_seconds=60 * 60,
        fallback_link_patterns=["/is-ilani/"],
    ),
    "linkedin": SourceAdapter(
        key="linkedin",
        display_name="LinkedIn",
        search_url="https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search",
        enabled_by_default=False,
        list_item_selectors=["li", "div.base-card"],
        link_selectors=["a.base-card__full-link", "a[href*='/jobs/view/']"],
        title_selectors=["h3.base-search-card__title", "h3", ".sr-only"],
        company_selectors=[".base-search-card__subtitle", "h4.base-search-card__subtitle"],
        location_selectors=[".job-search-card__location", ".base-search-card__metadata"],
        description_selectors=[".base-search-card__metadata"],
    ),
    "iskur": SourceAdapter(
        key="iskur",
        display_name="İŞKUR",
        # Eski "/iskatilim/isara" adresi 404 veriyor; arama ASP.NET formu ile yapılır.
        search_url="https://esube.iskur.gov.tr/Istihdam/AcikIsIlanAra.aspx",
        postback_target="ctl04$ctlAcikIsPageCommand$CommandItem_Search",
        postback_query_field="ctl04$ctlArananMetin2",
        parser=_parse_iskur,
        detail_fetch=False,
        location_param="",
    ),
    "isin_olsun": SourceAdapter(
        key="isin_olsun",
        display_name="İşin Olsun",
        search_url="https://isinolsun.com/is-ilanlari",
        list_item_selectors=["div.ilan-listesi > div", "div.ilan-kutu", "article"],
        link_selectors=["a[href*='/is-ilanlari/']", "a.ilan-link"],
        title_selectors=[".ilan-title", "h2", "h3"],
        company_selectors=[".firma-adi", ".company-name"],
        location_selectors=[".il-yeri", ".konum"],
        description_selectors=[".ilan-aciklama", ".ozet"],
        fallback_link_patterns=["/is-ilanlari/"],
    ),
}


def get_adapter(source: str) -> Optional[SourceAdapter]:
    """HTML kaynağı adaptörü (API kaynakları için `api_sources.get_api_source`)."""
    return SOURCES.get(source.strip().lower())


def list_sources() -> list:
    """Tüm kaynaklar: önce API tabanlılar, sonra HTML ayrıştıranlar."""
    from jobmatch.sources.api_sources import list_api_sources

    return [*list_api_sources(), *SOURCES.values()]


def known_source_keys() -> List[str]:
    return [source.key for source in list_sources()]


def parse_html(source: str, html: str, base_url: str = "") -> List[RawJob]:
    """Kaynağa göre HTML ayrıştırır; JSON-LD varsa onu tercih eder."""
    adapter = get_adapter(source)
    if adapter is None:
        return []
    if adapter.parser is not None:
        return adapter.parser(html, base_url or adapter.search_url)
    soup = BeautifulSoup(html or "", "html.parser")
    structured = _jsonld_jobs(soup, adapter.key, base_url or adapter.search_url)
    if structured:
        return structured
    return adapter.parse(html, base_url or adapter.search_url)


def excerpt(text: str, keyword: str, width: int = 80) -> str:
    """Anahtar kelimenin çevresinden kısa alıntı üretir."""
    if not text:
        return ""
    index = text.lower().find(keyword.lower())
    if index == -1:
        return " ".join(text.split())[:width]
    return snippet_around(text, index, index + len(keyword), width=width)
