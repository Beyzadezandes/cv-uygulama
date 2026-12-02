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
```

## Kurulum

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # ayarları düzenleyin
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

### API

```bash
.venv/bin/python -m uvicorn aktar_api:app --host 0.0.0.0 --port 8000
```

* Swagger UI: `http://localhost:8000/docs`
* OpenAPI: `http://localhost:8000/openapi.json`
* Kontrol paneli: `http://localhost:8000/`

## Veri modelleri

| Varlık | Alanlar |
|---|---|
| `base_cv` | `id, full_name, contact_info, summary, education, experience, projects, skills, certifications, languages, updated_at` |
| `job_postings` | `id, source, external_id, title, company, location, employment_type, description, apply_url, content_hash, status, created_at` |
| `job_analyses` | `id, job_id, match_score, matched_skills, gap_skills, fit_summary, recommended_action, created_at` |
| `tailored_applications` | `id, job_id, tailored_cv_text, tailored_cv_structured, cover_letter, grounding_audit, approval_status, approved_at` |
| `dispatch_logs` | `id, application_id, channel, recipient_or_endpoint, delivery_status, response_payload, dispatched_at` |

`status` değerleri: `new | analyzed | tailored | approved | submitted | skipped | error`
`recommended_action`: `strong_apply | tailor_and_review | skip`
`approval_status`: `pending | approved | rejected`
`channel`: `email | ats_api | manual_portal` · `delivery_status`: `queued | sent | failed`

## API uçları

| Uç | Açıklama |
|---|---|
| `POST /scrape` | Kaynaklardan ilan çeker, `content_hash` ile tekilleştirir, isteğe bağlı analiz yapar |
| `POST /analyze` | Ana CV'ye göre `match_score` / `gap_skills` / `recommended_action` üretir |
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
   (`EMAIL_MODE=smtp`) ve özel ağ ATS uç noktaları varsayılan olarak devre dışıdır.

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

## Testler

```bash
.venv/bin/python -m pytest tests -q
```

99 test: yetenlik taksonomisi, deep link normalizasyonu, yerel/CrowdAI analiz ve halüsinasyon
denetimi, Ana CV bütünlüğü, grounding kayıtları, proxy havuzu (normalizasyon, rotasyon
stratejileri, doğrulama, kalıcılık, IP sızıntısı koruması), içerik tekilleştirme ve uçtan uca
API + onay akışı.

## Klasör düzeni

```
aktar_api.py         FastAPI uygulaması (router'lar, /docs, /openapi.json)
api/routers/         jobs, analysis, tailoring, approval, logs, base_cv, system, legacy
config.py            Ortam değişkeni ayarları
models.py            Pydantic sözleşmesi (5 varlık + istek/yanıt gövdeleri)
storage.py           SQLite depolama katmanı
Scraper.py           Proxy + jitter + backoff + retry + dedup çekim servisi
job_sources.py       Kaynak adaptörleri (JSON-LD + CSS seçici)
proxy_pool.py        Proxy havuzu (sağlık kontrolü, rotasyon, cooldown)
crowdai_client.py    OpenAI uyumlu CrowdAI istemcisi (JSON modu, retry)
cv_analyzer.py       Analiz: match_score, matched_skills, gap_skills, fit_summary
matcher_cv.py        ATS CV + kapak yazısı + grounding_audit + bütünlük denetimi
deep_links.py        apply_url normalizasyonu ve takip meta verisi
dispatch.py          E-posta / ATS / manuel portal aktarımı
reference_cv.py      Referans Ana CV metin ⇄ yapılandırılmış model
seed_data.py         Demo Ana CV ve demo ilanlar
ui/                  React + TypeScript kontrol paneli (5 sekme)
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
