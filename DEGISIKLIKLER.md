# Yapılan düzeltmeler

## Neden ilan çekmiyordu
1. `.env.example` içinde `PROXY_ALLOW_DIRECT=false` + boş `PROXY_URLS` → havuzda proxy yokken **hiçbir istek atılamıyordu**. Varsayılan `true` yapıldı, açıklandı.
2. Canlı çekim, otomatik toplama ve paneldeki "canlı" anahtarı varsayılan kapalıydı; `.env.example` artık çalışan değerlerle geliyor.
3. Kaynak adaptörlerinin CSS seçicileri tahmindi ve siteler JS ile yüklendiği/engellediği için 0 ilan dönüyordu. **JSON API kaynakları** eklendi (`job_apis.py`: Jooble/Türkiye, Remotive, Arbeitnow, RemoteOK) ve HTML için genel bağlantı yedeği eklendi.
4. `.env` içindeki `*_SEARCH_URL` değerleri hiç kullanılmıyordu; artık kullanılıyor.

## Backend hataları
- **Yetim ilan hatası:** `scrape()` veritabanında zaten olan ilanları da yeni kimlikle döndürüyordu; otomatik toplayıcı bunları analiz etmeye çalışınca `FOREIGN KEY constraint failed` ile tur çöküyordu. Artık yalnızca gerçekten eklenen ilanlar döner.
- Tekilleştirme yalnızca `content_hash` ile yapılıyordu (açıklama değişince aynı ilan tekrar eklenirdi); artık (kaynak + dış kimlik) önce kontrol ediliyor ve detay sayfası çekilmeden önce.
- `SCRAPER_DETAIL_FETCH_LIMIT` yalnızca açık/kapalı anahtar gibi davranıyordu (her ilan için ayrı sayfa isteği); gerçek üst sınır oldu.
- Zamanlayıcı ilk turu bir tam periyot sonra çalıştırıyordu; artık etkinleşince ~5 sn sonra çalışıyor.
- Analiz bekleyen kayıtlı ilanlar (status=`new`) hiç işlenmiyordu; artık her turda işleniyor.
- Otomatik seçim, kullanıcının ilerlettiği (`tailored/approved/submitted`) ilanı `skipped` yapabiliyordu; artık dokunmuyor.
- Elle ve zamanlanmış turlar üst üste binebiliyordu; kilit eklendi.
- Seçim hatası sessizce yutuluyordu; artık çalışma raporuna yazılıyor.
- `PUT /base-cv` demo bayrağını temizlemiyordu; demo CV ile analiz yapılırken artık uyarı veriliyor, demo CV'den arama terimi türetilmiyor.
- 404 gibi kalıcı hatalar boşuna yeniden deneniyordu; `Retry-After` başlığı dikkate alınıyor.

## Yeni
- Arama terimi boşsa CV'den türetilir (son unvan + ilk iki beceri).
- HTML kaynaklarında `robots.txt` kontrolü (`SCRAPER_RESPECT_ROBOTS`, varsayılan açık).
- API anahtarı loglarda/hata mesajlarında maskelenir.
- Testler: `tests/test_job_apis.py` ve `test_scraper.py` / `test_automation.py` içine regresyon testleri.

## İkinci tur (aktarım / onay / durum yönetimi)
- `POST /analyze` yeniden analizde `tailored/approved/submitted/skipped` ilanları `analyzed` durumuna geri düşürüyordu; artık yalnızca `new` ilan `analyzed` olur.
- `POST /tailor` (yeniden üretim) `submitted` ilanı `tailored` durumuna geri düşürüyordu; artık düşürmez.
- `POST /approve-dispatch`: outbox'a kaydedilen veya manuel portal için kuyruğa alınan başvuru "submitted" sayılıyordu (gerçekte gönderilmemişti). Artık yalnızca `sent` olunca `submitted`, kuyruktakiler `approved` olur.
- E-posta: `Date` başlığı ISO biçimindeydi (RFC 5322 dışı, bazı sunucularca reddedilir) → düzeltildi; `Message-ID` artık gerçekten üretiliyor; port 465 için `SMTP_SSL` desteği eklendi.
- Tüm modüllerde tanımsız isim taraması yapıldı (temiz); arayüzün çağırdığı tüm uçların backend'de karşılığı doğrulandı.

## Üçüncü tur (gerçek zamanlı entegrasyon)
- **Arayüz sahte veri gösteriyordu:** `App.tsx` açılışta ve bağlantı koptuğunda `MOCK_*` ilanlarını gösteriyordu; bu yüzden gerçek ilanlar gelse bile "demo" görünüyordu. Sahte veri tamamen kaldırıldı; backend yoksa açık bir uyarı çıkar ve panel kendiliğinden yeniden bağlanır.
- **Canlı yenileme:** panel 30 sn'de bir ilanları/kaynakları/sağlığı, Otomasyon sekmesi 20 sn'de bir çalışma geçmişini yeniler (sekme gizliyken durur).
- **Demo ilanlar her açılışta yeniden yükleniyordu:** artık yalnızca ilk kurulumda (`demo_seeded`); gerçek ilan gelince otomatik silinir (`AUTO_PURGE_DEMO`).
- **Veritabanı güncelleme:** bilinen ilanlar değişmişse yerinde güncellenir (`refresh_job_from_source`); `last_seen_at` / `updated_at` sütunları; eski veritabanları açılışta otomatik göç ettirilir. Boş değerler dolu alanı ezmez.
- **Yeniden analiz hatası (bu turda bulundu ve düzeltildi):** ilan içeriği değişince analiz yenilenmiyordu. `content_hash` kimlik özeti olduğu için açıklama değişince değişmiyordu; ayrıca zaman damgaları saniye hassasiyetindeydi. Analize `job_hash` (başlık+şirket+yer+açıklama parmak izi) eklendi.
- **Kaynak sınırlarına saygı:** kaynak başına asgari aralık, bellek + kalıcı önbellek, tek istekle birden çok sorgu (Arbeitnow/RemoteOK).
- **Proxy yedeği:** doğrudan bağlantı engellenince/sınırlanınca otomatik proxy denemesi; her adım çalışma raporunun `notes` alanında.
- **Raporlama:** çalışma geçmişinde "Güncellenen" sütunu ve notlar; `GET /sources` artık kaynak başına ilan sayısı, son çekim zamanı ve asgari aralığı döndürür.
- Yeni testler: `tests/test_realtime.py` (11 test).

