"""Kariyer.net, İŞKUR ve Kariyer Kapısı adaptörleri — sentetik HTML ile."""
from __future__ import annotations

from urllib.parse import parse_qs

import httpx

from jobmatch.sources.html_sources import get_adapter, parse_html
from jobmatch.core.storage import Storage
from tests.test_scraper import _service

KARIYERNET_HTML = """
<div>
 <a href="/is-ilani/sponsor-firma-depo-gorevlisi-1" data-test="ad-card-item" class="k-ad-card">
  <p data-test="ad-card-sponsored-item-title" class="sponsored-title">Sponsorlu İlan</p>
  <span data-test="ad-card-title">Depo Görevlisi</span>
 </a>
 <a href="/is-ilani/ornek-yazilim-a-s-python-gelistirici-4600001" data-test="ad-card-item" class="k-ad-card">
  <span data-test="ad-card-title" class="k-ad-card-title">Python Geliştirici</span>
  <div class="subtitle"><span data-test="subtitle">ÖRNEK YAZILIM A.Ş.</span></div>
  <span data-test="location" class="location">İzmir</span>
  <span data-test="work-model" class="work-model">Hibrit</span>
 </a>
</div>
"""

ISKUR_FORM = """
<form method="post" action="./AcikIsIlanAra.aspx">
 <input type="hidden" name="__VIEWSTATE" value="VS123" />
 <input type="hidden" name="__EVENTVALIDATION" value="EV456" />
 <input type="hidden" name="__EVENTTARGET" value="" />
 <input type="text" name="ctl04$ctlArananMetin2" value="" />
 <input type="checkbox" name="ctl04$chkKamu" />
 <select name="ctl04$ddlIl"><option selected="selected" value="">--Tüm İller--</option><option value="35">İZMİR</option></select>
 <input type="submit" name="ctl04$btnGizli" value="x" />
</form>
"""

ISKUR_RESULTS = """
<table>
 <tr><td>
  <a onclick="PopupJobDetails('00009925089','Özel','0');return false;"
     id="ctl04_ctlGridAcikIslerListeDetail_ctl02_flag_00009925089" href="javascript:void(0)"> Yazılım Uzmanı</a>
  <span id="ctl04_ctlGridAcikIslerListeDetail_ctl02_ctlCalismaPeriyotDL">Daimi</span> /
  <span id="ctl04_ctlGridAcikIslerListeDetail_ctl02_ctlCalismaSekliDL">Tam Zamanlı</span>
 </td>
 <td><span id="ctl04_ctlGridAcikIslerListeDetail_ctl02_ctlCalismaYeriDL">Ülke Geneli Başvuru (Çalışma Yeri: İZMİR / BORNOVA)</span></td>
 <td><span id="ctl04_ctlGridAcikIslerListeDetail_ctl02_ctlSonBasvuruTarihi">1.01.2027</span></td></tr>
</table>
"""

def test_kariyernet_uses_kw_param_and_new_card_markup():
    adapter = get_adapter("kariyer.net")
    assert adapter.build_url(query="python", location="İzmir") == "https://www.kariyer.net/is-ilanlari?kw=python"
    jobs = parse_html("kariyer.net", KARIYERNET_HTML, "https://www.kariyer.net/is-ilanlari?kw=python")
    assert len(jobs) == 1  # "Sponsorlu İlan" atlanır
    job = jobs[0]
    assert (job["title"], job["company"], job["location"], job["employment_type"]) == (
        "Python Geliştirici", "ÖRNEK YAZILIM A.Ş.", "İzmir", "Hibrit"
    )
    assert job["apply_url"] == "https://www.kariyer.net/is-ilani/ornek-yazilim-a-s-python-gelistirici-4600001"
    assert adapter.detail_fetch is False


def test_iskur_postback_form_and_result_parsing():
    adapter = get_adapter("iskur")
    assert adapter.uses_postback
    form = adapter.postback_form(ISKUR_FORM, "yazılım")
    assert form["__VIEWSTATE"] == "VS123" and form["__EVENTVALIDATION"] == "EV456"
    assert form["ctl04$ctlArananMetin2"] == "yazılım"
    assert form["__EVENTTARGET"] == "ctl04$ctlAcikIsPageCommand$CommandItem_Search"
    assert "ctl04$chkKamu" not in form and "ctl04$btnGizli" not in form
    assert form["ctl04$ddlIl"] == ""

    jobs = parse_html("iskur", ISKUR_RESULTS)
    assert len(jobs) == 1
    job = jobs[0]
    assert job["title"] == "Yazılım Uzmanı"
    assert job["location"] == "İZMİR / BORNOVA"
    assert job["employment_type"] == "Daimi / Tam Zamanlı"
    assert job["company"] == ""  # işyeri adı yalnızca girişle görünür; uydurulmaz
    assert "uiID=00009925089" in job["apply_url"] and "AcikIsIlanDetay.aspx" in job["apply_url"]
    assert "Son başvuru: 1.01.2027" in job["description"]


def test_iskur_scrape_posts_search_with_viewstate_and_cookie(tmp_path, monkeypatch):
    storage = Storage(tmp_path / "iskur.db")
    posts: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if request.method == "POST":
            posts.append(request)
            return httpx.Response(200, html=ISKUR_RESULTS)
        return httpx.Response(200, html=ISKUR_FORM, headers={"set-cookie": "ASP.NET_SessionId=abc; path=/"})

    service = _service(storage, monkeypatch, handler, sources="iskur",
                       ISKUR_SEARCH_URL="https://esube.iskur.gov.tr/Istihdam/AcikIsIlanAra.aspx")
    jobs, run = service.scrape(sources=["iskur"], query="yazılım", limit=5)
    assert [job.title for job in jobs] == ["Yazılım Uzmanı"]
    assert len(posts) == 1
    body = parse_qs(posts[0].content.decode())
    assert body["ctl04$ctlArananMetin2"] == ["yazılım"]
    assert body["__VIEWSTATE"] == ["VS123"]
    assert "ASP.NET_SessionId=abc" in posts[0].headers.get("cookie", "")
    storage.close()


def test_blocked_html_source_waits_instead_of_retrying(tmp_path, monkeypatch):
    storage = Storage(tmp_path / "block.db")
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.path.endswith("robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        return httpx.Response(403, text="Access to this page has been denied")

    service = _service(storage, monkeypatch, handler, sources="kariyer.net", SCRAPER_SOURCE_INTERVALS="true")
    _, run = service.scrape(sources=["kariyer.net"], query="python", limit=5)
    assert any("engelledi" in error for error in run.errors)
    page_calls = [c for c in calls if "robots" not in c]
    assert len(page_calls) == 1  # 403'te ısrarla yeniden denenmez

    calls.clear()
    _, run2 = service.scrape(sources=["kariyer.net"], query="java", limit=5)
    assert calls == []  # bekleme süresi dolmadan siteye çıkılmaz
    assert not run2.errors
    storage.close()


def test_unreachable_html_source_pauses_after_timeout(tmp_path, monkeypatch):
    storage = Storage(tmp_path / "down.db")
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.path.endswith("robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        raise httpx.ConnectTimeout("timeout", request=request)

    service = _service(storage, monkeypatch, handler, sources="kariyer.net", SCRAPER_SOURCE_INTERVALS="true")
    _, run = service.scrape(sources=["kariyer.net"], query="python", limit=5)
    assert any("zaman aşımı" in error and "yeniden denenecek" in error for error in run.errors)

    calls.clear()
    _, run2 = service.scrape(sources=["kariyer.net"], query="java", limit=5)
    assert calls == []  # site yanıt vermediyse bir saat boyunca tekrar beklenmez
    assert not run2.errors
    storage.close()


KARIYER_KAPISI_PAYLOAD = [
    {"guid": "aaaa-1", "kurumAdi": "ÖRNEK BAKANLIĞI", "birimAdi": "PERSONEL DAİRESİ",
     "ilanBaslik": "SÖZLEŞMELİ BİLİŞİM PERSONELİ ALIMI", "ilanTipi": "1",
     "ilanTuru": "Sözleşmeli Personel İlanları", "sonDurumu": "Aktif",
     "basTarih": "2026-11-30T08:00:00", "bitTarih": "2026-12-06T23:59:00", "basvuruLinki": ""},
    {"guid": "bbbb-2", "kurumAdi": "ÖRNEK BELEDİYESİ", "birimAdi": "",
     "ilanBaslik": "MÜHENDİS ALIM DUYURUSU", "ilanTipi": "2", "ilanTuru": "Duyuru",
     "sonDurumu": "Aktif", "basTarih": "2026-12-01T08:00:00", "bitTarih": "2026-12-20T23:59:00",
     "basvuruLinki": "https://ornek.bel.tr/ilan"},
    {"guid": "cccc-3", "kurumAdi": "ESKİ KURUM", "ilanBaslik": "SÜRESİ DOLMUŞ İLAN", "ilanTipi": "1",
     "sonDurumu": "Aktif", "bitTarih": "2026-11-01T23:59:00"},
]


def test_kariyer_kapisi_api_request_and_parse():
    from jobmatch.sources.api_sources import _kariyer_kapisi_parse, get_api_source

    source = get_api_source("kariyer_kapisi")
    assert get_adapter("kariyer_kapisi") is None  # artık HTML değil, JSON kaynak
    request = source.build_request("bilişim", "", 10, "")
    assert request["method"] == "POST"
    assert request["url"] == "https://api.kariyerkapisi.gov.tr/api/ilan/SearchIlanPublic"
    assert request["json_body"]["searchText"] == "bilişim"

    jobs = _kariyer_kapisi_parse(KARIYER_KAPISI_PAYLOAD, "bilişim", 10, today="2026-12-03")
    assert [j["title"] for j in jobs] == ["SÖZLEŞMELİ BİLİŞİM PERSONELİ ALIMI", "MÜHENDİS ALIM DUYURUSU"]
    first, second = jobs
    assert first["company"] == "ÖRNEK BAKANLIĞI"
    assert first["apply_url"] == "https://kariyerkapisi.gov.tr/IlanDetay?i=aaaa-1"
    assert "Başvuru: 30.11.2026 – 06.12.2026" in first["description"]
    assert second["apply_url"] == "https://ornek.bel.tr/ilan"  # duyuru: kurumun kendi bağlantısı


def test_kariyer_kapisi_scrape_sends_search_json(tmp_path, monkeypatch):
    import json

    storage = Storage(tmp_path / "kk.db")
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json=KARIYER_KAPISI_PAYLOAD[:1])

    service = _service(storage, monkeypatch, handler, sources="kariyer_kapisi")
    jobs, run = service.scrape(sources=["kariyer_kapisi"], query="bilişim", limit=5)
    assert bodies and bodies[0]["searchText"] == "bilişim"
    assert not run.errors
    storage.close()
