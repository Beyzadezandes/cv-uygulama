import re
from typing import Any, Dict, Set


def _kelime_kumesi(metin: str) -> Set[str]:
    temiz = re.sub(r"[^a-zA-ZçğıöşüÇĞİÖŞÜ0-9+#.\-/ ]+", " ", metin.lower())
    return {
        kelime.strip(".-/")
        for kelime in temiz.split()
        if len(kelime.strip(".-/")) >= 2
    }


def ilan_puanla(cv_metni: str, ilan: Dict[str, Any]) -> Dict[str, Any]:
    baslik = str(ilan.get("baslik") or ilan.get("title") or "")
    firma = str(ilan.get("firma") or ilan.get("company") or "")
    konum = str(ilan.get("konum") or ilan.get("location") or "")
    detay = str(ilan.get("detay") or ilan.get("aciklama") or ilan.get("description") or "")

    ilan_tam = f"{baslik} {firma} {konum} {detay}".strip()
    if not cv_metni.strip() or not ilan_tam:
        return {"puan": 50, "gerekce": "CV veya ilan detayı sınırlı; varsayılan orta puan verildi."}

    cv_set = _kelime_kumesi(cv_metni)
    ilan_set = _kelime_kumesi(ilan_tam)

    ortak = sorted(cv_set.intersection(ilan_set))
    baslik_set = _kelime_kumesi(baslik)
    baslik_eslesme = len(cv_set.intersection(baslik_set))

    # Temel puan + başlık eşleşmesi + genel kelime/teknoloji örtüşmesi
    puan = 35 + (baslik_eslesme * 10) + (len(ortak) * 4)
    puan = max(15, min(99, puan))

    if ortak:
        one_cikan = ", ".join(ortak[:6])
        gerekce = f"Öne çıkan eşleşmeler ({len(ortak)}): {one_cikan}."
    else:
        gerekce = "Doğrudan anahtar kelime eşleşmesi az; genel rol uyumu üzerinden puanlandı."

    return {"puan": puan, "gerekce": gerekce}