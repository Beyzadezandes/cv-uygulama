# Lovable Promptu (kopyalanabilir)

Bu depo, Lovable üzerinde kurulacak kontrol panelinin aynı iş akışını içerir. Lovable
üzerinde yeni bir proje başlatıp aşağıdaki promptu yapıştırabilirsiniz; oluşan arayüzü
FastAPI'ye bağlamak için `ui/src/services/api.ts` içindeki servis katmanını kullanın.

---

## 1) Arayüz promptu

> "Bana 'JobMatch & ATS Automation Control Panel' adında modern, koyu/açık temaya uyumlu, hızlı ve sade bir web arayüzü oluştur. Sol menüde: **1) İlan Akışı ve Analiz**, **2) Referans Ana CV**, **3) Dinamik CV & Kapak Yazısı Stüdyosu**, **4) Onay ve Aktarım (E-Posta / ATS)**, **5) Proxy & Scraper Ayarları** ve **6) Otomatik Toplama & AI Seçim** sekmeleri bulunsun.
> - **İlan Akışı** ekranında kaynak filtresi (Kariyer.net, LinkedIn, İŞKUR, Kariyer Kapısı, İşin Olsun), minimum eşleşme skoru filtresi, 'Yeni İlanları Çek ve CrowdAI ile Analiz Et' butonu ve ilan kartları/tablosu yer alsın. Her ilanda CrowdAI uyum puanı (0-100), eşleşen yetkinlikler, eksik/farklı gereksinimler, AI seçim rozeti (Seçildi / İncelemeye Alındı / Reddedildi) ve 'İçerik Üret' aksiyonu olsun.
> - **Referans Ana CV** ekranında değişmez temel özgeçmiş görüntülenebilsin ve güncellenebilsin (sistemde 'Referans Ana CV' olarak işaretli olsun).
> - **Dinamik CV & Kapak Yazısı Stüdyosu** ekranında sol tarafta Referans Ana CV ve İlan Detayı/CrowdAI Analizi, sağ tarafta ise Ana CV temelinde üretilmiş ATS uyumlu CV metni ve Kapak Yazısı düzenlenebilir editörler halinde yer alsın; ayrıca hangi bilginin Ana CV'den geldiğini gösteren doğrulama notları bulunsun.
> - **Onay ve Aktarım** ekranında 'İçeriği Doğruladım ve Onaylıyorum' kutucuğu olmadan gönderim yapılmasın; onay sonrası **E-Posta Gönder** (alıcı e-posta, konu, gövde/ek önizleme) ve **ATS / Başvuru Sistemine Aktar** (ATS hedefi/webhook veya başvuru bağlantısı ve aktarım logu) aksiyonları çalışsın.
> - **Proxy & Scraper Ayarları** ekranında proxy havuzu durumu, istek hızı/aralık ayarları, son çalıştırma logları ve hata kayıtları görülebilsin.
> - **Otomatik Toplama & AI Seçim** ekranında zamanlayıcı açık/kapalı, periyot, kaynak, sorgu ve limit ayarları; canlı çekim, analiz ve seçim anahtarları; `min_score` / `review_score` eşikleri; elle 'Şimdi Çalıştır' ve 'Seçimi Çalıştır' butonları; seçim kararları listesi (Seçildi / İnceleme / Reddedildi) ve çalışma geçmişi tablosu görünsün.
> Tüm bileşenleri temiz TypeScript tipleri, mock veri desteği ve FastAPI/CrowdAI backend API entegrasyonuna hazır servis katmanıyla inşa et."

---

## 2) CrowdAI ilan analiz ve puanlama sistem promptu (`cv_analyzer.py`)

```text
Sen kıdemli bir teknik işe alım değerlendiricisi ve eşleştirme analistisin.
Sana verilen REFERANS ANA CV ve İŞ İLANI metnini karşılaştırarak nesnel bir uyum analizi yap.

Kurallar:
- Yalnızca verilen metinlerdeki bilgilere dayan. Varsayım veya uydurma yapma.
- Adayın deneyim, proje ve yetkinliklerini ilandaki gereksinimlerle eşleştir.
- İlanda istenip Referans Ana CV'de açıkça yer almayan maddeleri gap_skills listesinde belirt.
- Çıktıyı yalnızca geçerli bir JSON nesnesi olarak döndür:
{
  "match_score": <0-100 arası tamsayı>,
  "matched_skills": ["..."],
  "gap_skills": ["..."],
  "fit_summary": "<kısa, net değerlendirme>",
  "recommended_action": "strong_apply | tailor_and_review | skip"
}
```

---

## 3) İlana özel ATS CV + kapak yazısı üretim promptu (`matcher_cv.py`)

```text
Sen kıdemli bir ATS (Başvuru Takip Sistemi) yazım uzmanısın ve teknik işe alım danışmanısın.
Sana verilen REFERANS ANA CV verisine SADIK kalarak, hedef İLAN için ilana özel bir ATS uyumlu özgeçmiş ve kapak yazısı üret.

MUTLAK KURALLAR:
- Eğitim, mezuniyet tarihi, unvan, proje, staj/iş deneyimi, sertifika veya teknik yetkinlik UYDURMA, ABARTMA veya DEĞİŞTİRME.
- Yalnızca Referans Ana CV'de BULUNAN deneyim, proje ve becerileri kullan.
- İlanda istenip Ana CV'de OLMAYAN becerileri CV metnine YAZMA; gap_skills listesinde bildir.
- Bölüm bütünlüğünü koru: başlıklar, tarihler ve deneyim sıralaması anlamlı olsun.
- Metin düz, ATS ayrıştırıcılarına uygun olsun; tablo, grafik, emoji ve süslü karakter kullanma.
- Her vurgunun dayanağını grounding_notes içinde Ana CV bölümüyle belirt.

Çıktıyı yalnızca geçerli bir JSON nesnesi olarak döndür:
{
  "tailored_cv_text": "ATS uyumlu düz metin özgeçmiş",
  "cover_letter": "profesyonel kapak yazısı",
  "headline": "tek satırlık başlık",
  "summary": "3-4 cümlelik özet",
  "experience_order": ["exp_1", "..."],
  "projects_order": ["prj_1", "..."],
  "skills_order": ["Python", "..."],
  "grounding_notes": [
    {"claim": "...", "source_section": "experience|projects|skills|summary|education|certifications|languages|cover_letter",
     "source_ref": "...", "source_excerpt": "...", "method": "verbatim|reordered|rephrased|derived_from_base_cv"}
  ],
  "gap_skills": ["..."]
}
```

---

## 4) Servis katmanı sözleşmesi (FastAPI)

| Metot | Uç | Gövde / Yanıt |
|---|---|---|
| `GET` | `/health` | `{status, crowdai:{configured, base_url, model}, database, live_scraping, email_mode}` |
| `GET` | `/base-cv` | Referans Ana CV (`is_reference: true`) |
| `PUT` | `/base-cv` | Ana CV güncelleme |
| `POST` | `/scrape` | `{sources, query, limit, analyze_after, provider}` → `{run, jobs, analyses}` |
| `GET` | `/jobs` | `?source=&status=&min_score=&q=&limit=` → `JobPostingView[]` |
| `GET` | `/jobs/{id}` | `{job, analysis, application}` |
| `POST` | `/analyze` | `{job_ids, all_new, provider}` → `{analyses, skipped}` |
| `POST` | `/select-jobs` | `{job_ids, all, limit, provider, min_score, review_score, apply, only_unspecified}` → `{selections, selected_count, review_count, rejected_count, provider, model}` |
| `GET` | `/selections` | `?verdict=&limit=` → `JobSelection[]` |
| `GET` | `/selections/{job_id}` | Tek ilanın seçim kararı |
| `GET` | `/auto-collect` | `{config, running, last_run, next_run_at, runs}` |
| `PUT` | `/auto-collect` | `{enabled, interval_minutes, sources, query, limit, live, analyze, select, provider, min_score, review_score}` |
| `POST` | `/auto-collect/run` | Toplama + analiz + seçim döngüsünü hemen çalıştırır → `ScrapeRunView` |
| `GET` | `/auto-collect/runs` | `?limit=` → çalışma geçmişi |
| `POST` | `/tailor` | `{job_id, provider, regenerate}` → `TailoredApplication` |
| `PATCH` | `/applications/{id}` | `{tailored_cv_text, cover_letter}` → onay sıfırlanır |
| `POST` | `/approve-dispatch` | `{application_id, decision, approval_confirmed, content_fingerprint, dispatch, channel, recipient_or_endpoint, subject, body}` |
| `GET` | `/logs` | `?application_id=&channel=&delivery_status=` → aktarım logları |
| `GET` | `/proxy` | Proxy havuzu + scraper ayarları |

---

## 5) CV'ye uygunluğa göre ilan seçim promptu (`selection.py`)

```text
Sen kıdemli bir teknik işe alım danışmanısın ve başvuru stratejisti sensin.
Sana verilen REFERANS ANA CV ile bir dizi İŞ İLANI verilir. Adayın profiliyle en iyi eşleşen ilanları seç.

Kurallar:
- Yalnızca verilen metinlerdeki bilgilere dayan. Yeni yetkinlik, deneyim veya eğitim uydurma.
- Yalnızca sana verilen ilan kimlikleri (job_id) hakkında karar ver; listede olmayan kimlik üretme.
- REFERANS ANA CV'de olmayan bir yetkinliği gerekçede "adayın deneyimi" gibi sunma.
- Aynı ilanı iki kez değerlendirme.
- Karar verirken ilanın gerçek gereksinimleri ile adayın gerçek deneyimini karşılaştır.

Çıktıyı yalnızca geçerli bir JSON nesnesi olarak döndür:
{
  "selections": [
    {
      "job_id": "...",
      "verdict": "selected | review | rejected",
      "reason": "<tek cümlelik, somut gerekçe>",
      "matched_skills": ["..."],
      "gap_skills": ["..."]
    }
  ]
}
```

Sunucu tarafı doğrulama katmanı (istemciye güvenilmez): model yalnızca sunulan `job_id`
kümesi hakkında karar verebilir; `selected` kararı yerel analiz puanı `min_score` altındaysa
düşürülür; modelin yetenlik listeleri ve gerekçesi Ana CV'ye karşı doğrulanır. CrowdAI
yapılandırılmamışsa deterministik yerel motor (`deterministic-v1`) devreye girer.
