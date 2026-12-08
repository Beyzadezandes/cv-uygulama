# JobMatch & ATS Otomasyon

Jooble (Türkiye dâhil), Remotive, Arbeitnow, RemoteOK API'lerinden ve Kariyer.net, İŞKUR, Kariyer Kapısı, İşin Olsun sayfalarından (LinkedIn isteğe bağlı) ilan toplayan;
CrowdAI ile eşleştirme analizi yapan; **değişmez Referans Ana CV** temelinde ilana özel
ATS uyumlu özgeçmiş ve kapak yazısı üreten, bu özgeçmişleri **indirilebilir PDF** olarak
saklayan; dış gönderimi yalnızca **insan onayı** sonrası gerçekleştiren uçtan uca otomasyon mimarisi.

```
┌──────────────┐   ┌───────────────┐   ┌──────────────────┐   ┌──────────────────┐
│ sources/     │──▶│ cv/analyzer   │──▶│  cv/tailoring    │──▶│  main.py (API)   │
│ proxy+jitter │   │ CrowdAI/yerel │   │ ATS CV + kapak   │   │  onay + aktarım  │
│ backoff+dedup│   │ match_score   │   │ grounding_audit  │   │  /docs, /logs    │
└──────────────┘   │ gap_skills    │   └──────────────────┘   └──────────────────┘
                   └───────────────┘            ▲     │
                                                │     ▼
                    Referans Ana CV (değişmez) ─┘ ┌──────────────────┐
                                                  │ cv/pdf_export    │
                                                  │ Üretilen CV'lerim│
                                                  │ PDF + önizleme   │
                                                  └──────────────────┘

   ┌───────────────┐   ┌────────────────────────────────────────────────────────┐
   │ collector     │──▶│ selection     (selected / review / rejected)          │
   │ periyodik     │   │ CrowdAI gerekçesi + yerel eşik/yetenlik doğrulaması    │
   │ zamanlayıcı   │   └────────────────────────────────────────────────────────┘
   └───────────────┘
```

## Bilgisayara kurulum (Windows)

### 1. Gerekli programlar

| Program | Sürüm | Nereden |
|---|---|---|
| Python | 3.12 (test edilen sürüm) | https://www.python.org/downloads/ — kurulumda **"Add python.exe to PATH"** kutusunu işaretleyin |
| Node.js | 20 veya üstü (LTS) | https://nodejs.org/ — arayüz için gerekir |
| Git | herhangi | https://git-scm.com/download/win — depoyu GitHub'dan indirmek için (ZIP indirirseniz gerekmez) |

Kurulumdan sonra **yeni** bir PowerShell penceresi açıp kontrol edin:

```powershell
python --version
node --version
```

### 2. Projeyi indirin

Depo gizli olduğundan GitHub hesabınızla erişim izniniz olmalıdır. İlk `git clone`
sırasında GitHub giriş penceresi açılır.

```powershell
git clone https://github.com/Beyzadezandes/cv-uygulama.git
cd cv-uygulama
```

Alternatif: GitHub sayfasında **Code → Download ZIP** ile indirip klasörü açın ve PowerShell'i
o klasörde başlatın.

> Klasörü OneDrive dışında (ör. `C:\Projeler\cv-uygulama`) tutmanız önerilir; OneDrive
> eşitlemesi `.venv` ve `node_modules` içindeki binlerce dosyayı yükler ve veritabanını kilitleyebilir.

### 3. Tek komutla kurup başlatın

```powershell
.\baslat.bat
```

Bu betik ilk çalıştırmada her şeyi kendisi kurar:

1. `.venv` sanal ortamını oluşturur ve `requirements.txt` paketlerini yükler,
2. `.env` yoksa `.env.example` dosyasından kopyalar,
3. arayüz bağımlılıklarını (`ui\node_modules`) kurar ve arayüzü ayrı bir pencerede açar,
4. backend'i başlatır.

Açılan adresler (yalnızca bu bilgisayardan erişilebilir):

* Arayüz: http://127.0.0.1:5173
* API belgeleri (Swagger): http://127.0.0.1:8000/docs

Yalnızca backend'i başlatmak için: `.\baslat.bat -SadeceApi`. Kapatmak için açık pencerelerde
`Ctrl+C`'ye basın. Sonraki açılışlarda yine `.\baslat.bat` yeterlidir; kurulum adımları atlanır.

### 4. `.env` ayarları

`.env` dosyasını Not Defteri ile açın. Bu dosya kişisel anahtarlarınızı içerir ve
**GitHub'a gönderilmez** (`.gitignore`). Değişiklikten sonra uygulamayı yeniden başlatın.

| Ayar | Ne işe yarar | Zorunlu mu |
|---|---|---|
| `JOOBLE_API_KEY` | Türkiye ilanları; ücretsiz anahtar: https://jooble.org/api/about | Önerilir |
| `PROXY_URLS` | Kendi proxy'niz, ör. `http://kullanici:parola@sunucu:port` (virgülle birden fazla) | Hayır |
| `AUTO_COLLECT_QUERY` | CV'den türetilen aramalara eklenecek terimler, ör. `bilişim` | Hayır |
| `EMAIL_MODE`, `SMTP_*` | Günlük ilan özeti e-postası (aşağıya bakın) | Hayır |
| `CROWDAI_API_KEY` | Yapay zekâ destekli analiz; boşsa yerel analiz motoru kullanılır | Hayır |
| `CV_PDF_FONT`, `CV_PDF_FONT_BOLD` | PDF için Türkçe karakterli `.ttf` yazı tipi; boşsa sistemde otomatik aranır (Windows'ta Arial) | Hayır |

Proxy'leri arayüzdeki **Proxy & Kaynaklar** ekranından da ekleyebilirsiniz; orada eklenenler veritabanında
saklanır. Proxy yalnızca **sizin** tanımladığınız adreslerle kullanılır.

**E-posta özeti (Gmail):** Google hesabınızda 2 adımlı doğrulamayı açın ve
https://myaccount.google.com/apppasswords adresinden 16 haneli bir *Uygulama Şifresi* oluşturun.
Sonra `.env` içine:

```
EMAIL_MODE=smtp
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=adresiniz@gmail.com
SMTP_PASSWORD=uygulama-sifresi
SMTP_FROM=adresiniz@gmail.com
```

Ardından **Otomasyon & E-posta** ekranındaki **Günlük ilan özeti e-postası** kartında alıcı adresini ve gönderim saatini
(İstanbul saati) girip özeti etkinleştirin. `EMAIL_MODE=outbox` iken e-posta gönderilmez,
yalnızca uygulama içinde saklanır.

### 5. Hesaplar ve ilk giriş

Uygulamaya giriş yapmadan hiçbir ekran açılmaz. İki rol vardır:

| Rol | Kim | Erişim |
|---|---|---|
| **Kullanıcı** | Giriş ekranındaki **Kayıt ol** sekmesinden kaydolan herkes | Kendi Ana CV'si, başvuruları, üretilen CV'leri, e-posta özeti ve **Hesabım** paneli |
| **Geliştirici (admin)** | Komut satırından oluşturulan veya bir geliştiricinin yetki verdiği hesap | Yukarıdakilere ek olarak **Yönetim Paneli**, **Proxy & Kaynaklar** ve ortak otomatik toplama ayarları |

Her kullanıcının verisi ayrıdır: bir kullanıcı başkasının CV'sini, başvurularını veya PDF'lerini
göremez. İlan listesi herkes için ortaktır; ilan üzerindeki ilerleme (analiz, seçim, başvuru
durumu) kişiye özeldir.

**İlk geliştirici hesabını oluşturun** (proje klasöründe, uygulama çalışırken de olur):

```powershell
.\.venv\Scripts\python -m jobmatch.manage admin-olustur
```

E-posta, ad ve parola sorulur; parola ekranda görünmez. Giriş sistemi eklenmeden önceki
verileriniz (Ana CV, başvurular, üretilen CV'ler) **ilk geliştirici hesabına aktarılır**, kaybolmaz.

Diğer komutlar:

| Komut | Ne yapar |
|---|---|
| `python -m jobmatch.manage kullanicilar` | Hesapları listeler |
| `python -m jobmatch.manage rol-ver <e-posta> admin` | Kayıtlı bir kullanıcıyı geliştirici yapar (`user` ile geri alınır) |
| `python -m jobmatch.manage parola-sifirla <e-posta>` | Unutulan parolayı değiştirir, açık oturumları kapatır |

Kayıtları kapatmak için `.env` içinde `ALLOW_REGISTRATION=false` yapın; o zaman hesapları
yalnızca geliştiriciler açar.

### 6. İlk kullanım

Arayüzün sol menüsü üç gruptan oluşur:

| Grup | Ekran | Ne yapılır |
|---|---|---|
| Genel | **Genel Bakış** | İlan sayısı, CV'ye uygun ilanlar, ortalama uyum puanı, son 7 günün grafiği, en uygun fırsatlar |
| Genel | **İlanlar** | Kaynak filtreleri, uyum skoru, ilan detayı; üst çubuktaki arama bu ekranı açar |
| Başvuru | **Referans Ana CV** | CV dosyası yükleme, ayrıştırılan bölümleri kontrol edip kaydetme |
| Başvuru | **CV & Kapak Yazısı** | İlana özel CV ve kapak yazısı üretimi ve düzenlemesi |
| Başvuru | **Üretilen CV'lerim** | İlana özel CV'lerin PDF'i: oluşturma, önizleme, indirme, yeniden üretme, silme |
| Başvuru | **Onay ve Başvuru** | İnsan onayı ve ilanın kendi bağlantısından başvuru |
| Ayarlar | **Otomasyon & E-posta** | Otomatik toplama zamanlayıcısı, AI seçim, günlük e-posta özeti |
| Ayarlar | **Proxy & Kaynaklar** | Proxy havuzu, kaynak durumları, loglar (yalnızca geliştirici) |
| Ayarlar | **Hesabım** | Profil, parola değiştirme, oturumlar, verilerinizin özeti |
| Ayarlar | **Yönetim Paneli** | Yalnızca geliştirici: sistem durumu, güvenlik denetimleri, kullanıcılar, yedek ve bakım |

Sağ üstteki düğmeyle koyu (varsayılan) ve açık tema arasında geçiş yapılır.

1. **Referans Ana CV** ekranından kendi CV'nizi yükleyin. PDF, Word (.docx), ODT, RTF ve TXT
   desteklenir; Türkçe ve İngilizce CV'ler ayrıştırılır (ayrıntı: "Desteklenen CV dosyaları").
   Ayrıştırılan bölümleri kontrol edip **kaydedin**; yükleme tek başına kaydetmez. Demo CV
   varken analiz demo bilgilere göre yapılır.
2. Otomatik toplama açılıştan birkaç saniye sonra ilk turu çalıştırır, sonra her
   `AUTO_COLLECT_INTERVAL_MINUTES` dakikada (varsayılan 15) tekrarlar. Arama terimleri CV'nizdeki
   son unvan ve ilk iki beceriden türetilir; `AUTO_COLLECT_QUERY` terimleri bunlara eklenir.
3. Her tur: çek → tekilleştir → analiz et → **seçildi / inceleme / elendi**. Sonuçları
   **Genel Bakış**, **İlanlar** ve **Otomasyon & E-posta** ekranlarında görürsünüz.
4. Beğendiğiniz ilan için **CV & Kapak Yazısı** ekranında ilana özel CV ve ön yazı üretin;
   Ana CV değişmez.
5. **Üretilen CV'lerim** ekranında ilanı ve dili seçip **PDF oluştur**'a basın; PDF'i önizleyip
   bilgisayarınıza indirin (ayrıntı: "Üretilen CV'lerim (PDF)").
6. Başvuru, **Onay ve Başvuru** ekranında **onayınızdan sonra** ilanın kendi bağlantısı üzerinden yapılır.

### Desteklenen CV dosyaları

| Biçim | Ayrıntı |
|---|---|
| PDF | Metin tabanlı PDF'ler. Yalnızca kopyalama/yazdırma kısıtlı (açma parolası olmayan) PDF'ler de açılır; parola korumalı PDF'te açık bir hata mesajı çıkar. Taranmış (görüntü) PDF'ten metin çıkarılamaz |
| Word (.docx) | Gövde, tablolar, **üst/alt bilgi**, içerik denetimleri (şablon alanları) ve **metin kutuları** okunur. Alt bilgideki iletişim bilgileri de algılanır |
| ODT | LibreOffice / Google Dokümanlar belgeleri |
| RTF | Türkçe karakterler dahil; `.doc` uzantısıyla kaydedilmiş RTF dosyaları da okunur |
| TXT / MD | Kodlama otomatik tanınır: UTF-8 (BOM'lu/BOM'suz), Not Defteri "Unicode" (UTF-16) ve ANSI (Türkçe Windows-1254); Windows satır sonları düzeltilir |
| Kariyer Kapısı "Kariyer Özeti" | kariyerkapisi.gov.tr'den indirilen özet dosyası (TXT) ayrıca tanınır: öğrenim, deneyim (bordro dönemleri tek deneyimde birleşir), program bilgileri → beceriler, projeler, seminer/eğitimler → sertifikalar. Bu dosyada ad, e-posta ve telefon **bulunmaz**; kimlik alanlarını elle doldurun. Ücret talebi ve "Diğer Bilgiler" hiçbir alana taşınmaz |
| Eski Word (.doc) | Desteklenmez; Word'de **Farklı Kaydet → .docx** ile dönüştürün |

En fazla dosya boyutu 10 MB'tır.

### Üretilen CV'lerim (PDF)

Her ilan için Ana CV'nizden uyarlanan özgeçmiş, gerçek bir PDF dosyası olarak üretilir ve saklanır.

* **İçerik:** mevcut ilana özel üretim kullanılır; Ana CV'nizdeki bilgiler ilana göre sıralanır ve
  öne çıkarılır, deneyim / beceri / sertifika **eklenmez**. PDF, **CV & Kapak Yazısı** ekranındaki
  metinden oluşur; orada yaptığınız düzenlemeler PDF'e yansır. Seçilen ilan için uyarlanmış içerik
  yoksa Ana CV'den otomatik hazırlanır.
* **Düzen:** ATS uyumlu tek sütun; tablo ve görsel yok. Sistemdeki Unicode yazı tipi (Windows'ta
  Arial) PDF'e gömülür, böylece Türkçe karakterler (ç, ğ, ı, İ, ö, ş, ü) her bilgisayarda doğru görünür.
  Bölümler: kişisel bilgiler, profesyonel özet, iş deneyimi, projeler, eğitim, teknik yetkinlikler,
  sertifikalar, diller, gönüllülük ve etkinlikler.
* **Dil:** *Otomatik* ilan metninin diline göre seçer. **İngilizce**'de bölüm başlıkları ve kalıplar
  İngilizce olur ("WORK EXPERIENCE", "Present"); içerik metni Ana CV'nizdeki dilde kalır, çeviri yapılmaz.
* **Liste:** ilan başlığı, şirket, oluşturma tarihi, dil, durum (**Oluşturuldu / Güncellendi / Başarısız**),
  dosya adı ve boyutu. Her satırda **Önizle**, **PDF indir**, **Yeniden üret** ve **Sil** düğmeleri vardır.
* **Dosya adı:** `CV_SirketAdi_IlanBasligi_YYYY-AA-GG.pdf` — Türkçe karakterler ve özel işaretler
  Windows/macOS/Linux için güvenli hale getirilir.
* **Saklama:** PDF'ler `data/generated_cvs/` klasöründe tutulur (git'e girmez) ve yeniden başlatmada
  korunur. Aynı ilan ve dil için tek kayıt tutulur; yeniden üretim kaydı günceller, çoğaltmaz.
  Dosya kaybolmuşsa indirme sırasında yeniden oluşturulur.
* **Uyarılar:** Ana CV bu PDF'ten sonra değişirse "yeniden üretebilirsiniz" uyarısı, CV metni
  düzenlenirse **PDF'i güncelle** bağlantısı çıkar.
* **Yeniden üret:** CV'yi güncel Ana CV'den baştan uyarlar; o ilan için **CV & Kapak Yazısı**
  ekranında yaptığınız elle düzenlemeler silinir (düğme önce onay ister).
* **Sil:** yalnızca PDF'i ve kaydını siler; Referans Ana CV ve başvuru kaydı korunur.
* Uygulamada oturum açma olmadığı için kayıtların kullanıcı kimliği `local`'dır.

### Sorun giderme

| Belirti | Çözüm |
|---|---|
| `python` / `npm` bulunamadı | Programı kurduktan sonra PowerShell'i kapatıp yeniden açın; Python kurulumunda PATH kutusu işaretli olmalı |
| "running scripts is disabled" | `.ps1` yerine `.\baslat.bat` kullanın (betiği yalnızca o çalıştırma için izinli başlatır) |
| `8000` veya `5173` portu kullanımda | Önceki pencerede uygulama hâlâ açık; o pencerede `Ctrl+C` yapın |
| Arayüz açılıyor ama veri yok | Backend penceresinin açık olduğundan emin olun (http://127.0.0.1:8000/health) |
| Bir kaynaktan ilan gelmiyor | **Otomasyon & E-posta** ekranındaki notlara bakın: kaynaklar asgari istek aralığına uyar, engelleyen siteler 6 saat, yanıt vermeyenler 1 saat beklenir |
| Jooble 0 ilan | `.env` içinde `JOOBLE_API_KEY` dolu mu kontrol edin |
| CV yüklendi ama alanlar boş veya karışık | Dosyayı kaydettiğiniz biçimi kontrol edin (yukarıdaki tablo). Kariyer Kapısı Kariyer Özeti'nde kimlik bilgileri yoktur; elle doldurun. Taranmış PDF yerine Word veya metin tabanlı PDF yükleyin |
| "Eski Word (.doc) biçimi desteklenmiyor" | Word'de **Farklı Kaydet → Word Belgesi (.docx)** ile kaydedip yeniden yükleyin |
| Üretilen CV "Başarısız" | Hata metni satırda görünür. "Yazı tipi bulunamadı" ise `.env` içine `CV_PDF_FONT=C:\yol\yazi-tipi.ttf` (Türkçe karakterli bir .ttf) ekleyin |
| PDF önizleme açılmıyor | Backend'i yeniden başlattıysanız sayfayı yenileyin; **PDF indir** ile dosyayı doğrudan açabilirsiniz |

Testleri çalıştırmak için: `.\.venv\Scripts\python.exe -m pytest -q`

Kaynak çekimini komut satırından denemek için:

```powershell
$env:SCRAPER_LIVE_ENABLED = 'true'; .\.venv\Scripts\python.exe -m jobmatch.sources.scraper remotive python 5
```

### Kaynaklar

| Kaynak | Tür | Not |
|---|---|---|
| `jooble` | JSON API | Türkiye için en iyi seçenek; ücretsiz `JOOBLE_API_KEY` gerekir, yoksa atlanır |
| `remotive`, `arbeitnow`, `remoteok` | JSON API | Anahtarsız; uzaktan/Avrupa ağırlıklı |
| `kariyer_kapisi` | JSON API | Kamu ilanları (kariyerkapisi.gov.tr); anahtarsız. Başlıklar genel olduğundan `AUTO_COLLECT_QUERY=bilişim` gibi bir terim ekleyin |
| `kariyer.net`, `iskur`, `isin_olsun` | HTML | Sayfa yapısına bağlıdır; `robots.txt` izin vermezse çekilmez. Kariyer.net ve İŞKUR yalnızca başlık verir; bu ilanlar en fazla **inceleme**ye düşer |
| `linkedin` | HTML | Varsayılan kapalı (`SCRAPER_ENABLE_LINKEDIN`); kullanım koşullarını kontrol edin |

API kaynakları proxy gerektirmez ve site tasarımı değişince kırılmaz. HTML kaynaklarında seçiciler
tutmazsa genel bağlantı kalıbı yedeği devreye girer; yine de 0 ilan dönerse scraper logunda
(`GET /logs/scraper`) nedeni yazar. Her kaynağın kendi kullanım koşulları geçerlidir.

### Gerçek zamanlı akış nasıl çalışır

| Konu | Davranış |
|---|---|
| Sürekli güncelleme | Zamanlayıcı her `AUTO_COLLECT_INTERVAL_MINUTES` dakikada bir çeker; panel 30 sn'de bir listeyi yeniler |
| Veritabanını güncelleme | Zaten kayıtlı ilan (kaynak + dış kimlik) tekrar eklenmez; başlık/şirket/yer/açıklama değiştiyse **yerinde güncellenir** (`updated_at`), her görülmede `last_seen_at` yenilenir |
| Yeniden analiz | İlan içeriği değişince önceki analiz eskimiş sayılır ve otomatik yeniden analiz edilir |
| Kaynak sınırları | Her API kaynağı için asgari istek aralığı (Jooble 10 dk, Remotive 6 sa, Arbeitnow 15 dk, RemoteOK 30 dk, Kariyer Kapısı 1 sa); HTML kaynaklarında sorgu başına aralık (Kariyer.net 1 sa). Aralık dolmadan ağa çıkılmaz, önceki yanıt kullanılır. Engelleyen (403/429) siteler 6 saat, yanıt vermeyenler 1 saat beklenir. Ayarlama: `SOURCE_MIN_INTERVAL_MINUTES` |
| Proxy yedeği | Doğrudan bağlantı 429/403/5xx/zaman aşımı verirse aynı istek sizin proxy havuzunuzdan yeniden denenir (`SCRAPER_PROXY_FALLBACK`). 401/404 yeniden denenmez. Havuz boşsa çalışma raporunda `PROXY_URLS` ipucu görünür |
| Demo veri | Yalnızca bir kez yüklenir; gerçek ilan gelince otomatik silinir (`AUTO_PURGE_DEMO`). Elle: `POST /jobs/clear-demo` |
| Eski veritabanı | Yeni sütunlar açılışta otomatik eklenir; veri kaybı olmaz |

Önemli sınırlar: proxy yalnızca **sizin** tanımladığınız proxy'leri kullanır; `robots.txt`
yasaklıyorsa HTML kaynağı proxy ile de çekilmez; JavaScript ile yüklenen sayfalar HTML
kaynaklarında 0 ilan verebilir — bu durumda API kaynaklarını (özellikle Jooble) kullanın.

## Elle kurulum (macOS / Linux veya betiksiz)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env                       # ayarları düzenleyin
.venv/bin/python -m jobmatch                # = uvicorn jobmatch.main:app, 127.0.0.1:8000
```

Arayüz (ayrı terminalde):

```bash
cd ui && npm install && npm run dev        # http://127.0.0.1:5173 (API isteklerini 8000'e yönlendirir)
```

Tek sunucudan servis etmek isterseniz `cd ui && npm run build` ile `ui/dist` üretin; FastAPI bunu
http://127.0.0.1:8000/ adresinden sunar. OpenAPI şeması: `/openapi.json`.

## Veri modelleri

| Varlık | Alanlar |
|---|---|
| `base_cv` | `id, full_name, contact_info, summary, education, experience, projects, skills, certifications, languages, activities, updated_at` |
| `job_postings` | `id, source, external_id, title, company, location, employment_type, description, apply_url, content_hash, status, created_at` |
| `job_analyses` | `id, job_id, match_score, matched_skills, gap_skills, fit_summary, recommended_action, created_at` |
| `job_selections` | `id, job_id, verdict, match_score, rank, reasons, matched_skills, gap_skills, provider, model, created_at` |
| `scrape_runs` | `id, started_at, finished_at, mode, sources, query, requested, fetched, inserted, duplicates, errors, status, trigger, analyzed, selected` |
| `tailored_applications` | `id, job_id, tailored_cv_text, tailored_cv_structured, cover_letter, grounding_audit, approval_status, approved_at` |
| `dispatch_logs` | `id, application_id, channel, recipient_or_endpoint, delivery_status, response_payload, dispatched_at` |
| `generated_cvs` | `id, user_id, job_id, application_id, company, job_title, language, status, pdf_path, error, source_fingerprint, base_cv_fingerprint, created_at, updated_at` — (`user_id`, `job_id`, `language`) tekildir |

`status` değerleri: `new | analyzed | tailored | approved | submitted | skipped | error`
`recommended_action`: `strong_apply | tailor_and_review | skip`
`approval_status`: `pending | approved | rejected`
`channel`: `email | ats_api | manual_portal` · `delivery_status`: `queued | sent | failed`
`verdict`: `selected | review | rejected` · `trigger`: `manual | auto | selection`
`generated_cvs.status`: `generated | updated | failed` · `language`: `tr | en`

## API uçları

| Uç | Açıklama |
|---|---|
| `POST /scrape` | Kaynaklardan ilan çeker, (kaynak + dış kimlik) ve `content_hash` ile tekilleştirir, yalnızca **yeni** ilanları döndürür, isteğe bağlı analiz yapar |
| `POST /analyze` | Ana CV'ye göre `match_score` / `gap_skills` / `recommended_action` üretir |
| `POST /select-jobs` | Toplanan ilanları Ana CV'ye uygunluğa göre `selected / review / rejected` olarak seçer |
| `GET /selections` · `GET /selections/{job_id}` | Seçim kararları listesi / tek ilan kararı |
| `GET /auto-collect` · `PUT /auto-collect` | Otomatik toplama durumu ve kalıcı ayarlar (zamanlayıcıyı başlatır/durdurur) |
| `POST /auto-collect/run` · `GET /auto-collect/runs` | Toplama + analiz + seçim döngüsünü elle çalıştırır / çalışma geçmişi |
| `POST /tailor` | İlana özel ATS CV + kapak yazısı + `grounding_audit` üretir |
| `POST /approve-dispatch` | Onay doğrulaması ve e-posta / ATS / manuel portal aktarımı |
| `GET /logs` | Aktarım logları · `GET /logs/scraper` scraper logları |
| `GET /base-cv` · `PUT /base-cv` | Referans Ana CV okuma / güncelleme |
| `POST /base-cv/upload` | CV dosyasını (PDF, DOCX, ODT, RTF, TXT/MD) okuyup ayrıştırır; **kaydetmez** |
| `GET /generated-cvs` | Üretilen CV'lerin listesi (dosya adı, boyut, "profil değişti" uyarıları dahil) |
| `POST /generated-cvs` | `{job_id, language: auto/tr/en, retailor}` ile ilana özel CV'yi PDF olarak üretir veya günceller |
| `POST /generated-cvs/{id}/regenerate` | `retailor=true`: güncel Ana CV'den yeniden uyarlar · `false`: mevcut metinle PDF'i yeniler |
| `GET /generated-cvs/{id}/pdf` | PDF'i önizleme için (`download=false`, inline) veya indirme için (`download=true`) döndürür |
| `DELETE /generated-cvs/{id}` | Yalnızca PDF'i ve kaydını siler |
| `GET /jobs` · `GET /jobs/{id}` | İlan listesi ve detayı |
| `GET /proxy` · `GET /proxy/stats` | Proxy havuzu durumu ve toplu istatistik |
| `POST /proxy` · `DELETE /proxy/{url}` | Havuza proxy ekleme / çıkarma (panelden yönetim) |
| `POST /proxy/{url}/validate` · `POST /proxy/health-check` | Tek proxy / tüm havuz sağlık kontrolü |
| `POST /proxy/{url}/toggle` · `PATCH /proxy/settings` | Etkinlik, rotasyon stratejisi, doğrudan bağlantı izni |
| `GET /health` · `GET /sources` | Sağlık durumu ve kaynak listesi |

## Güvenlik ve doğruluk kuralları

1. **Ana CV değişmezdir.** Eğitim, mezuniyet tarihi, unvan, proje, staj/iş deneyimi, sertifika ve
   teknik yetkinlikler uydurulamaz, abartılamaz veya değiştirilemez.
2. **Yalnızca gerçek vurgu.** Deneyim/proje/beceriler ilan anahtar kelimelerine göre yeniden
   sıralanır ve ifade edilir; bölüm bütünlüğü ve tarih doğruluğu korunur.
3. **Boşluk şeffaflığı.** Ana CV'de olmayan ilan gereksinimleri `gap_skills` olarak raporlanır;
   hiçbir koşulda uydurulmaz.
4. **İnsan onayı zorunluluğu.** `POST /approve-dispatch` çağrısı `approval_confirmed=true` ve
   güncel `content_fingerprint` olmadan dış gönderim yapmaz. Panelde onay kutusu işaretlenmeden
   gönderim düğmesi etkinleşmez.
5. **Çift denetimli CrowdAI çıktısı.** Modelin "eşleşti" dediği her yetkinlik Ana CV metninde
   doğrulanır; doğrulanamayanlar `gap_skills`’e taşınır. İçerik üretiminde doğrulama
   başarısızsa yerel deterministik üretime düşülür.
6. **Yalnızca yerel erişim.** Sunucu yalnızca `127.0.0.1`'i dinler. Tarayıcıda açık başka bir
   web sitesi API'yi kullanamaz: izinli arayüz adresleri dışından gelen istekler (`Origin`)
   ve tarayıcının "başka site" olarak işaretlediği değiştirici istekler `403` ile, yabancı
   `Host` başlıkları (DNS rebinding) `400` ile reddedilir. `CORS_ALLOW_ORIGINS` içindeki `*`
   yok sayılır; ek bir arayüz adresi gerekirse tam adres yazılır.
7. **Giriş zorunlu, veriler kişiye özel.** Giriş/kayıt dışındaki tüm uçlar oturum ister (`401`).
   Parolalar `scrypt` ile tuzlanarak özetlenir; oturum anahtarı `HttpOnly` ve `SameSite=Strict`
   çerezde tutulur, veritabanında yalnızca özeti saklanır; oturumlar 7 gün sonra sona erer.
   Art arda 5 hatalı giriş 15 dakika engellenir. Yönetim, proxy, outbox ve ortak toplama
   ayarları yalnızca geliştirici rolüne açıktır (`403`). Kullanıcıya ait kayıtlar başka bir
   hesaptan kimlik numarasıyla da açılamaz (`404`).
8. **Varsayılan olarak kapalı.** Canlı çekim (`SCRAPER_LIVE_ENABLED`), LinkedIn, gerçek e-posta
   (`EMAIL_MODE=smtp`), özel ağ ATS uç noktaları ve otomatik toplama zamanlayıcısı
   (`AUTO_COLLECT_ENABLED`) varsayılan olarak devre dışıdır.
9. **Seçim kararı doğrulanır.** Otomatik seçimde modelin `selected` kararı yerel puan eşiğini
   geçmiyorsa düşürülür; modelin yetenlik listeleri ve gerekçesi Ana CV'ye karşı denetlenir.
   Ayrıntılar için aşağıdaki "Otomatik ilan toplama" bölümüne bakınız.

## Otomatik ilan toplama ve yapay zekâ destekli seçim

Sistem artık ilanları **elle değil, periyodik olarak** toplayıp Referans Ana CV'ye göre
seçebilir. Zamanlayıcı FastAPI uygulamasının yaşam döngüsüne bağlıdır: uygulama açılınca
etkinse kendiliğinden devam eder, kapanırken durur.

| Yetenek | Nerede |
|---|---|
| Kaynak / sorgu / limit / periyot ayarları | `PUT /auto-collect` · panel "Otomasyon & E-posta" ekranı |
| Canlı çekim açık-kapalı | `AutoCollectConfig.live` — **canlı çekim için `SCRAPER_LIVE_ENABLED=true` da gerekir**; ortam anahtarı kapalıyken yalnızca kayıtlı ilanlar işlenir |
| Analiz ve seçim açık-kapalı | `AutoCollectConfig.analyze` / `.select` |
| Elle tetikleme | `POST /auto-collect/run` · panel "Şimdi Çalıştır" |
| Çalışma geçmişi | `GET /auto-collect/runs` · `scrape_runs` tablosu |
| Kalıcı ayarlar | `app_settings` tablosu (`auto_collect` anahtarı) |
| Seçim kararları | `job_selections` tablosu · `GET /selections` |

### Karar modeli

Her ilan `selected`, `review` veya `rejected` olarak sınıflandırılır:

* `selected` → uygun; panelde öne çıkarılır, ilan `skipped` olmaktan çıkar,
* `review` → kararsız; insan incelemesi bekler,
* `rejected` → uyumsuz; ilan `skipped` olarak işaretlenir (istenirse `apply=false` ile yalnızca
  kayıt tutulur).

Eşikler `min_score` ve `review_score` ile belirlenir: puan `min_score` üstündeyse `selected`,
`review_score` üstündeyse `review`, altındaysa `rejected`.

### Doğrulama katmanı (uydurma koruması)

1. **Sunulan ilan kümesi sınırı.** Model yalnızca sunucuda verilen `job_id` değerleri hakkında
   karar verebilir; listede olmayan kimlik yok sayılır.
2. **Eşik koruması.** Model `selected` dese bile yerel analiz puanı `min_score` altındaysa karar
   düşürülür; yerel puandan yüksek puanı `selected` ilan etmesi engellenir.
3. **Yetenlik doğrulaması.** Modelin `matched_skills` / `gap_skills` listeleri yerel analizin Ana
   CV'ye karşı doğruladığı maddelerle kesişir; model yeni yetkinlik uyduramaz.
4. **Gerekçe denetimi.** Model gerekçesi Ana CV'de bulunmayan bir yetkinlik içeriyorsa gerekçe
   düşürülür, yerine "doğrulanamadı" notu ve yerel analiz gerekçesi yazılır.
5. **Deterministik yedek.** CrowdAI yapılandırılmamışsa veya hata verirse kararlar yerel
   deterministik motorla (`deterministic-v1`) verilir; panelde hangi sağlayıcının kullanıldığı
   görünür.

## Proxy entegrasyonu

| Yetenek | Nerede |
|---|---|
| Proxy ekleme / çıkarma (çalışma zamanında) | `POST /proxy`, `DELETE /proxy/{url}` · panelde "Proxy ekle" |
| Adres normalizasyonu | `host:port`, `http://host:port`, `socks5://kullanici:sifre@host:port` |
| Sağlık kontrolü & tek proxy doğrulama | `POST /proxy/health-check`, `POST /proxy/{url}/validate` |
| Rotasyon stratejileri | `random`, `round_robin`, `least_failures` (`PROXY_ROTATION_STRATEGY`) |
| 403/429 otomatik rotasyonu | Engel yanıtında proxy devre dışı bırakılır, sıradaki denemede başka proxy kullanılır |
| Jitter + üstel backoff | `SCRAPER_MIN/MAX_DELAY_SECONDS`, `SCRAPER_BACKOFF_BASE_SECONDS` |
| IP sızıntısı koruması | `PROXY_ALLOW_DIRECT=false` → trafik yalnızca proxy üzerinden akar |
| Kalıcı istatistik & proxy listesi | `app_settings` tablosu (`PROXY_PERSIST_STATS=true`) |

Havuzdaki proxy'ler `PROXY_URLS` ortam değişkeninden **ve** panelden eklenenlerden birleşerek
oluşur; panelde eklenenler veritabanında saklanır ve yeniden başlatmada korunur. SOCKS proxy
desteklenebilir ancak ayrıca `pip install httpx-socks` gerekir (yoksa doğrulamada açık hata
mesajı verilir).

### Webshare entegrasyonu

Webshare hesabındaki proxy listesi sisteme iki kanaldan bağlanabilir:

1. **Ortam değişkeni (önerilen).** `.env` dosyasında:

   ```bash
   PROXY_URLS=http://<kullanici-adi>:<parola>@p.webshare.io:80
   PROXY_ALLOW_DIRECT=false
   ```

   `p.webshare.io` Webshare'in Backbone / Rotating Proxy Endpoint adresidir ve hesaptaki
   listenin tamamına tek bir giriş noktası olarak hizmet eder. Alternatif portlar:
   `1080`, `3128` veya `9999-29999` arası.

2. **Panel.** "Proxy & Kaynaklar → Proxy ekle" kutusuna tam adres yazılır
   (`http://kullanici:parola@p.webshare.io:80`); adres `app_settings` tablosunda saklanır ve
   yeniden başlatmada korunur.

| Webshare yeteneği | Sistemdeki karşılığı |
|---|---|
| Proxy listesi / Backbone adresi | Havuza tek giriş (`p.webshare.io:80`) |
| IP rotasyonu | Kullanıcı adına `-rotate` eklenir: `http://<kullanici>-rotate:<parola>@p.webshare.io:80` |
| Ülke hedefleme | Kullanıcı adına ülke kodu: `<kullanici>-tr-rotate` (desteklenen planlar) |
| Sticky oturum | Kullanıcı adına sayı: `<kullanici>-1234` |
| Kimlik doğrulama | `http://kullanici:parola@host:port` biçiminde havuza alınır |
| Engel (403/429) | Proxy devre dışı bırakılır, sıradaki denemede başka proxy seçilir |

**Güvenlik notları**

* `PROXY_ALLOW_DIRECT=false` iken trafik **hiçbir koşulda** doğrudan bağlantıya düşmez;
  kullanılabilir proxy yoksa istek hata ile sonlanır (IP sızıntısı olmaz).
* Proxy parolaları API yanıtlarında, panelde ve scraper loglarında maskelenir
  (`masked_url` alanı). Panel işlemleri (doğrula / kaldır / etkin-pasif) maskeli adresle
  yapılır; sunucu bunu gerçek havuz kaydına çözer (`ProxyPool.resolve`).
* `.env` dosyası `.gitignore` içindedir; kimlik bilgileri depoya girmez.
* **Ayar önceliği:** `PROXY_URLS` ve `PROXY_ALLOW_DIRECT` ortam değişkenleri **ilk kurulumda**
  temel değerleri belirler. Panelden yapılan değişiklikler `app_settings` tablosunda saklanır
  ve yeniden başlatmada **panel değerleri kazanır**. Ortam değişkenini değiştirdikten sonra
  etkinleştirmek için aynı ayarı panelden de güncellemeniz gerekir.

## Testler

```bash
.venv/bin/python -m pytest        # Windows: .\.venv\Scripts\python.exe -m pytest
```

245 test: yetenlik taksonomisi, deep link normalizasyonu, yerel/CrowdAI analiz ve halüsinasyon
denetimi, Ana CV bütünlüğü, grounding kayıtları, proxy havuzu (normalizasyon, rotasyon
stratejileri, doğrulama, kalıcılık, IP sızıntısı koruması), otomatik toplama yaşam döngüsü ve
seçim mantığı (eşik kovaları, uydurma koruması, `skipped` işaretleme), içerik tekilleştirme,
uçtan uca API + onay akışı, CV dosya biçimleri (TXT kodlamaları, Word şablon öğeleri, ODT, RTF,
şifreli PDF), Kariyer Kapısı Kariyer Özeti ve PDF üretimi (Türkçe karakter, önizleme/indirme,
yeniden başlatma sonrası erişim, yol güvenliği, silme). Testlerde yalnızca sentetik veri kullanılır.

## Klasör düzeni

```
cv-uygulama/
├── baslat.bat                 Tek tıkla kurulum + başlatma (Windows)
├── scripts/baslat.ps1         baslat.bat'ın çalıştırdığı PowerShell betiği
├── jobmatch/                  Backend (Python paketi)
│   ├── main.py                FastAPI uygulaması: router'lar, /docs, /openapi.json
│   ├── __main__.py            `python -m jobmatch` ile sunucuyu başlatır
│   ├── demo_data.py           Demo Ana CV ve demo ilanlar
│   ├── api/
│   │   ├── dependencies.py    Paylaşılan depo, scraper, toplayıcı, özet zamanlayıcısı
│   │   └── routers/           jobs, analysis, automation, tailoring, approval,
│   │                          digest, logs, base_cv, generated_cvs, system
│   ├── core/
│   │   ├── config.py          Ortam değişkeni ayarları (.env)
│   │   ├── models.py          Pydantic sözleşmesi (varlıklar + istek/yanıt gövdeleri)
│   │   ├── storage.py         SQLite depolama katmanı
│   │   └── utils.py           Metin/zaman/özet yardımcıları
│   ├── cv/
│   │   ├── parser.py          PDF/Word/ODT/RTF/metin CV ayrıştırma (Türkçe + İngilizce)
│   │   ├── kariyer_ozeti.py   Kariyer Kapısı "Kariyer Özeti" dökümü okuyucusu
│   │   ├── skills.py          Beceri taksonomisi ve eş anlamlılar
│   │   ├── analyzer.py        Eşleştirme analizi: match_score, matched/gap skills
│   │   ├── tailoring.py       İlana özel ATS CV + kapak yazısı + grounding denetimi
│   │   ├── pdf_export.py      ATS uyumlu PDF çıktısı (fpdf2, gömülü Unicode yazı tipi)
│   │   └── generated_cvs.py   Üretilen CV'ler: üretim, saklama, güvenli dosya yolu, silme
│   ├── sources/
│   │   ├── scraper.py         Çekim servisi: proxy, jitter, backoff, istek aralıkları, dedup
│   │   ├── html_sources.py    HTML kaynak adaptörleri (Kariyer.net, İŞKUR, İşin Olsun)
│   │   ├── api_sources.py     JSON API kaynakları (Jooble, Remotive, Arbeitnow, RemoteOK, Kariyer Kapısı)
│   │   ├── proxy_pool.py      Proxy havuzu: sağlık kontrolü, rotasyon, cooldown, maskeleme
│   │   └── deep_links.py      Başvuru bağlantısı normalizasyonu
│   ├── automation/
│   │   ├── collector.py       Periyodik toplama: çek → analiz et → seç
│   │   ├── selection.py       CV'ye uygunluğa göre seçim (seçildi / inceleme / elendi)
│   │   ├── digest.py          İstanbul saatine göre günlük e-posta özeti
│   │   └── dispatch.py        Onaylı aktarım: e-posta / ATS / manuel portal paketi
│   └── integrations/
│       └── crowdai.py         OpenAI uyumlu CrowdAI istemcisi
├── ui/                        React + TypeScript arayüz (Vite)
│   └── src/                   App, components/ (Dashboard, JobFeed, ReferenceCv, Studio,
│                              GeneratedCvs, Approval, Automation, ProxySettings), services/api.ts, types/
├── tests/                     pytest testleri
├── docs/DEGISIKLIKLER.md      Değişiklik notları
├── data/                      SQLite veritabanı, outbox ve generated_cvs/ PDF'leri (git'e girmez)
├── requirements.txt           Python bağımlılıkları
├── pyproject.toml             Proje bilgisi ve pytest ayarları
└── .env.example               Ayar şablonu (.env git'e girmez)
```

## CrowdAI hakkında

CrowdAI için herhangi bir kamuya açık LLM API dokümanı bulunmadığından istemci
**OpenAI uyumlu** olarak tasarlanmıştır: `POST {CROWDAI_BASE_URL}/chat/completions`,
`Authorization: Bearer {CROWDAI_API_KEY}`, yanıt `choices[0].message.content` içinden okunur.
Sağlayıcı adresi, model adı ve anahtar tamamen ortam değişkenlerinden gelir; hiçbir uç nokta
kodda sabitlenmemiştir. Anahtar yoksa ya da sağlayıcı hata verirse sistem
**deterministik yerel motor**a düşer ve panelde "yerel mod" olarak gösterir.
