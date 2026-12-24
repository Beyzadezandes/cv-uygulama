# Kariyerizin'i yayına alma (Oracle Cloud / Render / Railway)

Uygulama tek bir Docker imajı olarak çalışır. `Dockerfile` önce React arayüzünü derler, sonra
FastAPI ile birlikte sunar. Veriler (SQLite, PDF'ler, outbox, yedekler, şifreleme anahtarı)
`/data` klasöründe tutulur. Bu klasör **kalıcı diske** bağlanmalıdır; bağlanmazsa her yeniden
başlatmada veriler silinir.

> SQLite tek sunucu örneğiyle çalışır. Örnek sayısını 1'de bırakın.

## Ortak ayarlar

| Değişken | Değer |
|---|---|
| `APP_ENV` | `production` (imajda hazır) |
| `DATABASE_PATH` | `/data/jobmatch.db` (imajda hazır) |
| `APP_SECRET_KEY` | Uzun, rastgele bir metin. IMAP parolalarını şifreler; **değiştirmeyin** |
| `PUBLIC_URL` | Özel alan adı kullanıyorsanız `https://alanadiniz.com`. Boşsa platformun verdiği adres otomatik kullanılır |
| `ALLOW_REGISTRATION` | `true` (herkes kaydolabilir) veya `false` |
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | Dil modeli (docs/KILAVUZ.md › Dil modeli) |
| `EMAIL_MODE=smtp`, `SMTP_*` | E-posta gönderimi (isteğe bağlı; uygulama içinden de ayarlanır) |
| `GOOGLE_CLIENT_ID/SECRET`, `LINKEDIN_CLIENT_ID/SECRET` | Google / LinkedIn ile giriş (isteğe bağlı). Sağlayıcıya `https://<adres>/auth/oauth/google/callback` (veya `/linkedin/callback`) geri dönüş adresini ekleyin |

Yayında oturum çerezi yalnızca HTTPS üzerinden gönderilir (`Secure`). API yalnızca uygulamanın
kendi adresinden gelen isteklere yanıt verir. Platformun sağlık denetimi `/healthz` adresini
kullanır; bu adres veri döndürmez. Uygulama konteynerde root olmayan bir kullanıcıyla çalışır,
API belgeleri (`/docs`) yayında kapalıdır ve çok büyük istekler `413` ile reddedilir.

**E-posta:** En kolayı, yayına aldıktan sonra uygulama sahibi olarak **Yönetim Paneli › Uygulama
e-posta göndericisi** kartında Gmail adresini ve uygulama şifresini girmektir (önce giriş denenir,
parola şifreli saklanır). Kullanıcılar isterse **Hesabım › E-posta gönderimi**'nden kendi adresini
bağlar. Platform panelinden `EMAIL_MODE=smtp` + `SMTP_*` girmek de hâlâ çalışır.

## Oracle Cloud (ücretsiz, kendi alan adınızla)

Oracle Cloud'un **Always Free** Ampere (ARM) sunucusu ücretsizdir ve kalıcı disklidir. Uygulama
`deploy/oracle/` altındaki Docker Compose ile çalışır; önünde **Caddy** 80/443'ü dinler ve HTTPS
sertifikasını (Let's Encrypt) kendiliğinden alıp yeniler.

1. **Hesap:** https://www.oracle.com/cloud/free/ adresinden hesap açın (kimlik doğrulaması için
   kart istenir; Always Free kaynaklar ücretlendirilmez). Ana bölge (home region) sonradan
   değişmez; Frankfurt veya Amsterdam gibi yakın bir bölge seçin.
2. **Sunucu:** *Compute › Instances › Create instance*
   - Image: **Canonical Ubuntu 24.04** (veya 22.04)
   - Shape: **Ampere › VM.Standard.A1.Flex** — 2 OCPU, 12 GB bellek (Always Free sınırı içinde)
   - Networking: *Assign a public IPv4 address* açık
   - SSH keys: bilgisayarınızdaki **genel** anahtarı (`.pub`) yükleyin. Özel anahtar
     bilgisayarınızda kalır.
   - Oluşunca sayfadaki **Public IP address** değerini not edin.
3. **Ağ izinleri:** Sunucunun *Subnet › Security List › Add Ingress Rules* bölümüne kaynak
   `0.0.0.0/0`, TCP, hedef port **80** ve **443** kuralları ekleyin (22 zaten açıktır).
4. **Alan adı (Güzel Hosting › Alan Adlarım › DNS Yönetimi):**
   - `@` (kariyerizin.com.tr) → **A** → sunucunun genel IP'si
   - `www` → **A** → aynı IP (ya da `CNAME` → kariyerizin.com.tr)
   Alan adı Güzel Hosting'in ad sunucularını kullanıyor olmalı. Değişikliğin yayılması birkaç
   dakika ile birkaç saat sürebilir.
5. **Kurulum:** Sunucuya bağlanın (`ssh ubuntu@<IP>`) ve çalıştırın:

   ```bash
   curl -fsSL https://raw.githubusercontent.com/Beyzadezandes/cv-uygulama/main/deploy/oracle/kur.sh | bash
   ```

   Betik Docker'ı kurar, sunucunun güvenlik duvarında 80/443'ü açar, kodu `/opt/kariyerizin`
   klasörüne indirir, `deploy/oracle/.env` dosyasını oluşturur (`APP_SECRET_KEY` rastgele) ve
   uygulamayı başlatır.
6. **Anahtarlar (isteğe bağlı):** `nano /opt/kariyerizin/deploy/oracle/.env` ile dil modeli
   (`LLM_*`) ve Google/LinkedIn anahtarlarını girin, sonra betiği yeniden çalıştırın.
   Google/LinkedIn'e `https://kariyerizin.com.tr/auth/oauth/<google|linkedin>/callback` dönüş
   adreslerini ekleyin.
7. **İlk yönetici:** Kurulum kodunu görmek için:

   ```bash
   cd /opt/kariyerizin/deploy/oracle && docker compose logs app | grep -i "KURULUM KODU"
   ```

   Sitede **Yönetici girişi › İlk yöneticiyi kurulum koduyla belirle** bölümüne girin. Ardından
   **Yönetim Paneli › Uygulama e-posta göndericisi** kartından Gmail göndericisini bağlayın.

**Güncelleme:** Kod GitHub'a gönderildikten sonra sunucuda `bash /opt/kariyerizin/deploy/oracle/kur.sh`.
Veriler `kariyerizin-data` Docker biriminde kalır; güncelleme verileri silmez.

## Render

1. Depoyu GitHub'a gönderin.
2. Render panelinde **New › Blueprint** seçin ve depoyu bağlayın. `render.yaml` okunur.
3. Sorulan gizli değerleri doldurun: `LLM_*`, isteğe bağlı `PUBLIC_URL` ve `SMTP_*`.
   `APP_SECRET_KEY` Render tarafından üretilir.
4. Kalıcı disk (`/data`, 1 GB) Blueprint'te tanımlıdır. Render'da disk yalnızca ücretli planlarda
   vardır; bu yüzden plan `starter` olarak ayarlıdır.
5. İlk dağıtımdan sonra **Logs** sekmesinde `YÖNETİCİ KURULUM KODU` satırını bulun. Siteye girin
   ve **Yönetici girişi › İlk yöneticiyi kurulum koduyla belirle** bölümüne bu kodu girin.

## Railway

1. Railway'de **New Project › Deploy from GitHub repo** seçin. `railway.json` ve `Dockerfile`
   otomatik kullanılır.
2. Servise bir **Volume** ekleyin ve bağlama yolunu `/data` yapın.
3. **Variables** bölümüne `APP_SECRET_KEY` (uzun, rastgele bir metin) ve gerekiyorsa `LLM_*` ile
   `SMTP_*` değerlerini ekleyin.
4. **Settings › Networking › Generate Domain** ile genel adres alın. Bu adres
   `RAILWAY_PUBLIC_DOMAIN` olarak otomatik tanınır.
5. **Deploy Logs** içindeki `YÖNETİCİ KURULUM KODU` ile ilk yöneticiyi belirleyin.

## Dağıtımdan sonra kontrol

- `https://<adres>/healthz` → `{"status":"ok"}`
- Giriş ekranı açılıyor, kayıt olunabiliyor.
- Kurulum koduyla ilk yönetici belirlendi; Yönetim Paneli › Güvenlik denetimleri yeşil.
- Yönetim Paneli › Bakım › **Yedek al** ile ilk yedeği alın. Yedekler de `/data` diskindedir.

## Google aramalarında görünme

Uygulama arama motorları için `/robots.txt` ve `/sitemap.xml` sunar (`PUBLIC_URL` ayarlıysa).
Yalnızca herkese açık giriş sayfası taranır; kullanıcı verileri ve API yolları taranmaz.
Sayfa başlığı, açıklaması ve paylaşım önizlemesi (`og:*`) `ui/index.html` içindedir.

Google'ın siteyi hızlı bulması için:

1. [Google Search Console](https://search.google.com/search-console) › **Mülk ekle** › **Alan adı**
   seçin ve alan adınızı yazın.
2. Verilen `google-site-verification=…` metnini alan adı panelinizde (ör. Güzel Hosting ›
   DNS Yönetimi) **TXT** kaydı olarak `@` adına ekleyin ve **Doğrula**'ya basın.
3. **Site haritaları** bölümüne `sitemap.xml` yazıp gönderin; **URL denetimi**'nde ana sayfa için
   **Dizine eklenmesini iste**'ye basın.

Yeni bir sitenin aramalarda görünmesi birkaç gün sürebilir; sıralama Google'ın kararıdır.

## Yerelde (Docker ile) deneme

```bash
docker build -t kariyerizi .
docker run -p 8000:8000 -v kariyerizi-data:/data -e APP_SECRET_KEY=yerel-deneme -e PUBLIC_URL=http://localhost:8000 kariyerizi
```
