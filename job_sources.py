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

from utils import sha256_hex, snippet_around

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

    def build_url(self, query: str = "", location: str = "") -> str:
        """Arama terimini kaynağın beklediği parametre biçimine çevirir."""
        if not query:
            return self.search_url
        separator = "&" if "?" in self.search_url else "?"
        params = {self.param_name: query}
        if location:
            params["location"] = location
        return f"{self.search_url}{separator}{urlencode(params)}"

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

        for node in self._candidate_nodes(soup):
            link = self._first_link(node, self.link_selectors, base_url)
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
                    "employment_type": "",
                    "description": description,
                    "apply_url": link,
                    "content_hash": sha256_hex(
                        f"{self.key}|{link}|{title}|{company}|{description[:200]}"
                    ),
                }
            )
        return jobs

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


SOURCES: Dict[str, SourceAdapter] = {
    "kariyer.net": SourceAdapter(
        key="kariyer.net",
        display_name="Kariyer.net",
        search_url="https://www.kariyer.net/is-ilanlari",
        list_item_selectors=["li.ilan-item", "div.ilan-liste li", "div[data-id^='ilan']"],
        link_selectors=["a.ilan-detay-link", "a[href*='/is-ilanlari/']", "a[href*='/is-ilan/']"],
        title_selectors=["h4.ilan-title", ".ilan-title", "h3", "h4"],
        company_selectors=[".ilan-firma", ".firma-adi", "[class*='company']"],
        location_selectors=[".ilan-yer", ".il-yeri", "[class*='location']"],
        description_selectors=[".ilan-aciklama", ".ilan-ozet", "[class*='aciklama']"],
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
        search_url="https://esube.iskur.gov.tr/iskatilim/isara",
        list_item_selectors=["div.ilan-liste-item", "div[data-ilan-id]", "li.ilan-item"],
        link_selectors=["a[href*='is-ilan-detay']", "a.ilan-detay", "a[href*='/isara/']"],
        title_selectors=[".ilan-baslik", "h5", "h4"],
        company_selectors=[".firma-adi", ".ilan-firma"],
        location_selectors=[".il-yeri", ".location"],
        description_selectors=[".ilan-aciklama", ".aciklama"],
    ),
    "kariyer_kapisi": SourceAdapter(
        key="kariyer_kapisi",
        display_name="Kariyer Kapısı",
        search_url="https://kariyerkapisi.gov.tr/is-ilanlari",
        list_item_selectors=["div.ilan-card", "article.ilan", "div.card"],
        link_selectors=["a[href*='/is-ilanlari/']", "a.ilan-baslik"],
        title_selectors=[".ilan-baslik", "h3", "h4"],
        company_selectors=[".kurum-adi", ".firma-adi"],
        location_selectors=[".il-yeri", ".sehir"],
        description_selectors=[".ilan-aciklama", ".ozet"],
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
    ),
}


def get_adapter(source: str) -> Optional[SourceAdapter]:
    return SOURCES.get(source.strip().lower())


def list_sources() -> List[SourceAdapter]:
    return list(SOURCES.values())


def parse_html(source: str, html: str, base_url: str = "") -> List[RawJob]:
    """Kaynağa göre HTML ayrıştırır; JSON-LD varsa onu tercih eder."""
    adapter = get_adapter(source)
    if adapter is None:
        return []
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
