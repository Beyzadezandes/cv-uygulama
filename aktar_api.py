import io
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from docx import Document
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from pypdf import PdfReader

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="JobMatch AI API", version="1.0.0")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

# Bellekte tutulan son ilan listesi (Supabase yoksa veya yanıt dönmezse yedek olarak kullanılır)
_SON_ILANLAR: List[Dict[str, Any]] = []


# --- Pydantic Modelleri ---
class SenkronizeIstek(BaseModel):
    cv_metni: str = ""
    limit: int = Field(default=20, ge=1, le=200)
    kaynak_tara: bool = False


class OzelCvIstek(BaseModel):
    cv_metni: str
    ilan_baslik: str = ""
    ilan_firma: str = ""
    ilan_konum: str = ""
    ilan_detayi: str = ""
    ilan_metni: str = ""


# --- Dosya Metni Çıkarma Yardımcıları ---
def _metin_cikar_pdf(veri: bytes) -> str:
    reader = PdfReader(io.BytesIO(veri))
    parcalar: List[str] = []
    for sayfa in reader.pages:
        metin = sayfa.extract_text() or ""
        if metin.strip():
            parcalar.append(metin.strip())
    return "\n\n".join(parcalar)


def _metin_cikar_docx(veri: bytes) -> str:
    doc = Document(io.BytesIO(veri))
    satirlar: List[str] = []
    for p in doc.paragraphs:
        if p.text.strip():
            satirlar.append(p.text.strip())
    for tablo in doc.tables:
        for satir in tablo.rows:
            hucreler = [h.text.strip() for h in satir.cells if h.text.strip()]
            if hucreler:
                satirlar.append(" | ".join(hucreler))
    return "\n".join(satirlar)


# --- Mevcut Modüllerle Esnek Entegrasyon Yardımcıları ---
def _supabase_ilanlari_getir(limit: int = 20) -> List[Dict[str, Any]]:
    url = os.getenv("SUPABASE_URL", "").strip()
    key = (
        os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        or os.getenv("SUPABASE_KEY", "").strip()
        or os.getenv("SUPABASE_ANON_KEY", "").strip()
    )
    if not url or not key:
        return []

    try:
        from supabase import create_client

        client = create_client(url, key)
        tablo_adi = os.getenv("SUPABASE_ILAN_TABLOSU", "ilanlar").strip() or "ilanlar"
        res = client.table(tablo_adi).select("*").limit(limit).execute()
        return list(res.data or [])
    except Exception as exc:
        print(f"[Supabase okuma uyarısı]: {exc}")
        return []


def _scraper_calistir(limit: int = 20) -> List[Dict[str, Any]]:
    try:
        import Scraper as scraper_mod

        for fn_name in (
            "ilanlari_topla_ve_kaydet",
            "ilanlari_cek_ve_kaydet",
            "ilanlari_topla",
            "ilanlari_cek",
            "main",
        ):
            fn = getattr(scraper_mod, fn_name, None)
            if callable(fn):
                sonuc = fn(limit) if fn.__code__.co_argcount >= 1 else fn()
                if isinstance(sonuc, list):
                    return sonuc
                if isinstance(sonuc, dict) and isinstance(sonuc.get("ilanlar"), list):
                    return sonuc["ilanlar"]
    except Exception as exc:
        print(f"[Scraper uyarısı]: {exc}")
    return []


def _ilan_normalize_et(ham: Dict[str, Any], cv_metni: str) -> Dict[str, Any]:
    baslik = (
        ham.get("baslik")
        or ham.get("title")
        or ham.get("ilan_baslik")
        or "İlan Başlığı Belirtilmemiş"
    )
    firma = (
        ham.get("firma")
        or ham.get("company")
        or ham.get("sirket")
        or ham.get("ilan_firma")
        or "Belirtilmemiş"
    )
    konum = (
        ham.get("konum")
        or ham.get("location")
        or ham.get("sehir")
        or ham.get("ilan_konum")
        or "Türkiye"
    )
    detay = (
        ham.get("detay")
        or ham.get("aciklama")
        or ham.get("description")
        or ham.get("ilan_detayi")
        or ham.get("ilan_metni")
        or ""
    )
    url_val = ham.get("url") or ham.get("link") or ham.get("ilan_url") or ""

    puan: Optional[Any] = ham.get("puan") or ham.get("skor") or ham.get("score")
    if cv_metni.strip():
        try:
            import matcher_cv

            for fn_name in ("ilan_puanla", "puan_hesapla", "eslestir", "skorla"):
                fn = getattr(matcher_cv, fn_name, None)
                if callable(fn):
                    hesaplanan = fn(cv_metni, ham)
                    if isinstance(hesaplanan, dict):
                        puan = hesaplanan.get("puan", hesaplanan.get("skor", puan))
                        detay = hesaplanan.get("gerekce") or hesaplanan.get("detay") or detay
                    elif hesaplanan is not None:
                        puan = hesaplanan
                    break
        except Exception:
            pass

        if puan is None:
            cv_kelimeler = {w.lower() for w in cv_metni.split() if len(w) > 3}
            ilan_metin = f"{baslik} {firma} {konum} {detay}".lower()
            eslesen = sum(1 for k in cv_kelimeler if k in ilan_metin)
            puan = min(99, max(20, 45 + eslesen * 5))
    elif puan is None:
        puan = 50

    return {
        "baslik": str(baslik),
        "firma": str(firma),
        "konum": str(konum),
        "detay": str(detay),
        "url": str(url_val),
        "puan": puan,
    }


def _ozel_cv_uret(istek: OzelCvIstek) -> str:
    ilan_icerik = istek.ilan_detayi.strip() or istek.ilan_metni.strip() or istek.ilan_baslik.strip()

    try:
        import cv_analyzer

        for fn_name in ("ilana_ozel_cv_olustur", "ozel_cv_uret", "cv_uyarla", "analiz_ve_cv_uret"):
            fn = getattr(cv_analyzer, fn_name, None)
            if callable(fn):
                try:
                    sonuc = fn(
                        cv_metni=istek.cv_metni,
                        ilan_baslik=istek.ilan_baslik,
                        ilan_firma=istek.ilan_firma,
                        ilan_konum=istek.ilan_konum,
                        ilan_detayi=ilan_icerik,
                    )
                except TypeError:
                    sonuc = fn(istek.cv_metni, ilan_icerik)

                if isinstance(sonuc, dict):
                    metin = (
                        sonuc.get("ozel_cv")
                        or sonuc.get("ozel_cv_metni")
                        or sonuc.get("cv_metni")
                        or sonuc.get("cv")
                        or sonuc.get("icerik")
                    )
                    if metin:
                        return str(metin)
                elif isinstance(sonuc, str) and sonuc.strip():
                    return sonuc.strip()
    except Exception as exc:
        print(f"[cv_analyzer uyarısı]: {exc}")

    return (
        f"HEDEF POZİSYON: {istek.ilan_baslik or 'Belirtilmemiş'}\n"
        f"KURUM / KONUM: {istek.ilan_firma or 'Belirtilmemiş'} | {istek.ilan_konum or 'Belirtilmemiş'}\n"
        f"{'=' * 56}\n\n"
        f"ÖZET & HEDEF UYUMU\n"
        f"{istek.ilan_baslik or 'İlgili pozisyon'} gereksinimlerine odaklanarak hazırlanan özgeçmiş taslağı.\n\n"
        f"İLAN DETAYI / ÖNE ÇIKAN BEKLENTİLER\n"
        f"{ilan_icerik or 'İlan detayı belirtilmedi.'}\n\n"
        f"ADAY ÖZGEÇMİŞ İÇERİĞİ\n"
        f"{istek.cv_metni.strip()}\n"
    )


# --- Endpoint'ler ---
@app.get("/", response_class=HTMLResponse)
async def ana_sayfa(request: Request):
    index_dosya = TEMPLATES_DIR / "index.html"
    if not index_dosya.exists():
        raise HTTPException(status_code=404, detail="templates/index.html bulunamadı.")
    return templates.TemplateResponse(request, "index.html", {"request": request})


@app.post("/api/cv-dosya-yukle")
async def cv_dosya_yukle(dosya: UploadFile = File(...)):
    ad = (dosya.filename or "").lower()
    veri = await dosya.read()
    if not veri:
        raise HTTPException(status_code=400, detail="Yüklenen dosya boş.")

    try:
        if ad.endswith(".pdf"):
            metin = _metin_cikar_pdf(veri)
        elif ad.endswith(".docx"):
            metin = _metin_cikar_docx(veri)
        elif ad.endswith((".txt", ".md", ".csv", ".json")):
            metin = veri.decode("utf-8", errors="replace")
        else:
            raise HTTPException(
                status_code=400,
                detail="Desteklenmeyen dosya türü. Lütfen .pdf, .docx, .txt, .md, .csv veya .json yükle.",
            )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Dosya metni okunamadı: {exc}")

    metin = metin.strip()
    if not metin:
        raise HTTPException(
            status_code=400,
            detail="Dosyadan metin çıkarılamadı (PDF taranmış görsel olabilir).",
        )

    return {"dosya_adi": dosya.filename, "cv_metni": metin}


@app.post("/api/ilanlari-senkronize-et")
async def ilanlari_senkronize_et(istek: SenkronizeIstek):
    global _SON_ILANLAR

    ham_ilanlar: List[Dict[str, Any]] = []

    if istek.kaynak_tara:
        ham_ilanlar = _scraper_calistir(istek.limit)

    if not ham_ilanlar:
        ham_ilanlar = _supabase_ilanlari_getir(istek.limit)

    if not ham_ilanlar and _SON_ILANLAR:
        ham_ilanlar = _SON_ILANLAR[: istek.limit]

    if not ham_ilanlar:
        ham_ilanlar = [
            {
                "baslik": "Bilgisayar Programcısı / Backend Geliştirici",
                "firma": "Örnek Teknoloji A.Ş.",
                "konum": "Elazığ / Hibrit",
                "detay": "Python, FastAPI, SQL ve web servis geliştirme deneyimi.",
                "url": "",
            },
            {
                "baslik": "Bilgi İşlem / Teknik Destek Uzmanı",
                "firma": "Anadolu Bilişim Ltd.",
                "konum": "Tokat / Tam Zamanlı",
                "detay": "Ağ altyapısı, donanım bakımı, Linux/Windows sistem desteği ve raporlama.",
                "url": "",
            },
        ]

    islenen = [_ilan_normalize_et(item, istek.cv_metni) for item in ham_ilanlar[: istek.limit]]
    islenen.sort(
        key=lambda x: x["puan"] if isinstance(x["puan"], (int, float)) else -1,
        reverse=True,
    )
    _SON_ILANLAR = islenen

    return {"toplam": len(islenen), "ilanlar": islenen}


@app.post("/api/ilana-ozel-cv")
async def ilana_ozel_cv(istek: OzelCvIstek):
    if not istek.cv_metni.strip():
        raise HTTPException(status_code=400, detail="CV metni boş olamaz.")

    ozel_metin = _ozel_cv_uret(istek)
    return {
        "ilan_baslik": istek.ilan_baslik,
        "ilan_firma": istek.ilan_firma,
        "ozel_cv": ozel_metin,
    }