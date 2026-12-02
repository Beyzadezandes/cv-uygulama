import os
from typing import Any, Dict, List


def _varsayilan_ilanlar(limit: int = 20) -> List[Dict[str, Any]]:
    kayitlar: List[Dict[str, Any]] = [
        {
            "baslik": "Bilgisayar Programcısı / Backend Geliştirici",
            "firma": "Örnek Teknoloji A.Ş.",
            "konum": "Elazığ / Hibrit",
            "detay": "Python, FastAPI, SQL ve REST API geliştirme deneyimi.",
            "url": "https://www.kariyer.net/is-ilanlari",
        },
        {
            "baslik": "Bilgi İşlem & Ağ Destek Teknikeri",
            "firma": "Anadolu Bilişim Sistemleri",
            "konum": "Tokat / Tam Zamanlı",
            "detay": "Yerel ağ yapılandırma, switch/sunucu desteği, donanım bakımı ve raporlama.",
            "url": "https://www.kariyer.net/is-ilanlari",
        },
        {
            "baslik": "Full Stack Web Geliştirici",
            "firma": "Dijital Çözümler Ltd.",
            "konum": "Uzaktan / Türkiye",
            "detay": "JavaScript, React, Python ve veritabanı yönetimi ile web uygulama geliştirme.",
            "url": "https://www.kariyer.net/is-ilanlari",
        },
    ]
    return kayitlar[:limit]


def ilanlari_topla(limit: int = 20) -> List[Dict[str, Any]]:
    hedef_url = os.getenv("SCRAPER_URL", "https://www.kariyer.net/is-ilanlari").strip()
    if not hedef_url:
        return _varsayilan_ilanlar(limit)

    try:
        from playwright.sync_api import sync_playwright

        sonuclar: List[Dict[str, Any]] = []
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.set_default_timeout(12000)
            page.goto(hedef_url, wait_until="domcontentloaded")

            kartlar = page.locator("a[href*='/is-ilani/']").all()
            for kart in kartlar:
                if len(sonuclar) >= limit:
                    break
                baslik = (kart.inner_text() or "").strip().splitlines()
                ilk_satir = baslik[0].strip() if baslik else ""
                href = kart.get_attribute("href") or ""
                if len(ilk_satir) >= 4:
                    tam_url = href if href.startswith("http") else f"https://www.kariyer.net{href}"
                    sonuclar.append({
                        "baslik": ilk_satir,
                        "firma": "Kariyer.net",
                        "konum": "Türkiye",
                        "detay": "Kariyer.net üzerinden otomatik çekilen ilan.",
                        "url": tam_url,
                    })
            browser.close()

        return sonuclar if sonuclar else _varsayilan_ilanlar(limit)
    except Exception as exc:
        print(f"[Scraper bilgi]: Canlı tarama atlandı ({exc}), yedek ilan listesi kullanılıyor.")
        return _varsayilan_ilanlar(limit)


def ilanlari_topla_ve_kaydet(limit: int = 20) -> List[Dict[str, Any]]:
    return ilanlari_topla(limit=limit)