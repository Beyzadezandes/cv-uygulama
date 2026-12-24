# Kariyerizin — Güvenlik Testi Raporu (17 Aralık 2026)

Uygulama, gerçek bir sunucu örneğine (izole veritabanı kopyası, yalnızca bu bilgisayar) karşı
saldırgan gözüyle denendi. Bulunan açıklar kapatıldı ve her biri için kalıcı otomatik test yazıldı
(`tests/test_security_hardening.py`). Tüm backend testleri: **434 geçti**.

## Özet

| # | Saldırı | Sonuç |
|---|---|---|
| 1 | Oturumsuz erişim (82 API ucunun tamamı tek tek denendi) | Güvenli: hepsi `401` |
| 2 | Sahte `Host` başlığı (DNS rebinding) | Güvenli: `400` |
| 3 | Başka siteden istek (CSRF, yabancı `Origin`) | Güvenli: `403` |
| 4 | SQL enjeksiyonu (giriş formu, yol ve sorgu parametreleri) | Güvenli: tüm sorgular parametreli |
| 5 | Oturum çerezi çalma (XSS ile) | Güvenli: `HttpOnly`, `SameSite=Strict`, yayında `Secure` |
| 6 | Güvenlik başlıkları | Güvenli: CSP (`script-src 'self'`), `nosniff`, `X-Frame-Options`, `Referrer-Policy` |
| 7 | Yol geçişi (`../.env`, veritabanı dosyası) | Güvenli: okunamıyor |
| 8 | Kayıtta `role=admin` göndererek yetki yükseltme | Güvenli: yok sayılıyor |
| 9 | Normal kullanıcının yönetici uçlarına erişimi | Güvenli: `403` |
| 10 | Başka kullanıcının CV / PDF verisini okuma veya silme (IDOR) | Güvenli: `404` |
| 11 | Dosya yükleme: 11 MB dosya, zip bombası (300 MB'a açılan .docx), XXE, `../` dosya adı | Güvenli |
| 12 | Kalıcı XSS (CV alanlarına `<script>`) | Güvenli: React kaçışlıyor, CSP satır içi betiği engelliyor |
| 13 | Kaba kuvvet parola denemesi | Güvenli: 5 hatalı denemeden sonra `429` (15 dk) |
| 14 | OAuth açık yönlendirme | Güvenli |
| 15 | Hata mesajlarında iç bilgi sızıntısı | Güvenli: yığın izi dönmüyor |
| 16 | Çıkıştan sonra eski oturum çereziyle erişim | Güvenli: `401` |
| 17 | **Çok büyük istek gövdesi (hizmet engelleme)** | **AÇIKTI → kapatıldı** |
| 18 | **Proxy havuzu üzerinden iç ağa erişim (SSRF)** | **AÇIKTI → kapatıldı** |

## Kapatılan açıklar

### 1. Hizmet engelleme: sınırsız istek gövdesi — yüksek önem

**Bulgu:** 30 MB'lık tek bir JSON isteği (`POST /base-cv/parse`) CV ayrıştırıcısını dakikalarca
meşgul etti; bu sürede sunucu `/healthz` dahil hiçbir isteğe yanıt vermedi. Oturum açmış herhangi
bir kullanıcı uygulamayı tek istekle durdurabiliyordu.

**Düzeltme:**
- `BodySizeLimitMiddleware`: dosya yüklemelerinde 12 MB, diğer isteklerde 2 MB üst sınır. Sınır
  aşılırsa gövde belleğe alınmadan `413` döner.
- CV metni en fazla 120.000 karakter (gerçek CV'ler birkaç on bin karakterdir).

**Doğrulama:** Aynı saldırı artık anında `413` alıyor, sunucu çalışmaya devam ediyor.

### 2. SSRF: proxy havuzuna iç ağ adresi — orta önem

**Bulgu:** Yönetici, proxy olarak `http://169.254.169.254` (bulut meta veri servisi) veya
`http://[fe80::1]` gibi adresler ekleyebiliyordu. Bulutta yayınlandığında bu, sunucunun iç ağını
ve kimlik bilgilerini yoklamak için kullanılabilirdi.

**Düzeltme:** Bulut meta veri adresleri ve ana makine adları, bağlantı-yerel, belirsiz (`0.0.0.0`),
çok noktaya yayın ve ayrılmış adresler proxy olarak reddediliyor.

## Kabul edilen riskler (bilinçli tercih)

- **Yerel proxy adresleri** (`127.0.0.1:8888` gibi) izinlidir: kullanıcının kendi bilgisayarında
  çalışan proxy'ler için gereklidir ve proxy eklemek yalnızca yöneticiye açıktır.
- **CV ayrıştırma maliyeti:** 120.000 karakterlik bir CV yaklaşık 1–2 saniye işlem alır. Oturum
  açmış bir kullanıcı art arda çok sayıda istek gönderirse sunucuyu yavaşlatabilir. Genel bir
  istek hızı sınırlayıcı (ör. platformun ters vekilinde) yayında önerilir.

## Yayın için yapılan ek sertleştirmeler

- Konteyner root olmayan kullanıcıyla (`kariyerizin`, uid 10001) çalışır; Docker sağlık denetimi eklendi.
- Yayında (`APP_ENV=production`) `/docs`, `/redoc`, `/openapi.json` kapalı.
- SQLite: yeni indeksler, yetim kayıt bırakmayan tetikleyiciler, `busy_timeout=5000`,
  `synchronous=NORMAL`; eski veritabanları veri kaybı olmadan göç eder.

## Yayından önce sizin yapmanız gerekenler

1. **E-posta:** Yönetim Paneli › *Uygulama e-posta göndericisi* kartında Gmail adresini ve uygulama
   şifresini girin (parola şifreli saklanır; önce giriş denenir). `.env` / platform paneli de çalışır.
2. **`APP_SECRET_KEY`:** Render otomatik üretir; Railway'de uzun, rastgele bir değer girin ve
   sonra değiştirmeyin.
3. **Kalıcı disk** `/data` yoluna bağlı olmalı; örnek sayısı 1 kalmalı (SQLite).
4. İlk dağıtımdan sonra loglardaki **YÖNETİCİ KURULUM KODU** ile ilk yöneticiyi belirleyin ve
   Yönetim Paneli › Bakım › **Yedek al** ile ilk yedeği alın.
