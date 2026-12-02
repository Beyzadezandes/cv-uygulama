from urllib.parse import quote_plus


def ilan_baglantisi_hazirla(url: str = "", baslik: str = "", firma: str = "") -> str:
    temiz_url = (url or "").strip()
    if temiz_url.startswith(("http://", "https://")):
        return temiz_url

    sorgu = " ".join(p for p in [baslik.strip(), firma.strip()] if p).strip()
    if not sorgu:
        return ""
    return f"https://www.kariyer.net/is-ilanlari?ara={quote_plus(sorgu)}"