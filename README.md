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
| `GET /proxy` · `POST /proxy/health-check` | Proxy havuzu durumu |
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

## Testler

```bash
.venv/bin/python -m pytest tests -q
```

62 test: yetenlik taksonomisi, deep link normalizasyonu, yerel/CrowdAI analiz ve halüsinasyon
denetimi, Ana CV bütünlüğü, grounding kayıtları, proxy rotasyonu/backoff, içerik tekilleştirme
ve uçtan uca API + onay akışı.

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
