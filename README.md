# JobMatch & ATS Otomasyon

Kariyer.net, LinkedIn, İŞKUR, Kariyer Kapısı ve İşin Olsun kaynaklarından ilan toplayan;
CrowdAI ile eşleştirme analizi yapan; **değişmez Referans Ana CV** temelinde ilana özel
ATS uyumlu özgeçmiş ve kapak yazısı üreten; dış gönderimi yalnızca **insan onayı** sonrası
gerçekleştiren uçtan uca otomasyon mimarisi.

```
┌──────────────┐   ┌───────────────┐   ┌──────────────────┐   ┌──────────────────┐
│ Scraper.py   │──▶│ cv_analyzer   │──▶│  matcher_cv      │──▶│  aktar_api.py    │
│ proxy+jitter │   │ CrowdAI/yerel │   │ ATS CV + kapak   │   │  onay + aktarım  │
│ backoff+dedup│   │ match_score   │   │ grounding_audit  │   │  /docs, /logs    │
└──────────────┘   │ gap_skills    │   └──────────────────┘   └──────────────────┘
                   └───────────────┘            ▲
                                             │
                              Referans Ana CV (değişmez referans)

   ┌───────────────┐   ┌────────────────────────────────────────────────────────┐
   │ collector.py  │──▶│ selection.py  (selected / review / rejected)          │
   │ periyodik     │   │ CrowdAI gerekçesi + yerel eşik/yetenlik doğrulaması    │
   │ zamanlayıcı   │   └────────────────────────────────────────────────────────┘
   └───────────────┘
```

## Kurulum

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # ayarları düzenleyin
```

Kısayol komutlar:

```bash
make setup     # sanal ortam + panel bağımlılıkları
make build     # React panelini derler (ui/dist)
make serve     # API + paneli 8000 portunda başlatır
make test      # tüm backend testleri
```

### Arayüz (React + TypeScript)

```bash
cd ui
npm install
npm run build                 # ui/dist üretir; FastAPI bunu "/" adresinden servis eder
```

Geliştirme sırasında arayüzü ayrı çalıştırmak için:

```bash
cd ui && npm run dev           # http://localhost:5173 (FastAPI'ye proxy'ler)
```

> **Önemli:** `ui/dist` bilinçli olarak Git'e dâhil edilmez. `git pull` sonrası panel
> **otomatik olarak güncellenmez**; sunucu başlatıldığında `ui_build.py` derlemeyi
> **arka planda** yeniden üretir (Node.js 18+ gerekir). Derleme sürerken API normal çalışır,
> panel sayfası "Arayüz derleniyor" bilgisini gösterip kendini yeniler. Node yoksa şablon
> yedek paneli sunulur; tam paneli elle derlemek için: `cd ui && npm ci && npm run build`.

### API

```bash
.venv/bin/python serve.py 8000          # IPv4 + IPv6 (önerilen)
.venv/bin/python -m uvicorn aktar_api:app --host 0.0.0.0 --port 8000   # yalnızca IPv4
```

`serve.py` hem `0.0.0.0` hem `[::]` üzerinde dinler. Sandbox ve container ortamlarında
`localhost` hem `127.0.0.1` hem `::1` adresine çözülür; yalnızca IPv4'e bağlı bir sunucuya
IPv6 öncelikli bir istemci (ör. preview/proxy tüneli) bağlanamaz ve tarayıcıya 404/502 görünür.

* Swagger UI: `http://localhost:8000/docs`
* OpenAPI: `http://localhost:8000/openapi.json`
* Kontrol paneli: `http://localhost:8000/`
* Panel teşhisi: `http://localhost:8000/diagnostics` (origin, sürüm, son istekler)

### "Not Found" hatası ve panel/backend eşleşmesi

Panel bir uç çağırdığında 404 alırsa ekranda kırmızı bir uyarı çıkar. Bu genellikle
**panelin derlemesinin backend'den eski olmasından** kaynaklanır (derleme çıktısı Git'te
bulunmadığı için `git pull` sonrası yenilenmez). Belirtiler ve çözüm:

| Belirti | Neden | Çözüm |
| --- | --- | --- |
| Sayfa "Arayüz derleniyor" diyor, birkaç saniye sonra panel geliyor | `ui/dist` yok/bayattı; sunucu arka planda derliyor | Bekleyin; derleme bitince panel açılır |
| Sayfa "Arayüz derlenemedi" diyor | Node.js yok veya `npm ci` başarısız | `cd ui && npm ci && npm run build` (Node.js 18+), sonra sunucuyu yeniden başlatın |
| Şablon yedek paneli açılıyor | React derlemesi yok; yedek panel API ile çalışır | Aynı derleme komutu |
| Panelde "Demo Aday" gibi örnek veriler, üstte kırmızı uyarı | Backend'e ulaşılamıyor; panel **mock veriyle** çalışıyor | Sunucuyu yeniden başlatın; `cd ui && npm ci && npm run build` |
| Hata mesajı `Not Found (404 · GET /base-cv)` | Backend'de o uç yok (panel bayat) | Aynı derleme komutu |
| Kenar çubuğunda `panel <commit>` ile `sürüm <build>` farklı | Panel ve backend farklı sürümde | Paneli yeniden derleyip sunucuyu yeniden başlatın |

Tanılamak için:

```bash
curl -s http://localhost:8000/diagnostics | python3 -m json.tool
```

Bu çıktı; panelin hangi origin'de açıldığını, son istekleri, **kayıtlı uçların tam
listesini**, panel derlemesinin bayat olup olmadığını ve panel/backend commit
uyuşmasını gösterir. Paneldeki **Teşhis Bilgisi** düğmesi de aynı çıktıyı üretir.

Bilinmeyen bir uç çağrıldığında backend artık düz "Not Found" yerine istenen yolu,
metodu ve yakın uç önerilerini döndürür (`method`, `path`, `suggestions`, `hint`).

## Veri modelleri

| Varlık | Alanlar |
|---|---|
| `base_cv` | `id, full_name, contact_info, summary, education, experience, projects, skills, certifications, languages, updated_at` |
| `job_postings` | `id, source, external_id, title, company, location, employment_type, description, apply_url, content_hash, status, created_at` |
| `job_analyses` | `id, job_id, match_score, matched_skills, gap_skills, fit_summary, recommended_action, created_at` |
| `job_selections` | `id, job_id, verdict, match_score, rank, reasons, matched_skills, gap_skills, provider, model, created_at` |
| `scrape_runs` | `id, started_at, finished_at, mode, sources, query, requested, fetched, inserted, duplicates, errors, status, trigger, analyzed, selected` |
| `tailored_applications` | `id, job_id, tailored_cv_text, tailored_cv_structured, cover_letter, grounding_audit, approval_status, approved_at` |
| `dispatch_logs` | `id, application_id, channel, recipient_or_endpoint, delivery_status, response_payload, dispatched_at` |

`status` değerleri: `new | analyzed | tailored | approved | submitted | skipped | error`
`recommended_action`: `strong_apply | tailor_and_review | skip`
`approval_status`: `pending | approved | rejected`
`channel`: `email | ats_api | manual_portal` · `delivery_status`: `queued | sent | failed`
`verdict`: `selected | review | rejected` · `trigger`: `manual | auto | selection`

## API uçları

| Uç | Açıklama |
|---|---|
| `POST /scrape` | Kaynaklardan ilan çeker, `content_hash` ile tekilleştirir, isteğe bağlı analiz yapar |
| `POST /analyze` | Ana CV'ye göre `match_score` / `gap_skills` / `recommended_action` üretir |
| `POST /select-jobs` | Toplanan ilanları Ana CV'ye uygunluğa göre `selected / review / rejected` olarak seçer |
| `GET /selections` · `GET /selections/{job_id}` | Seçim kararları listesi / tek ilan kararı |
| `GET /auto-collect` · `PUT /auto-collect` | Otomatik toplama durumu ve kalıcı ayarlar (zamanlayıcıyı başlatır/durdurur) |
| `POST /auto-collect/run` · `GET /auto-collect/runs` | Toplama + analiz + seçim döngüsünü elle çalıştırır / çalışma geçmişi |
| `POST /tailor` | İlana özel ATS CV + kapak yazısı + `grounding_audit` üretir |
| `POST /approve-dispatch` | Onay doğrulaması ve e-posta / ATS / manuel portal aktarımı |
| `GET /logs` | Aktarım logları · `GET /logs/scraper` scraper logları |
| `GET /base-cv` · `PUT /base-cv` | Referans Ana CV okuma / güncelleme |
| `GET /jobs` · `GET /jobs/{id}` | İlan listesi ve detayı |
| `GET /proxy` · `GET /proxy/stats` | Proxy havuzu durumu ve toplu istatistik |
| `POST /proxy` · `DELETE /proxy/{url}` | Havuza proxy ekleme / çıkarma (panelden yönetim) |
| `POST /proxy/{url}/validate` · `POST /proxy/health-check` | Tek proxy / tüm havuz sağlık kontrolü |
| `POST /proxy/{url}/toggle` · `PATCH /proxy/settings` | Etkinlik, rotasyon stratejisi, doğrudan bağlantı izni |
| `GET /health` · `GET /sources` | Sağlık durumu ve kaynak listesi |
| `GET /diagnostics` | Panel bağlantı teşhisi: origin, sürüm ve son istekler |

Önceki sürüm uçları geriye dönük uyum için korunmuştur:
`GET /api/info`, `POST /api/cv-dosya-yukle`, `POST /api/ilanlari-senkronize-et`,
`POST /api/ilan-ozel-cv`.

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
6. **Varsayılan olarak kapalı.** Canlı çekim (`SCRAPER_LIVE_ENABLED`), LinkedIn, gerçek e-posta
   (`EMAIL_MODE=smtp`), özel ağ ATS uç noktaları ve otomatik toplama zamanlayıcısı
   (`AUTO_COLLECT_ENABLED`) varsayılan olarak devre dışıdır.
7. **Seçim kararı doğrulanır.** Otomatik seçimde modelin `selected` kararı yerel puan eşiğini
   geçmiyorsa düşürülür; modelin yetenlik listeleri ve gerekçesi Ana CV'ye karşı denetlenir.
   Ayrıntılar için aşağıdaki "Otomatik ilan toplama" bölümüne bakınız.

## Otomatik ilan toplama ve yapay zekâ destekli seçim

Sistem artık ilanları **elle değil, periyodik olarak** toplayıp Referans Ana CV'ye göre
seçebilir. Zamanlayıcı FastAPI uygulamasının yaşam döngüsüne bağlıdır: uygulama açılınca
etkinse kendiliğinden devam eder, kapanırken durur.

| Yetenek | Nerede |
|---|---|
| Kaynak / sorgu / limit / periyot ayarları | `PUT /auto-collect` · panel "Otomatik Toplama & AI Seçim" sekmesi |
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

2. **Panel.** "Proxy & Scraper Ayarları → Proxy ekle" kutusuna tam adres yazılır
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
.venv/bin/python -m pytest tests -q
```

118 test: yetenlik taksonomisi, deep link normalizasyonu, yerel/CrowdAI analiz ve halüsinasyon
denetimi, Ana CV bütünlüğü, grounding kayıtları, proxy havuzu (normalizasyon, rotasyon
stratejileri, doğrulama, kalıcılık, IP sızıntısı koruması), otomatik toplama yaşam döngüsü ve
seçim mantığı (eşik kovaları, uydurma koruması, `skipped` işaretleme), içerik tekilleştirme ve
uçtan uca API + onay akışı.

## Klasör düzeni

```
aktar_api.py         FastAPI uygulaması (router'lar, /docs, /openapi.json, /diagnostics)
serve.py             Dual-stack (IPv4 + IPv6) başlatıcı
api/routers/         jobs, analysis, automation, tailoring, approval, logs, base_cv, system, legacy
config.py            Ortam değişkeni ayarları
models.py            Pydantic sözleşmesi (varlıklar + istek/yanıt gövdeleri)
storage.py           SQLite depolama katmanı
Scraper.py           Proxy + jitter + backoff + retry + dedup çekim servisi
job_sources.py       Kaynak adaptörleri (JSON-LD + CSS seçici)
proxy_pool.py        Proxy havuzu (sağlık kontrolü, rotasyon, cooldown)
crowdai_client.py    OpenAI uyumlu CrowdAI istemcisi (JSON modu, retry)
cv_analyzer.py       Analiz: match_score, matched_skills, gap_skills, fit_summary
selection.py         CV'ye uygunluğa göre ilan seçimi (CrowdAI + yerel doğrulama)
collector.py         Otomatik toplama zamanlayıcısı (çekim → analiz → seçim)
matcher_cv.py        ATS CV + kapak yazısı + grounding_audit + bütünlük denetimi
deep_links.py        apply_url normalizasyonu ve takip meta verisi
dispatch.py          E-posta / ATS / manuel portal aktarımı
reference_cv.py      Referans Ana CV metin ⇄ yapılandırılmış model
seed_data.py         Demo Ana CV ve demo ilanlar
ui/                  React + TypeScript kontrol paneli (6 sekme)
templates/index.html  Eski tek dosya panel (yedek)
docs/LOVABLE_PROMPT.md  Lovable promptu (kopyalanabilir)
```

## CrowdAI hakkında

CrowdAI için herhangi bir kamuya açık LLM API dokümanı bulunmadığından istemci
**OpenAI uyumlu** olarak tasarlanmıştır: `POST {CROWDAI_BASE_URL}/chat/completions`,
`Authorization: Bearer {CROWDAI_API_KEY}`, yanıt `choices[0].message.content` içinden okunur.
Sağlayıcı adresi, model adı ve anahtar tamamen ortam değişkenlerinden gelir; hiçbir uç nokta
kodda sabitlenmemiştir. Anahtar yoksa ya da sağlayıcı hata verirse sistem
**deterministik yerel motor**a düşer ve panelde "yerel mod" olarak gösterir.
