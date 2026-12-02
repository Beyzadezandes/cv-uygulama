import re
from typing import List


def _ilgi_ceken_satirlar(cv_metni: str, ilan_icerik: str, limit: int = 8) -> List[str]:
    ilan_kelimeler = {
        k.lower()
        for k in re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9+#.]{3,}", ilan_icerik)
    }
    satirlar = [s.strip() for s in cv_metni.splitlines() if s.strip()]
    puanli = []
    for idx, satir in enumerate(satirlar):
        satir_kelimeler = {
            k.lower()
            for k in re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9+#.]{3,}", satir)
        }
        eslesme = len(satir_kelimeler.intersection(ilan_kelimeler))
        puanli.append((eslesme, -idx, satir))

    puanli.sort(reverse=True)
    secilen = [satir for eslesme, _, satir in puanli if eslesme > 0][:limit]
    if not secilen:
        secilen = satirlar[:limit]
    return secilen


def ilana_ozel_cv_olustur(
    cv_metni: str,
    ilan_baslik: str = "",
    ilan_firma: str = "",
    ilan_konum: str = "",
    ilan_detayi: str = "",
) -> str:
    hedef_rol = ilan_baslik.strip() or "Hedef Pozisyon"
    kurum = ilan_firma.strip() or "Kurum Belirtilmemiş"
    lokasyon = ilan_konum.strip() or "Konum Belirtilmemiş"
    detay = ilan_detayi.strip()

    secili_maddeler = _ilgi_ceken_satirlar(cv_metni, f"{hedef_rol} {detay}", limit=8)
    madde_blok = "\n".join(f"• {m}" for m in secili_maddeler)

    ozet = (
        f"{kurum} bünyesindeki '{hedef_rol}' ({lokasyon}) pozisyonu için "
        f"özgeçmişteki ilgili teknik/mesleki deneyim ve yetkinlikler öne çıkarılarak hazırlanmıştır."
    )

    bolumler = [
        f"HEDEF POZİSYON: {hedef_rol}",
        f"KURUM / KONUM: {kurum} | {lokasyon}",
        "=" * 60,
        "PROFESYONEL ÖZET",
        ozet,
        "",
        "İLAN GEREKSİNİMLERİYLE ÖNE ÇIKAN DENEYİM & YETKİNLİKLER",
        madde_blok,
    ]

    if detay:
        bolumler.extend([
            "",
            "İLAN DETAY NOTLARI",
            detay,
        ])

    bolumler.extend([
        "",
        "TAM ÖZGEÇMİŞ METNİ",
        cv_metni.strip(),
    ])

    return "\n".join(bolumler).strip()