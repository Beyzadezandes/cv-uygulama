<div align="center">

<img src="docs/images/logo.png" alt="Kariyerizin logosu" width="200" />

# Kariyerizin

**Tek bir Referans Ana CV'den, her ilana özel ATS uyumlu özgeçmiş.**

İlanları toplar, Ana CV'nize göre puanlar, ilana özel CV ve kapak yazısını yerel yapay zekâyla
yazar; başvuruyu yalnızca sizin onayınızla gönderir.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-SQLite-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React_19-TypeScript-61DAFB?logo=react&logoColor=black)
![Flutter](https://img.shields.io/badge/Flutter-Android_%7C_iOS-02569B?logo=flutter&logoColor=white)
![Testler](https://img.shields.io/badge/testler-416_backend_%C2%B7_13_mobil-2E9E6E)

</div>

<p align="center">
  <img src="docs/images/genel-bakis.png" alt="Genel Bakış ekranı" width="900" />
</p>

---

## Neler yapar?

| | |
|---|---|
| **İlan toplama** | Jooble, Remotive, Arbeitnow, RemoteOK, Kariyer Kapısı, İŞKUR, Kariyer.net ve İşin Olsun'dan ilanları toplar; tekrar eden ilanları ayıklar, değişenleri yerinde günceller. |
| **Günlük düzen** | Bugünün ilanlarının hepsi incelenmeden yeni otomatik çekim yapılmaz. Gece 00:00'da (İstanbul) seçilmemiş eski ilanlar temizlenir, yenileri çekilir. **Yeni ilan çek** düğmesiyle istediğiniz an çekebilirsiniz. |
| **Süre kontrolü** | Son başvuru tarihi geçmiş ilanlar hiç çekilmez; kayıtlı ilanlar "Süresi geçmiş" ya da "Eski olabilir" olarak işaretlenir. |
| **Uyum puanı** | Her ilan Ana CV'nize göre 0–100 arası puanlanır; eşleşen ve eksik yetkinlikler ayrı ayrı gösterilir. |
| **KPSS atama** | Ayrı bir bölümde yalnızca KPSS (veya EKPSS) puanı isteyen kamu ilanları listelenir; Kariyer Kapısı'ndan otomatik çekilir. Puan türü, asgari puan, sınav yılı, cinsiyet, yaş, eğitim düzeyi, bölüm, askerlik, sürücü belgesi, boy, ikamet ve YDS şartları KPSS bilgileriniz ve Ana CV'nizle karşılaştırılır; karşılamadığınız şart gerekçesiyle söylenir (ör. "İlan yalnızca kadın adaylara açık; profilinizdeki cinsiyet: Erkek"). KPSS puanı girmek isteğe bağlıdır; ÖSYM tercih kılavuzundaki kadro nitelikleri yapıştırılarak da kontrol edilebilir. |
| **İlan seç** | İlanlar tek tek, büyük ve okunaklı gelir; klavyeyle **Seç / Geç**. Seçtikleriniz ayrı bir sayfada toplanır. |
| **Türkçeye çevir** | Yabancı dildeki ilanlar tek tıkla Türkçeye çevrilir; çeviri saklanır. |
| **İlana özel CV** | Özet ve kapak yazısını dil modeli yazar, CV gövdesi Ana CV'den kurulur. Ana CV'de olmayan bir yetkinlik çıkarsa sonuç reddedilir. |
| **ATS uyumlu PDF** | Tek sütunlu, Türkçe karakter destekli PDF üretir; önizleme ve indirme. |
| **İnsan onayı** | E-posta, ATS ya da form gönderimi yalnızca açık onayınızdan sonra yapılır. |
| **Mobil uygulama** | Android / iOS: ilanları inceleme, seçme, çeviri, ilana özel CV ve PDF. |

## Ekranlar

<table>
  <tr>
    <td width="50%"><img src="docs/images/ilan-sec.png" alt="İlan seç ekranı" /><br /><sub><b>İlan seç</b> — uyum puanı, eşleşen ve eksik yetkinlikler, Seç / Geç</sub></td>
    <td width="50%"><img src="docs/images/ilana-ozel-cv.png" alt="İlana özel CV stüdyosu" /><br /><sub><b>İlana özel CV</b> — ATS uyumlu CV ve kapak yazısı, Ana CV ile doğrulanır</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/giris.jpg" alt="Giriş ekranı" /><br /><sub><b>Giriş</b> — e-posta, Google veya LinkedIn ile</sub></td>
    <td width="50%" align="center"><img src="docs/images/wordmark.png" alt="Kariyerizin yazı işareti" width="360" /><br /><sub>Ekranlardaki tüm veriler sentetiktir (Demo Aday).</sub></td>
  </tr>
</table>

## Nasıl çalışır?

```
 İlan kaynakları ──▶ Toplayıcı ──▶ Uyum analizi ──▶ İlan seç ──▶ İlana özel CV ──▶ Onay ──▶ Gönderim
 (API + HTML)       (aralık,       (Ana CV'ye      (Seç/Geç,    (dil modeli +     (insan)   (e-posta /
                    robots.txt,     göre puan)      çeviri)      doğrulama, PDF)            ATS / form)
                    tekilleştirme)                                      ▲
                                            Referans Ana CV (değişmez) ─┘
```

## Hızlı başlangıç (Windows)

Gerekenler: **Python 3.12**, **Node.js 20+**, isteğe bağlı olarak **Ollama** (yerel dil modeli).

```powershell
git clone https://github.com/Beyzadezandes/cv-uygulama.git
cd cv-uygulama
copy .env.example .env      # ayarları yalnızca .env içine yazın
.\baslat.bat                # kurar ve başlatır → http://127.0.0.1:8000
```

Geliştirme sırasında arayüzü ayrıca çalıştırmak için:

```powershell
.\baslat.bat -SadeceApi     # yalnızca API (8000)
cd ui; npm run dev          # arayüz → http://localhost:5173
```

- **Yönetici girişi** kullanıcı girişinden ayrı bir ekrandır: giriş kartının altındaki **Yönetici girişi** düğmesi ya da `http://127.0.0.1:8000/#/yonetim`
- **Yerel dil modeli:** [Ollama](https://ollama.com) kurun, `ollama pull qwen2.5:3b` çalıştırın;
  `.env` içine `LLM_BASE_URL=http://localhost:11434/v1` ve `LLM_MODEL=qwen2.5:3b` yazın.
  Model bilgisayarınızda çalışır, CV'niz dışarı gönderilmez.
- **Mobil:** `cd mobile; flutter run` — ayrıntılar [docs/MOBIL.md](docs/MOBIL.md).

Ayrıntılı kurulum, `.env` ayarları, Google / LinkedIn girişi, proxy ve API uçları:
**[docs/KILAVUZ.md](docs/KILAVUZ.md)**.

## Değişmez kurallar

1. **İnsan onayı:** Dış gönderim yalnızca kullanıcının açık onayından sonra yapılır.
2. **Proxy:** Yalnızca kullanıcının kendi tanımladığı proxy'ler kullanılır.
3. **robots.txt:** Bir kaynak `robots.txt` ile yasaklıyorsa HTML içeriği proxy üzerinden de çekilmez.
4. **Referans Ana CV:** Ana CV hiçbir zaman değiştirilmez; özel CV'lere Ana CV'de olmayan bilgi eklenmez.
5. **İstek aralığı:** Bir kaynağın asgari bekleme süresi dolmadan ağa çıkılmaz.

## Proje yapısı

| Klasör | İçerik |
|---|---|
| [`jobmatch/`](jobmatch) | Backend: FastAPI + SQLite (Python) |
| [`ui/`](ui) | Web arayüzü: React 19 + TypeScript + Vite |
| [`mobile/`](mobile) | Android / iOS uygulaması (Flutter) |
| [`tests/`](tests) | Backend testleri (pytest) |
| [`docs/`](docs) | [Kılavuz](docs/KILAVUZ.md), [mobil](docs/MOBIL.md), [yayına alma](docs/YAYIN.md) |
| [`scripts/`](scripts) | Kurulum ve başlatma betikleri |

## Doğrulama

```powershell
.\.venv\Scripts\python -m pytest     # backend
cd ui; npx tsc -b; npm run build     # web arayüzü
cd mobile; flutter test              # mobil
```

## Gizlilik

- Ayarlar ve anahtarlar yalnızca `.env` dosyasında durur; `.env` ve `data/` depoya girmez.
- Ana CV'niz, başvurularınız ve PDF'leriniz yalnızca sizin hesabınıza görünür.
- Testlerde ve örneklerde yalnızca sentetik veri kullanılır.
